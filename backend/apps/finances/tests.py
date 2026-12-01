"""Dépenses, tableau de bord, rapport Excel, tri, filtres de période, stock, remise à zéro et contrôle de cohérence.
Refonte client : les travaux sont des saisies d'activité payées par campement (voir tests_campements.py)."""
from io import StringIO

from django.core.management import call_command

from apps.accounts.models import Journal
from apps.core.testing import AUJOURDHUI, HIER, XLSX, ApiTestCase, jour, lire_classeur
from apps.finances.models import CategorieDepense, Depense, PaiementCampement, Prevision

AUJ = AUJOURDHUI.isoformat()


class FinancesTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.referentiel()
        self.categorie = self.categorie_depense('Carburant')

    def depense(self, designation, date=HIER, montant=1000, **valeurs):
        return self.post('depenses/', {'designation': designation, 'categorie_id': self.categorie['id'],
                                       'campement_id': self.campement['id'], 'date': date, 'montant_total': montant, **valeurs})

    def payer(self, montant, status=201):
        return self.post('paiements-campement/', {'campement_id': self.campement['id'], 'montant': montant,
                                                  'type_paiement': 'ESPECES'}, status=status)

    # --- Tableau de bord : dû = travaux du mois, payé = paiements des campements ---
    def test_tableau_de_bord(self):
        self.creer_travail(date_travail=AUJ, quantite=100, prix_unitaire=200)   # 20 000
        self.creer_travail(activite='RABATAGE', date_travail=AUJ, quantite=50, prix_unitaire=100)  # 5 000
        self.payer(15000)
        kpis = self.get(f'tableau-de-bord/?periode={AUJ[:7]}')['kpis']
        self.assertEqual((kpis['remunerationDuee'], kpis['remunerationPayee'], kpis['resteAPayer']), (25000.0, 15000.0, 10000.0))
        self.assertEqual((kpis['nbTravaux'], kpis['montantTravaux']), (2, 25000.0))
        # Les travaux sont les dépenses (17 nov. 2026) ; le paiement les règle sans s'y ajouter
        # 15 000 payés : imputés au premier travail (20 000, payé en partie), le second (5 000) reste à payer
        self.assertEqual((kpis['totalDepenses'], kpis['depensesPayees'], kpis['depensesAvances'], kpis['depensesAPayer']),
                         (25000.0, 0.0, 20000.0, 5000.0))

    def test_repartition_des_depenses_par_campement_et_nature(self):
        self.creer_travail(date_travail=AUJ, quantite=100, prix_unitaire=100)
        self.payer(10000)
        self.depense('Gasoil', date=AUJ, montant=2500)
        self.depense('Gasoil commun', date=AUJ, montant=1500, campement_id=None)  # prévision pour tous les campements
        donnees = self.get(f'tableau-de-bord/?periode={AUJ[:7]}')
        self.assertEqual({a['name']: a['value'] for a in donnees['depensesParActivite']},
                         {'Travaux des campements': 10000.0, 'Hors travaux': 4000.0})
        self.assertNotIn('depensesParBloc', donnees)
        par_campement = {c['name']: c['value'] for c in donnees['depensesParCampement']}
        self.assertEqual(par_campement, {'Camp A': 12500.0, 'Tous les campements': 1500.0})
        self.assertEqual(sum(par_campement.values()), donnees['kpis']['totalDepenses'])
        self.assertEqual({c['name'] for c in donnees['depensesParCategorie']}, {'Travaux des campements', 'Carburant'})

    def test_un_nouveau_mois_n_affiche_que_ses_donnees(self):
        """19 nov. 2026 : sans période choisie, le tableau de bord montre le mois en cours, même s'il est encore vide."""
        self.depense('Gasoil ancien', date='2025-09-10', montant=7000)
        donnees = self.get('tableau-de-bord/')
        self.assertEqual(donnees['periode'], AUJ[:7])
        self.assertEqual(donnees['kpis']['totalDepenses'], 0.0)
        self.assertEqual(donnees['periodes'][0], AUJ[:7])
        self.assertIn('2025-09', donnees['periodes'])
        # Listes filtrées sur le mois en cours (filtre par défaut de l'interface) : rien du mois ancien
        self.assertEqual(self.get(f"depenses/?date_debut={AUJ[:7]}-01"), [])

    # --- Rapport Excel ---
    def test_rapport_excel(self):
        self.depense('=Gasoil tracteur', date='2025-09-10', montant=7000.5)
        self.creer_travail(date_travail='2025-09-12', quantite=100, prix_unitaire=500)  # 50 000
        response = self.client.get('/api/v1/rapport/?periode=2025-09')
        self.assertEqual((response.status_code, response['Content-Type']), (200, XLSX))
        self.assertIn('attachment; filename="ALLAKRO_Rapport_2025-09.xlsx"', response['Content-Disposition'])
        noms, textes, feuilles = lire_classeur(response.content)
        self.assertEqual(noms, ['Synthèse', 'Rapport du mois', 'Bilan financier', 'Campements', 'Blocs', 'Travaux', 'Dépenses',
                                'Achats particuliers', 'Stock'])  # plus de feuille Journal (1er déc. 2026)
        self.assertIn('Septembre 2025', textes)
        self.assertIn('=Gasoil tracteur', textes)  # un texte saisi reste du texte, jamais une formule
        self.assertNotIn('<f>Gasoil', feuilles['Dépenses'])
        self.assertIn('<v>7000.5</v>', feuilles['Dépenses'])
        self.assertIn('<v>50000</v>', feuilles['Bilan financier'])
        self.assertIn('<v>50000</v>', feuilles['Travaux'])
        self.assertIn('Plants', textes)
        self.assertIn('<v>2860</v>', feuilles['Blocs'])
        for absent in ('Rémunérations', 'Équipe', 'Personnes affectées', 'Matricule'):
            self.assertNotIn(absent, textes)
        self.assertEqual(self.client.get('/api/v1/rapport/?periode=2025-13').status_code, 400)

    def test_apercu_du_classeur(self):
        """L'aperçu montre le contenu des mêmes feuilles que le fichier, déjà mis en forme, avec les premières lignes seulement."""
        self.depense('Gasoil tracteur', date='2025-09-10', montant=7000.5)
        self.creer_travail(date_travail='2025-09-12', quantite=100, prix_unitaire=500)
        donnees = self.get('rapport/apercu/?periode=2025-09')
        self.assertEqual([f['nom'] for f in donnees['feuilles']], ['Rapport du mois', 'Bilan financier', 'Campements', 'Blocs', 'Travaux',
                                                                   'Dépenses', 'Achats particuliers', 'Stock'])
        self.assertEqual(donnees['periode'], 'Septembre 2025')
        self.assertTrue(donnees['indicateurs'][0]['valeurs'])
        depenses = next(f for f in donnees['feuilles'] if f['nom'] == 'Dépenses')['tableaux'][0]
        self.assertIn('Gasoil tracteur', [c for ligne in depenses['lignes'] for c in ligne])
        self.assertIn('10/09/2025', [c for ligne in depenses['lignes'] for c in ligne])
        self.assertEqual(depenses['colonnes'][0], {'titre': 'Date', 'alignement': 'centre'})
        self.assertLessEqual(len(depenses['lignes']), 8)
        self.assertEqual(self.client.get('/api/v1/rapport/apercu/?periode=2025-13').status_code, 400)

    def test_excel_rattache_les_donnees_au_campement_responsable_et_bloc(self):
        self.creer_travail(date_travail=AUJ)
        self.payer(4000)
        self.depense('Gasoil', date=AUJ, montant=2500)
        _, textes, _ = lire_classeur(self.client.get(f'/api/v1/rapport/?periode={AUJ[:7]}').content)
        self.assertIn(self.responsable.nom_complet, textes)
        for titre in ('Responsable', 'Dépenses par rubrique et catégorie', 'Dépenses par campement', 'Situation des campements',
                      'Paiements versés aux responsables', 'Total des charges'):
            self.assertIn(titre, textes)

    def test_classeur_grandes_bases_avec_filtres_et_rapport_en_cellules_fusionnees(self):
        """1er déc. 2026 : une grande base à plat par feuille avec filtres ; le rapport du mois en cellules fusionnées colorées."""
        self.depense('Gasoil tracteur', date=AUJ, montant=7000)
        self.creer_travail(date_travail=AUJ, quantite=100, prix_unitaire=500)
        noms, _, feuilles = lire_classeur(self.client.get(f'/api/v1/rapport/?periode={AUJ[:7]}').content)
        self.assertNotIn('Journal', noms)
        self.assertIn('<mergeCell ', feuilles['Rapport du mois'])
        self.assertNotIn('<autoFilter', feuilles['Rapport du mois'])
        for nom in ('Blocs', 'Travaux', 'Dépenses'):
            self.assertIn('<autoFilter', feuilles[nom], nom)  # une seule base, un filtre
        for nom in ('Campements', 'Bilan financier'):
            self.assertIn('<tablePart ', feuilles[nom], nom)  # deux tableaux : chacun son filtre
        # Blocs : tous les campements dans la même base (une colonne Campement), pas un tableau par campement
        self.assertEqual(feuilles['Blocs'].count('<autoFilter'), 1)

    def test_excel_sans_paiement_annule(self):
        self.creer_travail(date_travail=AUJ)
        self.payer(3000)
        autre = self.payer(2000)
        self.post(f"paiements-campement/{autre['id']}/annuler/", {}, status=200)
        _, _, feuilles = lire_classeur(self.client.get(f"/api/v1/rapport/?periode={AUJ[:7]}").content)
        self.assertIn('<v>3000</v>', feuilles['Campements'])
        self.assertNotIn('<v>2000</v>', feuilles['Campements'])


    def test_le_code_du_bloc_n_est_jamais_affiche(self):
        """Refonte client (B1) : Excel, tableau de bord et API montrent le nom du bloc, jamais son code (BLC-…)."""
        self.creer_travail()
        depense = Depense.objects.get(travail__isnull=False)
        self.assertEqual(self.get(f'depenses/{depense.pk}/')['bloc_nom'], self.bloc['nom'])
        response = self.client.get(f"/api/v1/rapport/?periode={HIER[:7]}&campement_id={self.campement['id']}")
        _, textes, _ = lire_classeur(response.content)
        self.assertNotIn(self.bloc['code'], textes)
        self.assertNotIn('Code bloc', textes)
        self.assertIn(self.bloc['nom'], textes)
        self.assertNotIn(self.bloc['code'], response['Content-Disposition'])

    def test_dates_et_periodes_renseignees_automatiquement(self):
        depense = self.post('depenses/', {'designation': 'Gasoil', 'categorie_id': self.categorie['id'],
                                          'campement_id': self.campement['id'], 'montant_total': 5000})
        travail = self.post('travaux/', {'type_travail_id': self.activite('OUVERTURES'), 'bloc_id': self.bloc['id'],
                                         'unite': 'plantes', 'quantite': 1, 'prix_unitaire': 1})
        self.assertEqual((depense['date'], travail['date_travail']), (AUJ, AUJ))

    # --- Dépenses ---
    def test_validations_depense(self):
        base = {'designation': 'Gasoil', 'categorie_id': self.categorie['id'], 'campement_id': self.campement['id'], 'montant_total': 5000}
        self.assertIn('date', self.post('depenses/', {**base, 'date': jour(1)}, status=400))
        # Campement vide = « Tous les campements » : une seule dépense pour l'ensemble, prévision ou non (27 nov. 2026)
        salaires = self.categorie_depense('Salaires')
        pour_tous = self.post('depenses/', {**base, 'categorie_id': salaires['id'], 'campement_id': None, 'date': HIER})
        self.assertEqual((pour_tous['campement_id'], pour_tous['campement_nom'], pour_tous['rubrique']), (None, 'Tous les campements', 'PLANTATION'))
        commune = self.post('depenses/', {**base, 'campement_id': None, 'date': HIER})
        self.assertEqual((commune['campement_id'], commune['campement_nom'], commune['rubrique']), (None, 'Tous les campements', 'PREVISIONS'))
        # Elle compte dans le total de l'exploitation, pas dans celui d'un campement
        # (le mois de la dépense est demandé : le 1er du mois, « hier » est dans le mois précédent)
        total = self.get(f"tableau-de-bord/?periode={HIER[:7]}")['kpis']['totalDepenses']
        un_campement = self.get(f"tableau-de-bord/?periode={HIER[:7]}&campement_id={self.campement['id']}")['kpis']['totalDepenses']
        self.assertEqual(total - un_campement, 10000.0)
        for systeme in (CategorieDepense.achat_particuliers(), CategorieDepense.salaires()):
            self.assertIn('categorie_id', self.post('depenses/', {**base, 'categorie_id': systeme.pk, 'date': HIER}, status=400))
        self.assertEqual(self.post('depenses/', {**base, 'date': HIER})['campement_id'], self.campement['id'])

    def test_modifier_et_supprimer_une_depense(self):
        depense = self.depense('Gasoil', montant=5000)
        modifiee = self.patch(f"depenses/{depense['id']}/", {'montant_total': 8000, 'statut': 'PAYEE'})
        self.assertEqual((modifiee['montant_total'], modifiee['prix_unitaire'], modifiee['statut'], modifiee['modifiable']),
                         (8000.0, 8000.0, 'PAYEE', True))
        self.delete(f"depenses/{depense['id']}/")

    def test_un_travail_est_une_depense_qui_suit_la_saisie_et_les_paiements(self):
        """17 nov. 2026 : une dépense par travail valide ; À payer, Avance, Payée selon les paiements ; pas de dépense de paiement."""
        travail = self.creer_travail(date_travail=AUJ)  # 10 000
        depense = Depense.objects.get(travail_id=travail['id'])
        detail = self.get(f'depenses/{depense.pk}/')
        self.assertEqual((detail['modifiable'], detail['origine']['type'], detail['categorie'], detail['statut'], detail['montant_total']),
                         (False, 'TRAVAIL', 'Travaux des campements', 'A_PAYER', 10000.0))
        self.assertIn('Travaux', str(self.patch(f'depenses/{depense.pk}/', {'montant_total': 1}, status=400)['detail']))
        self.delete(f'depenses/{depense.pk}/', status=400)
        paiement = self.payer(4000)
        self.assertFalse(Depense.objects.filter(paiement_campement__pk=paiement['id']).exists())
        self.assertEqual(Depense.objects.get(pk=depense.pk).statut, 'AVANCE')
        self.payer(6000)
        self.assertEqual(Depense.objects.get(pk=depense.pk).statut, 'PAYEE')
        self.patch(f"travaux/{travail['id']}/", {'quantite': 12})  # 12 000 : payé 10 000 seulement
        depense.refresh_from_db()
        self.assertEqual((depense.montant_total, depense.quantite, depense.statut), (12000, 12, 'AVANCE'))

    def test_depense_saisie_a_la_main_toujours_payee_sans_choix_du_statut(self):
        depense = self.depense('Gasoil', montant=5000, statut='AVANCE')
        self.assertEqual(depense['statut'], 'PAYEE')
        self.assertEqual(self.patch(f"depenses/{depense['id']}/", {'montant_total': 6000, 'statut': 'AVANCE'})['statut'], 'PAYEE')

    # --- Tri et filtres de période ---
    def test_listes_triees_par_creation_decroissante(self):
        premiere = self.depense('Première saisie', jour(-1))
        seconde = self.depense('Seconde saisie (date plus ancienne)', jour(-20))
        self.assertEqual([d['id'] for d in self.get('depenses/')][:2], [seconde['id'], premiere['id']])
        t1 = self.creer_travail()
        t2 = self.creer_travail(date_travail=jour(-40))
        self.assertEqual([t['id'] for t in self.get('travaux/')][:2], [t2['id'], t1['id']])
        self.assertEqual([b['id'] for b in self.get('blocs/')][:2], [self.bloc2['id'], self.bloc['id']])
        plantation2 = self.post('plantations/', {'nom': 'Sud', 'superficie': 50})
        self.assertEqual([p['id'] for p in self.get('plantations/')][:2], [plantation2['id'], self.plantation['id']])

    def test_activites_gardent_l_ordre_metier(self):
        libelles = [a['libelle'] for a in self.get('types-travaux/')]
        self.assertEqual((libelles[0], libelles[-1]), ('OUVERTURES', 'AUTRE'))

    def test_filtre_de_periode_des_depenses(self):
        self.depense('Septembre', '2025-09-10', 1000)
        self.depense('Début octobre', '2025-10-01', 2000)
        self.depense('Fin octobre', '2025-10-31', 4000)
        noms = lambda url: sorted(d['designation'] for d in self.get(url))  # noqa: E731
        self.assertEqual(noms('depenses/?date_debut=2025-10-01&date_fin=2025-10-31'), ['Début octobre', 'Fin octobre'])
        self.assertEqual(noms('depenses/?date_debut=2025-10-15'), ['Fin octobre'])
        self.assertEqual(noms('depenses/?date_fin=2025-09-30'), ['Septembre'])
        self.assertEqual(noms('depenses/?periode=2025-09'), ['Septembre'])
        total = sum(d['montant_total'] for d in self.get('depenses/?date_debut=2025-10-01&date_fin=2025-10-31'))
        self.assertEqual(total, 6000.0)

    def test_filtre_de_periode_invalide(self):
        self.assertIn('date_debut', self.client.get('/api/v1/depenses/?date_debut=pas-une-date').json())
        reponse = self.client.get('/api/v1/depenses/?date_debut=2025-10-31&date_fin=2025-10-01')
        self.assertEqual(reponse.status_code, 400)
        self.assertIn('date_fin', reponse.json())

    def test_filtre_de_periode_des_travaux_et_paiements(self):
        self.creer_travail(date_travail=jour(-40))
        self.creer_travail(date_travail=AUJ)
        self.payer(1000)
        self.assertEqual(len(self.get(f'travaux/?date_debut={jour(-41)}&date_fin={jour(-39)}')), 1)
        self.assertEqual(len(self.get(f'paiements-campement/?date_debut={AUJ}')), 1)
        self.assertEqual(self.get(f'paiements-campement/?date_fin={jour(-1)}'), [])

    # --- Prévisions : module retiré, données conservées ---
    def test_previsions_retirees_sans_perte_de_donnees(self):
        prevision = Prevision.objects.create(
            campement_id=self.campement['id'], categorie_id=self.categorie['id'], periode_debut='2025-09-01',
            periode_fin='2025-09-30', designation='Budget', montant_prevu=1000)
        self.assertEqual(self.client.get('/api/v1/previsions/').status_code, 404)
        self.assertNotIn('previsionsData', self.get('tableau-de-bord/'))
        self.assertTrue(Prevision.objects.filter(pk=prevision.pk).exists())

    # --- Routes retirées (refonte client) ---
    def test_personnel_equipes_et_remunerations_retires(self):
        for route in ('salaires/', 'paiements-salaire/', 'equipes/', 'fonctions/', 'membres-equipe/', 'affectations/'):
            self.assertEqual(self.client.get(f'/api/v1/{route}').status_code, 404, route)

    # --- Stock ---
    def test_supprimer_un_produit_avec_ses_mouvements_et_un_mouvement(self):
        produit = self.post('produits/', {'nom': 'Engrais', 'unite': 'kg', 'stock_minimum': 5, 'prix_unitaire': 100})
        mvt = {'produit_id': produit['id'], 'campement_id': self.campement['id'], 'date': HIER, 'motif': 'Test'}
        entree = self.post('mouvements-stock/', {**mvt, 'type_mouvement': 'ENTREE', 'quantite': 100})
        self.post('mouvements-stock/', {**mvt, 'type_mouvement': 'SORTIE', 'quantite': 70})
        self.assertEqual(self.get(f"produits/{produit['id']}/")['nb_mouvements'], 2)
        self.delete(f"mouvements-stock/{entree['id']}/")
        self.assertEqual(self.get(f"produits/{produit['id']}/")['stock_calcule'], -70.0)
        self.assertTrue(Journal.objects.filter(details__contains='négatif').exists())
        self.delete(f"produits/{produit['id']}/")
        self.assertEqual(self.get('mouvements-stock/'), [])

    def test_stock_retirer_un_produit_sans_le_supprimer(self):
        produit = self.post('produits/', {'nom': 'Engrais', 'unite': 'kg', 'stock_minimum': 50, 'prix_unitaire': 100})
        self.assertIn(produit['id'], [a['id'] for a in self.get('tableau-de-bord/')['stockAlerts']])
        self.assertFalse(self.patch(f"produits/{produit['id']}/", {'actif': False})['actif'])
        self.assertNotIn(produit['id'], [a['id'] for a in self.get('tableau-de-bord/')['stockAlerts']])

    # --- Remise à zéro et contrôle de cohérence ---
    def test_remise_a_zero_propre_et_coherente(self):
        self.creer_travail(date_travail=AUJ)
        with self.assertRaises(Exception):
            call_command('reinitialiser_base', stdout=StringIO())  # --confirmer obligatoire
        sortie = StringIO()
        call_command('reinitialiser_base', '--confirmer', stdout=sortie)
        self.assertIn('aucune incohérence', sortie.getvalue())
        from apps.achats.models import AchatParticulier
        from apps.core.models import Bloc, Campement, Personne, Plantation
        from apps.exploitation.models import Travail
        from apps.stock.models import MouvementStock, Produit
        systeme = [CategorieDepense.CODE_TRAVAUX, CategorieDepense.CODE_ACHAT_PARTICULIERS]
        compteurs = [Plantation.objects.count(), Campement.objects.count(), Bloc.objects.count(), Travail.objects.count(),
                     PaiementCampement.objects.count(), AchatParticulier.objects.count(), Produit.objects.count(),
                     MouvementStock.objects.count(), Depense.objects.exclude(categorie__code__in=systeme).count()]
        self.assertEqual(compteurs, [3] * 9)
        self.assertEqual(Depense.objects.count(), 9)  # 3 saisies directes + 3 travaux + 3 achats (les paiements n'en sont plus)
        self.assertEqual(Personne.objects.count(), 4)  # 3 responsables sans compte + la personne du compte
        self.login(self.admin.username)  # les comptes sont conservés
        self.assertEqual(self.get('auth/me/')['role'], 'big_boss')

    def test_le_controle_de_coherence_detecte_un_ecart(self):
        self.creer_travail(date_travail=AUJ)
        self.payer(3000)
        call_command('verifier_coherence', stdout=StringIO())
        Depense.objects.filter(travail__isnull=False).update(montant_total=1)
        with self.assertRaises(Exception) as ctx:
            call_command('verifier_coherence', stdout=StringIO())
        self.assertIn('incohérence', str(ctx.exception))
