"""Indicateurs du tableau de bord et du bilan mensuel, calculés en base."""
from decimal import Decimal

from django.db.models import Q, Sum
from django.db.models.functions import TruncMonth
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.achats.models import AchatParticulier
from apps.core.models import Bloc, Campement
from apps.core.utils import ids_campements, parse_periode, periode_courante, periode_of, shift_periode
from apps.exploitation.models import Travail
from apps.stock.models import Produit

from . import campements as regles_campements
from .models import CategorieDepense, Depense, PaiementCampement

MOIS_COURTS = ['Jan', 'Fév', 'Mar', 'Avr', 'Mai', 'Jun', 'Jul', 'Aoû', 'Sep', 'Oct', 'Nov', 'Déc']


def somme(queryset, champ):
    return float(queryset.aggregate(total=Sum(champ))['total'] or 0)


def periodes_disponibles():
    """Mois en cours et mois pour lesquels il existe des données, du plus récent au plus ancien."""
    mois = set()
    for model, champ in ((Depense, 'date_depense'), (Travail, 'date_travail'),
                         (PaiementCampement, 'date_paiement'), (AchatParticulier, 'date_achat')):
        mois.update(model.objects.annotate(m=TruncMonth(champ)).values_list('m', flat=True).distinct())
    return sorted({periode_of(m) for m in mois if m} | {periode_courante()}, reverse=True)


class TableauDeBordView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        params = request.query_params
        periodes = periodes_disponibles()
        # Par défaut le mois en cours (19 nov. 2026) : un nouveau mois commence vide, les mois passés restent consultables
        periode = params.get('periode') or periode_courante()
        try:
            debut, fin = parse_periode(periode)
        except Exception:
            raise serializers.ValidationError({'periode': 'Période invalide (format attendu : AAAA-MM).'})

        campement_id = params.get('campement_id')
        if campement_id and not campement_id.isdigit():
            raise serializers.ValidationError({'campement_id': 'Identifiant invalide.'})

        return Response(construire_tableau(periode, periodes, campement_id))


def construire_tableau(periode, periodes, campement_id=None):
    """Indicateurs d'un mois (toute l'exploitation ou un campement) : utilisés par l'écran, le bilan et la clôture mensuelle."""
    debut, fin = parse_periode(periode)
    # Périmètre : tout, ou un campement (19 nov. 2026 : plus de filtre par bloc, tout se rattache au campement)
    def perimetre(qs, campement_lookup='campement_id'):
        if campement_id:
            return qs.filter(**{f'{campement_lookup}__in': ids_campements(campement_id)})
        return qs

    depenses = perimetre(Depense.objects.all())
    depenses_mois = depenses.filter(date_depense__range=(debut, fin))
    total_depenses = somme(depenses_mois, 'montant_total')
    prec_debut, prec_fin = parse_periode(shift_periode(periode, -1))
    total_precedent = somme(depenses.filter(date_depense__range=(prec_debut, prec_fin)), 'montant_total')
    evolution = round((total_depenses - total_precedent) / total_precedent * 100) if total_precedent else 0
    depenses_payees = somme(depenses_mois.filter(statut='PAYEE'), 'montant_total')

    par_categorie = [
        {'name': row['categorie__libelle'], 'value': float(row['total'])}
        for row in depenses_mois.values('categorie__libelle').annotate(total=Sum('montant_total')).order_by('-total')
        if row['total']
    ]

    # Par rubrique du rapport du mois : dépenses plantation ou prévisions
    rubriques = dict(CategorieDepense.Rubrique.choices)
    par_rubrique = [
        {'name': rubriques.get(row['categorie__rubrique'], row['categorie__rubrique']), 'value': float(row['total'])}
        for row in depenses_mois.values('categorie__rubrique').annotate(total=Sum('montant_total')).order_by('-total')
        if row['total']
    ]
    # Par nature : travaux des campements, ou « Hors travaux » (achats, charges…)
    par_activite_totaux = {}
    for depense in depenses_mois.only('montant_total', 'travail_id'):
        nom = 'Travaux des campements' if depense.travail_id else 'Hors travaux'
        par_activite_totaux[nom] = par_activite_totaux.get(nom, Decimal('0')) + depense.montant_total
    par_activite = [{'name': nom, 'value': float(total)}
                    for nom, total in sorted(par_activite_totaux.items(), key=lambda x: -x[1]) if total]

    campements = Campement.objects.filter(actif=True).select_related('responsable')
    if campement_id:
        campements = campements.filter(pk__in=ids_campements(campement_id))
    filtre_dep = Q(depenses__date_depense__range=(debut, fin))
    par_campement = [
        {'name': c.nom.replace('Campement ', ''), 'label': c.nom, 'value': float(c.total or 0),
         'responsable': c.responsable.nom_complet if c.responsable_id else None}
        for c in campements.annotate(total=Sum('depenses__montant_total', filter=filtre_dep))
    ]
    # Prévisions communes à tous les campements (sans campement) : une ligne à part, pour que la somme soit le total
    communes = somme(depenses_mois.filter(campement__isnull=True), 'montant_total') if not campement_id else 0
    if communes:
        par_campement.append({'name': 'Tous les campements', 'label': 'Tous les campements', 'value': communes, 'responsable': None})

    debut_6_mois, _ = parse_periode(shift_periode(periode, -5))
    totaux_mois = {
        periode_of(row['m']): float(row['total'] or 0)
        for row in depenses.filter(date_depense__range=(debut_6_mois, fin))
        .annotate(m=TruncMonth('date_depense')).values('m').annotate(total=Sum('montant_total'))
    }
    evolution_data = []
    for decalage in range(-5, 1):
        p = shift_periode(periode, decalage)
        evolution_data.append({'month': MOIS_COURTS[int(p[5:7]) - 1], 'periode': p, 'total': totaux_mois.get(p, 0)})

    travaux = perimetre(Travail.objects.exclude(statut='ANNULE'), campement_lookup='bloc__campement_id') \
        .filter(date_travail__range=(debut, fin))
    # Même calcul que le bilan (finances/campements.situation_groupe) : reste à payer = reste des mois précédents + dû
    # − payé. Les clés gardent leur nom (résumés des mois déjà clôturés).
    if campement_id:
        ids_situation = list(ids_campements(campement_id))
    else:
        ids_situation = list(Campement.objects.values_list('pk', flat=True))
    situation = regles_campements.situation_groupe(ids_situation, debut, fin)
    remuneration_due = float(situation['du_mois'])
    remuneration_payee = float(situation['paye_mois'])
    reste_precedent = float(situation['reste_precedent'])
    reste_a_payer = float(situation['reste'])
    # Montant des travaux par activité (les unités diffèrent d'une activité à l'autre : on compare des FCFA)
    travaux_par_type = [
        {'name': row['type_travail__libelle'], 'value': float(row['total'] or 0)}
        for row in travaux.values('type_travail__libelle').annotate(total=Sum('montant_total')).order_by('-total')
    ]

    achats = perimetre(AchatParticulier.objects.filter(date_achat__range=(debut, fin)))

    # Stock par campement (21 nov. 2026) : une alerte par produit et campement sous le seuil
    from apps.stock.models import stocks_par_campement

    ids = ids_campements(campement_id) if campement_id else None
    produits = list(Produit.objects.filter(actif=True).avec_stock(ids))
    stocks = stocks_par_campement(produits, ids)
    alertes = [
        {'id': p.pk, 'nom': p.nom, 'campement_nom': s['campement_nom'], 'unite': p.unite,
         'stock_calcule': float(s['stock']), 'stock_minimum': float(p.stock_minimum)}
        for p in produits for s in stocks.get(p.pk, []) if s['stock'] < p.stock_minimum
    ]
    if not campement_id:  # produit jamais entré en stock dans aucun campement
        alertes += [{'id': p.pk, 'nom': p.nom, 'campement_nom': None, 'unite': p.unite, 'stock_calcule': 0.0,
                     'stock_minimum': float(p.stock_minimum)} for p in produits if p.pk not in stocks and p.stock_minimum > 0]

    blocs = perimetre(Bloc.objects.filter(actif=True))

    return ({
        'periode': periode,
        'periodes': periodes,
        'kpis': {
            'totalDepenses': total_depenses,
            'depensesEvolution': evolution,
            'depensesPayees': depenses_payees,
            # « Avance » : payé en partie (achat ou travail) ; « À payer » : travaux pas encore payés (17 nov. 2026)
            'depensesAvances': somme(depenses_mois.filter(statut='AVANCE'), 'montant_total'),
            'depensesAPayer': somme(depenses_mois.filter(statut='A_PAYER'), 'montant_total'),
            'depensesEnAttente': total_depenses - depenses_payees,
            'remunerationDuee': remuneration_due,
            'remunerationPayee': remuneration_payee,
            'resteAPayer': reste_a_payer,
            'restePrecedent': reste_precedent,
            'tauxPaiement': round(situation['taux'] * 100) if situation['taux'] is not None else 0,
            'nbTravaux': travaux.count(),
            'montantTravaux': somme(travaux, 'montant_total'),
            'quantiteTotale': somme(travaux.filter(unite='ha'), 'quantite'),
            'stockDisponible': float(sum((p.stock_calcule for p in produits), Decimal('0'))),
            'valeurStock': float(sum((p.stock_calcule * p.prix_unitaire for p in produits), Decimal('0'))),
            'achatsParticuliers': somme(achats, 'montant_total'),
            'nbAchats': achats.count(),
            'blocsActifs': blocs.count(),
        },
        'depensesParCategorie': par_categorie,
        'depensesParCampement': par_campement,
        'depensesParActivite': par_activite,
        'depensesParRubrique': par_rubrique,
        'depensesEvolutionData': evolution_data,
        'remunerationData': [
            {'name': 'Reste des mois précédents', 'value': reste_precedent},
            {'name': 'Dû du mois', 'value': remuneration_due},
            {'name': 'Payé', 'value': remuneration_payee},
            {'name': 'Reste à payer', 'value': reste_a_payer},
        ],
        'travauxData': travaux_par_type,
        'stockAlerts': alertes,
    })
