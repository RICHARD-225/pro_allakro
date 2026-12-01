"""Contenu du rapport : neuf feuilles au plus (une par thème, sans doublon), avec des valeurs typées calculées en base.
Chaque feuille est une grande base à plat (toutes les lignes ensemble, avec filtres) ; deux tableaux seulement quand leurs
colonnes n'ont rien en commun (campements : situation et paiements ; stock : état et mouvements ; bilan financier : quatre tableaux, comme avant)."""
from dataclasses import dataclass, field
from decimal import Decimal

from django.db.models import Count, DecimalField, Sum, Value
from django.db.models.functions import Coalesce, TruncMonth
from django.utils import timezone

from apps.core import formats
from apps.achats.models import AchatParticulier, PaiementAchat
from apps.core.models import Bloc, Campement
from apps.core.unites import nom_unite
from apps.core.utils import parse_periode, periode_courante, periode_of, shift_periode
from apps.exploitation.models import Travail
from apps.stock.models import MouvementStock, Produit

from ..calculs import statut_paiement
from .. import campements as regles_campements
from ..models import CategorieDepense, Depense, PaiementCampement, TypePaiement
from ..tableau_de_bord import MOIS_COURTS, periodes_disponibles

ZERO = Decimal('0')
ZERO_SQL = Value(ZERO, output_field=DecimalField(max_digits=15, decimal_places=2))
STATUTS_PAIEMENT = {'PAYEE': 'Payée', 'PARTIELLE': 'Partiellement payée', 'NON_PAYEE': 'Non payée'}  # achats (règlement du vendeur)
STATUTS_DEPENSE = {'PAYEE': 'Payée', 'AVANCE': 'Payée en partie', 'A_PAYER': 'À payer'}


@dataclass
class Colonne:
    titre: str
    # texte, long (retour à la ligne), code, date, dateheure, mois, montant, quantite, entier, pourcentage, statut
    type: str = 'texte'
    # None, 'somme' ou ('ratio', titre du numérateur, titre du dénominateur)
    total: object = None


@dataclass
class Cellule:
    """Valeur affichée avec un autre type que celui de sa colonne (tableaux « libellé / valeur »)."""
    valeur: object
    type: str


@dataclass
class Tableau:
    colonnes: list
    lignes: list
    titre: str = ''
    note: str = ''
    libelle_total: str = 'Total'
    vide: str = 'Aucune donnée pour cette sélection.'
    saut_de_page: bool = False  # à l'impression, le tableau commence sur une nouvelle page
    # Mise en page du rapport du mois : cellules fusionnées en hauteur [{'col', 'debut', 'fin', 'fond', 'gras'}] (lignes comptées
    # dans `lignes`) et couleur de fond de chaque ligne ; un tableau à cellules fusionnées n'a pas de filtre
    fusions: list = field(default_factory=list)
    fonds_lignes: list = field(default_factory=list)
    filtrable: bool = True


@dataclass
class Feuille:
    nom: str
    titre: str
    description: str
    tableaux: list
    theme: str
    etat_actuel: bool = False          # état à la date du jour (stock) : la période ne s'applique pas
    perimetre_applicable: bool = True

    @property
    def nb_lignes(self):
        return sum(len(t.lignes) for t in self.tableaux)


@dataclass
class Indicateur:
    libelle: str
    valeur: object
    type: str  # montant, entier, quantite, pourcentage, evolution


@dataclass
class Synthese:
    groupes: list = field(default_factory=list)       # [(thème, [Indicateur…])]
    categories: list = field(default_factory=list)    # [(catégorie, montant)]
    evolution: list = field(default_factory=list)     # [(libellé du mois, montant)]


# Dépenses, achats et stock se rattachent au campement (19 nov. 2026) ; seuls les travaux gardent leur bloc. Les feuilles de
# détail n'indiquent que le campement (le responsable est dans la feuille « Campements » : pas de répétition à chaque ligne).
COLONNES_LIEU = [Colonne('Campement')]
COLONNES_LIEU_TRAVAIL = [*COLONNES_LIEU, Colonne('Bloc')]
TOUS_LES_CAMPEMENTS = 'Tous les campements'


def lieu(campement):
    """Campement d'une ligne ; sans campement : dépense commune à tous les campements."""
    return [TOUS_LES_CAMPEMENTS if campement is None else campement.nom]


def lieu_travail(bloc):
    return [*lieu(bloc.campement), bloc.nom]


def part(montant, total):
    return (montant / total) if total else None


def somme(queryset, champ):
    return queryset.aggregate(total=Sum(champ))['total'] or ZERO


# --- Feuilles de détail ---

def situation_campements(p):
    """Dû, payé, reste des périodes précédentes et reste à payer des campements du périmètre : même calcul que le bilan."""
    return regles_campements.situation_groupe([c.pk for c in campements_du_perimetre(p)], p.debut, p.fin)


def campements_du_perimetre(p):
    """Campements concernés par le rapport (celui choisi, ceux du responsable, ou tous)."""
    if p.campement:
        return [p.campement]
    if p.campements:
        return list(p.campements)
    return list(Campement.objects.select_related('responsable').order_by('nom', 'pk'))


def feuille_campements(p):
    """Campements : ce qui est dû, payé et reste à payer pour chacun, puis les paiements versés aux responsables."""
    periode = p.periode or periode_courante()
    situations = []
    for campement in campements_du_perimetre(p):
        s = regles_campements.situation(campement, periode)
        situations.append([campement.nom, campement.responsable.nom_complet if campement.responsable_id else '',
                           s['du_mois'], s['paye_mois'], s['reste_precedent'], s['reste']])
    colonnes_situation = [Colonne('Campement'), Colonne('Responsable'), Colonne('Dû du mois', 'montant', 'somme'),
                          Colonne('Payé dans le mois', 'montant', 'somme'), Colonne('Reste des mois précédents', 'montant', 'somme'),
                          Colonne('Reste à payer', 'montant', 'somme')]
    ids = [c.pk for c in campements_du_perimetre(p)]
    paiements = p.sur_periode(PaiementCampement.objects.filter(campement_id__in=ids, annule=False).select_related('campement'),
                              'date_paiement').order_by('date_paiement', 'id')
    modes = dict(TypePaiement.choices)
    lignes = [[x.campement.nom, x.beneficiaire_nom, x.date_paiement, x.montant, modes.get(x.type_paiement, x.type_paiement), x.reference]
              for x in paiements]
    colonnes_paiements = [Colonne('Campement'), Colonne('Versé à'), Colonne('Date', 'date'), Colonne('Montant (FCFA)', 'montant', 'somme'),
                          Colonne('Mode de paiement'), Colonne('Référence', 'code')]
    return Feuille('Campements', f"Campements — {libelle_periode_simple(periode)}",
                   "Dû, payé et reste à payer de chaque campement, puis les paiements versés aux responsables.",
                   [Tableau(colonnes_situation, situations, titre='Situation des campements',
                            note="Un reste non payé est reporté de mois en mois : reste = reste des mois précédents + dû du mois − payé."),
                    Tableau(colonnes_paiements, lignes, titre='Paiements versés aux responsables',
                            vide='Aucun paiement sur cette période.')],
                   'operations')


def feuille_blocs(p):
    """
    Blocs : une seule grande base, une ligne par bloc de tous les campements (même sans travaux ce mois-ci) et une colonne par
    activité du mois (montant). On filtre sur le campement pour retrouver un campement ; le prix de chaque activité est dans
    la feuille « Travaux ».
    """
    periode = p.periode or periode_courante()
    par_campement = []
    activites = []
    for campement in campements_du_perimetre(p):
        lignes_etat = list(regles_campements.lignes_etat(campement, periode))
        travailles = {l['bloc_id'] for l in lignes_etat}
        blocs_campement = [b for b in Bloc.objects.filter(campement=campement).order_by('nom', 'pk') if b.actif or b.pk in travailles]
        montants = {b.pk: {} for b in blocs_campement}
        for l in lignes_etat:
            par_activite = montants.setdefault(l['bloc_id'], {})
            par_activite[l['activite']] = par_activite.get(l['activite'], ZERO) + l['montant']
            if l['activite'] not in activites:
                activites.append(l['activite'])
        par_campement.append((campement, blocs_campement, montants))

    lignes = []
    for campement, blocs_campement, montants in par_campement:
        responsable = campement.responsable.nom_complet if campement.responsable_id else ''
        for b in blocs_campement:
            lignes.append([campement.nom, responsable, b.nom if b.actif else f"{b.nom} (inactif)", b.superficie, b.nombre_plantes,
                           *[montants[b.pk].get(a) for a in activites], sum(montants[b.pk].values(), ZERO)])
    colonnes = [Colonne('Campement'), Colonne('Responsable'), Colonne('Bloc'), Colonne('Superficie (ha)', 'quantite', 'somme'),
                Colonne('Plants', 'entier', 'somme'), *[Colonne(a, 'montant', 'somme') for a in activites],
                Colonne('Total (FCFA)', 'montant', 'somme')]
    return Feuille('Blocs', f"Blocs — {libelle_periode_simple(periode)}",
                   "Tous les blocs ensemble : superficie, plants et montant des travaux du mois, par activité. Filtrez sur le campement.",
                   [Tableau(colonnes, lignes, vide='Aucun bloc.', libelle_total='Total')], 'operations')


def libelle_periode_simple(periode):
    from apps.core.validators import libelle_periode
    return libelle_periode(periode)


def feuille_depenses(p):
    depenses = p.sur_periode(p.filtrer(
        Depense.objects.select_related('categorie', 'campement', 'achat_particulier', 'paiement_campement')), 'date_depense')
    lignes = []
    for d in depenses.order_by('date_depense', 'id'):
        achat = getattr(d, 'achat_particulier', None)
        source = f"Achat à {achat.particulier}" if achat else ("Saisie d'activité" if d.travail_id else 'Saisie directe')
        lignes.append([
            d.date_depense, d.designation, d.categorie.libelle, d.categorie.get_rubrique_display(), *lieu(d.campement),
            d.quantite, nom_unite(d.unite), d.prix_unitaire, d.montant_total, STATUTS_DEPENSE.get(d.statut, d.statut), source,
        ])
    colonnes = [
        Colonne('Date', 'date'), Colonne('Désignation', 'long'), Colonne('Catégorie'), Colonne('Rubrique'), *COLONNES_LIEU,
        Colonne('Quantité', 'quantite'), Colonne('Unité', 'code'), Colonne('Prix unitaire', 'montant'),
        Colonne('Montant (FCFA)', 'montant', 'somme'), Colonne('Statut', 'statut'), Colonne('Source'),
    ]
    return Feuille('Dépenses', 'Dépenses', "Toutes les dépenses : travaux, achats aux particuliers, charges et prévisions.",
                   [Tableau(colonnes, lignes)], 'finances')


def feuille_achats(p):
    achats = p.sur_periode(p.filtrer(
        AchatParticulier.objects.select_related('particulier', 'campement')
        .annotate(paye=Coalesce(Sum('paiements__montant'), ZERO_SQL))), 'date_achat')
    lignes = []
    for a in achats.order_by('date_achat', 'id'):
        lignes.append([
            a.date_achat, str(a.particulier), a.designation, a.poids, nom_unite(a.unite_poids), a.prix_unitaire,
            a.montant_total, a.paye, max(a.montant_total - a.paye, ZERO),
            STATUTS_PAIEMENT[statut_paiement(a.montant_total, a.paye)], *lieu(a.campement),
        ])
    colonnes = [
        Colonne('Date', 'date'), Colonne('Vendeur'), Colonne('Produit', 'long'), Colonne('Quantité', 'quantite'), Colonne('Unité', 'code'),
        Colonne('Prix unitaire', 'montant'), Colonne('Montant (FCFA)', 'montant', 'somme'),
        Colonne('Payé', 'montant', 'somme'), Colonne('Reste à payer', 'montant', 'somme'),
        Colonne('Statut', 'statut'), *COLONNES_LIEU,
    ]
    return Feuille('Achats particuliers', 'Achats aux particuliers',
                   "Produits achetés à des particuliers et règlement des vendeurs.",
                   [Tableau(colonnes, lignes)], 'finances')


def feuille_travaux(p):
    travaux = p.sur_periode(p.filtrer(
        Travail.objects.exclude(statut=Travail.Statut.ANNULE).select_related('type_travail', 'bloc__campement__responsable'),
        campement='bloc__campement_id'), 'date_travail').order_by('date_travail', 'id')
    lignes = [[
        t.date_travail, t.activite_libelle, *lieu_travail(t.bloc),
        t.quantite, nom_unite(t.unite), t.prix_unitaire, t.montant_total,
    ] for t in travaux]
    colonnes = [
        Colonne('Date', 'date'), Colonne('Activité'), *COLONNES_LIEU_TRAVAIL, Colonne('Quantité', 'quantite'),
        Colonne('Unité', 'code'), Colonne('Prix unitaire', 'montant'), Colonne('Montant (FCFA)', 'montant', 'somme'),
    ]
    return Feuille('Travaux', 'Travaux', "Saisies d'activité : montant = quantité × prix unitaire (prix propre à chaque saisie).",
                   [Tableau(colonnes, lignes)], 'operations')


def feuille_stock(p):
    """Stock : l'état du jour par campement et produit, puis les mouvements de la période."""
    from apps.stock.models import stocks_par_campement

    produits = list(Produit.objects.filter(actif=True).order_by('nom'))
    stocks = stocks_par_campement(produits)
    ids = None if not (p.campement or p.campements) else {c.pk for c in ([p.campement] if p.campement else p.campements)}
    lignes = []
    for produit in produits:
        for s in stocks.get(produit.pk, []):
            if ids is not None and s['campement_id'] not in ids:
                continue
            lignes.append([s['campement_nom'], produit.nom, produit.categorie, produit.unite, s['stock'], produit.stock_minimum,
                           produit.prix_unitaire, s['stock'] * produit.prix_unitaire,
                           'Stock faible' if s['stock'] < produit.stock_minimum else 'Suffisant'])
    lignes.sort(key=lambda l: (l[0] or '', l[1]))
    colonnes = [
        Colonne('Campement'), Colonne('Produit'), Colonne('Catégorie'), Colonne('Unité', 'code'),
        Colonne('Stock', 'quantite'), Colonne('Seuil minimum', 'quantite'), Colonne('Prix unitaire', 'montant'),
        Colonne('Valeur (FCFA)', 'montant', 'somme'), Colonne('État', 'statut'),
    ]
    mouvements = p.sur_periode(p.filtrer(MouvementStock.objects.select_related('produit', 'campement')),
                               'date_mouvement').order_by('date_mouvement', 'id')
    lignes_mouvements = [[
        *lieu(m.campement), m.produit.nom, m.date_mouvement, m.get_type_mouvement_display(), m.quantite, m.produit.unite,
        m.prix_unitaire, abs(m.quantite) * m.prix_unitaire, m.motif,
    ] for m in mouvements]
    colonnes_mouvements = [
        *COLONNES_LIEU, Colonne('Produit'), Colonne('Date', 'date'), Colonne('Type', 'statut'), Colonne('Quantité', 'quantite'),
        Colonne('Unité', 'code'), Colonne('Prix unitaire', 'montant'), Colonne('Valeur (FCFA)', 'montant'), Colonne('Motif', 'long'),
    ]
    return Feuille('Stock', 'Stock', "État du stock de chaque campement à la date du jour, puis ses entrées, sorties et ajustements.",
                   [Tableau(colonnes, lignes, titre='État du stock', note="Stock = entrées − sorties ± ajustements, tenu par campement."),
                    Tableau(colonnes_mouvements, lignes_mouvements, titre='Mouvements de la période', vide='Aucun mouvement sur cette période.')],
                   'stock', etat_actuel=True)


# --- Bilan financier ---

def feuille_bilan(p):
    """Bilan financier : dépenses par rubrique et catégorie, par campement, règlement, puis total des charges (quatre tableaux)."""
    depenses = p.sur_periode(p.filtrer(Depense.objects.all()), 'date_depense')
    total_depenses = somme(depenses, 'montant_total')
    repartition = lambda libelle: [  # noqa: E731
        Colonne(libelle), Colonne('Nombre', 'entier', 'somme'), Colonne('Montant (FCFA)', 'montant', 'somme'),
        Colonne('Part', 'pourcentage', 'somme'),
    ]
    ordre = {code: i for i, (code, _) in enumerate(CategorieDepense.Rubrique.choices)}
    par_categorie = sorted(
        depenses.values('categorie__rubrique', 'categorie__libelle').annotate(nb=Count('id'), montant=Sum('montant_total')),
        key=lambda r: (ordre.get(r['categorie__rubrique'], 9), -r['montant']))
    lignes_categories = [[CategorieDepense.Rubrique(r['categorie__rubrique']).label, r['categorie__libelle'], r['nb'], r['montant'],
                          part(r['montant'], total_depenses)] for r in par_categorie]

    campements = {c.pk: c for c in Campement.objects.all()}
    par_campement = [[*lieu(campements.get(row['campement_id'])), row['nb'], row['montant'], part(row['montant'], total_depenses)]
                     for row in depenses.values('campement_id').annotate(nb=Count('id'), montant=Sum('montant_total')).order_by('-montant')]

    reglement = []
    for code, libelle in STATUTS_DEPENSE.items():
        agg = depenses.filter(statut=code).aggregate(nb=Count('id'), montant=Sum('montant_total'))
        montant = agg['montant'] or ZERO
        reglement.append([libelle, agg['nb'], montant, part(montant, total_depenses)])

    achats = p.sur_periode(p.filtrer(AchatParticulier.objects.all()), 'date_achat')
    montant_achats = somme(achats, 'montant_total')
    paye_achats = somme(PaiementAchat.objects.filter(achat__in=achats), 'montant')

    vide = 'Aucune dépense pour cette sélection.'
    tableaux = [
        Tableau([Colonne('Rubrique'), *repartition('Catégorie')], lignes_categories, titre='Dépenses par rubrique et catégorie', vide=vide),
        Tableau(repartition('Campement'), par_campement, titre='Dépenses par campement', vide=vide),
        Tableau([Colonne('Statut', 'statut'), Colonne('Nombre', 'entier', 'somme'), Colonne('Montant (FCFA)', 'montant', 'somme'),
                 Colonne('Part', 'pourcentage', 'somme')], reglement, titre='Règlement des dépenses'),
        Tableau([Colonne('Poste'), Colonne('Montant (FCFA)', 'montant', 'somme')], [
            ['Dépenses (travaux, achats réglés, charges, prévisions)', total_depenses],
            ['Achats restant à régler aux vendeurs', max(montant_achats - paye_achats, ZERO)],
        ], titre='Total des charges', libelle_total='Total des charges',
            note=("Les travaux comptent dans les dépenses dès leur saisie (payés ou non) ; pour les achats, seules les "
                  "sommes versées y figurent, le reste à régler s'y ajoute.")),
    ]
    return Feuille('Bilan financier', 'Bilan financier',
                   "Dépenses par rubrique, catégorie et campement, règlement et total des charges.", tableaux, 'synthese')


# --- Synthèse (indicateurs clés et graphiques) ---

def synthese(p):
    depenses = p.sur_periode(p.filtrer(Depense.objects.all()), 'date_depense')
    total_depenses = somme(depenses, 'montant_total')
    payees = somme(depenses.filter(statut='PAYEE'), 'montant_total')
    evolution = None
    if p.periode:
        debut, fin = parse_periode(shift_periode(p.periode, -1))
        precedent = somme(p.filtrer(Depense.objects.filter(date_depense__range=(debut, fin))), 'montant_total')
        evolution = part(total_depenses - precedent, precedent)

    s = situation_campements(p)

    travaux = p.sur_periode(p.filtrer(Travail.objects.exclude(statut='ANNULE'), campement='bloc__campement_id'), 'date_travail')
    achats = p.sur_periode(p.filtrer(AchatParticulier.objects.all()), 'date_achat')
    produits = list(Produit.objects.filter(actif=True).avec_stock())
    mouvements = p.sur_periode(p.filtrer(MouvementStock.objects.all()), 'date_mouvement')

    groupes = [
        ('Dépenses', [
            Indicateur('Total des dépenses', total_depenses, 'montant'),
            Indicateur('Dépenses payées', payees, 'montant'),
            Indicateur('Évolution sur un mois', evolution, 'evolution'),
        ]),
        ('Travaux et paiements', [
            Indicateur('Travaux dus', s['du_mois'], 'montant'),
            Indicateur('Payé', s['paye_mois'], 'montant'),
            Indicateur('Reste à payer', s['reste'], 'montant'),
        ]),
        ('Activité', [
            Indicateur('Travaux (hors annulés)', travaux.count(), 'entier'),
            Indicateur('Surface travaillée (ha)', somme(travaux.filter(unite='ha'), 'quantite'), 'quantite'),
            Indicateur('Achats aux particuliers', somme(achats, 'montant_total'), 'montant'),
        ]),
        ('Stock', [
            Indicateur('Valeur du stock', sum((pr.stock_calcule * pr.prix_unitaire for pr in produits), ZERO), 'montant'),
            Indicateur('Produits en alerte', sum(1 for pr in produits if pr.stock_calcule < pr.stock_minimum), 'entier'),
            Indicateur('Mouvements de la période', mouvements.count(), 'entier'),
        ]),
    ]

    categories = [(row['categorie__libelle'], row['total'])
                  for row in depenses.values('categorie__libelle').annotate(total=Sum('montant_total')).order_by('-total')
                  if row['total']]

    # Six derniers mois jusqu'à la période choisie (ou la plus récente disposant de données)
    disponibles = periodes_disponibles()
    fin_periode = p.periode or (disponibles[0] if disponibles else timezone.localdate().strftime('%Y-%m'))
    mois = [shift_periode(fin_periode, decalage) for decalage in range(-5, 1)]
    debut_6, _ = parse_periode(mois[0])
    _, fin_6 = parse_periode(mois[-1])
    totaux = {periode_of(row['m']): row['total'] for row in p.filtrer(Depense.objects.filter(date_depense__range=(debut_6, fin_6)))
              .annotate(m=TruncMonth('date_depense')).values('m').annotate(total=Sum('montant_total'))}
    evolution_6_mois = [(f"{MOIS_COURTS[int(m[5:7]) - 1]} {m[:4]}", totaux.get(m) or ZERO) for m in mois]

    return Synthese(groupes, categories, evolution_6_mois)


def feuilles(p):
    """Feuilles de détail, dans l'ordre du classeur (après la synthèse)."""
    from ..rapport_mois import feuille as feuille_rapport_mois
    liste = [
        feuille_rapport_mois(p), feuille_bilan(p),                      # le mois en chiffres
        feuille_campements(p), feuille_blocs(p),                        # où en est chaque campement et chaque bloc
        feuille_travaux(p), feuille_depenses(p), feuille_achats(p),     # le détail
        feuille_stock(p),
    ]
    return liste
