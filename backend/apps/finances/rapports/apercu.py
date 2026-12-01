"""
Aperçu du classeur Excel (30 nov. 2026) : le contenu de chaque feuille, lisible à l'écran avant de télécharger le fichier.
Mêmes données que le classeur (`donnees.feuilles`), mises en forme comme dans l'interface : chaque valeur est déjà du texte
(espaces fines, virgule décimale, dates en jj/mm/aaaa) et chaque colonne dit de quel côté s'aligner. Seules les premières
lignes de chaque tableau sont envoyées ; le fichier contient tout.
"""
from datetime import date, datetime
from decimal import Decimal

from apps.core import formats

from . import donnees

LIGNES_PAR_TABLEAU = 8
A_DROITE = {'montant', 'quantite', 'entier', 'pourcentage'}
AU_CENTRE = {'date', 'dateheure', 'statut', 'evolution'}


def _texte(valeur, type_):
    """Une valeur de cellule, mise en forme selon le type de sa colonne (comme dans le fichier Excel)."""
    if isinstance(valeur, donnees.Cellule):
        valeur, type_ = valeur.valeur, valeur.type
    if valeur is None or valeur == '':
        return ''
    if isinstance(valeur, datetime):
        return valeur.strftime('%d/%m/%Y %H:%M')
    if isinstance(valeur, date):
        return valeur.strftime('%m/%Y') if type_ == 'mois' else valeur.strftime('%d/%m/%Y')
    if type_ == 'pourcentage':
        return f"{formats.nombre(Decimal(str(valeur)) * 100, 1)}{formats.ESPACE}%"
    if type_ == 'evolution':
        v = Decimal(str(valeur)) * 100
        return f"{'▲' if v > 0 else '▼' if v < 0 else ''} {formats.nombre(abs(v), 1)}{formats.ESPACE}%".strip()
    if isinstance(valeur, (int, float, Decimal)) and not isinstance(valeur, bool):
        return formats.montant(valeur) if type_ in ('montant', 'entier') else formats.nombre(valeur)
    return str(valeur)


def _alignement(type_):
    return 'droite' if type_ in A_DROITE else 'centre' if type_ in AU_CENTRE else 'gauche'


def _tableau(tableau):
    colonnes = tableau.colonnes
    lignes = [[_texte(v, c.type) for v, c in zip(ligne, colonnes)] for ligne in tableau.lignes[:LIGNES_PAR_TABLEAU]]
    total = None
    if tableau.lignes and any(c.total == 'somme' for c in colonnes):
        total = []
        for i, c in enumerate(colonnes):
            if c.total == 'somme':
                somme = sum((Decimal(str(l[i])) for l in tableau.lignes if isinstance(l[i], (int, float, Decimal))), Decimal('0'))
                total.append(_texte(somme, c.type if c.type != 'pourcentage' else 'pourcentage'))
            else:
                total.append(tableau.libelle_total if i == 0 else '')
    return {
        'titre': tableau.titre, 'note': tableau.note, 'vide': tableau.vide,
        'colonnes': [{'titre': c.titre, 'alignement': _alignement(c.type)} for c in colonnes],
        'lignes': lignes, 'total': total, 'nb_lignes': len(tableau.lignes),
        'masquees': max(len(tableau.lignes) - LIGNES_PAR_TABLEAU, 0),
    }


def apercu(perimetre, utilisateur):
    """Synthèse (indicateurs) et feuilles du classeur, prêtes à afficher."""
    feuilles = donnees.feuilles(perimetre)
    resume = donnees.synthese(perimetre)
    return {
        'periode': perimetre.libelle_periode, 'perimetre': perimetre.libelle_perimetre, 'fichier': perimetre.nom_fichier,
        'indicateurs': [{'theme': theme, 'valeurs': [{'libelle': i.libelle, 'valeur': _texte(i.valeur, i.type) or '—'} for i in indicateurs]}
                        for theme, indicateurs in resume.groupes],
        'feuilles': [{'nom': f.nom, 'titre': f.titre, 'description': f.description, 'nb_lignes': f.nb_lignes,
                      'etat_actuel': f.etat_actuel, 'tableaux': [_tableau(t) for t in f.tableaux]} for f in feuilles],
    }
