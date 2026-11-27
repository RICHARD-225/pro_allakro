"""
Reçus numériques (PDF A4) aux couleurs ALLAKRO :
- reçu de paiement d'une rémunération (avec la mention « Paiement effectué via le chef d'équipe » si besoin) ;
- reçu d'achat aux particuliers.
Les polices Vera (fournies avec ReportLab) affichent les accents sur tous les systèmes.
"""
import io
import os
from decimal import Decimal

import reportlab
from django.db.models import Sum
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, KeepTogether, NextPageTemplate, PageBreak, PageTemplate, Paragraph,
                                Spacer, Table, TableStyle)

from apps.core import formats
from apps.core.utils import montant_en_lettres

from .calculs import statut_paiement

VERT_NUIT = colors.HexColor('#1c3a27')
VERT = colors.HexColor('#2f6142')
VERT_CLAIR = colors.HexColor('#dceee0')
VERT_PALE = colors.HexColor('#f0f7f2')
OLIVE_PALE = colors.HexColor('#f3f1d2')
OLIVE = colors.HexColor('#5e561e')
GRIS = colors.HexColor('#697069')
LIGNE = colors.HexColor('#d0d4d0')
ROUGE = colors.HexColor('#b3382c')
TEXTE = colors.HexColor('#383b38')

_POLICES = os.path.join(os.path.dirname(reportlab.__file__), 'fonts')
for _nom, _fichier in (('Vera', 'Vera.ttf'), ('Vera-Bold', 'VeraBd.ttf'), ('Vera-Italic', 'VeraIt.ttf')):
    if _nom not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(_nom, os.path.join(_POLICES, _fichier)))

MODES = {'ESPECES': 'Espèces', 'MOBILE_MONEY': 'Mobile Money', 'VIREMENT': 'Virement', 'AUTRE': 'Autre'}
STATUTS_ACHAT = {'NON_PAYEE': 'Non payé', 'PARTIELLE': 'Partiellement payé', 'PAYEE': 'Payé'}

STYLE_TEXTE = ParagraphStyle('texte', fontName='Vera', fontSize=9, leading=11, textColor=TEXTE)
STYLE_LIBELLE = ParagraphStyle('libelle', parent=STYLE_TEXTE, textColor=GRIS, fontSize=8.5)
STYLE_VALEUR = ParagraphStyle('valeur', parent=STYLE_TEXTE, fontName='Vera-Bold')
STYLE_SECTION = ParagraphStyle('section', fontName='Vera-Bold', fontSize=10.5, leading=13, textColor=VERT, spaceBefore=2)
STYLE_MONTANT = ParagraphStyle('montant', fontName='Vera-Bold', fontSize=20, leading=23, textColor=VERT_NUIT)
STYLE_PETIT = ParagraphStyle('petit', parent=STYLE_TEXTE, fontSize=8, leading=10, textColor=GRIS)
STYLE_MENTION = ParagraphStyle('mention', parent=STYLE_TEXTE, fontName='Vera-Bold', textColor=OLIVE, alignment=TA_CENTER)
STYLE_SIGNATURE = ParagraphStyle('signature', parent=STYLE_PETIT, alignment=TA_CENTER)
STYLE_DROITE = ParagraphStyle('droite', parent=STYLE_VALEUR, alignment=TA_RIGHT)

LARGEUR = A4[0] - 36 * mm


# Format unique des chiffres (le même que l'interface)
def _pdf(fonction):
    return lambda *args: formats.pour_pdf(fonction(*args))


fcfa, nombre, prix, quantite, montant = (_pdf(f) for f in (formats.fcfa, formats.nombre, formats.prix, formats.quantite, formats.montant))


def date_fr(valeur):
    return valeur.strftime('%d/%m/%Y') if valeur else '—'


def echapper(texte):
    return str(texte if texte not in (None, '') else '—').replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def section(titre, lignes):
    """Bloc « libellé / valeur » sur deux colonnes, sous un titre de section."""
    donnees = [[Paragraph(echapper(libelle), STYLE_LIBELLE), Paragraph(echapper(valeur), STYLE_VALEUR)] for libelle, valeur in lignes]
    tableau = Table(donnees, colWidths=[LARGEUR * 0.36, LARGEUR * 0.64])
    tableau.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LINEBELOW', (0, 0), (-1, -1), 0.4, LIGNE),
        ('TOPPADDING', (0, 0), (-1, -1), 2.5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 2.5),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
    ]))
    return KeepTogether([Paragraph(titre, STYLE_SECTION), Spacer(1, 1.5 * mm), tableau, Spacer(1, 3.5 * mm)])


def encadre_montant(libelle, montant, details):
    contenu = [[Paragraph(libelle, STYLE_LIBELLE)], [Paragraph(fcfa(montant), STYLE_MONTANT)], [Paragraph(details, STYLE_TEXTE)]]
    tableau = Table(contenu, colWidths=[LARGEUR])
    tableau.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), VERT_PALE),
        ('BOX', (0, 0), (-1, -1), 0.8, VERT_CLAIR),
        ('LINEBEFORE', (0, 0), (0, -1), 4, VERT),
        ('LEFTPADDING', (0, 0), (-1, -1), 12),
        ('TOPPADDING', (0, 0), (-1, 0), 8),
        ('BOTTOMPADDING', (0, -1), (-1, -1), 8),
    ]))
    return tableau


def mention(texte):
    tableau = Table([[Paragraph(texte, STYLE_MENTION)]], colWidths=[LARGEUR])
    tableau.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), OLIVE_PALE),
        ('BOX', (0, 0), (-1, -1), 0.8, colors.HexColor('#c8c45e')),
        ('TOPPADDING', (0, 0), (-1, -1), 6), ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
    ]))
    return tableau


def signatures(gauche, droite):
    case = lambda titre: [Spacer(1, 20 * mm), Paragraph(titre, STYLE_SIGNATURE)]  # noqa: E731
    tableau = Table([[case(gauche), case(droite)]], colWidths=[LARGEUR / 2 - 4 * mm, LARGEUR / 2 - 4 * mm],
                    hAlign='CENTER', spaceBefore=3 * mm)
    tableau.setStyle(TableStyle([
        ('BOX', (0, 0), (0, 0), 0.6, LIGNE), ('BOX', (1, 0), (1, 0), 0.6, LIGNE),
        ('VALIGN', (0, 0), (-1, -1), 'BOTTOM'), ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
    ]))
    return tableau


def _assembler(titre, documents, emis_par, nature, titre_pdf):
    """
    Mise en page commune : bandeau vert, référence, contenu, pied de page. `documents` : liste de (référence, éléments,
    filigrane) ; `filigrane` = (texte, couleur) en diagonale. Chaque document commence sur une nouvelle page, avec son
    propre en-tête et sa propre numérotation (« Page 1 » recommence) : un PDF peut ainsi regrouper plusieurs documents.
    """
    tampon = io.BytesIO()
    genere_le = timezone.localtime()
    debuts = {}

    def decor_de(index, reference, filigrane):
        def decor(canvas, doc):
            largeur, hauteur = A4
            debuts.setdefault(index, doc.page)
            if filigrane:
                texte, couleur = filigrane
                canvas.saveState()
                canvas.setFillColor(couleur)
                canvas.setFillAlpha(0.13)
                canvas.setFont('Vera-Bold', 120)
                canvas.translate(largeur / 2, hauteur / 2 - 10 * mm)
                canvas.rotate(35)
                canvas.drawCentredString(0, 0, texte)
                canvas.restoreState()
            canvas.saveState()
            canvas.setFillColor(VERT)
            canvas.rect(0, hauteur - 34 * mm, largeur, 34 * mm, stroke=0, fill=1)
            canvas.setFillColor(VERT_NUIT)
            canvas.rect(0, hauteur - 36 * mm, largeur, 2 * mm, stroke=0, fill=1)
            canvas.setFillColor(colors.white)
            canvas.setFont('Vera-Bold', 22)
            canvas.drawString(18 * mm, hauteur - 17 * mm, 'ALLAKRO')
            canvas.setFont('Vera', 9)
            canvas.setFillColor(VERT_CLAIR)
            canvas.drawString(18 * mm, hauteur - 24 * mm, 'Gestion des plantations')
            canvas.setFillColor(colors.white)
            canvas.setFont('Vera-Bold', 13)
            canvas.drawRightString(largeur - 18 * mm, hauteur - 16 * mm, titre)
            canvas.setFont('Vera', 10)
            canvas.drawRightString(largeur - 18 * mm, hauteur - 23 * mm, reference)
            canvas.setFillColor(GRIS)
            canvas.setFont('Vera', 7.5)
            canvas.drawString(18 * mm, 12 * mm, f"{nature} · édité le {genere_le:%d/%m/%Y} à {genere_le:%H:%M} par {emis_par} · application ALLAKRO")
            canvas.drawRightString(largeur - 18 * mm, 12 * mm, f"Page {doc.page - debuts[index] + 1}")
            canvas.setStrokeColor(LIGNE)
            canvas.line(18 * mm, 16 * mm, largeur - 18 * mm, 16 * mm)
            canvas.restoreState()
        return decor

    document = BaseDocTemplate(tampon, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=42 * mm,
                               bottomMargin=22 * mm, title=titre_pdf, author='ALLAKRO')
    contenu = []
    modeles = []
    for index, (reference, elements, filigrane) in enumerate(documents):
        cadre = Frame(document.leftMargin, document.bottomMargin, document.width, document.height, id=f'cadre{index}')
        modeles.append(PageTemplate(id=f'doc{index}', frames=[cadre], onPage=decor_de(index, reference, filigrane)))
        if index:
            contenu += [NextPageTemplate(f'doc{index}'), PageBreak()]
        contenu += list(elements)
    document.addPageTemplates(modeles)
    document.build(contenu)
    return tampon.getvalue()


def construire(titre, numero, elements, emis_par, filigrane=None, nature='Reçu', reference=None):
    """Un document : bandeau vert, numéro, contenu, pied de page ; `filigrane` = (texte, couleur) en diagonale."""
    return _assembler(titre, [(reference or f"N° {numero}", elements, filigrane)], emis_par, nature, f"{titre.capitalize()} {numero}")


def construire_lot(titre, documents, emis_par, nature='Fiche'):
    """Plusieurs documents dans un seul PDF (un par campement) : `documents` = liste de (référence, éléments)."""
    return _assembler(titre, [(reference, elements, None) for reference, elements in documents], emis_par, nature,
                      f"{titre.capitalize()} — {len(documents)} documents")


def _nom_utilisateur(utilisateur):
    return getattr(utilisateur, 'nom_complet', None) or 'ALLAKRO'


def recu_achat(achat, utilisateur=None):
    paye = achat.paiements.aggregate(total=Sum('montant'))['total'] or Decimal('0')
    reste = max(achat.montant_total - paye, Decimal('0'))
    vendeur = achat.particulier
    campement = achat.campement
    reglements = list(achat.paiements.order_by('date_paiement', 'id'))

    details = (f"Achat du {date_fr(achat.date_achat)} · {quantite(achat.poids, achat.unite_poids)} × {prix(achat.prix_unitaire, achat.unite_poids)}"
               f"<br/>Arrêté à la somme de : {echapper(montant_en_lettres(achat.montant_total))}")
    elements = [encadre_montant("Montant de l'achat", achat.montant_total, details), Spacer(1, 5 * mm)]
    elements.append(section('Vendeur (fournisseur)', [
        ('Nom', str(vendeur)), ('Téléphone', vendeur.telephone), ('Adresse', vendeur.adresse),
    ]))
    elements.append(section('Achat', [
        ('Produit', achat.designation), ('Date', date_fr(achat.date_achat)),
        ('Quantité', quantite(achat.poids, achat.unite_poids)), ('Prix unitaire', prix(achat.prix_unitaire, achat.unite_poids)),
        ('Montant', fcfa(achat.montant_total)),
        ('Plantation', campement.plantation.nom if campement else None),
        ('Campement', campement.nom if campement else None),
    ]))
    lignes = [(f"Règlement du {date_fr(r.date_paiement)} ({MODES.get(r.type_paiement, r.type_paiement)})", fcfa(r.montant))
              for r in reglements]
    lignes += [('Total payé', fcfa(paye)), ('Reste à payer', fcfa(reste)),
               ('Statut', STATUTS_ACHAT[statut_paiement(achat.montant_total, paye)])]
    elements.append(section('Règlement du vendeur', lignes))
    elements.append(signatures('Signature du vendeur', 'Signature et cachet ALLAKRO'))
    return construire("REÇU D'ACHAT", achat.reference, elements, _nom_utilisateur(utilisateur),
                      ('PAYÉ', VERT) if reste <= 0 else None)


def recu_paiement_campement(paiement, utilisateur=None):
    """Reçu d'un paiement de campement (refonte client), au nom du responsable du campement."""
    from . import campements as regles
    from .models import PaiementCampement

    campement = paiement.campement
    # Situation juste après CE paiement : dû à ce jour, payé jusqu'à ce paiement compris (paiements valides)
    du_total = regles.du(campement)
    paye = (PaiementCampement.objects.filter(campement=campement, annule=False, pk__lte=paiement.pk)
            .aggregate(total=Sum('montant'))['total'] or Decimal('0'))
    if paiement.annule:
        paye += paiement.montant
    reste = max(du_total - paye, Decimal('0'))
    details = f"Paiement du {date_fr(paiement.date_paiement)} · Mode : {MODES.get(paiement.type_paiement, paiement.type_paiement)}"
    if paiement.reference:
        details += f" · Référence : {echapper(paiement.reference)}"
    details += f"<br/>Arrêté à la somme de : {montant_en_lettres(paiement.montant)}"
    if paiement.observation:
        details += f"<br/>Observation : {echapper(paiement.observation)}"
    elements = []
    if paiement.annule:
        quand = timezone.localtime(paiement.date_annulation).strftime('%d/%m/%Y') if paiement.date_annulation else ''
        motif = f" — {echapper(paiement.motif_annulation)}" if paiement.motif_annulation else ''
        elements += [mention(f"PAIEMENT ANNULÉ le {quand}{motif} : ce reçu n'a plus de valeur de paiement."), Spacer(1, 3 * mm)]
    elements += [encadre_montant('Montant payé', paiement.montant, details),
                 Spacer(1, 3 * mm)]
    elements.append(section('Bénéficiaire (responsable du campement)', [
        ('Nom', paiement.beneficiaire_nom), ('Téléphone', paiement.beneficiaire_telephone),
    ]))
    elements.append(section('Campement', [
        ('Plantation', campement.plantation.nom), ('Campement', campement.nom),
    ]))
    elements.append(section('Situation du campement', [
        ('Travaux dus à ce jour', fcfa(du_total)),
        ('Montant de ce paiement', fcfa(paiement.montant)),
        ('Total payé (ce paiement compris)', fcfa(paye)),
        ('Reste à payer', fcfa(reste)),
    ]))
    elements.append(signatures('Signature du responsable', 'Signature et cachet ALLAKRO'))
    filigrane = ('ANNULÉ', ROUGE) if paiement.annule else (('PAYÉ', VERT) if reste <= 0 else None)
    return construire('REÇU DE PAIEMENT', paiement.numero, elements, _nom_utilisateur(utilisateur), filigrane)


STYLE_ENTETE = ParagraphStyle('entete', parent=STYLE_LIBELLE, fontName='Vera-Bold', fontSize=8, textColor=VERT_NUIT)
STYLE_ENTETE_DROITE = ParagraphStyle('entete_droite', parent=STYLE_ENTETE, alignment=TA_RIGHT)
STYLE_CELLULE = ParagraphStyle('cellule', parent=STYLE_TEXTE, fontSize=8.5, leading=10.5)
STYLE_CELLULE_DROITE = ParagraphStyle('cellule_droite', parent=STYLE_CELLULE, alignment=TA_RIGHT)
STYLE_TOTAL = ParagraphStyle('total', parent=STYLE_CELLULE, fontName='Vera-Bold')
STYLE_TOTAL_DROITE = ParagraphStyle('total_droite', parent=STYLE_TOTAL, alignment=TA_RIGHT)


def tableau(titre, entetes, lignes, parts, droites, total=None, vide='Aucune ligne.'):
    """Tableau à colonnes (parts = largeurs relatives ; droites = indices des colonnes alignées à droite), total en bas."""
    cellule = lambda i, texte, gras=False: Paragraph(echapper(texte) if texte != '' else '', (  # noqa: E731
        (STYLE_TOTAL_DROITE if i in droites else STYLE_TOTAL) if gras else (STYLE_CELLULE_DROITE if i in droites else STYLE_CELLULE)))
    if not lignes:
        return KeepTogether([Paragraph(titre, STYLE_SECTION), Spacer(1, 1.5 * mm), Paragraph(vide, STYLE_PETIT), Spacer(1, 3.5 * mm)])
    donnees = [[Paragraph(echapper(e), STYLE_ENTETE_DROITE if i in droites else STYLE_ENTETE) for i, e in enumerate(entetes)]]
    donnees += [[cellule(i, v) for i, v in enumerate(ligne)] for ligne in lignes]
    if total:
        donnees.append([cellule(i, v, True) for i, v in enumerate(total)])
    somme_parts = sum(parts)
    t = Table(donnees, colWidths=[LARGEUR * p / somme_parts for p in parts], repeatRows=1)
    style = [
        ('BACKGROUND', (0, 0), (-1, 0), VERT_CLAIR), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LINEBELOW', (0, 0), (-1, -1), 0.4, LIGNE), ('TOPPADDING', (0, 0), (-1, -1), 2.5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 2.5), ('LEFTPADDING', (0, 0), (-1, -1), 4), ('RIGHTPADDING', (0, 0), (-1, -1), 4),
    ]
    if total:
        style.append(('BACKGROUND', (0, -1), (-1, -1), VERT_PALE))
    t.setStyle(TableStyle(style))
    return KeepTogether([Paragraph(titre, STYLE_SECTION), Spacer(1, 1.5 * mm), t, Spacer(1, 4 * mm)])


def elements_releve(campement, debut, fin):
    """
    Contenu du relevé de situation d'un campement sur des mois civils (debut, fin : AAAA-MM), à remettre au responsable :
    situation de chaque mois, travaux (saisies valides), paiements valides, reste à payer à la fin de la période.
    Renvoie (éléments, libellé de la période).
    """
    from apps.core.utils import parse_periode, shift_periode
    from apps.core.validators import libelle_periode

    from . import campements as regles

    date_debut, _ = parse_periode(debut)
    _, date_fin = parse_periode(fin)
    mois, periode = [], debut
    while periode <= fin:
        mois.append(periode)
        periode = shift_periode(periode, 1)
    situations = [regles.situation(campement, m) for m in mois]
    reste_initial, reste_final = situations[0]['reste_precedent'], situations[-1]['reste']
    du_periode = sum((s['du_mois'] for s in situations), Decimal('0'))
    paye_periode = sum((s['paye_mois'] for s in situations), Decimal('0'))
    libelle = libelle_periode(debut) if debut == fin else f"{libelle_periode(debut)} à {libelle_periode(fin)}"

    responsable = campement.responsable
    elements = [encadre_montant(f"Reste à payer au {date_fr(min(date_fin, timezone.localdate()))}", reste_final,
                                f"Relevé de {echapper(libelle)} · {echapper(campement.nom)}"), Spacer(1, 3 * mm)]
    elements.append(section('Campement', [
        ('Plantation', campement.plantation.nom), ('Campement', campement.nom),
        ('Responsable', responsable.nom_complet if responsable else ''),
        ('Téléphone', (responsable.telephone or '') if responsable else ''),
    ]))
    elements.append(section('Situation de la période', [
        ('Reste des mois précédents', fcfa(reste_initial)),
        ('Travaux de la période', fcfa(du_periode)),
        ('Payé dans la période', fcfa(paye_periode)),
        ('Reste à payer', fcfa(reste_final)),
    ]))
    if len(mois) > 1:
        elements.append(tableau('Situation mois par mois', ['Mois', 'Dû du mois', 'Payé', 'Reste fin de mois'], [
            [libelle_periode(m), fcfa(s['du_mois']), fcfa(s['paye_mois']), fcfa(s['reste'])] for m, s in zip(mois, situations)
        ], [3, 2, 2, 2], {1, 2, 3}))
    travaux = (regles.saisies([campement.pk]).filter(date_travail__range=(date_debut, date_fin))
               .select_related('bloc', 'type_travail').order_by('date_travail', 'bloc__nom', 'pk'))
    elements.append(tableau('Travaux', ['Date', 'Bloc', 'Activité', 'Quantité', 'Prix unitaire', 'Montant'], [
        [date_fr(t.date_travail), t.bloc.nom, t.activite_libelle, quantite(t.quantite, t.unite),
         prix(t.prix_unitaire, t.unite), fcfa(t.montant_total)] for t in travaux
    ], [1.6, 2, 2.2, 1.8, 2.2, 2], {3, 4, 5}, total=['Total', '', '', '', '', fcfa(du_periode)],
        vide='Aucun travail sur la période.'))
    paiements = (regles.paiements_valides([campement.pk]).filter(date_paiement__range=(date_debut, date_fin))
                 .order_by('date_paiement', 'pk'))
    elements.append(tableau('Paiements', ['Date', 'N° reçu', 'Mode', 'Versé à', 'Montant'], [
        [date_fr(x.date_paiement), x.numero, MODES.get(x.type_paiement, x.type_paiement),
         x.beneficiaire_nom, fcfa(x.montant)] for x in paiements
    ], [1.6, 1.6, 2.6, 3, 2], {4}, total=['Total', '', '', '', fcfa(paye_periode)], vide='Aucun paiement sur la période.'))
    elements.append(signatures('Signature du responsable', 'Signature et cachet ALLAKRO'))
    return elements, libelle


def releve_campement(campement, debut, fin, utilisateur=None):
    """Relevé de situation d'un campement (un PDF) ; voir `elements_releve`."""
    elements, libelle = elements_releve(campement, debut, fin)
    return construire('RELEVÉ DE SITUATION', '', elements, _nom_utilisateur(utilisateur), nature='Relevé', reference=libelle)


def releves_campements(campements, debut, fin, utilisateur=None):
    """Relevés de plusieurs campements sur la même période : un seul PDF, une page (ou plus) par campement."""
    documents = []
    for campement in campements:
        elements, libelle = elements_releve(campement, debut, fin)
        documents.append((f"{campement.nom} · {libelle}", elements))
    return construire_lot('RELEVÉ DE SITUATION', documents, _nom_utilisateur(utilisateur), nature='Relevé')
