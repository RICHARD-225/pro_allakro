"""Contenu du rapport : une feuille par thème, avec des valeurs typées (dates, montants, textes) calculées en base."""
from dataclasses import dataclass, field
from decimal import Decimal

from django.db.models import Count, DecimalField, Q, Sum, Value
from django.db.models.functions import Coalesce, TruncMonth
from django.utils import timezone

from apps.core import formats
from apps.accounts.models import Journal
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


@dataclass
class Feuille:
    nom: str
    titre: str
    description: str
    tableaux: list
    theme: str
    etat_actuel: bool = False          # état à la date du jour (stock) : la période ne s'applique pas
    perimetre_applicable: bool = True  # le journal et le stock couvrent toute l'exploitation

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


# Dépenses, achats et stock se rattachent au campement (19 nov. 2026) ; seuls les travaux gardent leur bloc
COLONNES_LIEU = [Colonne('Campement'), Colonne('Responsable du campement')]
COLONNES_LIEU_TRAVAIL = [*COLONNES_LIEU, Colonne('Bloc')]
TOUS_LES_CAMPEMENTS = 'Tous les campements'


def lieu(campement):
    """Campement et responsable d'une ligne ; sans campement : prévision commune à tous les campements."""
    if campement is None:
        return [TOUS_LES_CAMPEMENTS, '']
    return [campement.nom, campement.responsable.nom_complet if campement.responsable_id else '']


def lieu_travail(bloc):
    return [*lieu(bloc.campement), bloc.nom]


def activite_de(depense):
    """Nature d'une dépense : travaux des campements (saisies d'activité), sinon « Hors travaux » (achats, charges…)."""
    if depense.travail_id:
        return 'Travaux des campements'
    return 'Hors travaux'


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


def feuille_etat_campements(p):
    """État par campement (refonte client) : une ligne par bloc et activité du mois, puis la situation de chaque campement."""
    periode = p.periode or periode_courante()
    lignes, situations = [], []
    for campement in campements_du_perimetre(p):
        for l in regles_campements.lignes_etat(campement, periode):
            if p.bloc and l['bloc_id'] != p.bloc.pk:
                continue
            prix = ' et '.join(formats.nombre(x) for x in l['prix_unitaire'])
            lignes.append([campement.nom, l['bloc_nom'], l['superficie'], l['nombre_plantes'], l['activite'],
                           l['quantite'], nom_unite(l['unite']), prix, l['montant']])
        s = regles_campements.situation(campement, periode)
        situations.append([campement.nom, campement.responsable.nom_complet if campement.responsable_id else '',
                           s['du_mois'], s['paye_mois'], s['reste_precedent'], s['reste']])
    colonnes = [Colonne('Campement'), Colonne('Bloc'), Colonne('Superficie (ha)', 'quantite'), Colonne('Plants', 'entier'),
                Colonne('Activité'), Colonne('Quantité', 'quantite'), Colonne('Unité', 'code'), Colonne('Prix unitaire (FCFA)'),
                Colonne('Total (FCFA)', 'montant', 'somme')]
    colonnes_situation = [Colonne('Campement'), Colonne('Responsable du campement'), Colonne('Dû du mois', 'montant', 'somme'),
                          Colonne('Payé dans le mois', 'montant', 'somme'), Colonne('Reste des mois précédents', 'montant', 'somme'),
                          Colonne('Reste à payer', 'montant', 'somme')]
    return Feuille('État par campement', f"État par campement — {libelle_periode_simple(periode)}",
                   "Travaux du mois par bloc et activité (total = quantité × prix unitaire), puis ce qui est dû, payé et reste à payer.",
                   [Tableau(colonnes, lignes, titre='Travaux du mois', vide='Aucune saisie ce mois-ci.'),
                    Tableau(colonnes_situation, situations, titre='Situation des campements',
                            note="Un reste non payé est reporté de mois en mois : reste = reste des mois précédents + dû du mois − payé.")],
                   'operations')


def feuille_tableau_blocs(p):
    """
    Même présentation que la feuille du client : par campement, une ligne par bloc et une colonne par activité du mois
    (montant). L'en-tête d'une activité rappelle son prix quand il est unique (ex. « RABATAGE (20 F/plant) »).
    """
    periode = p.periode or periode_courante()
    tableaux = []
    for campement in campements_du_perimetre(p):
        lignes_etat = [l for l in regles_campements.lignes_etat(campement, periode)]
        if not lignes_etat:
            continue
        activites = []
        for l in lignes_etat:
            if l['activite'] not in activites:
                activites.append(l['activite'])

        def entete(activite):
            prix = {(x, l['unite']) for l in lignes_etat if l['activite'] == activite for x in l['prix_unitaire']}
            if len(prix) != 1:
                return activite
            (montant, unite), = prix
            return f"{activite} ({formats.prix(montant, unite)})"

        blocs = {}
        for l in lignes_etat:
            ligne = blocs.setdefault(l['bloc_id'], {'nom': l['bloc_nom'], 'superficie': l['superficie'],
                                                    'plants': l['nombre_plantes'], 'montants': {}})
            ligne['montants'][l['activite']] = ligne['montants'].get(l['activite'], ZERO) + l['montant']
        lignes = [[b['nom'], b['superficie'], b['plants'], *[b['montants'].get(a) for a in activites],
                   sum(b['montants'].values(), ZERO)] for b in blocs.values()]
        colonnes = [Colonne('Bloc'), Colonne('Superficie (ha)', 'quantite'), Colonne('Plants', 'entier'),
                    *[Colonne(entete(a), 'montant', 'somme') for a in activites], Colonne('Total (FCFA)', 'montant', 'somme')]
        responsable = campement.responsable.nom_complet if campement.responsable_id else ''
        tableaux.append(Tableau(colonnes, lignes, titre=f"{campement.nom}{f' — {responsable}' if responsable else ''}",
                                libelle_total='Total du campement'))
    if not tableaux:
        tableaux = [Tableau([Colonne('Bloc')], [], vide='Aucune saisie ce mois-ci.')]
    return Feuille('Tableau par bloc', f"Tableau par bloc — {libelle_periode_simple(periode)}",
                   "Présentation de la feuille de suivi : une ligne par bloc, une colonne par activité (montant du mois).",
                   tableaux, 'operations')


def feuille_paiements_campements(p):
    ids = [c.pk for c in campements_du_perimetre(p)]
    paiements = p.sur_periode(PaiementCampement.objects.filter(campement_id__in=ids, annule=False).select_related('campement'),
                              'date_paiement').order_by('date_paiement', 'id')
    modes = dict(TypePaiement.choices)
    lignes = [[x.date_paiement, x.campement.nom, x.beneficiaire_nom, x.montant,
               modes.get(x.type_paiement, x.type_paiement), x.reference] for x in paiements]
    colonnes = [Colonne('Date', 'date'), Colonne('Campement'), Colonne('Versé à (responsable)'),
                Colonne('Montant (FCFA)', 'montant', 'somme'), Colonne('Mode de paiement'), Colonne('Référence', 'code')]
    return Feuille('Paiements campements', 'Paiements des campements',
                   "Paiements versés aux responsables de campement (chacun a son reçu) : ils règlent les travaux.",
                   [Tableau(colonnes, lignes)], 'personnel')


def libelle_periode_simple(periode):
    from apps.core.validators import libelle_periode
    return libelle_periode(periode)


def feuille_depenses(p):
    depenses = p.sur_periode(p.filtrer(
        Depense.objects.select_related('categorie', 'campement__responsable', 'achat_particulier', 'paiement_campement')),
        'date_depense')
    lignes = []
    for d in depenses.order_by('date_depense', 'id'):
        achat = getattr(d, 'achat_particulier', None)
        source = f"Achat à {achat.particulier}" if achat else ("Saisie d'activité" if d.travail_id else 'Saisie directe')
        lignes.append([
            d.date_depense, d.date_depense, d.designation, d.categorie.libelle, d.categorie.get_rubrique_display(),
            activite_de(d), *lieu(d.campement),
            d.quantite, d.unite, d.prix_unitaire, d.montant_total, STATUTS_DEPENSE.get(d.statut, d.statut), source,
        ])
    colonnes = [
        Colonne('Date', 'date'), Colonne('Période', 'mois'), Colonne('Désignation', 'long'), Colonne('Catégorie'),
        Colonne('Rubrique'), Colonne('Activité'), *COLONNES_LIEU, Colonne('Quantité', 'quantite'), Colonne('Unité', 'code'),
        Colonne('Prix unitaire', 'montant'), Colonne('Montant (FCFA)', 'montant', 'somme'),
        Colonne('Statut', 'statut'), Colonne('Source'),
    ]
    return Feuille('Dépenses', 'Dépenses', "Toutes les dépenses : travaux des campements (une par saisie), achats aux particuliers, charges et prévisions.",
                   [Tableau(colonnes, lignes)], 'finances')


def feuille_achats(p):
    achats = p.sur_periode(p.filtrer(
        AchatParticulier.objects.select_related('particulier', 'campement__responsable')
        .annotate(paye=Coalesce(Sum('paiements__montant'), ZERO_SQL))), 'date_achat')
    lignes = []
    for a in achats.order_by('date_achat', 'id'):
        lignes.append([
            a.date_achat, str(a.particulier), a.particulier.telephone, a.designation, a.poids,
            a.unite_poids, a.prix_unitaire, a.montant_total, a.paye, max(a.montant_total - a.paye, ZERO),
            STATUTS_PAIEMENT[statut_paiement(a.montant_total, a.paye)], *lieu(a.campement),
        ])
    colonnes = [
        Colonne('Date', 'date'), Colonne('Vendeur'), Colonne('Téléphone', 'code'),
        Colonne('Produit', 'long'), Colonne('Poids / Qté', 'quantite'), Colonne('Unité', 'code'),
        Colonne('Prix unitaire', 'montant'), Colonne('Montant (FCFA)', 'montant', 'somme'),
        Colonne('Payé', 'montant', 'somme'), Colonne('Reste à payer', 'montant', 'somme'),
        Colonne('Statut', 'statut'), *COLONNES_LIEU,
    ]
    return Feuille('Achats particuliers', 'Achats aux particuliers',
                   "Produits achetés à des particuliers : montant = poids × prix unitaire, et règlement des vendeurs.",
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
    return Feuille('Travaux', 'Travaux', "Saisies d'activité par bloc : montant = quantité × prix unitaire (prix propre à chaque saisie).",
                   [Tableau(colonnes, lignes)], 'operations')


def feuille_exploitation(p):
    filtre_travaux = Q(travaux__date_travail__range=(p.debut, p.fin)) if p.debut else Q()
    blocs = p.filtrer(Bloc.objects.select_related('campement__plantation', 'campement__responsable')).annotate(
        nb_travaux=Count('travaux', filter=filtre_travaux, distinct=True),
    )
    # Montant des travaux du bloc (les autres dépenses se rattachent au campement, pas au bloc)
    depenses = {row['bloc_id']: row['total'] for row in p.sur_periode(
        Travail.objects.exclude(statut=Travail.Statut.ANNULE), 'date_travail').values('bloc_id').annotate(total=Sum('montant_total'))}
    lignes = [[
        b.campement.plantation.nom, b.campement.nom, b.campement.responsable.nom_complet if b.campement.responsable_id else '',
        b.nom, b.superficie, b.nombre_plantes,
        'Oui' if b.actif else 'Non', b.nb_travaux, depenses.get(b.pk) or ZERO,
    ] for b in blocs.order_by('campement__plantation__nom', 'campement__nom', 'nom', 'pk')]
    colonnes = [
        Colonne('Plantation'), Colonne('Campement'), Colonne('Responsable du campement'), Colonne('Bloc'),
        Colonne('Superficie (ha)', 'quantite', 'somme'), Colonne('Nombre de plantes', 'entier', 'somme'),
        Colonne('Actif', 'code'), Colonne('Travaux', 'entier', 'somme'), Colonne('Montant des travaux (FCFA)', 'montant', 'somme'),
    ]
    return Feuille('Exploitation', "Vue d'ensemble de l'exploitation",
                   "Chaque bloc avec sa plantation, son campement, ses plantes et ses travaux.",
                   [Tableau(colonnes, lignes)], 'operations')


def feuille_stock(p):
    """Stock à la date du jour, par campement et produit (le stock se tient par campement depuis le 21 nov. 2026)."""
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
    tableau = Tableau(colonnes, lignes, note="Stock = entrées − sorties ± ajustements, tenu par campement.")
    return Feuille('Stock', 'État du stock', "Stock de chaque produit dans chaque campement à la date du jour, calculé à partir des mouvements.",
                   [tableau], 'stock', etat_actuel=True)


def feuille_mouvements(p):
    mouvements = p.sur_periode(p.filtrer(
        MouvementStock.objects.select_related('produit', 'campement__responsable')),
        'date_mouvement').order_by('date_mouvement', 'id')
    lignes = [[
        m.date_mouvement, m.produit.nom, m.get_type_mouvement_display(), m.quantite, m.produit.unite, m.prix_unitaire,
        abs(m.quantite) * m.prix_unitaire, *lieu(m.campement),
        m.motif, m.reference,
    ] for m in mouvements]
    colonnes = [
        Colonne('Date', 'date'), Colonne('Produit'), Colonne('Type', 'statut'), Colonne('Quantité', 'quantite'),
        Colonne('Unité', 'code'), Colonne('Prix unitaire', 'montant'), Colonne('Valeur (FCFA)', 'montant'),
        *COLONNES_LIEU, Colonne('Motif', 'long'), Colonne('Référence', 'code'),
    ]
    return Feuille('Mouvements de stock', 'Mouvements de stock', "Entrées, sorties et ajustements de stock, avec le campement concerné.",
                   [Tableau(colonnes, lignes)], 'stock')


def feuille_journal(p):
    entrees = p.sur_periode(Journal.objects.select_related('utilisateur__personne'), 'date_action__date') \
        .order_by('-date_action')[:10000]
    lignes = [[
        timezone.localtime(j.date_action).replace(tzinfo=None), j.utilisateur.nom_complet if j.utilisateur else 'Système',
        j.action, j.table_concernee, j.details, j.adresse_ip or '',
    ] for j in entrees]
    colonnes = [
        Colonne('Date et heure', 'dateheure'), Colonne('Utilisateur'), Colonne('Action'), Colonne('Élément'),
        Colonne('Détails', 'long'), Colonne('Adresse IP', 'code'),
    ]
    return Feuille('Journal', "Journal d'activité",
                   "Actions enregistrées par l'application, de la plus récente à la plus ancienne (10 000 au plus).",
                   [Tableau(colonnes, lignes)], 'audit', perimetre_applicable=False)


# --- Bilan financier ---

def feuille_bilan(p):
    depenses = p.sur_periode(p.filtrer(Depense.objects.all()), 'date_depense')
    total_depenses = somme(depenses, 'montant_total')
    colonnes_repartition = lambda libelle: [  # noqa: E731
        Colonne(libelle), Colonne('Nombre', 'entier', 'somme'), Colonne('Montant (FCFA)', 'montant', 'somme'),
        Colonne('Part', 'pourcentage', 'somme'),
    ]

    def repartition(champ):
        return [[row[champ], row['nb'], row['montant'], part(row['montant'], total_depenses)]
                for row in depenses.values(champ).annotate(nb=Count('id'), montant=Sum('montant_total')).order_by('-montant')]

    campements = {c.pk: c for c in Campement.objects.select_related('responsable')}
    par_campement = []
    for row in depenses.values('campement_id').annotate(nb=Count('id'), montant=Sum('montant_total')).order_by('-montant'):
        par_campement.append([*lieu(campements.get(row['campement_id'])), row['nb'], row['montant'], part(row['montant'], total_depenses)])
    par_activite = {}
    for depense in depenses.only('montant_total', 'travail_id'):
        cumul = par_activite.setdefault(activite_de(depense), [0, ZERO])
        cumul[0] += 1
        cumul[1] += depense.montant_total
    par_activite = [[nom, nb, montant, part(montant, total_depenses)]
                    for nom, (nb, montant) in sorted(par_activite.items(), key=lambda x: -x[1][1])]

    reglement = []
    for code, libelle in STATUTS_DEPENSE.items():
        agg = depenses.filter(statut=code).aggregate(nb=Count('id'), montant=Sum('montant_total'))
        montant = agg['montant'] or ZERO
        reglement.append([libelle, agg['nb'], montant, part(montant, total_depenses)])

    s = situation_campements(p)

    achats = p.sur_periode(p.filtrer(AchatParticulier.objects.all()), 'date_achat')
    montant_achats = somme(achats, 'montant_total')
    paye_achats = somme(PaiementAchat.objects.filter(achat__in=achats), 'montant')

    valeur = [Colonne('Indicateur'), Colonne('Valeur', 'montant')]
    tableaux = [
        Tableau(colonnes_repartition('Catégorie'), repartition('categorie__libelle'), titre='Dépenses par catégorie',
                vide='Aucune dépense pour cette sélection.'),
        Tableau([Colonne('Campement'), Colonne('Responsable du campement'), Colonne('Nombre', 'entier', 'somme'),
                 Colonne('Montant (FCFA)', 'montant', 'somme'), Colonne('Part', 'pourcentage', 'somme')],
                par_campement, titre='Dépenses par campement', vide='Aucune dépense pour cette sélection.'),
        Tableau(colonnes_repartition('Rubrique'), [
            [CategorieDepense.Rubrique(row['categorie__rubrique']).label, row['nb'], row['montant'], part(row['montant'], total_depenses)]
            for row in depenses.values('categorie__rubrique').annotate(nb=Count('id'), montant=Sum('montant_total')).order_by('-montant')],
            titre='Dépenses plantation et prévisions', vide='Aucune dépense pour cette sélection.'),
        Tableau(colonnes_repartition('Activité'), par_activite, titre='Dépenses par activité',
                note="Les travaux des campements sont des dépenses (une par saisie) ; les autres dépenses sont « Hors travaux ».",
                vide='Aucune dépense pour cette sélection.'),
        Tableau([Colonne('Statut', 'statut'), Colonne('Nombre', 'entier', 'somme'), Colonne('Montant (FCFA)', 'montant', 'somme'),
                 Colonne('Part', 'pourcentage', 'somme')], reglement, titre='Règlement des dépenses'),
        Tableau(valeur, [
            ['Reste des périodes précédentes', s['reste_precedent']],
            ['Travaux dus (montant des travaux)', s['du_mois']],
            ['Payé aux campements', s['paye_mois']],
            ['Reste à payer', s['reste']],
            ['Taux de paiement', Cellule(s['taux'], 'pourcentage')],
        ], titre='Travaux et paiements des campements', saut_de_page=True),
        Tableau(valeur, [
            ['Montant des achats', montant_achats],
            ['Payé aux vendeurs', paye_achats],
            ['Reste à payer', max(montant_achats - paye_achats, ZERO)],
            ["Nombre d'achats", Cellule(achats.count(), 'entier')],
        ], titre='Achats aux particuliers'),
        Tableau([Colonne('Poste'), Colonne('Montant (FCFA)', 'montant', 'somme')], [
            ['Dépenses (travaux des campements, achats réglés, charges)', total_depenses],
            ['Achats restant à régler aux vendeurs', max(montant_achats - paye_achats, ZERO)],
        ], titre='Récapitulatif des charges', libelle_total='Total des charges',
            note=("Les travaux comptent dans les dépenses dès leur saisie (payés ou non) ; pour les achats, seules les "
                  "sommes versées y figurent, le reste à régler s'y ajoute.")),
    ]
    return Feuille('Bilan financier', 'Bilan financier',
                   "Répartition des dépenses, règlements, travaux et paiements, achats et total des charges.",
                   tableaux, 'synthese')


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
            Indicateur('Pas encore payées (à payer ou payées en partie)', total_depenses - payees, 'montant'),
            Indicateur('Évolution sur un mois', evolution, 'evolution'),
        ]),
        ('Travaux et paiements', [
            Indicateur('Travaux dus', s['du_mois'], 'montant'),
            Indicateur('Payé', s['paye_mois'], 'montant'),
            Indicateur('Reste à payer (périodes précédentes comprises)', s['reste'], 'montant'),
            Indicateur('Taux de paiement', s['taux'], 'pourcentage'),
        ]),
        ('Activité', [
            Indicateur('Travaux (hors annulés)', travaux.count(), 'entier'),
            Indicateur('Surface travaillée (ha)', somme(travaux.filter(unite='ha'), 'quantite'), 'quantite'),
            Indicateur('Achats aux particuliers', somme(achats, 'montant_total'), 'montant'),
            Indicateur('Blocs actifs', p.filtrer(Bloc.objects.filter(actif=True)).count(), 'entier'),
        ]),
        ('Stock', [
            Indicateur('Valeur du stock', sum((pr.stock_calcule * pr.prix_unitaire for pr in produits), ZERO), 'montant'),
            Indicateur('Produits en alerte', sum(1 for pr in produits if pr.stock_calcule < pr.stock_minimum), 'entier'),
            Indicateur('Produits suivis', len(produits), 'entier'),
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


def feuilles(p, avec_journal=False):
    """Feuilles de détail, dans l'ordre du classeur (après la synthèse)."""
    from ..rapport_mois import feuille as feuille_rapport_mois
    liste = [
        feuille_rapport_mois(p), feuille_etat_campements(p), feuille_tableau_blocs(p), feuille_paiements_campements(p),
        feuille_bilan(p), feuille_depenses(p), feuille_achats(p),
        feuille_travaux(p), feuille_exploitation(p),
        feuille_stock(p), feuille_mouvements(p),
    ]
    if avec_journal:
        liste.append(feuille_journal(p))
    return liste
