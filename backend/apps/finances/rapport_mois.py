"""
Rapport du mois, sur le modèle de la feuille du client « Rapport du mois de … » (mise en page reprise de sa photo, 27 nov. 2026) :

  Rubriques | Désignations | Coûts unitaires | Nombres | (unité) | Coûts totaux | Coût / rubrique | Cumul

- Rubriques : « Dépenses plantation » et « Prévisions » (rubrique choisie sur chaque catégorie de dépense). Dépenses plantation :
  Travaux des campements (une ligne par activité), Salaires, Achats aux particuliers (un seul cumul), puis les autres
  catégories (entretien…). Prévisions : Carburant, Loyer, Communication, Équipement, puis les autres.
- Dans une rubrique, les lignes sont rangées par catégorie (bandes de couleur).
- « Coût / rubrique » : un total pour toute la rubrique « Dépenses plantation » ; un total par catégorie dans « Prévisions »
  (comme la feuille du client). « Cumul » : un seul total, celui de tout le tableau.
- Pied : « Fait à …, le … » et le signataire (réglés dans les Paramètres), puis la situation des campements. Pas de cumul
  depuis janvier (cumuls par catégorie et par activité supprimés à la demande du client, 27 nov. 2026).

Le rapport reprend exactement les dépenses du mois (même total que la page Dépenses) : les travaux en font partie
depuis le 17 nov. 2026 ; les paiements aux campements les règlent et figurent dans « Situation des campements ».
"""
from datetime import date as Date
from decimal import Decimal

from django.utils import timezone

from apps.core.unites import nom_unite, par_unite
from apps.core.utils import cle_comparaison, parse_periode
from apps.core.validators import libelle_periode

from . import campements as regles_campements
from .models import CategorieDepense, Depense

ZERO = Decimal('0')
# Deux rubriques (rubrique choisie sur chaque catégorie de dépense) : « Dépenses plantation » (travaux, salaires, achats aux
# particuliers, entretien…) puis « Prévisions » (carburant, loyer, communication, équipement…).
ORDRE_RUBRIQUES = [CategorieDepense.Rubrique.PLANTATION, CategorieDepense.Rubrique.PREVISIONS]
# Catégories en tête de leur rubrique, dans cet ordre (1er déc. 2026) : Dépenses plantation commence par les travaux, puis les
# salaires, puis les achats aux particuliers ; Prévisions par carburant, loyer, communication, équipement.
# Clés de `cle_comparaison` (majuscules, sans accents).
PRIORITE = {
    CategorieDepense.Rubrique.PREVISIONS: ['CARBURANT', 'LOYER', 'COMMUNICATION', 'EQUIPEMENT'],
}
LIBELLE_ACHATS = 'Achats aux particuliers'
MOIS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre']


def date_longue(jour):
    return f"{jour.day:02d}/{jour.month:02d}/{jour.year}"


def _ligne(designation, unite, quantite, prix, montant):
    return {'designation': designation, 'unite': unite or '', 'quantite': Decimal(quantite or 0), 'montant': Decimal(montant or 0),
            'prix': {Decimal(prix or 0).normalize()}, 'nb': 1, 'sans_detail': False}


def _elements(depense):
    """Ligne(s) brutes d'une dépense : activité pour un travail, vendeur et produit pour un achat, sinon la désignation."""
    travail = getattr(depense, 'travail', None)
    if travail is not None:
        return _ligne(travail.activite_libelle, travail.unite, travail.quantite, travail.prix_unitaire, depense.montant_total)
    achat = getattr(depense, 'achat_particulier', None)
    if achat is not None:
        # Les achats aux particuliers se cumulent en une seule ligne (seul le versé compte pour un achat payé en partie)
        ligne = _ligne(LIBELLE_ACHATS, '', 0, 0, depense.montant_total)
        ligne['sans_detail'] = True
        return ligne
    return _ligne(depense.designation, depense.unite, depense.quantite, depense.prix_unitaire, depense.montant_total)


def _regrouper(lignes_brutes):
    groupes = {}
    for l in lignes_brutes:
        cle = (cle_comparaison(l['designation']), l['unite'], l['sans_detail'])
        g = groupes.get(cle)
        if g is None:
            groupes[cle] = l
        else:
            g['quantite'] += l['quantite']
            g['montant'] += l['montant']
            g['prix'] |= l['prix']
            g['nb'] += 1
    lignes = []
    for g in sorted(groupes.values(), key=lambda x: cle_comparaison(x['designation'])):
        if g['sans_detail']:
            cout, moyen, nombre = None, False, None
        elif len(g['prix']) == 1:
            cout, moyen, nombre = next(iter(g['prix'])), False, g['quantite']
        else:  # prix différents d'une saisie à l'autre : coût moyen
            cout = (g['montant'] / g['quantite']).quantize(Decimal('0.01')) if g['quantite'] else None
            moyen, nombre = True, g['quantite']
        lignes.append({'designation': g['designation'], 'unite': g['unite'], 'unite_libelle': nom_unite(g['unite']),
                       'par_unite': par_unite(g['unite']), 'cout_unitaire': cout, 'cout_moyen': moyen, 'nombre': nombre,
                       'cout_total': g['montant'], 'nb_saisies': g['nb']})
    return lignes


def _depenses(p, debut, fin):
    return p.filtrer(Depense.objects.filter(date_depense__range=(debut, fin)))


def _rubrique_de(categorie):
    return CategorieDepense.Rubrique.PLANTATION if categorie.systeme else categorie.rubrique


def _rang(categorie, rubrique):
    """Place d'une catégorie dans sa rubrique : travaux, salaires, achats aux particuliers, puis celles de PRIORITE, puis les autres par nom."""
    if categorie.code == CategorieDepense.CODE_TRAVAUX:
        return (0, '0')
    cle = cle_comparaison(categorie.libelle)
    if rubrique == CategorieDepense.Rubrique.PLANTATION and cle.startswith('SALAIRE'):
        return (0, '1')
    if categorie.code == CategorieDepense.CODE_ACHAT_PARTICULIERS:
        return (0, '2')
    priorite = PRIORITE.get(rubrique, [])
    return (1, str(priorite.index(cle)).zfill(2)) if cle in priorite else (2, cle)


def rapport(p, periode, lieu='', signataire='', date_signature=None):
    """Rapport d'un mois (AAAA-MM) sur le périmètre p (Perimetre : toute l'exploitation ou un campement)."""
    debut, fin = parse_periode(periode)
    depenses = (_depenses(p, debut, fin)
                .select_related('categorie', 'travail__type_travail', 'achat_particulier__particulier')
                .order_by('date_depense', 'pk'))
    par_categorie = {}
    nb_depenses = 0
    for d in depenses:
        nb_depenses += 1
        par_categorie.setdefault(d.categorie, []).append(_elements(d))

    rubriques = []
    for code in ORDRE_RUBRIQUES:
        groupes = []
        for c in sorted((c for c in par_categorie if _rubrique_de(c) == code), key=lambda c: _rang(c, code)):
            lignes = _regrouper(par_categorie[c])
            groupes.append({'nom': c.libelle, 'lignes': lignes, 'total': sum((l['cout_total'] for l in lignes), ZERO)})
        if groupes:
            rubriques.append({'code': code, 'nom': CategorieDepense.Rubrique(code).label, 'groupes': groupes,
                              'total': sum((g['total'] for g in groupes), ZERO),
                              # Prévisions : un total par catégorie ; Dépenses plantation : un seul total pour la rubrique
                              'total_par_groupe': code == CategorieDepense.Rubrique.PREVISIONS})
    total = sum((r['total'] for r in rubriques), ZERO)

    from .rapports.donnees import campements_du_perimetre
    campements = []
    for c in campements_du_perimetre(p):
        s = regles_campements.situation(c, periode)
        if any(s[k] for k in ('du_mois', 'paye_mois', 'reste_precedent', 'reste')):
            campements.append({'id': c.pk, 'nom': c.nom, 'responsable': c.responsable.nom_complet if c.responsable_id else '',
                               'du_mois': s['du_mois'], 'paye_mois': s['paye_mois'], 'reste_precedent': s['reste_precedent'],
                               'reste': s['reste']})
    totaux_campements = {k: sum((c[k] for c in campements), ZERO) for k in ('du_mois', 'paye_mois', 'reste_precedent', 'reste')}
    jour = date_signature or min(timezone.localdate(), Date(fin.year, fin.month, fin.day))
    return {
        'periode': periode, 'libelle': libelle_periode(periode), 'mois_annee': f"{MOIS[debut.month - 1]} {debut.year}",
        'perimetre': p.libelle_perimetre, 'rubriques': rubriques, 'total': total,
        'nb_depenses': nb_depenses,
        'campements': campements, 'totaux_campements': totaux_campements,
        'lieu': lieu, 'signataire': signataire, 'date_signature': jour.isoformat(),
    }


def en_json(donnees):
    """Montants et quantités en nombres pour l'interface."""
    def conv(x):
        if isinstance(x, Decimal):
            return float(x)
        if isinstance(x, dict):
            return {k: conv(v) for k, v in x.items()}
        if isinstance(x, list):
            return [conv(v) for v in x]
        return x
    return conv(donnees)


# --- Feuille Excel (première feuille du rapport) ---

# Couleurs de la feuille Excel (comme le PDF) : une teinte forte par rubrique (son nom, son total) et deux teintes douces qui
# alternent d'une catégorie à l'autre. Dépenses plantation en vert, Prévisions en ambre.
COULEURS_EXCEL = {
    CategorieDepense.Rubrique.PLANTATION: ('#cfe6d3', ['#eef7ef', '#f8fcf8']),
    CategorieDepense.Rubrique.PREVISIONS: ('#f2d9a6', ['#fcf1d9', '#fef9ec']),
}
GRIS_CUMUL = '#e4e8e4'


def feuille(p):
    """
    Feuille Excel du rapport : le même tableau que le PDF. La rubrique, la catégorie, le coût par rubrique et le cumul sont des
    cellules fusionnées en hauteur, colorées par rubrique et par catégorie pour faciliter la lecture.
    """
    from apps.core.utils import periode_courante

    from .rapports.donnees import Colonne, Feuille, Tableau

    periode = p.periode or periode_courante()
    d = rapport(p, periode)
    lignes, fonds, fusions = [], [], []
    for r in d['rubriques']:
        fort, douces = COULEURS_EXCEL[r['code']]
        debut_rubrique = len(lignes)
        for numero, g in enumerate(r['groupes']):
            fond = douces[numero % 2]
            debut_groupe = len(lignes)
            for i, l in enumerate(g['lignes']):
                if r['total_par_groupe']:
                    cout_rubrique = g['total'] if i == 0 else None
                else:
                    cout_rubrique = r['total'] if len(lignes) == debut_rubrique else None
                lignes.append([r['nom'] if len(lignes) == debut_rubrique else '', g['nom'] if i == 0 else '', l['designation'],
                               l['cout_unitaire'], l['nombre'], l['unite_libelle'], l['cout_total'], cout_rubrique,
                               d['total'] if not lignes else None])
                fonds.append(fond)
            fin_groupe = len(lignes) - 1
            fusions.append({'col': 1, 'debut': debut_groupe, 'fin': fin_groupe, 'fond': fond, 'valeur': g['nom'], 'gras': True})
            if r['total_par_groupe']:
                fusions.append({'col': 7, 'debut': debut_groupe, 'fin': fin_groupe, 'fond': fond, 'valeur': g['total'], 'gras': True})
        fin_rubrique = len(lignes) - 1
        fusions.append({'col': 0, 'debut': debut_rubrique, 'fin': fin_rubrique, 'fond': fort, 'valeur': r['nom'], 'gras': True})
        if not r['total_par_groupe']:
            fusions.append({'col': 7, 'debut': debut_rubrique, 'fin': fin_rubrique, 'fond': fort, 'valeur': r['total'], 'gras': True})
    if lignes:
        fusions.append({'col': 8, 'debut': 0, 'fin': len(lignes) - 1, 'fond': GRIS_CUMUL, 'valeur': d['total'], 'gras': True, 'grand': True})
    colonnes = [Colonne('Rubrique'), Colonne('Catégorie'), Colonne('Désignation', 'long'), Colonne('Coût unitaire (FCFA)', 'montant'),
                Colonne('Nombre', 'quantite'), Colonne('Unité', 'code'), Colonne('Coût total (FCFA)', 'montant', 'somme'),
                Colonne('Coût / rubrique (FCFA)', 'montant'), Colonne('Cumul (FCFA)', 'montant')]
    return Feuille('Rapport du mois', f"Rapport du mois de {d['mois_annee']}",
                   "Dépenses du mois comme dans le rapport imprimé : rubrique, catégorie, coût unitaire × nombre = coût total, puis cumul.",
                   [Tableau(colonnes, lignes, titre='', libelle_total='Total du mois', vide='Aucune dépense ce mois-ci.',
                            fusions=fusions, fonds_lignes=fonds, filtrable=False)],
                   'finances')


# --- PDF (A4 paysage, épuré) ---

def pdf(p, periode, utilisateur=None, lieu='', signataire='', date_signature=None):
    import io

    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import CondPageBreak, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    from . import recus  # polices Vera enregistrées

    d = rapport(p, periode, lieu, signataire, date_signature)
    page = landscape(A4)
    marge = 14 * mm
    largeur = page[0] - 2 * marge

    ENCRE, DOUX, TRAIT = colors.HexColor('#1f2a22'), colors.HexColor('#6b746d'), colors.HexColor('#d9dfda')
    VERT, VERT_NUIT = colors.HexColor('#2f6142'), colors.HexColor('#1c3a27')
    ENTETE = colors.HexColor('#eef3ef')
    # Une couleur par rubrique (27 nov. 2026) : vert pour Dépenses plantation (travaux, salaires…), ambre pour Prévisions.
    # Chaque rubrique a une teinte forte (son nom, son total) et deux teintes douces qui alternent d'une catégorie à l'autre.
    COULEURS = {
        CategorieDepense.Rubrique.PLANTATION: (colors.HexColor('#d6ebd9'), [colors.HexColor('#eef7ef'), colors.HexColor('#f8fcf8')]),
        CategorieDepense.Rubrique.PREVISIONS: (colors.HexColor('#f6e0b4'), [colors.HexColor('#fcf1d9'), colors.HexColor('#fef9ec')]),
    }

    # Plus le tableau est long, plus les lignes sont serrées : le tableau et la signature tiennent sur la même feuille
    nb_lignes = sum(len(g['lignes']) for r in d['rubriques'] for g in r['groupes'])
    if nb_lignes <= 17:
        taille, interligne, marge_ligne = 8.6, 11, 3.0
    elif nb_lignes <= 24:
        taille, interligne, marge_ligne = 7.8, 9.4, 1.8
    else:
        taille, interligne, marge_ligne = 7.2, 8.6, 1.3

    def style(nom, **k):
        base = {'fontName': 'Vera', 'fontSize': taille, 'leading': interligne, 'textColor': ENCRE}
        base.update(k)
        return ParagraphStyle(nom, **base)

    S_TEXTE, S_DROITE = style('t'), style('d', alignment=TA_RIGHT)
    S_UNITE = style('u', textColor=DOUX)
    S_RUBRIQUE = style('r', fontName='Vera-Bold', fontSize=taille + 0.9, leading=interligne + 1, alignment=TA_CENTER)
    S_ENTETE = style('e', fontName='Vera-Bold', fontSize=taille - 0.4, textColor=colors.white, alignment=TA_CENTER)
    S_GROUPE = style('g', fontSize=taille - 1.4, leading=taille, textColor=DOUX, alignment=TA_CENTER)
    S_GROUPE_MONTANT = style('gm', fontName='Vera-Bold', fontSize=taille + 0.4, alignment=TA_CENTER)
    S_CUMUL = style('cu', fontName='Vera-Bold', fontSize=taille + 4, leading=taille + 7, alignment=TA_CENTER)
    S_TOTAL, S_TOTAL_D = style('tt', fontName='Vera-Bold', fontSize=9.5), style('td', fontName='Vera-Bold', fontSize=9.5, alignment=TA_RIGHT)
    S_TITRE = style('ti', fontName='Vera-Bold', fontSize=16, leading=19, alignment=TA_CENTER, textColor=VERT_NUIT)
    S_SOUS = style('so', fontSize=9, leading=11, alignment=TA_CENTER, textColor=DOUX)
    S_SECTION = style('se', fontName='Vera-Bold', fontSize=10.5, leading=13, textColor=VERT_NUIT)
    S_FAIT = style('fa', fontSize=9.5, leading=13, alignment=TA_RIGHT)
    S_NOM = style('no', fontName='Vera-Bold', fontSize=10, leading=13, alignment=TA_RIGHT)
    S_NOTE = style('nt', fontSize=7.6, leading=10, textColor=DOUX, alignment=TA_LEFT)
    P = lambda texte, s=S_TEXTE: Paragraph(recus.echapper(texte) if texte not in ('', None) else '', s)  # noqa: E731
    fcfa = lambda x: recus.montant(x) if x is not None else ''  # noqa: E731  (FCFA dans l'en-tête)

    elements = [Paragraph(f"Rapport du mois de {d['mois_annee']}", S_TITRE), Spacer(1, 1 * mm),
                Paragraph(f"{recus.echapper(d['perimetre'])} · montants en FCFA", S_SOUS), Spacer(1, 3 * mm)]

    # Tableau principal, au format de la feuille du client. Les cellules « fusionnées » (rubrique, coût par rubrique, cumul)
    # portent leur valeur sur la ligne du milieu de leur bloc, sans trait intérieur : même aspect qu'une fusion, mais le
    # tableau peut se couper d'une page à l'autre.
    entetes = ['Rubriques', 'Désignations', 'Coûts unitaires', 'Nombres', '', 'Coûts totaux', 'Coût / rubrique', 'Cumul']
    donnees = [[P(e, S_ENTETE) for e in entetes]]
    regles = []
    for r in d['rubriques']:
        debut_rubrique = len(donnees)
        fort, douces = COULEURS[r['code']]
        bande = 0
        for g in r['groupes']:
            debut_groupe = len(donnees)
            for l in g['lignes']:
                unitaire = '' if l['cout_unitaire'] is None else recus.nombre(l['cout_unitaire']) + (' (moy.)' if l['cout_moyen'] else '')
                nb = '' if l['nombre'] is None else recus.nombre(l['nombre'])
                donnees.append(['', P(l['designation']), P(unitaire, S_DROITE), P(nb, S_DROITE), P(l['unite_libelle'], S_UNITE),
                                P(fcfa(l['cout_total']), S_DROITE), '', ''])
            fin_groupe = len(donnees) - 1
            fond = douces[bande % len(douces)]
            regles += [('BACKGROUND', (1, debut_groupe), (5, fin_groupe), fond), ('LINEBELOW', (1, fin_groupe), (5, fin_groupe), 0.8, TRAIT)]
            if r['total_par_groupe']:
                donnees[(debut_groupe + fin_groupe) // 2][6] = [P(g['nom'], S_GROUPE), P(fcfa(g['total']), S_GROUPE_MONTANT)]
                regles += [('BACKGROUND', (6, debut_groupe), (6, fin_groupe), fond), ('LINEBELOW', (6, fin_groupe), (6, fin_groupe), 0.8, TRAIT)]
            bande += 1
        fin_rubrique = len(donnees) - 1
        donnees[(debut_rubrique + fin_rubrique) // 2][0] = P(r['nom'], S_RUBRIQUE)
        regles.append(('BACKGROUND', (0, debut_rubrique), (0, fin_rubrique), fort))
        if not r['total_par_groupe']:
            donnees[(debut_rubrique + fin_rubrique) // 2][6] = P(fcfa(r['total']), S_GROUPE_MONTANT)
            regles.append(('BACKGROUND', (6, debut_rubrique), (6, fin_rubrique), fort))
        regles.append(('LINEBELOW', (0, fin_rubrique), (-1, fin_rubrique), 1, DOUX))
    if d['rubriques']:
        derniere = len(donnees) - 1
        donnees[(1 + derniere) // 2][7] = P(fcfa(d['total']), S_CUMUL)
        parts = [2.1, 5.0, 2.2, 1.9, 1.4, 2.2, 2.3, 2.3]
        t = Table(donnees, colWidths=[largeur * x / sum(parts) for x in parts], repeatRows=1)
        t.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), VERT_NUIT), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('BOX', (0, 0), (-1, -1), 0.8, DOUX), ('LINEAFTER', (0, 0), (6, -1), 0.4, TRAIT),
            ('LINEBELOW', (1, 1), (5, -1), 0.3, TRAIT),
            ('BACKGROUND', (0, 1), (0, -1), ENTETE), ('BACKGROUND', (7, 1), (7, -1), ENTETE),
            ('TOPPADDING', (0, 0), (-1, -1), marge_ligne), ('BOTTOMPADDING', (0, 0), (-1, -1), marge_ligne),
            ('LEFTPADDING', (0, 0), (-1, -1), 5), ('RIGHTPADDING', (0, 0), (-1, -1), 5),
        ] + regles))
        elements.append(t)
    else:
        elements.append(P('Aucune dépense ce mois-ci.', S_SOUS))

    # « Fait à …, le … » et signataire, comme la feuille du client : juste sous le tableau
    jour = Date.fromisoformat(d['date_signature'])
    fait = f"Fait à {d['lieu']}, le {date_longue(jour)}" if d['lieu'] else f"Fait le {date_longue(jour)}"
    elements.append(KeepTogether([Spacer(1, 5 * mm), P(fait, S_FAIT), Spacer(1, 1.5 * mm),
                                  P(d['signataire'] or recus._nom_utilisateur(utilisateur), S_NOM)]))

    # Situation des campements : sous la signature, ou sur la page suivante s'il n'y reste pas assez de place
    elements += [CondPageBreak(60 * mm), Spacer(1, 8 * mm)]

    tc = d['totaux_campements']
    lignes = [[P(x, style('se2', fontName='Vera-Bold', fontSize=8, textColor=VERT_NUIT, alignment=TA_RIGHT if i >= 2 else TA_LEFT))
               for i, x in enumerate(['Campement', 'Responsable', 'Travaux du mois', 'Payé dans le mois', 'Reste à payer'])]]
    lignes += [[P(c['nom']), P(c['responsable']), P(fcfa(c['du_mois']), S_DROITE), P(fcfa(c['paye_mois']), S_DROITE),
                P(fcfa(c['reste']), S_DROITE)] for c in d['campements']]
    lignes.append([P('Total', S_TOTAL), '', P(fcfa(tc['du_mois']), S_TOTAL_D), P(fcfa(tc['paye_mois']), S_TOTAL_D), P(fcfa(tc['reste']), S_TOTAL_D)])
    tc_table = Table(lignes, colWidths=[largeur * x for x in (0.26, 0.26, 0.16, 0.16, 0.16)])
    tc_table.setStyle(TableStyle([('LINEBELOW', (0, 0), (-1, 0), 0.8, VERT), ('LINEBELOW', (0, 1), (-1, -2), 0.3, TRAIT),
                                  ('LINEABOVE', (0, -1), (-1, -1), 0.8, DOUX), ('TOPPADDING', (0, 0), (-1, -1), 3),
                                  ('BOTTOMPADDING', (0, 0), (-1, -1), 3), ('SPAN', (0, -1), (1, -1))]))
    bloc_campements = [Paragraph('Situation des campements', S_SECTION), Spacer(1, 2 * mm)]
    bloc_campements += [tc_table] if d['campements'] else [P('Aucun campement concerné ce mois-ci.', S_NOTE)]
    elements.append(KeepTogether(bloc_campements))

    genere = timezone.localtime()
    emis_par = recus._nom_utilisateur(utilisateur)

    def decor(canvas, doc):
        canvas.saveState()
        l, h = page
        canvas.setFillColor(VERT_NUIT)
        canvas.setFont('Vera-Bold', 11)
        canvas.drawString(marge, h - 11 * mm, 'ALLAKRO')
        canvas.setFont('Vera', 8)
        canvas.setFillColor(DOUX)
        canvas.drawString(marge + 21 * mm, h - 11 * mm, 'Gestion des plantations')
        canvas.drawRightString(l - marge, h - 11 * mm, f"Rapport du mois · {d['mois_annee']}")
        canvas.setStrokeColor(VERT)
        canvas.setLineWidth(1.2)
        canvas.line(marge, h - 13.5 * mm, l - marge, h - 13.5 * mm)
        canvas.setStrokeColor(TRAIT)
        canvas.setLineWidth(0.5)
        canvas.line(marge, 11 * mm, l - marge, 11 * mm)
        canvas.setFont('Vera', 7)
        canvas.drawString(marge, 7 * mm, f"Rapport · édité le {genere:%d/%m/%Y} à {genere:%H:%M} par {emis_par} · application ALLAKRO")
        canvas.drawRightString(l - marge, 7 * mm, f"Page {doc.page}")
        canvas.restoreState()

    tampon = io.BytesIO()
    SimpleDocTemplate(tampon, pagesize=page, leftMargin=marge, rightMargin=marge, topMargin=19 * mm, bottomMargin=15 * mm,
                      title=f"Rapport du mois de {d['mois_annee']}", author='ALLAKRO').build(elements, onFirstPage=decor, onLaterPages=decor)
    return tampon.getvalue()
