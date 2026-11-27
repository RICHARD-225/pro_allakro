"""
Vue d'ensemble des campements (21 nov. 2026) : l'écran « Campements » montre, pour chaque campement, l'essentiel (responsable,
blocs, superficie, plants) et sa situation du mois (travaux, dépenses, payé, reste) ; la fiche d'un campement ajoute le
résumé des mois passés. Les montants viennent des règles de `campements.py` (dû, payé, reste) et des dépenses du campement.
"""
from decimal import Decimal

from django.db.models import Count, Sum
from django.db.models.functions import TruncMonth

from apps.core.models import Bloc
from apps.core.utils import parse_periode, periode_courante
from apps.exploitation.models import Travail

from . import campements as regles
from .models import Depense

ZERO = Decimal('0')


def _nb(valeur):
    return float(valeur or 0)


def _stats_blocs(campement):
    """Blocs actifs du campement : nombre, superficie et plants (somme)."""
    blocs = Bloc.objects.filter(campement=campement, actif=True)
    total = blocs.aggregate(n=Count('pk'), ha=Sum('superficie'), plants=Sum('nombre_plantes'))
    return {'nb_blocs': total['n'] or 0, 'superficie': _nb(total['ha']), 'nombre_plantes': int(total['plants'] or 0)}


def _depenses_du_mois(campement, debut, fin):
    return (Depense.objects.filter(campement=campement, date_depense__range=(debut, fin))
            .aggregate(t=Sum('montant_total'))['t'] or ZERO)


def apercu(campement, periode=None):
    """Une ligne de la liste des campements : informations essentielles et situation du mois."""
    periode = periode or periode_courante()
    debut, fin = parse_periode(periode)
    situation = regles.situation(campement, periode)
    travaux = regles.saisies([campement.pk]).filter(date_travail__range=(debut, fin))
    derniere = regles.saisies([campement.pk]).order_by('-date_travail').values_list('date_travail', flat=True).first()
    responsable = campement.responsable
    return {
        'id': campement.pk, 'nom': campement.nom, 'actif': campement.actif, 'localisation': campement.localisation,
        'description': campement.description, 'plantation_id': campement.plantation_id, 'plantation_nom': campement.plantation.nom,
        'responsable_id': campement.responsable_id, 'responsable_nom': responsable.nom_complet if responsable else '',
        'responsable_telephone': (responsable.telephone or '') if responsable else '',
        **_stats_blocs(campement),
        'periode': periode, 'nb_travaux_mois': travaux.count(),
        'du_mois': _nb(situation['du_mois']), 'paye_mois': _nb(situation['paye_mois']),
        'reste': _nb(situation['reste']), 'depenses_mois': _nb(_depenses_du_mois(campement, debut, fin)),
        'derniere_saisie': derniere.isoformat() if derniere else None,
    }


def depenses_par_mois(campement):
    """Dépenses du campement mois par mois : total, dont travaux (saisies d'activité) et dont autres dépenses."""
    mois = {}
    lignes = (Depense.objects.filter(campement=campement).annotate(m=TruncMonth('date_depense'))
              .values('m', 'travail_id').annotate(total=Sum('montant_total'), n=Count('pk')))
    for l in lignes:
        periode = l['m'].strftime('%Y-%m')
        entree = mois.setdefault(periode, {'travaux': ZERO, 'autres': ZERO, 'nb_travaux': 0})
        if l['travail_id'] is not None:
            entree['travaux'] += l['total']
            entree['nb_travaux'] += l['n']
        else:
            entree['autres'] += l['total']
    return mois


def resume(campement, nb_mois_passes=12):
    """Fiche d'un campement : situation du mois en cours, activités du mois et résumé des mois passés (le plus récent d'abord)."""
    periode = periode_courante()
    ligne = apercu(campement, periode)
    depenses = depenses_par_mois(campement)
    par_activite = {}
    for l in regles.lignes_etat(campement, periode):
        par_activite[l['activite']] = par_activite.get(l['activite'], ZERO) + l['montant']
    historique = {h['periode']: h for h in regles.historique(campement)}
    # Mois passés : seulement ceux où il s'est passé quelque chose (dépenses, travaux ou paiements), jusqu'à nb_mois_passes
    actifs = set(depenses) | {p for p, h in historique.items() if h['du_mois'] or h['paye_mois']}
    periodes = sorted((p for p in actifs if p < periode), reverse=True)[:nb_mois_passes]
    passes = []
    for p in periodes:
        d = depenses.get(p, {'travaux': ZERO, 'autres': ZERO, 'nb_travaux': 0})
        h = historique.get(p)
        passes.append({
            'periode': p, 'depenses': _nb(d['travaux'] + d['autres']), 'travaux': _nb(d['travaux']), 'autres': _nb(d['autres']),
            'nb_travaux': d['nb_travaux'], 'paye': _nb(h['paye_mois']) if h else 0.0, 'reste': _nb(h['reste']) if h else 0.0,
        })
    return {
        'campement': ligne,
        'par_activite': [{'activite': a, 'montant': _nb(m)} for a, m in sorted(par_activite.items(), key=lambda x: -x[1])],
        'mois_passes': passes,
        'depenses_annee': _nb(sum((v['travaux'] + v['autres'] for p, v in depenses.items() if p[:4] == periode[:4]), ZERO)),
        'nb_travaux_total': Travail.objects.filter(bloc__campement=campement).exclude(statut=Travail.Statut.ANNULE).count(),
    }
