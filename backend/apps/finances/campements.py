"""
Paiements par campement et état mensuel (refonte client, `SPEC_REFONTE.md`, phase 3). TOUTES les règles sont ici.

- Dû d'un campement = montant de ses travaux (saisies d'activité) non annulés.
- Une saisie d'activité est payée en totalité à l'enregistrement, par un paiement daté du jour des travaux (21 nov. 2026).
- Un paiement du Bilan (ancien reste dû) est versé au responsable, total ou partiel, jamais au-delà du reste à payer ;
  daté du mois en cours, jamais dans le futur. Il a son reçu ; il n'est pas une dépense (les travaux le sont).
- Un reste non payé n'expire pas : il est reporté de mois en mois et se paie quand on veut.
- État d'un mois : dû du mois, payé dans le mois, reste des mois précédents, reste = précédent + dû − payé.
"""
from collections import OrderedDict
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from rest_framework import serializers

from apps.core import formats
from apps.core.models import Campement
from apps.core.utils import parse_periode, periode_courante, shift_periode
from apps.exploitation.models import Travail

from . import clotures
from .models import PaiementCampement

ZERO = Decimal('0')


def fcfa(valeur):
    return formats.fcfa(valeur)


# --- Montants ---

def saisies(campement_ids):
    """Travaux (saisies d'activité) non annulés des campements donnés."""
    return Travail.objects.filter(bloc__campement_id__in=campement_ids).exclude(statut=Travail.Statut.ANNULE)


def paiements_valides(campement_ids):
    return PaiementCampement.objects.filter(campement_id__in=campement_ids, annule=False)


def _somme(queryset, champ):
    return queryset.aggregate(total=Sum(champ))['total'] or ZERO


def du(campement, jusqu_au=None):
    travaux = saisies([campement.pk])
    if jusqu_au is not None:
        travaux = travaux.filter(date_travail__lte=jusqu_au)
    return _somme(travaux, 'montant_total')


def paye(campement, exclure=None):
    paiements = paiements_valides([campement.pk])
    if exclure is not None:
        paiements = paiements.exclude(pk=exclure.pk)
    return _somme(paiements, 'montant')


def reste_a_payer(campement, exclure=None):
    """Reste à payer à ce jour : tout le dû (tous mois confondus) moins tous les paiements valides."""
    return du(campement) - paye(campement, exclure)


def situation_groupe(campement_ids, debut=None, fin=None):
    """
    Situation de plusieurs campements sur une période (bornes facultatives) : SEUL calcul du reste à payer, partagé par le
    bilan, le tableau de bord, la clôture et l'Excel. Un paiement règle le reste du campement, quel que soit le mois du
    travail : le reste à payer tient donc toujours compte des mois précédents.
    taux = part de ce qu'il y avait à payer (reste précédent + dû de la période) réellement payée dans la période.
    """
    travaux, paiements = saisies(campement_ids), paiements_valides(campement_ids)
    precedent = ZERO
    if debut is not None:
        precedent = (_somme(travaux.filter(date_travail__lt=debut), 'montant_total')
                     - _somme(paiements.filter(date_paiement__lt=debut), 'montant'))
        travaux, paiements = travaux.filter(date_travail__gte=debut), paiements.filter(date_paiement__gte=debut)
    if fin is not None:
        travaux, paiements = travaux.filter(date_travail__lte=fin), paiements.filter(date_paiement__lte=fin)
    du_periode, paye_periode = _somme(travaux, 'montant_total'), _somme(paiements, 'montant')
    a_payer = precedent + du_periode
    return {'du_mois': du_periode, 'paye_mois': paye_periode, 'reste_precedent': precedent,
            'reste': a_payer - paye_periode, 'taux': (paye_periode / a_payer) if a_payer > 0 else None}


def situation(campement, periode):
    """État d'un mois pour un campement : dû, payé, reste des mois précédents et reste à payer à la fin du mois."""
    debut, fin = parse_periode(periode)
    return situation_groupe([campement.pk], debut, fin)


def mois_actifs(campement):
    """Mois (AAAA-MM), du premier mois avec une saisie ou un paiement jusqu'au mois en cours, du plus récent au plus ancien."""
    dates = [d for d in (
        Travail.objects.filter(bloc__campement=campement).order_by('date_travail').values_list('date_travail', flat=True).first(),
        PaiementCampement.objects.filter(campement=campement).order_by('date_paiement').values_list('date_paiement', flat=True).first(),
    ) if d is not None]
    courant = periode_courante()
    if not dates:
        return [courant]
    mois, periode = [], min(dates).strftime('%Y-%m')
    while periode <= courant:
        mois.append(periode)
        periode = shift_periode(periode, 1)
    return list(reversed(mois))


def historique(campement, mois=None):
    """Situation de chaque mois (dû, payé, reste des mois précédents, reste fin de mois), du plus récent au plus ancien."""
    return [{'periode': periode, **situation(campement, periode)} for periode in (mois or mois_actifs(campement))]


def lignes_etat(campement, periode):
    """
    Une ligne par bloc, activité, unité et prix unitaire du mois : quantité cumulée × prix = montant.
    Le prix n'est pas attaché à l'activité : il est saisi à chaque enregistrement et peut changer ; deux prix différents
    pour la même activité sur le même bloc donnent donc deux lignes.
    """
    debut, fin = parse_periode(periode)
    travaux = (saisies([campement.pk]).filter(date_travail__range=(debut, fin))
               .select_related('bloc', 'type_travail').order_by('bloc__nom', 'bloc_id', 'date_travail', 'pk'))
    groupes = OrderedDict()
    for t in travaux:
        cle = (t.bloc_id, t.activite_libelle, t.unite, t.prix_unitaire)
        g = groupes.setdefault(cle, {'bloc_id': t.bloc_id, 'bloc_nom': t.bloc.nom, 'superficie': t.bloc.superficie,
                                     'nombre_plantes': t.bloc.nombre_plantes, 'activite': t.activite_libelle, 'unite': t.unite,
                                     'quantite': ZERO, 'prix_unitaire': [], 'montant': ZERO})
        g['quantite'] += t.quantite
        g['montant'] += t.montant_total
        if t.prix_unitaire not in g['prix_unitaire']:
            g['prix_unitaire'].append(t.prix_unitaire)
    return sorted(groupes.values(), key=lambda g: (g['bloc_nom'].lower(), g['bloc_id'], g['activite'], g['prix_unitaire']))


# --- Paiements ---

def _pas_dans_le_futur(date_paiement):
    if date_paiement > timezone.localdate():
        raise serializers.ValidationError({'date': 'La date du paiement ne peut pas être dans le futur.'})


def verifier_date(date_paiement):
    aujourd_hui = timezone.localdate()
    if date_paiement > aujourd_hui:
        raise serializers.ValidationError({'date': 'La date du paiement ne peut pas être dans le futur.'})
    if (date_paiement.year, date_paiement.month) != (aujourd_hui.year, aujourd_hui.month):
        raise serializers.ValidationError({'date': 'La date du paiement doit être dans le mois en cours.'})


def _verifier_montant(campement, montant, exclure=None):
    reste = reste_a_payer(campement, exclure)
    if reste <= 0:
        raise serializers.ValidationError({'montant': f'Rien à payer : le campement {campement.nom} est à jour.'})
    if montant > reste:
        raise serializers.ValidationError({'montant': f'Le montant dépasse le reste à payer du campement ({fcfa(reste)}).'})


def _responsable(campement):
    personne = campement.responsable
    return (personne.nom_complet, personne.telephone or '') if personne is not None else ('', '')


@transaction.atomic
def enregistrer_paiement(campement, montant, date_paiement, type_paiement, reference='', observation='', a_la_saisie=False):
    # Paiement à la saisie : daté du jour des travaux, même sur un mois passé (21 nov. 2026) ; sinon mois en cours seulement
    # Verrou du campement : deux paiements simultanés ne peuvent pas dépasser le reste à payer
    campement = Campement.objects.select_for_update(of=('self',)).select_related('responsable').get(pk=campement.pk)
    if a_la_saisie:
        _pas_dans_le_futur(date_paiement)
    else:
        verifier_date(date_paiement)
    clotures.verifier_ouverte(date_paiement)
    _verifier_montant(campement, montant)
    nom, telephone = _responsable(campement)
    paiement = PaiementCampement.objects.create(
        campement=campement, montant=montant, date_paiement=date_paiement, type_paiement=type_paiement,
        reference=reference, observation=observation, beneficiaire_nom=nom, beneficiaire_telephone=telephone)
    return paiement


@transaction.atomic
def annuler_paiement(paiement, motif=''):
    """Le paiement reste dans l'historique (numéro, reçu marqué annulé) mais ne compte plus."""
    paiement = PaiementCampement.objects.select_for_update(of=('self',)).get(pk=paiement.pk)
    if paiement.annule:
        raise serializers.ValidationError({'detail': 'Ce paiement est déjà annulé.'})
    clotures.verifier_ouverte(paiement.date_paiement)
    paiement.annule, paiement.date_annulation = True, timezone.now()
    paiement.motif_annulation = (motif or '').strip()[:255]
    paiement.save(update_fields=['annule', 'date_annulation', 'motif_annulation'])
    return paiement


@transaction.atomic
def reactiver_paiement(paiement):
    """Remet en vigueur un paiement annulé, si le reste à payer le permet encore."""
    paiement = PaiementCampement.objects.select_for_update().get(pk=paiement.pk)
    if not paiement.annule:
        raise serializers.ValidationError({'detail': "Ce paiement n'est pas annulé."})
    campement = Campement.objects.select_for_update().get(pk=paiement.campement_id)
    clotures.verifier_ouverte(paiement.date_paiement)
    reste = reste_a_payer(campement)
    if paiement.montant > reste:
        raise serializers.ValidationError({'detail': f'Réactivation impossible : le reste à payer du campement n\'est plus que de {fcfa(reste)}.'})
    paiement.annule, paiement.date_annulation, paiement.motif_annulation = False, None, ''
    paiement.save(update_fields=['annule', 'date_annulation', 'motif_annulation'])
    return paiement
