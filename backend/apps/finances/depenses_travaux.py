"""
Travaux comptés dans les dépenses (demande du 17 nov. 2026) : chaque saisie d'activité valide est une dépense de la
catégorie « Travaux des campements » (même montant, date, bloc, quantité, unité, prix). Annulée ou supprimée, sa dépense
disparaît. Les paiements du campement ne sont pas des dépenses : ils règlent ces travaux et font passer leur statut de
« À payer » à « Payée en partie » puis « Payée ».

Paiement à la saisie : une saisie est payée en totalité à l'enregistrement (l'option d'avance a été retirée le 21 nov.
2026). Ce paiement est rattaché à ses travaux et les règle en premier ; les autres paiements du campement (Bilan) règlent
ensuite d'anciens travaux restés dus, les plus anciens d'abord. Le paiement suit sa saisie : modifiée, son montant suit ;
annulée ou supprimée, il est annulé (rétablie, il revient).

Tenu à jour par des signaux (enregistrement d'un travail ou d'un paiement) et par `synchroniser` après une mise à jour
groupée (annulation d'un travail).
"""
from decimal import Decimal

from django.db.models import Sum
from django.utils import timezone

ZERO = Decimal('0')
REFERENCE_SAISIE = 'Payé à la saisie'
MOTIF_SAISIE_ANNULEE = 'Saisie annulée ou supprimée'


def designation(travail):
    return f"{travail.activite_libelle} — {travail.bloc.nom}"[:255]


def synchroniser(travail):
    """Crée, met à jour ou supprime la dépense d'un travail, puis recalcule les statuts du (des) campement(s) concerné(s)."""
    from apps.exploitation.models import Travail

    from .models import CategorieDepense, Depense

    travail = Travail.objects.select_related('type_travail', 'bloc').get(pk=travail.pk)
    ancienne = Depense.objects.filter(travail=travail).first()
    campements = {travail.bloc.campement_id}
    if ancienne is not None:
        campements.add(ancienne.campement_id)
    if travail.statut == Travail.Statut.ANNULE:
        if ancienne is not None:
            ancienne.delete()
    else:
        valeurs = {
            'categorie': CategorieDepense.travaux(), 'bloc': travail.bloc, 'campement_id': travail.bloc.campement_id,
            'date_depense': travail.date_travail, 'designation': designation(travail), 'quantite': travail.quantite,
            'unite': travail.unite, 'prix_unitaire': travail.prix_unitaire, 'montant_total': travail.montant_total,
            'observation': travail.observation,
        }
        if ancienne is None:
            Depense.objects.create(travail=travail, statut=Depense.Statut.A_PAYER, **valeurs)
        else:
            for champ, valeur in valeurs.items():
                setattr(ancienne, champ, valeur)
            ancienne.save()
    ajuster_paiement_saisie(travail.paiement_saisie_id)
    for campement_id in campements:
        actualiser_statuts(campement_id)


def ajuster_paiement_saisie(paiement_id):
    """
    Le paiement « en totalité » d'une saisie vaut toujours le montant de ses travaux valides : 0 → annulé (motif
    automatique), sinon montant à jour et rétabli s'il avait été annulé automatiquement. Un paiement annulé à la main
    reste annulé.
    """
    from apps.exploitation.models import Travail

    from .models import PaiementCampement

    if not paiement_id:
        return
    paiement = PaiementCampement.objects.filter(pk=paiement_id).first()
    if paiement is None:
        return
    total = (Travail.objects.filter(paiement_saisie_id=paiement_id).exclude(statut=Travail.Statut.ANNULE)
             .aggregate(t=Sum('montant_total'))['t'] or ZERO)
    if total == 0:
        if not paiement.annule:
            PaiementCampement.objects.filter(pk=paiement_id).update(
                annule=True, date_annulation=timezone.now(), motif_annulation=MOTIF_SAISIE_ANNULEE)
    elif paiement.annule and paiement.motif_annulation == MOTIF_SAISIE_ANNULEE:
        PaiementCampement.objects.filter(pk=paiement_id).update(annule=False, date_annulation=None, motif_annulation='', montant=total)
    elif not paiement.annule and paiement.montant != total:
        PaiementCampement.objects.filter(pk=paiement_id).update(montant=total)


def actualiser_statuts(campement_id):
    """
    Statut des dépenses de travaux du campement : chaque paiement à la saisie règle d'abord ses travaux ; le reste des
    paiements valides règle ensuite les travaux encore dus, dans l'ordre (date, puis saisie). Payée, Payée en partie ou À payer.
    """
    from .models import Depense, PaiementCampement

    depenses = list(Depense.objects.filter(campement_id=campement_id, travail__isnull=False)
                    .select_related('travail').order_by('date_depense', 'travail_id'))
    regle = {d.pk: ZERO for d in depenses}
    disponible = ZERO
    for paiement in PaiementCampement.objects.filter(campement_id=campement_id, annule=False).order_by('date_paiement', 'pk'):
        reste = paiement.montant
        for d in depenses:
            if reste > 0 and d.travail.paiement_saisie_id == paiement.pk:
                part = min(reste, d.montant_total - regle[d.pk])
                regle[d.pk] += part
                reste -= part
        disponible += reste
    for d in depenses:
        part = min(disponible, d.montant_total - regle[d.pk])
        regle[d.pk] += part
        disponible -= part
    a_changer = []
    for d in depenses:
        if regle[d.pk] >= d.montant_total:
            statut = Depense.Statut.PAYEE
        elif regle[d.pk] > 0:
            statut = Depense.Statut.AVANCE
        else:
            statut = Depense.Statut.A_PAYER
        if d.statut != statut:
            d.statut = statut
            a_changer.append(d)
    Depense.objects.bulk_update(a_changer, ['statut'])


# --- Signaux ---

def travail_enregistre(sender, instance, raw=False, **kwargs):
    if not raw:
        synchroniser(instance)


def travail_supprime(sender, instance, **kwargs):
    from apps.core.models import Bloc

    ajuster_paiement_saisie(instance.paiement_saisie_id)
    campement_id = Bloc.objects.filter(pk=instance.bloc_id).values_list('campement_id', flat=True).first()
    if campement_id:
        actualiser_statuts(campement_id)


def paiement_change(sender, instance, raw=False, **kwargs):
    if not raw:
        actualiser_statuts(instance.campement_id)
