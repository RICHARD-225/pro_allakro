"""
Charge un jeu de données réaliste dans la base (PostgreSQL).

    python manage.py seed_allakro            # base vide uniquement
    python manage.py seed_allakro --reset    # efface les données métier puis recharge

Les données passent par les serializers et les règles de l'API : mêmes validations et mêmes calculs (codes automatiques,
saisies d'activité avec plafonds, montants = quantité × prix, payées à la saisie, et leurs dépenses…).
Refonte client : plus de personnel, d'équipes ni de rémunérations ; les responsables de campement sont des personnes
(prénom, nom, téléphone) sans compte : seul le Superviseur se connecte.
"""

import os

from django.contrib.auth.hashers import make_password
from django.contrib.auth.password_validation import validate_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import Journal, RoleUtilisateur, TentativeConnexion, Utilisateur
from apps.achats.models import AchatParticulier, PaiementAchat, Particulier
from apps.achats.serializers import AchatParticulierSerializer
from apps.core.models import Bloc, Campement, Personne, Plantation
from apps.core.serializers import BlocSerializer, PersonneSerializer, PlantationSerializer
from apps.exploitation.activites import ACTIVITES_EN_HECTARES, installer_activites
from apps.exploitation.models import Travail, TypeTravail
from apps.exploitation.serializers import SaisieActiviteSerializer
from apps.core.utils import next_code
from apps.finances import categories as categories_par_defaut
from apps.finances.models import CategorieDepense, Depense, PaiementCampement, Prevision, Tiers
from apps.finances.serializers import CategorieDepenseSerializer, DepenseSerializer
from apps.stock.models import MouvementStock, Produit
from apps.stock.serializers import MouvementStockSerializer, ProduitSerializer

# Ordre de suppression compatible avec les clés étrangères protégées
MODELES_A_VIDER = [
    Journal, TentativeConnexion, Utilisateur, RoleUtilisateur,
    PaiementAchat, AchatParticulier, Particulier,
    MouvementStock, Produit,
    PaiementCampement, Prevision, Depense, CategorieDepense, Tiers,
    Travail, TypeTravail,
]


class Command(BaseCommand):
    help = "Charge des données de démonstration réalistes (validées par l'API) dans la base."

    def add_arguments(self, parser):
        parser.add_argument('--reset', action='store_true', help='Efface les données métier existantes avant le chargement.')
        parser.add_argument('--admin-password', default=os.environ.get('ALLAKRO_DEMO_MOT_DE_PASSE'),
                            help='Mot de passe du compte Superviseur de démonstration (par défaut : variable d\'environnement ALLAKRO_DEMO_MOT_DE_PASSE).')

    def creer(self, serializer_class, data, instance=None, **context):
        serializer = serializer_class(instance=instance, data=data, context=context, partial=instance is not None)
        if not serializer.is_valid():
            raise CommandError(f"{serializer_class.__name__} invalide : {serializer.errors}\nDonnées : {data}")
        return serializer.save()

    @transaction.atomic
    def handle(self, *args, **options):
        if options['reset']:
            self.vider()
        elif Plantation.objects.exists() or Utilisateur.objects.exists():
            raise CommandError('La base contient déjà des données. Utilisez --reset pour tout recharger.')

        self.stdout.write('Chargement des données...')
        ids = {}
        c = self.creer
        aujourd_hui = timezone.localdate()

        # --- Responsables de campement : des personnes (prénom, nom, téléphone), sans compte ---
        admin = c(PersonneSerializer, {'nom': 'ALLAKRO', 'prenom': 'Admin'})
        ids['ADMIN'] = admin.pk
        for key, prenom, nom, tel in (('R1', 'Jean', 'Kouassi', '07 01 23 45 67'), ('R2', 'Moussa', 'Traoré', '07 09 01 23 45'),
                                      ('R3', 'Brice', "N'Guessan", '07 13 45 67 89'), ('R4', 'Paul', 'Zadi', '07 17 89 01 23'),
                                      ('R5', 'Awa', 'Coulibaly', '07 12 34 56 78')):
            ids[key] = c(PersonneSerializer, {'prenom': prenom, 'nom': nom, 'telephone': tel}).pk

        # --- Exploitation : plantations, campements (un responsable chacun), blocs (avec leur nombre de plantes) ---
        for key, nom in (('P1', 'ALLAKRO Nord'), ('P2', 'ALLAKRO Sud'), ('P3', 'ALLAKRO Centre')):
            ids[key] = c(PlantationSerializer, {'nom': nom, 'localisation': "Côte d'Ivoire"}).pk
        for key, nom, plantation, responsable in (('C1', 'Campement Nord', 'P1', 'R1'), ('C2', 'Campement Sud', 'P2', 'R2'),
                                                  ('C3', 'Campement Central', 'P3', 'R3'), ('C4', 'Campement Est', 'P1', 'R4'),
                                                  ('C5', 'Campement Ouest', 'P2', 'R5')):
            ids[key] = Campement.objects.create(nom=nom, plantation_id=ids[plantation], responsable_id=ids[responsable]).pk
        # Palmier à huile : environ 143 plants par hectare ; hévéa : environ 550
        blocs = (('B1', 'Bloc A1', 'C1', 45, 143), ('B2', 'Bloc A2', 'C1', 38, 143), ('B3', 'Bloc A3', 'C1', 52, 143),
                 ('B4', 'Bloc B1', 'C2', 41, 550), ('B5', 'Bloc B2', 'C2', 36, 550), ('B6', 'Bloc C1', 'C3', 48, 550),
                 ('B7', 'Bloc C2', 'C3', 33, 550), ('B8', 'Bloc D1', 'C4', 29, 143), ('B9', 'Bloc D2', 'C4', 31, 143),
                 ('B10', 'Bloc E1', 'C5', 25, 143))
        for key, nom, campement, superficie, densite in blocs:
            ids[key] = c(BlocSerializer, {'nom': nom, 'campement_id': ids[campement], 'superficie': superficie,
                                          'nombre_plantes': superficie * densite}).pk
        plants = dict(Bloc.objects.values_list('pk', 'nombre_plantes'))

        # --- Activités (liste officielle) ; la catégorie système des paiements de campement ---
        installer_activites(TypeTravail)
        TypeTravail.objects.filter(libelle__in=ACTIVITES_EN_HECTARES).update(unite_par_defaut='ha')
        activites = {t.libelle: t.pk for t in TypeTravail.objects.all()}
        CategorieDepense.travaux()

        # --- Saisies d'activité : campement, blocs cochés, unité (plants ou ha), prix saisi ; plafonds respectés ---
        mois = aujourd_hui.isoformat()
        saisies = (
            # campement, activité, précision (« Autre »), date, unité, prix, [(bloc, quantité)], mode de paiement
            # Une saisie est payée en totalité au responsable à l'enregistrement (plus d'avance depuis le 21 nov. 2026)
            ('C1', 'RABATAGE', '', '2025-09-03', 'plantes', 20, [('B1', plants[ids['B1']]), ('B2', plants[ids['B2']]), ('B3', 3000)], 'VIREMENT'),
            ('C1', 'OUVERTURES', '', '2025-09-05', 'ha', 8000, [('B1', 45), ('B2', 38)], 'ESPECES'),
            ('C2', 'PIQUETAGE', '', '2025-09-08', 'ha', 4000, [('B4', 41), ('B5', 36)], 'ESPECES'),
            ('C3', 'SAIGNEE', '', '2025-09-10', 'plantes', 25, [('B6', plants[ids['B6']]), ('B7', plants[ids['B7']])], 'MOBILE_MONEY'),
            ('C2', 'TRAITEMENT', '', '2025-08-20', 'ha', 5000, [('B5', 36)], 'ESPECES'),
            ('C3', 'AUTRE', 'Trouaison', '2025-08-22', 'plantes', 200, [('B6', 500)], 'ESPECES'),
            ('C4', 'DEFRICHAGE', '', '2025-07-05', 'ha', 3000, [('B8', 29), ('B9', 31)], 'ESPECES'),
            # Mois en cours : une saisie payée au responsable, puis une saisie annulée (son paiement aussi)
            ('C1', 'GREFFAGE', '', mois, 'plantes', 100, [('B2', 300)], 'ESPECES'),
            ('C1', 'TAPAGE', '', mois, 'ha', 2000, [('B3', 5)], 'ESPECES'),
        )
        for campement, activite, precision, date, unite, prix, lignes, mode in saisies:
            c(SaisieActiviteSerializer, {
                'campement_id': ids[campement], 'type_travail_id': activites[activite], 'activite_autre': precision,
                'date_travail': date, 'unite': unite, 'prix_unitaire': prix, 'type_paiement': mode,
                'lignes': [{'bloc_id': ids[bloc], 'quantite': quantite} for bloc, quantite in lignes]})
        for travail in Travail.objects.filter(type_travail_id=activites['TAPAGE'], bloc_id=ids['B3']):
            travail.statut = Travail.Statut.ANNULE
            travail.save()  # sa dépense de travaux disparaît

        # --- Dépenses saisies directement ---
        # Catégories proposées d'office (Salaires, Carburant… avec leur rubrique), puis quelques autres
        categories_par_defaut.installer(CategorieDepense, next_code)
        for libelle in ('Travaux agricoles', 'Équipements', 'Maintenance', 'Autres'):
            c(CategorieDepenseSerializer, {'libelle': libelle})
        for categorie in CategorieDepense.objects.all():
            ids[f'CAT_{categorie.libelle}'] = categorie.pk
        ids['CAT_ACHAT'] = CategorieDepense.achat_particuliers().pk
        CategorieDepense.travaux()
        campement_du_bloc = dict(Bloc.objects.values_list('pk', 'campement_id'))
        depenses = (
            ('Carburant', 'Gasoil tracteur', 85000, '2025-09-07', 'B1', 'PAYEE'),
            ('Produits phytosanitaires', 'Herbicide Bloc A3', 120000, '2025-09-10', 'B3', 'PAYEE'),
            ('Maintenance', 'Réparation pulvérisateur', 45000, '2025-09-12', 'B4', 'PAYEE'),
            ('Équipements', 'Achat débroussailleuse', 180000, '2025-09-15', 'B4', 'NON_PAYEE'),
            ('Travaux agricoles', 'Location tracteur Bloc A3', 160000, '2025-09-15', 'B3', 'PARTIELLE'),
            ('Carburant', 'Essence groupe électrogène', 60000, '2025-09-18', 'B6', 'PAYEE'),
            ('Communication', 'Crédit téléphone superviseurs', 25000, '2025-09-20', 'B6', 'PAYEE'),
            ('Produits phytosanitaires', 'Fongicide Bloc B2', 95000, '2025-09-14', 'B5', 'PAYEE'),
            ('Autres', 'Fournitures bureau', 15000, '2025-09-25', 'B6', 'PAYEE'),
            ('Carburant', 'Gasoil mois août', 110000, '2025-08-15', 'B1', 'PAYEE'),
            ('Produits phytosanitaires', 'Insecticide Bloc A1', 75000, '2025-08-10', 'B1', 'PAYEE'),
            ('Maintenance', 'Entretien tracteur', 70000, '2025-08-18', 'B4', 'PAYEE'),
            ('Carburant', 'Gasoil juillet', 95000, '2025-07-15', 'B1', 'PAYEE'),
            ('Équipements', 'Achat pioches', 95000, '2025-07-10', 'B6', 'PAYEE'),
            ('Salaires', "Salaire de Mamadou, chef d'équipe", 90000, '2025-09-30', 'B1', 'PAYEE'),
            ('Salaires', 'Salaire des ouvriers', 240000, '2025-09-30', 'B4', 'PAYEE'),
            # Prévision commune à tous les campements (sans campement)
            ('Carburant', 'Carburant des véhicules (tous les campements)', 150000, '2025-09-02', None, 'PAYEE'),
        )
        for categorie, designation, montant, date, bloc, _ in depenses:  # le statut d'une dépense saisie est toujours « Payée »
            c(DepenseSerializer, {'categorie_id': ids[f'CAT_{categorie}'], 'designation': designation, 'montant_total': montant,
                                  'date': date, 'campement_id': campement_du_bloc[ids[bloc]] if bloc else None})

        # --- Stock : le stock affiché est la somme des mouvements ---
        produits = (
            ('PR1', 'Herbicide', 'Phytosanitaire', 'L', 15000, 50), ('PR2', 'Fongicide', 'Phytosanitaire', 'L', 22000, 40),
            ('PR3', 'Insecticide', 'Phytosanitaire', 'L', 18000, 30), ('PR4', 'Super Gros', 'Engrais', 'kg', 1200, 200),
            ('PR5', 'Pyrical', 'Engrais', 'kg', 2500, 150), ('PR6', 'Fomès', 'Engrais', 'kg', 3000, 100),
            ('PR7', 'Gasoil', 'Carburant', 'L', 850, 500), ('PR8', 'Huile moteur', 'Maintenance', 'L', 5000, 20),
        )
        for key, nom, categorie, unite, prix, minimum in produits:
            ids[key] = c(ProduitSerializer, {'nom': nom, 'categorie': categorie, 'unite': unite,
                                             'prix_unitaire': prix, 'stock_minimum': minimum}).pk
        mouvements = (
            ('PR1', 'ENTREE', 200, '2025-09-01', 'Réception fournisseur', 'B1'), ('PR1', 'SORTIE', 80, '2025-09-10', 'Traitement Bloc A3', 'B3'),
            ('PR2', 'ENTREE', 80, '2025-08-20', 'Réception fongicide', 'B4'), ('PR2', 'SORTIE', 35, '2025-09-14', 'Fongicide Bloc B2', 'B5'),
            ('PR3', 'ENTREE', 100, '2025-09-08', 'Réception insecticide', 'B4'), ('PR3', 'SORTIE', 20, '2025-09-16', 'Traitement Bloc B1', 'B4'),
            ('PR4', 'ENTREE', 1000, '2025-09-03', 'Réception engrais', 'B1'), ('PR4', 'SORTIE', 500, '2025-09-12', 'Épandage Bloc A1', 'B1'),
            ('PR5', 'ENTREE', 300, '2025-08-25', 'Réception engrais', 'B6'), ('PR5', 'SORTIE', 120, '2025-09-15', 'Épandage Bloc C1', 'B6'),
            ('PR6', 'ENTREE', 100, '2025-08-25', 'Réception engrais', 'B6'), ('PR6', 'SORTIE', 65, '2025-09-18', 'Fomès Bloc C2', 'B7'),
            ('PR7', 'ENTREE', 3000, '2025-09-05', 'Livraison gasoil', 'B1'), ('PR7', 'SORTIE', 1000, '2025-09-07', 'Plein tracteurs', 'B1'),
            ('PR8', 'ENTREE', 60, '2025-08-10', 'Réception huile', 'B4'),
        )
        for produit, type_mouvement, quantite, date, motif, bloc in mouvements:
            c(MouvementStockSerializer, {'produit_id': ids[produit], 'type_mouvement': type_mouvement, 'quantite': quantite,
                                         'date': date, 'motif': motif, 'campement_id': campement_du_bloc[ids[bloc]]})

        # --- Achats aux particuliers (créent aussi les dépenses correspondantes) ---
        achats = (
            ("N'Guessan François", '07 21 23 45 67', 'Bois de chauffe', 100, 1250, '2025-09-10', 'B1', 125000),
            ('Brou Émilie', '07 22 34 56 78', 'Régimes de palmier', 340, 250, '2025-09-12', 'B4', 50000),
            ('Yapi Laurent', '07 23 45 67 89', 'Bois de chauffe', 48, 1250, '2025-09-15', 'B6', 0),
            ('Adjoumani Grace', '07 24 56 78 90', 'Régimes de palmier', 380, 250, '2025-09-18', 'B2', 95000),
        )
        for nom, tel, produit, poids, prix, date, bloc, verse in achats:
            c(AchatParticulierSerializer, {
                'particulier_nom': nom, 'particulier_telephone': tel, 'designation': produit, 'poids': poids,
                'unite_poids': 'kg', 'prix_unitaire': prix, 'date_achat': date, 'campement_id': campement_du_bloc[ids[bloc]],
                'montant_verse': verse,
            })

        # --- États finaux : un bloc fermé ---
        c(BlocSerializer, {'actif': False}, instance=Bloc.objects.get(pk=ids['B9']))

        # --- Compte unique (refonte client) : le Superviseur ; les responsables de campement n'ont pas de compte ---
        role, _ = RoleUtilisateur.objects.update_or_create(
            code=RoleUtilisateur.BIG_BOSS, defaults={'libelle': 'Superviseur', 'description': 'Compte unique, accès complet'})
        if not options['admin_password']:
            raise CommandError("Définissez la variable d'environnement ALLAKRO_DEMO_MOT_DE_PASSE (mot de passe du compte de démonstration, 10 caractères au moins) ou passez --admin-password.")
        validate_password(options['admin_password'])
        Utilisateur.objects.create(personne_id=ids['ADMIN'], role=role, username='admin@allakro.com',
                                   password_hash=make_password(options['admin_password']))

        self.stdout.write(self.style.SUCCESS(
            f"Données chargées : {Plantation.objects.count()} plantations, {Campement.objects.count()} campements, "
            f"{Bloc.objects.count()} blocs, {Personne.objects.count()} personnes, {Travail.objects.count()} saisies d'activité, "
            f"{PaiementCampement.objects.count()} paiements de campement, {Depense.objects.count()} dépenses, "
            f"{AchatParticulier.objects.count()} achats, {MouvementStock.objects.count()} mouvements de stock."
        ))
        self.stdout.write("Connexion Superviseur   : admin@allakro.com (mot de passe : celui que vous avez défini)")

    def vider(self):
        self.stdout.write('Suppression des données existantes...')
        for model in MODELES_A_VIDER:
            model.objects.all().delete()
        Bloc.objects.all().delete()
        Campement.objects.all().delete()
        Personne.objects.all().delete()
        Plantation.objects.all().delete()
