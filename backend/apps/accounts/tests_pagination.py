"""Listes paginées par le serveur : page, recherche (sans accents), tri, filtres, indicateurs sur toutes les lignes filtrées."""
from apps.core.testing import HIER, ApiTestCase, jour


class PaginationDepensesTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.referentiel()
        self.carburant = self.categorie_depense('Carburant')
        self.engrais = self.categorie_depense('Engrais')  # catégorie proposée d'office (Dépenses plantation ; Carburant est en Prévisions)
        for i in range(30):
            self.post('depenses/', {'designation': f'Dépense {i:02d}' + (' Réparation' if i % 5 == 0 else ''), 'categorie_id': (self.carburant if i % 2 else self.engrais)['id'],
                                    'campement_id': self.campement['id'], 'date': HIER, 'montant_total': 1000 + i})

    def test_pages_et_totaux(self):
        premiere = self.get('depenses/?page=1&page_size=10')
        self.assertEqual((premiere['count'], premiere['page'], premiere['pages'], len(premiere['results'])), (30, 1, 3, 10))
        derniere = self.get('depenses/?page=3&page_size=10')
        self.assertEqual(len(derniere['results']), 10)
        ids = {r['id'] for p in (1, 2, 3) for r in self.get(f'depenses/?page={p}&page_size=10')['results']}
        self.assertEqual(len(ids), 30)  # aucune ligne en double ni oubliée
        # Au-delà de la dernière page : la dernière page
        self.assertEqual(self.get('depenses/?page=99&page_size=10')['page'], 3)
        # Sans `page` : liste complète, comme avant
        self.assertEqual(len(self.get('depenses/')), 30)
        totaux = self.get('depenses/totaux/')
        self.assertEqual((totaux['nombre'], totaux['total'], totaux['payees'], totaux['avances']), (30, 30 * 1000 + sum(range(30)), 30 * 1000 + sum(range(30)), 0))

    def test_recherche_sans_accents_ni_majuscules_et_tous_les_mots(self):
        self.assertEqual(self.get('depenses/?page=1&q=reparation')['count'], 6)           # « Réparation » trouvé sans l'accent
        self.assertEqual(self.get('depenses/?page=1&q=REPARATION 05')['count'], 1)       # tous les mots
        self.assertEqual(self.get('depenses/?page=1&q=carbur')['count'], 15)             # catégorie
        self.assertEqual(self.get('depenses/?page=1&q=introuvable')['count'], 0)
        totaux = self.get('depenses/totaux/?q=reparation')
        self.assertEqual(totaux['nombre'], 6)

    def test_tri_et_filtres(self):
        croissant = [r['montant_total'] for r in self.get('depenses/?page=1&page_size=5&ordering=montant_total')['results']]
        decroissant = [r['montant_total'] for r in self.get('depenses/?page=1&page_size=5&ordering=-montant_total')['results']]
        self.assertEqual(croissant, [1000.0, 1001.0, 1002.0, 1003.0, 1004.0])
        self.assertEqual(decroissant, [1029.0, 1028.0, 1027.0, 1026.0, 1025.0])
        self.assertEqual(self.get('depenses/?page=1&page_size=5&ordering=colonne_inconnue')['count'], 30)  # clé inconnue ignorée
        self.assertEqual(self.get(f"depenses/?page=1&categorie_id={self.carburant['id']}")['count'], 15)
        self.assertEqual(self.get(f"depenses/totaux/?categorie_id={self.carburant['id']}")['nombre'], 15)
        self.assertEqual(self.get(f"depenses/?page=1&campement_id={self.campement['id']}")['count'], 30)
        self.assertEqual(self.get('depenses/?page=1&rubrique=PREVISIONS')['count'], 15)  # Carburant : rubrique Prévisions
        self.assertEqual(self.get(f'depenses/?page=1&date_debut={jour(5)}')['count'], 0)

    def test_parametres_invalides_et_taille_plafonnee(self):
        self.assertEqual(self.client.get('/api/v1/depenses/?page=abc').status_code, 400)
        self.assertEqual(self.client.get('/api/v1/depenses/?page=1&page_size=zzz').status_code, 400)
        self.assertEqual(self.get('depenses/?page=1&page_size=100000')['page_size'], 200)  # plafond
        self.assertEqual(self.client.get('/api/v1/depenses/?q=%27%20OR%201%3D1%3B--').status_code, 200)  # texte inerte, aucune injection


class PaginationAutresListesTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.ids = self.referentiel()

    def test_paiements_de_campement_pagines_recherche_et_tri(self):
        self.creer_travail(quantite=100, prix_unitaire=1000, date_travail=jour(0))  # 100 000 dus
        paiements = [self.post('paiements-campement/', {'campement_id': self.campement['id'], 'montant': m, 'type_paiement': 'ESPECES',
                                                         'reference': f'REF-{m}'}) for m in (3000, 2000, 5000)]
        liste = self.get('paiements-campement/?page=1&page_size=2&ordering=-montant')
        self.assertEqual((liste['count'], [r['montant'] for r in liste['results']]), (3, [5000.0, 3000.0]))
        self.assertEqual(self.get(f"paiements-campement/?page=1&q={paiements[1]['numero']}")['count'], 1)
        self.assertEqual(self.get('paiements-campement/?page=1&q=REF-5000')['count'], 1)

    def test_achats_statuts_et_totaux(self):
        base = {'particulier_nom': 'Koné', 'designation': 'Bois', 'unite_poids': 'kg', 'date_achat': HIER, 'campement_id': self.campement['id']}
        self.post('achats-particuliers/', {**base, 'poids': 10, 'prix_unitaire': 100, 'montant_verse': 1000})           # payé
        self.post('achats-particuliers/', {**base, 'particulier_nom': 'Yao', 'poids': 20, 'prix_unitaire': 100, 'montant_verse': 500})  # partiel
        self.post('achats-particuliers/', {**base, 'particulier_nom': 'Brou', 'poids': 30, 'prix_unitaire': 100})        # non payé
        for statut in ('PAYEE', 'PARTIELLE', 'NON_PAYEE'):
            self.assertEqual(self.get(f'achats-particuliers/?page=1&statut={statut}')['count'], 1, statut)
        totaux = self.get('achats-particuliers/totaux/')
        self.assertEqual((totaux['nombre'], totaux['total'], totaux['reste'], totaux['kg'], totaux['vendeurs']), (3, 6000.0, 4500.0, 60.0, 3))
        self.assertEqual(self.get('achats-particuliers/?page=1&q=kone')['count'], 1)  # « Koné » sans accent
        self.assertEqual(self.get('achats-particuliers/totaux/?statut=NON_PAYEE')['total'], 3000.0)

    def test_personnes_recherche_et_pas_de_doublon(self):
        self.post('personnes/', {'nom': 'Zadi', 'prenom': 'Paul', 'telephone': '07 55 55 55 55'})
        tous = self.get('personnes/?page=1&page_size=50')
        self.assertEqual(tous['count'], 3)  # 2 personnes des comptes + Zadi (responsable sans compte)
        self.assertEqual(len({r['id'] for r in tous['results']}), 3)
        self.assertEqual(self.get('personnes/?page=1&q=zadi')['count'], 1)
        self.assertEqual([r['nom'] for r in self.get('personnes/?page=1&ordering=-nom&page_size=1')['results']], ['Zadi'])

    def test_mouvements_de_stock_totaux_et_recherche(self):
        produit = self.post('produits/', {'nom': 'Engrais', 'unite': 'kg', 'stock_minimum': 0, 'prix_unitaire': 1})
        mvt = {'produit_id': produit['id'], 'campement_id': self.campement['id'], 'date': HIER, 'motif': 'Réception'}
        self.post('mouvements-stock/', {**mvt, 'type_mouvement': 'ENTREE', 'quantite': 100})
        self.post('mouvements-stock/', {**mvt, 'type_mouvement': 'SORTIE', 'quantite': 10, 'motif': 'Épandage'})
        self.post('mouvements-stock/', {**mvt, 'type_mouvement': 'AJUSTEMENT', 'quantite': -5, 'motif': 'Inventaire'})
        totaux = self.get('mouvements-stock/totaux/')
        self.assertEqual((totaux['nombre'], totaux['entrees'], totaux['sorties'], totaux['ajustements']), (3, 1, 1, 1))
        self.assertEqual(self.get('mouvements-stock/?page=1&q=epandage')['count'], 1)
        self.assertEqual(self.get('mouvements-stock/?page=1&type_mouvement=ENTREE')['count'], 1)

    def test_travaux_pages_recherche_et_tri(self):
        for i in range(12):
            self.creer_travail(quantite=i + 1, prix_unitaire=100)
        page = self.get('travaux/?page=2&page_size=5&ordering=-montant_total')
        self.assertEqual((page['count'], page['pages'], len(page['results'])), (12, 3, 5))
        montants = [r['montant_total'] for r in self.get('travaux/?page=1&page_size=12&ordering=-montant_total')['results']]
        self.assertEqual(montants, sorted(montants, reverse=True))
        self.assertEqual(self.get('travaux/?page=1&q=ouvertures')['count'], 12)
        self.assertEqual(self.get('travaux/?page=1&q=A1')['count'], 12)  # code du bloc (recherche sur le nom du bloc)

    def test_journal_pagine_et_recherche(self):
        self.post('plantations/', {'nom': 'Plantation Journal Essai', 'superficie': 1})
        page = self.get('journal/?page=1&page_size=5')
        self.assertEqual(len(page['results']), 5)
        self.assertGreater(page['count'], 5)
        self.assertGreaterEqual(self.get('journal/?page=1&q=journal essai')['count'], 1)
        self.assertEqual(self.get('journal/?page=1&page_size=3&ordering=-timestamp')['results'][0]['id'], self.get('journal/')[0]['id'])
