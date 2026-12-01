"""
Demande du 16 nov. 2026 : saisie simple (activité et catégorie tapées sans les créer avant, unités plants, kg, ha, jours,
m², litre) et rapport du mois sur le modèle de la feuille du client.
"""
from apps.core.testing import AUJOURDHUI, ApiTestCase
from apps.exploitation.models import Travail, TypeTravail
from apps.finances.models import CategorieDepense

JOUR = AUJOURDHUI.isoformat()
MOIS = JOUR[:7]


class SaisieLibreTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.referentiel()  # Camp A ; A1 : 20 ha, 2 860 plants ; A2 : 20 ha, 2 000 plants

    def saisir(self, activite, quantite, unite='plantes', prix=10, status=201, bloc=None):
        return self.post('travaux/saisie-groupee/', {
            'campement_id': self.campement['id'], 'activite': activite, 'date_travail': JOUR, 'unite': unite,
            'prix_unitaire': prix, 'lignes': [{'bloc_id': (bloc or self.bloc)['id'], 'quantite': quantite}]}, status=status)

    def test_une_activite_tapee_est_creee_une_seule_fois(self):
        self.saisir('  élagage  manuel ', 3, unite='jours', prix=2500)
        activite = TypeTravail.objects.get(libelle='ÉLAGAGE MANUEL')
        self.assertEqual((activite.actif, activite.unite_par_defaut), (True, 'jours'))
        self.saisir('Élagage manuel', 2, unite='jours', prix=2500)  # même nom, autre écriture : reprise
        self.assertEqual(TypeTravail.objects.filter(libelle__iexact='élagage manuel').count(), 1)
        self.assertEqual(Travail.objects.filter(type_travail=activite).count(), 2)

    def test_une_activite_existante_se_tape_aussi(self):
        self.saisir('rabatage', 100)
        self.assertEqual(Travail.objects.get().type_travail.libelle, 'RABATAGE')

    def test_une_saisie_refusee_ne_cree_pas_l_activite(self):
        refus = self.saisir('TROUAISON', 99999, status=400)  # plafond des plants dépassé
        self.assertIn('Plants dépassés', str(refus))
        self.assertFalse(TypeTravail.objects.filter(libelle='TROUAISON').exists())
        self.assertIn("Saisissez l'activité", str(self.saisir('   ', 5, status=400)))
        self.assertIn('nom de l', str(self.saisir('AUTRE', 5, status=400)))

    def test_les_unites_sans_plafond_ne_sont_pas_limitees(self):
        for unite in ('kg', 'jours', 'm²', 'litre'):
            self.saisir(f'ESSAI {unite}', 1_000_000, unite=unite, prix=1)
        self.assertIn('unité de la liste', str(self.saisir('ESSAI', 1, unite='tonne', status=400)))
        # Une activité a une seule unité : celle de sa dernière saisie (18 nov. 2026)
        self.saisir('MIXTE', 5, unite='kg')
        self.saisir('MIXTE', 10, unite='plantes')
        self.assertEqual(TypeTravail.objects.get(libelle='MIXTE').unite_par_defaut, 'plantes')

    def test_disponibilites_avec_une_activite_tapee_ou_absente(self):
        base = f"travaux/disponibilites/?campement_id={self.campement['id']}&date={JOUR}"
        neuve = self.get(f"{base}&unite=kg&activite=NOUVELLE")
        self.assertEqual((neuve['activite_id'], neuve['plafonnee'], neuve['blocs'][0]['capacite'], neuve['dernier_prix']),
                         (None, False, None, None))
        self.saisir('RABATAGE', 1000, prix=20)
        connue = self.get(f"{base}&unite=plantes&activite=Rabatage")
        a1 = next(b for b in connue['blocs'] if b['nom'] == 'A1')
        self.assertEqual((a1['deja'], a1['reste'], connue['dernier_prix']), (1000.0, 1860.0, 20.0))
        self.assertEqual(len(self.get(f"{base}&unite=plantes")['blocs']), 2)  # activité pas encore choisie

    def test_categorie_tapee_et_designations_proposees(self):
        donnees = {'designation': 'Gasoil tracteur', 'categorie_libelle': 'carburant', 'campement_id': self.campement['id'],
                   'date': JOUR, 'quantite': 40, 'unite': 'litre', 'prix_unitaire': 650}
        depense = self.post('depenses/', donnees)
        self.assertEqual((depense['categorie'], depense['montant_total']), ('Carburant', 26000.0))
        self.post('depenses/', {**donnees, 'categorie_libelle': 'CARBURANT', 'quantite': 10})
        self.assertEqual(CategorieDepense.objects.filter(libelle__iexact='carburant').count(), 1)
        self.assertEqual(self.get('depenses/designations/')[0],
                         {'designation': 'Gasoil tracteur', 'categorie': 'Carburant', 'unite': 'litre', 'prix_unitaire': 650.0})
        refus = self.post('depenses/', {**donnees, 'categorie_libelle': ''}, status=400)
        self.assertIn('Saisissez la catégorie', str(refus))
        refus = self.post('depenses/', {**donnees, 'categorie_libelle': CategorieDepense.LIBELLE_TRAVAUX}, status=400)
        self.assertIn('Catégorie automatique', str(refus))


class RapportMoisTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.referentiel()
        saisie = {'campement_id': self.campement['id'], 'date_travail': JOUR, 'unite': 'plantes'}
        # Deux saisies, payées en totalité à l'enregistrement (20 000 puis 15 000)
        self.post('travaux/saisie-groupee/', {**saisie, 'activite': 'RABATAGE', 'prix_unitaire': 20,
                                               'lignes': [{'bloc_id': self.bloc['id'], 'quantite': 1000}]})
        self.post('travaux/saisie-groupee/', {**saisie, 'activite': 'RABATAGE', 'prix_unitaire': 30,
                                               'lignes': [{'bloc_id': self.bloc2['id'], 'quantite': 500}]})
        self.post('depenses/', {'designation': 'Gasoil tracteur', 'categorie_libelle': 'Carburant', 'campement_id': self.campement['id'],
                                'date': JOUR, 'quantite': 40, 'unite': 'litre', 'prix_unitaire': 650})

    def test_rubriques_couts_total_et_situation(self):
        CategorieDepense.objects.filter(libelle='Carburant').update(rubrique='PREVISIONS')
        r = self.get(f'rapport-mois/?periode={MOIS}&lieu=Daoukro&signataire=KADIO&date_signature={JOUR}')
        self.assertEqual([(x['nom'], [g['nom'] for g in x['groupes']]) for x in r['rubriques']],
                         [('Dépenses plantation', ['Travaux des campements']), ('Prévisions', ['Carburant'])])
        rabatage = r['rubriques'][0]['groupes'][0]['lignes'][0]
        self.assertEqual((rabatage['designation'], rabatage['nombre'], rabatage['unite_libelle'], rabatage['cout_total'],
                          rabatage['cout_moyen'], rabatage['cout_unitaire']), ('RABATAGE', 1500.0, 'plants', 35000.0, True, 23.33))
        gasoil = r['rubriques'][1]['groupes'][0]['lignes'][0]
        self.assertEqual((gasoil['cout_unitaire'], gasoil['nombre'], gasoil['par_unite'], gasoil['cout_total']), (650.0, 40.0, 'litre', 26000.0))
        # Même total que les dépenses du mois (les travaux en font partie, les paiements ne s'y ajoutent pas)
        self.assertEqual(r['total'], 61000.0)
        self.assertEqual(r['total'], self.get(f'tableau-de-bord/?periode={MOIS}')['kpis']['totalDepenses'])
        self.assertEqual((r['lieu'], r['signataire'], r['date_signature']), ('Daoukro', 'KADIO', JOUR))
        camp = r['campements'][0]
        self.assertEqual((camp['du_mois'], camp['paye_mois'], camp['reste']), (35000.0, 35000.0, 0.0))
        self.assertIn(MOIS, r['periodes'])

    def test_lieu_et_signataire_enregistres_sur_le_serveur(self):
        """21 nov. 2026 : « Fait à » et signataire se règlent une fois (Paramètres) et valent sur tous les postes."""
        self.assertEqual(self.get('reglages-rapports/'), {'lieu': '', 'signataire': ''})
        # Sans réglage : pas de lieu, le nom du compte signe
        vide = self.get(f'rapport-mois/?periode={MOIS}')
        self.assertEqual(vide['lieu'], '')
        self.assertTrue(vide['signataire'])
        enregistre = self.patch('reglages-rapports/', {'lieu': '  Daoukro ', 'signataire': 'KADIO   Jean'})
        self.assertEqual(enregistre, {'lieu': 'Daoukro', 'signataire': 'KADIO Jean'})
        self.assertEqual(self.get('reglages-rapports/'), enregistre)
        rapport = self.get(f'rapport-mois/?periode={MOIS}')
        self.assertEqual((rapport['lieu'], rapport['signataire']), ('Daoukro', 'KADIO Jean'))
        # Un paramètre d'adresse prime pour un tirage particulier ; un réglage partiel ne touche pas l'autre
        self.assertEqual(self.get(f'rapport-mois/?periode={MOIS}&lieu=Abidjan')['lieu'], 'Abidjan')
        self.assertEqual(self.patch('reglages-rapports/', {'lieu': ''}), {'lieu': '', 'signataire': 'KADIO Jean'})
        self.assertEqual(self.client.get(f'/api/v1/rapport-mois/pdf/?periode={MOIS}').status_code, 200)
        # Trop long : refusé
        refus = self.client.patch('/api/v1/reglages-rapports/', {'lieu': 'x' * 81}, content_type='application/json')
        self.assertEqual(refus.status_code, 400)

    def test_le_rapport_ne_montre_que_le_mois_sans_cumul(self):
        """27 nov. 2026 : plus de cumul par catégorie ni par activité ; le tableau ne montre que les lignes du mois."""
        if AUJOURDHUI.month == 1:
            self.skipTest("Pas de mois antérieur dans l'année en janvier")
        avant = AUJOURDHUI.replace(month=1, day=15).isoformat()
        saisie = {'campement_id': self.campement['id'], 'date_travail': avant, 'unite': 'plantes', 'prix_unitaire': 10,
                  'lignes': [{'bloc_id': self.bloc['id'], 'quantite': 100}]}
        self.post('travaux/saisie-groupee/', {**saisie, 'activite': 'RABATAGE'})   # 1 000 en janvier
        self.post('travaux/saisie-groupee/', {**saisie, 'activite': 'PLANTING'})   # 1 000 en janvier, rien ce mois-ci
        self.post('depenses/', {'designation': 'Gasoil janvier', 'categorie_libelle': 'Carburant', 'campement_id': self.campement['id'],
                                'date': avant, 'quantite': 10, 'unite': 'litre', 'prix_unitaire': 500})  # 5 000
        r = self.get(f'rapport-mois/?periode={MOIS}')
        # Seulement les lignes du mois (PLANTING et le gasoil de janvier n'y sont pas) ; Cumul = total du tableau
        groupes = {g['nom']: g for x in r['rubriques'] for g in x['groupes']}
        travaux = groupes['Travaux des campements']
        self.assertEqual([l['designation'] for l in travaux['lignes']], ['RABATAGE'])
        self.assertEqual((travaux['total'], groupes['Carburant']['total'], r['total']), (35000.0, 26000.0, 61000.0))
        for cle in ('cumul', 'cumul_depuis', 'cumuls_activites', 'cumuls_categories'):
            self.assertNotIn(cle, r)
        # PDF et Excel se construisent sans ces cumuls
        pdf = self.client.get(f'/api/v1/rapport-mois/pdf/?periode={MOIS}')
        self.assertEqual(pdf.status_code, 200)
        self.assertEqual(self.client.get(f'/api/v1/rapport/?periode={MOIS}').status_code, 200)

    def test_rubriques_rangees_comme_la_feuille_du_client(self):
        """1er déc. 2026 : Dépenses plantation = Travaux, Salaires, Achats aux particuliers puis les autres catégories ;
        Prévisions = Carburant, Loyer, Communication, Équipement."""
        campement = self.campement['id']
        depense = lambda designation, categorie, quantite, prix: self.post('depenses/', {  # noqa: E731
            'designation': designation, 'categorie_libelle': categorie, 'campement_id': campement, 'date': JOUR,
            'quantite': quantite, 'unite': 'jours', 'prix_unitaire': prix})
        depense("Salaire chef d'équipe", 'Salaires', 5, 45000)
        depense('Salaire saigneur', 'Salaires', 1, 60000)
        depense('Loyer du bureau', 'Loyer', 1, 235000)
        depense('Ordinateur du bureau', 'Équipement', 1, 10000)
        depense('Engrais NPK', 'Engrais', 2, 5000)
        depense('Réparation du pont', 'Entretien et réparations', 1, 8000)
        r = self.get(f'rapport-mois/?periode={MOIS}')
        rubriques = {x['nom']: x for x in r['rubriques']}
        # Deux rubriques ; les travaux, les salaires et les achats ouvrent Dépenses plantation, chacun dans sa catégorie
        self.assertEqual([x['nom'] for x in r['rubriques']], ['Dépenses plantation', 'Prévisions'])
        self.assertEqual([g['nom'] for g in rubriques['Dépenses plantation']['groupes']],
                         ['Travaux des campements', 'Salaires', 'Engrais', 'Entretien et réparations'])
        self.assertEqual([g['nom'] for g in rubriques['Prévisions']['groupes']], ['Carburant', 'Loyer', 'Équipement'])
        salaires = rubriques['Dépenses plantation']['groupes'][1]
        self.assertEqual([(l['designation'], l['cout_unitaire'], l['nombre'], l['cout_total']) for l in salaires['lignes']],
                         [("Salaire chef d'équipe", 45000.0, 5.0, 225000.0), ('Salaire saigneur', 60000.0, 1.0, 60000.0)])
        # Un total pour toute la rubrique Dépenses plantation, un total par catégorie dans Prévisions
        self.assertEqual((rubriques['Dépenses plantation']['total_par_groupe'], rubriques['Prévisions']['total_par_groupe']), (False, True))
        self.assertEqual(rubriques['Dépenses plantation']['total'], 35000.0 + 225000.0 + 60000.0 + 10000.0 + 8000.0)
        self.assertEqual([g['total'] for g in rubriques['Prévisions']['groupes']], [26000.0, 235000.0, 10000.0])
        self.assertEqual(r['total'], sum(x['total'] for x in r['rubriques']))

    def test_les_achats_aux_particuliers_se_cumulent_en_une_ligne(self):
        """1er déc. 2026 : l'achat à des particuliers ne détaille pas chaque vendeur, il fait le cumul de tous les achats."""
        for vendeur, produit, poids, prix in (('Koffi', 'Régimes', 100, 75), ('Awa', 'Cabosses', 40, 100)):
            self.post('achats-particuliers/', {'particulier_nom': vendeur, 'designation': produit, 'poids': poids, 'unite_poids': 'kg',
                                               'prix_unitaire': prix, 'date_achat': JOUR, 'campement_id': self.campement['id'],
                                               'montant_verse': poids * prix})
        r = self.get(f'rapport-mois/?periode={MOIS}')
        achats = [g for x in r['rubriques'] for g in x['groupes'] if g['nom'] == 'Achat de produits particuliers']
        self.assertEqual(len(achats), 1)
        self.assertEqual([(l['designation'], l['cout_total']) for l in achats[0]['lignes']], [('Achats aux particuliers', 11500.0)])

    def test_filtre_campement_pdf_et_feuille_excel(self):
        autre = self.post('campements/', {'nom': 'Camp B', 'plantation_id': self.plantation['id'], 'responsable_id': self.responsable.pk})
        self.assertEqual(self.get(f"rapport-mois/?periode={MOIS}&campement_id={autre['id']}")['total'], 0.0)
        pdf = self.client.get(f'/api/v1/rapport-mois/pdf/?periode={MOIS}&lieu=Daoukro&signataire=KADIO')
        self.assertEqual((pdf.status_code, pdf['Content-Type'], pdf.content[:4]), (200, 'application/pdf', b'%PDF'))
        self.assertEqual(self.client.get('/api/v1/rapport-mois/?periode=2026-13').status_code, 400)
        import io
        import zipfile
        excel = self.client.get(f'/api/v1/rapport/?periode={MOIS}')
        classeur = zipfile.ZipFile(io.BytesIO(excel.content))
        self.assertIn('Rapport du mois', classeur.read('xl/workbook.xml').decode())
