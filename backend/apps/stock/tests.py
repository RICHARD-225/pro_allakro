"""Stock : tenu par campement (21 nov. 2026), calculé à partir des mouvements, sorties bornées, modification et suppression."""
from apps.core.testing import HIER, ApiTestCase


class StockTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.referentiel()

    def test_stock_calcule_et_sortie_bornee(self):
        produit = self.post('produits/', {'nom': 'Herbicide', 'unite': 'L', 'stock_minimum': 50, 'prix_unitaire': 100})
        self.assertNotIn('code', produit)  # le code n'est plus affiché (21 nov. 2026)
        mvt = {'produit_id': produit['id'], 'campement_id': self.campement['id'], 'date': HIER, 'motif': 'Test'}
        entree = self.post('mouvements-stock/', {**mvt, 'type_mouvement': 'ENTREE', 'quantite': 100})
        self.post('mouvements-stock/', {**mvt, 'type_mouvement': 'SORTIE', 'quantite': 70})
        errors = self.post('mouvements-stock/', {**mvt, 'type_mouvement': 'SORTIE', 'quantite': 31}, status=400)
        self.assertIn('Stock insuffisant', errors['quantite'][0])
        produit = self.get(f"produits/{produit['id']}/")
        self.assertEqual((produit['stock_calcule'], produit['status']), (30.0, 'low'))
        # Supprimer l'entrée est permis après confirmation (voir AnnulationEtRepartitionTests pour le détail)
        self.delete(f"mouvements-stock/{entree['id']}/")

    def test_un_produit_se_cree_sans_campement(self):
        """21 nov. 2026 : un produit n'a pas besoin de campement ; son stock entre ensuite par des mouvements « Entrée »."""
        base = {'nom': 'Engrais NPK', 'unite': 'sac', 'stock_minimum': 10, 'prix_unitaire': 500}
        produit = self.post('produits/', base)
        self.assertEqual((produit['stock_calcule'], produit['stocks']), (0.0, []))
        self.assertEqual([m for m in self.get('mouvements-stock/') if m['produit_id'] == produit['id']], [])
        # Une sortie sans stock est refusée ; l'entrée dans un campement approvisionne ce campement
        mvt = {'produit_id': produit['id'], 'campement_id': self.campement['id'], 'date': HIER, 'motif': 'Épandage'}
        self.assertIn('Stock insuffisant', self.post('mouvements-stock/', {**mvt, 'type_mouvement': 'SORTIE', 'quantite': 1}, status=400)['quantite'][0])
        self.post('mouvements-stock/', {**mvt, 'type_mouvement': 'ENTREE', 'quantite': 40, 'motif': 'Réception'})
        self.assertEqual(self.get(f"produits/{produit['id']}/")['stock_calcule'], 40.0)
        self.assertIn('Stock insuffisant', self.post('mouvements-stock/', {**mvt, 'type_mouvement': 'SORTIE', 'quantite': 41}, status=400)['quantite'][0])
        self.post('mouvements-stock/', {**mvt, 'type_mouvement': 'SORTIE', 'quantite': 15})
        self.assertEqual(self.get(f"produits/{produit['id']}/")['stock_calcule'], 25.0)

    def test_stock_par_campement(self):
        """Le stock d'un produit se tient par campement : une sortie est bornée par le stock du campement, pas par le total."""
        autre = self.post('campements/', {'nom': 'Camp B', 'plantation_id': self.plantation['id'], 'responsable_id': self.responsable.pk})
        produit = self.post('produits/', {'nom': 'Gasoil', 'unite': 'L', 'stock_minimum': 20, 'prix_unitaire': 800})
        mvt = {'produit_id': produit['id'], 'date': HIER, 'motif': 'Test'}
        self.post('mouvements-stock/', {**mvt, 'campement_id': self.campement['id'], 'type_mouvement': 'ENTREE', 'quantite': 100})
        self.post('mouvements-stock/', {**mvt, 'campement_id': autre['id'], 'type_mouvement': 'ENTREE', 'quantite': 10})
        refus = self.post('mouvements-stock/', {**mvt, 'campement_id': autre['id'], 'type_mouvement': 'SORTIE', 'quantite': 11}, status=400)
        self.assertIn('Stock insuffisant à Camp B : 10 L', refus['quantite'][0])
        self.post('mouvements-stock/', {**mvt, 'campement_id': self.campement['id'], 'type_mouvement': 'SORTIE', 'quantite': 90})
        total = self.get(f"produits/{produit['id']}/")
        self.assertEqual(total['stock_calcule'], 20.0)
        self.assertEqual({s['campement_nom']: s['stock'] for s in total['stocks']}, {'Camp A': 10.0, 'Camp B': 10.0})
        self.assertEqual(total['status'], 'low')  # chaque campement est sous le seuil de 20 L
        filtre = [p for p in self.get(f"produits/?campement_id={autre['id']}") if p['id'] == produit['id']][0]
        self.assertEqual((filtre['stock_calcule'], filtre['valeur_stock'], filtre['status']), (10.0, 8000.0, 'low'))
        # Tableau de bord : une alerte par campement sous le seuil
        alertes = self.get('tableau-de-bord/')['stockAlerts']
        self.assertEqual(sorted(a['campement_nom'] for a in alertes if a['id'] == produit['id']), ['Camp A', 'Camp B'])
        # Un mouvement sans campement est refusé
        self.assertIn('campement_id', self.post('mouvements-stock/', {**mvt, 'type_mouvement': 'ENTREE', 'quantite': 1}, status=400))

    def test_modifier_et_supprimer_un_produit(self):
        produit = self.post('produits/', {'nom': 'Fongicide', 'unite': 'L', 'stock_minimum': 5, 'prix_unitaire': 100})
        self.assertEqual(self.patch(f"produits/{produit['id']}/", {'prix_unitaire': 150})['valeur_stock'], 0.0)
        self.delete(f"produits/{produit['id']}/")
