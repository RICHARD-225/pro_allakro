"""
Fiche des travaux (19 nov. 2026) : fiche VIERGE remise au responsable du campement au début du mois, pour noter à la
main les travaux faits sur le campement ; elle sert ensuite à la saisie dans l'application. Seul le campement peut être
imprimé ; le nom et le contact du responsable, le mois et les dates se remplissent à la main.
"""
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, Spacer, Table, TableStyle

from .recus import (LARGEUR, LIGNE, STYLE_ENTETE, STYLE_LIBELLE, STYLE_VALEUR, VERT, VERT_CLAIR, _nom_utilisateur,
                    construire, construire_lot, echapper, signatures)

NB_LIGNES = 13  # une seule feuille A4, ligne Total et signatures comprises


def _champs(campement):
    """Campement (imprimé s'il est choisi) ; responsable, contact et mois laissés à remplir à la main."""
    lignes = [
        ('Campement', campement.nom if campement else ''),
        ('Nom du responsable', ''),
        ('Contact du responsable', ''),
        ('Mois', ''),
    ]
    donnees = [[Paragraph(libelle, STYLE_LIBELLE), Paragraph(echapper(valeur) if valeur else '', STYLE_VALEUR)]
               for libelle, valeur in lignes]
    t = Table(donnees, colWidths=[LARGEUR * 0.3, LARGEUR * 0.7], rowHeights=[9 * mm] * len(lignes))
    t.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'BOTTOM'), ('LINEBELOW', (1, 0), (1, -1), 0.6, LIGNE),
        ('LEFTPADDING', (0, 0), (-1, -1), 4), ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
    ]))
    return t


def _grille(nombre):
    """Tableau à remplir : une ligne par travail fait sur le campement, son total, et le total de la fiche en bas."""
    entetes = ['Date', 'Bloc', 'Activité', 'Quantité', 'Unité', 'Total (FCFA)', 'Observations']
    parts = [1.4, 1.5, 2.4, 1.3, 1.1, 1.7, 2.3]
    total = sum(parts)
    donnees = ([[Paragraph(e, STYLE_ENTETE) for e in entetes]] + [[''] * len(entetes) for _ in range(nombre)]
               + [[Paragraph('Total', STYLE_ENTETE)] + [''] * (len(entetes) - 1)])
    t = Table(donnees, colWidths=[LARGEUR * p / total for p in parts], rowHeights=[None] + [9.5 * mm] * (nombre + 1), repeatRows=1)
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), VERT_CLAIR), ('LINEBELOW', (0, 0), (-1, 0), 1, VERT),
        ('GRID', (0, 1), (-1, -1), 0.5, LIGNE), ('BOX', (0, 0), (-1, -1), 0.8, LIGNE),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'), ('TOPPADDING', (0, 0), (-1, 0), 4), ('BOTTOMPADDING', (0, 0), (-1, 0), 4),
        # Ligne « Total » : libellé sur Date à Unité ; case blanche sous la colonne Total pour y écrire le total de la fiche
        ('SPAN', (0, -1), (4, -1)), ('BACKGROUND', (0, -1), (-1, -1), VERT_CLAIR), ('BACKGROUND', (5, -1), (5, -1), colors.white),
        ('LINEABOVE', (0, -1), (-1, -1), 1, VERT),
    ]))
    return t


def _elements(campement, nb_lignes):
    return [_champs(campement), Spacer(1, 6 * mm), _grille(nb_lignes), Spacer(1, 4 * mm),
            signatures('Le responsable du campement', 'Pour ALLAKRO')]


def fiche_travaux(campement=None, utilisateur=None, nb_lignes=NB_LIGNES):
    return construire('FICHE DES TRAVAUX', '', _elements(campement, nb_lignes), _nom_utilisateur(utilisateur), nature='Fiche',
                      reference=campement.nom if campement else 'À remplir sur le campement')


def fiches_travaux(campements, utilisateur=None, nb_lignes=NB_LIGNES):
    """Une fiche par campement dans un seul PDF (une page chacune) : à imprimer d'un coup au début du mois."""
    return construire_lot('FICHE DES TRAVAUX', [(c.nom, _elements(c, nb_lignes)) for c in campements],
                          _nom_utilisateur(utilisateur), nature='Fiche')
