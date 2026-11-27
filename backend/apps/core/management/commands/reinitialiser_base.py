"""
Remise à zéro propre de la base : supprime toutes les données de test et recharge un jeu COHÉRENT et réduit
(3 lignes pour chaque élément), en conservant les comptes utilisateurs (et la personne de chaque compte).
Refonte client : responsables de campement sans compte, saisies d'activité et paiements de campement (plus de
personnel, d'équipes ni de rémunérations).

    python manage.py reinitialiser_base --confirmer

⚠ Commande destructive : sauvegarder la base avant (`pg_dump`). Les données passent par les serializers de l'API
(mêmes validations et mêmes calculs que l'application) ; le contrôle de cohérence est lancé à la fin.
Le scénario est expliqué dans `ALLAKRO_DOC.md` (partie 3.14).
"""
from datetime import timedelta

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import RoleUtilisateur, Utilisateur
from apps.achats.serializers import AchatParticulierSerializer
from apps.core.management.commands.seed_allakro import MODELES_A_VIDER
from apps.core.models import Bloc, Campement, Personne, Plantation
from apps.core.serializers import BlocSerializer, CampementSerializer, PersonneSerializer, PlantationSerializer
from apps.exploitation.activites import ACTIVITES_EN_HECTARES, installer_activites
from apps.exploitation.models import TypeTravail
from apps.exploitation.serializers import SaisieActiviteSerializer
from apps.core.utils import next_code
from apps.finances import categories as categories_par_defaut
from apps.finances.models import CategorieDepense
from apps.finances.serializers import CategorieDepenseSerializer, DepenseSerializer
from apps.stock.serializers import MouvementStockSerializer, ProduitSerializer

# On garde les comptes : tout le reste est vidé
A_VIDER = [m for m in MODELES_A_VIDER if m not in (Utilisateur, RoleUtilisateur)]


class Command(BaseCommand):
    help = "Supprime les données de test et recharge un jeu cohérent (3 lignes par élément) ; les comptes sont conservés."

    def add_arguments(self, parser):
        parser.add_argument('--confirmer', action='store_true', help='Obligatoire : confirme la suppression des données métier.')

    def creer(self, serializer_class, data, instance=None):
        serializer = serializer_class(instance=instance, data=data, partial=instance is not None)
        if not serializer.is_valid():
            raise CommandError(f"{serializer_class.__name__} invalide : {serializer.errors}\nDonnées : {data}")
        return serializer.save()

    def handle(self, *args, confirmer=False, **options):
        if not confirmer:
            raise CommandError("Commande destructive : elle efface les données métier. Sauvegardez la base puis relancez avec --confirmer.")
        with transaction.atomic():
            comptes = list(Utilisateur.objects.select_related('personne', 'role').order_by('id'))
            if not comptes:
                raise CommandError("Aucun compte utilisateur : la base serait inutilisable. Créez d'abord un compte.")
            self.vider([u.personne_id for u in comptes])
            self.charger(comptes)
        self.stdout.write('Contrôle de cohérence…')
        call_command('verifier_coherence', stdout=self.stdout)

    def vider(self, ids_comptes):
        self.stdout.write('Suppression des données de test (les comptes sont conservés)…')
        for model in A_VIDER:
            model.objects.all().delete()
        Bloc.objects.all().delete()
        Campement.objects.all().delete()
        Personne.objects.exclude(pk__in=ids_comptes).delete()
        Plantation.objects.all().delete()

    def charger(self, comptes):
        c = self.creer
        aujourdhui = timezone.localdate()
        j = lambda decalage: (aujourdhui + timedelta(days=decalage)).isoformat()  # noqa: E731
        # Saisies datées dans le mois en cours (le plafond est mensuel ; jamais dans le futur)
        jour_du_mois = lambda n: aujourdhui.replace(day=min(n, aujourdhui.day)).isoformat()  # noqa: E731

        # --- Responsables de campement (refonte client) : prénom, nom, téléphone, sans compte ---
        responsables = [c(PersonneSerializer, {'prenom': prenom, 'nom': nom, 'telephone': telephone})
                        for prenom, nom, telephone in (('Sékou', 'Diabaté', '07 02 34 56 78'), ('Aminata', 'Touré', '07 04 56 78 90'),
                                                       ('Moussa', 'Traoré', '07 09 01 23 45'))]

        # --- Exploitation : 3 plantations, 3 campements (un responsable chacun), 3 blocs ---
        plantations = [c(PlantationSerializer, {'nom': nom, 'localisation': "Côte d'Ivoire"})
                       for nom in ('ALLAKRO Nord', 'ALLAKRO Centre', 'ALLAKRO Sud')]
        campements = [c(CampementSerializer, {'nom': nom, 'plantation_id': plantation.pk, 'responsable_id': responsable.pk})
                      for nom, plantation, responsable in zip(('Campement Nord', 'Campement Centre', 'Campement Sud'), plantations, responsables)]
        # Densité : environ 143 plants à l'hectare (palmier) ou 550 (hévéa)
        blocs = [c(BlocSerializer, {'nom': nom, 'campement_id': campement.pk, 'superficie': superficie, 'nombre_plantes': superficie * densite})
                 for (nom, superficie, densite), campement in zip((('Bloc A1', 45, 143), ('Bloc B1', 48, 550), ('Bloc C1', 36, 550)), campements)]
        a1, b1, c1 = blocs

        # --- Activités (liste officielle) et catégories de dépenses ---
        installer_activites(TypeTravail)
        TypeTravail.objects.filter(libelle__in=ACTIVITES_EN_HECTARES).update(unite_par_defaut='ha')
        activites = {t.libelle: t.pk for t in TypeTravail.objects.all()}
        categories_par_defaut.installer(CategorieDepense, next_code)
        c(CategorieDepenseSerializer, {'libelle': 'Équipements'})
        categories = {x.libelle: x.pk for x in CategorieDepense.objects.all()}
        CategorieDepense.achat_particuliers()
        CategorieDepense.travaux()

        # --- Saisies d'activité (3) : quantité × prix saisi ; payée en totalité à l'enregistrement ---
        for campement, bloc, activite, unite, quantite, prix, jour, mode in (
            (campements[0], a1, 'RABATAGE', 'plantes', a1.nombre_plantes, 20, 2, 'ESPECES'),
            (campements[1], b1, 'OUVERTURES', 'ha', 20, 8000, 3, 'MOBILE_MONEY'),
            (campements[2], c1, 'PLANTING', 'plantes', 1000, 150, 4, 'ESPECES'),
        ):
            c(SaisieActiviteSerializer, {'campement_id': campement.pk, 'type_travail_id': activites[activite],
                                         'date_travail': jour_du_mois(jour), 'unite': unite, 'prix_unitaire': prix,
                                         'type_paiement': mode, 'lignes': [{'bloc_id': bloc.pk, 'quantite': quantite}]})


        # --- Dépenses saisies directement (3) ---
        for categorie, designation, montant, date, bloc in (
            ('Carburant', 'Gasoil tracteur', 85000, j(-18), a1), ('Équipements', 'Achat débroussailleuse', 180000, j(-9), b1),
            ('Salaires', "Salaire de Mamadou, chef d'équipe", 45000, j(-6), c1),
        ):
            c(DepenseSerializer, {'categorie_id': categories[categorie], 'designation': designation, 'montant_total': montant,
                                  'date': date, 'campement_id': bloc.campement_id})

        # --- Stock : 3 produits, 3 mouvements (le troisième produit, sans mouvement, déclenche l'alerte de stock) ---
        herbicide = c(ProduitSerializer, {'nom': 'Herbicide', 'categorie': 'Phytosanitaire', 'unite': 'L', 'prix_unitaire': 15000, 'stock_minimum': 50})
        fongicide = c(ProduitSerializer, {'nom': 'Fongicide', 'categorie': 'Phytosanitaire', 'unite': 'L', 'prix_unitaire': 22000, 'stock_minimum': 40})
        c(ProduitSerializer, {'nom': 'Super Gros', 'categorie': 'Engrais', 'unite': 'kg', 'prix_unitaire': 1200, 'stock_minimum': 200})
        for produit, type_mouvement, quantite, date, motif, bloc in (
            (herbicide, 'ENTREE', 200, j(-20), 'Réception fournisseur', a1), (herbicide, 'SORTIE', 80, j(-10), 'Traitement Bloc A1', a1),
            (fongicide, 'ENTREE', 80, j(-15), 'Réception fongicide', b1),
        ):
            c(MouvementStockSerializer, {'produit_id': produit.pk, 'type_mouvement': type_mouvement, 'quantite': quantite,
                                         'date': date, 'motif': motif, 'campement_id': bloc.campement_id})

        # --- Achats aux particuliers (3) : soldé, réglé en partie, réglé en partie ---
        for nom, telephone, produit, poids, prix, date, bloc, verse in (
            ("N'Guessan François", '07 21 23 45 67', 'Bois de chauffe', 100, 1250, j(-16), a1, 125000),
            ('Brou Émilie', '07 22 34 56 78', 'Régimes de palmier', 340, 250, j(-11), b1, 50000),
            ('Yapi Laurent', '07 23 45 67 89', 'Bois de chauffe', 48, 1250, j(-5), c1, 20000),
        ):
            c(AchatParticulierSerializer, {'particulier_nom': nom, 'particulier_telephone': telephone, 'designation': produit, 'poids': poids,
                                           'unite_poids': 'kg', 'prix_unitaire': prix, 'date_achat': date, 'campement_id': bloc.campement_id,
                                           'montant_verse': verse})
        self.stdout.write(self.style.SUCCESS("Données propres chargées : 3 responsables, 3 plantations, 3 campements, 3 blocs, "
                                             "3 saisies d'activité (payées à la saisie), 3 paiements de campement, "
                                             "3 dépenses saisies, 3 produits, 3 mouvements, 3 achats ; comptes conservés."))
