"""Paiements par campement et état mensuel (refonte client, phase 3) : dû = saisies d'activité du campement,
paiements totaux ou partiels au responsable (dépense et reçu), reste reporté de mois en mois, Excel."""
from datetime import date, timedelta

from apps.core.testing import AUJOURDHUI, ApiTestCase, jour, lire_classeur
from apps.core.models import Campement
from apps.finances.models import Depense, PaiementCampement

AUJ = AUJOURDHUI.isoformat()
MOIS = AUJ[:7]
NBSP = ' '


class OutilsCampements(ApiTestCase):
    """Référentiel et raccourcis communs (aucun test ici)."""

    def setUp(self):
        super().setUp()
        self.referentiel()  # Camp A (responsable : Test Resp) ; A1 : 20 ha, 2 860 plants ; A2 : 20 ha, 2 000 plants

    def saisir(self, activite, lignes, prix, unite='plantes', date=AUJ):
        """Travaux encore dus au campement (API travaux/, sans paiement à la saisie) : pour tester les paiements du Bilan."""
        return {'travaux': [self.post('travaux/', {
            'type_travail_id': self.activite(activite), 'bloc_id': b['id'], 'date_travail': date, 'unite': unite,
            'quantite': q, 'prix_unitaire': prix}) for b, q in lignes]}

    def payer(self, montant, status=201, **valeurs):
        return self.post('paiements-campement/', {'campement_id': self.campement['id'], 'montant': montant,
                                                  'type_paiement': 'ESPECES', **valeurs}, status=status)

    def etat(self, periode=MOIS):
        return self.get(f"etat-campements/?periode={periode}&campement_id={self.campement['id']}")['campements'][0]

    def feuille_du_client(self):
        self.saisir('RABATAGE', [(self.bloc, 2860), (self.bloc2, 2000)], 20)   # 57 200 + 40 000
        self.saisir('OUVERTURES', [(self.bloc, 2860)], 15)                      # 42 900


class PaiementsCampementTests(OutilsCampements):
    def test_etat_du_mois_d_un_campement(self):
        self.feuille_du_client()
        etat = self.etat()
        self.assertEqual((etat['nom'], etat['responsable_nom']), ('Camp A', 'Test Resp'))
        self.assertEqual((etat['du_mois'], etat['paye_mois'], etat['reste_precedent'], etat['reste']), (140100.0, 0.0, 0.0, 140100.0))
        lignes = [(l['bloc_nom'], l['activite'], l['quantite'], l['unite'], l['prix_unitaire'], l['montant']) for l in etat['lignes']]
        self.assertEqual(lignes, [('A1', 'OUVERTURES', 2860.0, 'plantes', [15.0], 42900.0), ('A1', 'RABATAGE', 2860.0, 'plantes', [20.0], 57200.0),
                                  ('A2', 'RABATAGE', 2000.0, 'plantes', [20.0], 40000.0)])
        self.assertEqual(etat['lignes'][0]['superficie'], 20.0)
        self.assertEqual(etat['lignes'][0]['nombre_plantes'], 2860)
        self.assertEqual({a['activite']: a['montant'] for a in etat['par_activite']}, {'RABATAGE': 97200.0, 'OUVERTURES': 42900.0})

    def test_apercu_des_campements_et_fiche_avec_mois_passes(self):
        """21 nov. 2026 : la liste des campements donne l'essentiel et la situation du mois ; la fiche ajoute le résumé des mois passés."""
        mois_passe = (date.today().replace(day=1) - timedelta(days=1)).replace(day=10).isoformat()
        self.feuille_du_client()                                                   # 140 100 dus ce mois-ci, rien de payé
        self.payer(40000)
        self.saisir('RABATAGE', [(self.bloc, 100)], 20, date=mois_passe)           # 2 000 le mois dernier
        autre = self.post('campements/', {'nom': 'Camp B', 'plantation_id': self.plantation['id'], 'responsable_id': self.responsable.pk})
        for d, q in ((AUJ, 10), (mois_passe, 5)):
            self.post('depenses/', {'designation': 'Gasoil', 'categorie_libelle': 'Carburant', 'campement_id': self.campement['id'],
                                    'date': d, 'quantite': q, 'unite': 'litre', 'prix_unitaire': 700})
        liste = self.get('campements-apercu/')
        self.assertEqual(liste['periode'], MOIS)
        lignes = {c['nom']: c for c in liste['campements']}
        a = lignes['Camp A']
        self.assertEqual((a['plantation_nom'], a['responsable_nom'], a['nb_blocs'], a['superficie'], a['nombre_plantes']),
                         ('Nord', 'Test Resp', 2, 40.0, 4860))
        self.assertEqual((a['du_mois'], a['paye_mois'], a['reste'], a['nb_travaux_mois']), (140100.0, 40000.0, 102100.0, 3))
        self.assertEqual(a['depenses_mois'], 140100.0 + 7000.0)
        self.assertEqual((lignes['Camp B']['id'], lignes['Camp B']['nb_blocs'], lignes['Camp B']['du_mois'], lignes['Camp B']['reste']),
                         (autre['id'], 0, 0.0, 0.0))
        fiche = self.get(f"campements-apercu/{self.campement['id']}/")
        self.assertEqual(fiche['campement']['reste'], 102100.0)
        self.assertEqual({x['activite']: x['montant'] for x in fiche['par_activite']}, {'RABATAGE': 97200.0, 'OUVERTURES': 42900.0})
        passe = fiche['mois_passes'][0]
        self.assertEqual((passe['periode'], passe['depenses'], passe['travaux'], passe['autres'], passe['nb_travaux']),
                         (mois_passe[:7], 2000.0 + 3500.0, 2000.0, 3500.0, 1))
        self.assertEqual(fiche['depenses_annee'], 140100.0 + 7000.0 + 5500.0 if mois_passe[:4] == AUJ[:4] else 147100.0)
        self.assertEqual(self.client.get('/api/v1/campements-apercu/999999/').status_code, 404)
        # La situation de chaque bloc, pour sa ligne : montant du mois, nombre de saisies, activités, dernière saisie
        blocs = self.get(f"blocs-apercu/?campement_id={self.campement['id']}")
        self.assertEqual(blocs['periode'], MOIS)
        self.assertEqual(len(blocs['blocs']), 2)
        self.assertEqual(sum(b['travaux_mois'] for b in blocs['blocs']), 140100.0)
        self.assertEqual(sum(b['nb_travaux_mois'] for b in blocs['blocs']), 3)
        self.assertEqual(sum(b['travaux_total'] for b in blocs['blocs']), 142100.0)  # + les 2 000 du mois dernier
        travaille = max(blocs['blocs'], key=lambda b: b['travaux_mois'])
        self.assertTrue(set(travaille['activites_mois']) <= {'RABATAGE', 'OUVERTURES'} and travaille['activites_mois'])
        self.assertEqual(travaille['derniere_saisie'], AUJ)
        self.assertEqual(self.get(f"blocs-apercu/?campement_id={autre['id']}")['blocs'], [])
        self.assertEqual(len(self.get('blocs-apercu/')['blocs']), 2)
        self.assertEqual(self.client.get('/api/v1/blocs-apercu/?campement_id=x').status_code, 400)

    def test_paiement_partiel_puis_solde_avec_recu(self):
        self.feuille_du_client()
        premier = self.payer(100000, reference='Caisse 1')
        self.assertEqual((premier['numero'], premier['beneficiaire_nom'], premier['date']), ('PCP-00001', 'Test Resp', AUJ))
        # Le paiement n'est pas une dépense : il règle les travaux (dépenses « Travaux des campements »)
        self.assertFalse(Depense.objects.filter(paiement_campement__pk=premier['id']).exists())
        self.assertEqual(sum(d.montant_total for d in Depense.objects.filter(campement_id=self.campement['id'])), 140100)
        etat = self.etat()
        self.assertEqual((etat['paye_mois'], etat['reste']), (100000.0, 40100.0))
        refus = self.payer(50000, status=400)
        self.assertIn(f'dépasse le reste à payer du campement (40{NBSP}100{NBSP}FCFA)', str(refus['montant']))
        self.payer(40100)
        self.assertEqual(self.etat()['reste'], 0.0)
        self.payer(1, status=400)  # plus rien à payer
        recu = self.client.get(f"/api/v1/paiements-campement/{premier['id']}/recu/")
        self.assertEqual((recu.status_code, recu['Content-Type']), (200, 'application/pdf'))
        self.assertTrue(recu.content.startswith(b'%PDF'))

    def test_date_du_paiement_dans_le_mois_jamais_dans_le_futur(self):
        self.feuille_du_client()
        self.assertIn('date', self.payer(1000, date=jour(1), status=400))
        self.assertIn('date', self.payer(1000, date=jour(-40), status=400))
        self.assertIn('montant', self.payer(0, status=400))
        self.assertEqual(self.payer(1000, date=AUJ)['date'], AUJ)

    def test_annuler_puis_reactiver_un_paiement(self):
        self.feuille_du_client()
        paiement = self.payer(140100)
        annule = self.post(f"paiements-campement/{paiement['id']}/annuler/", {'motif': 'Erreur'}, status=200)
        self.assertTrue(annule['annule'])
        self.assertEqual(set(Depense.objects.values_list('statut', flat=True)), {'A_PAYER'})
        self.assertEqual(self.etat()['reste'], 140100.0)
        self.post(f"paiements-campement/{paiement['id']}/annuler/", {}, status=400)  # déjà annulé
        self.post(f"paiements-campement/{paiement['id']}/reactiver/", {}, status=200)
        self.assertEqual(set(Depense.objects.values_list('statut', flat=True)), {'PAYEE'})
        self.assertEqual(self.etat()['reste'], 0.0)
        # Réactivation refusée si le reste ne suffit plus
        self.post(f"paiements-campement/{paiement['id']}/annuler/", {}, status=200)
        self.payer(140100)
        self.post(f"paiements-campement/{paiement['id']}/reactiver/", {}, status=400)
        self.assertEqual(PaiementCampement.objects.filter(annule=False).count(), 1)

    def test_reste_des_mois_precedents_reporte(self):
        mois_dernier = jour(-35)
        self.saisir('RABATAGE', [(self.bloc, 500)], 20, date=mois_dernier)   # 10 000 le mois dernier
        self.saisir('RABATAGE', [(self.bloc, 1000)], 20)                     # 20 000 ce mois-ci
        etat = self.etat()
        self.assertEqual((etat['reste_precedent'], etat['du_mois'], etat['reste']), (10000.0, 20000.0, 30000.0))
        self.payer(25000)  # le reste des mois précédents se paie quand on veut
        self.assertEqual(self.etat()['reste'], 5000.0)
        ancien = self.etat(mois_dernier[:7])
        self.assertEqual((ancien['du_mois'], ancien['paye_mois'], ancien['reste']), (10000.0, 0.0, 10000.0))

    def test_un_travail_annule_ne_compte_plus_dans_le_du(self):
        travail = self.saisir('RABATAGE', [(self.bloc, 1000)], 20)['travaux'][0]
        self.post(f"travaux/{travail['id']}/annuler/", {}, status=200)
        self.assertEqual(self.etat()['du_mois'], 0.0)
        self.payer(1, status=400)

    def test_tous_les_campements_et_excel(self):
        self.feuille_du_client()
        self.payer(40000)
        tous = self.get(f'etat-campements/?periode={MOIS}')
        self.assertEqual(tous['totaux'], {'du_mois': 140100.0, 'paye_mois': 40000.0, 'reste_precedent': 0.0, 'reste': 100100.0})
        response = self.client.get(f'/api/v1/rapport/?periode={MOIS}')
        noms, textes, feuilles = lire_classeur(response.content)
        self.assertIn('Campements', noms)
        self.assertIn('Blocs', noms)
        self.assertNotIn('État par campement', noms)
        self.assertIn('RABATAGE', textes)
        self.assertIn('<v>140100</v>', feuilles['Campements'])
        self.assertIn('Test Resp', textes)

    def test_plus_d_avance_a_la_saisie(self):
        """21 nov. 2026 : l'option d'avance est retirée ; une ancienne demande d'avance est ignorée, la saisie est payée en totalité."""
        donnees = {'campement_id': self.campement['id'], 'type_travail_id': self.activite('RABATAGE'), 'date_travail': AUJ,
                   'unite': 'plantes', 'prix_unitaire': 20, 'lignes': [{'bloc_id': self.bloc['id'], 'quantite': 2860}]}
        reponse = self.post('travaux/saisie-groupee/', {**donnees, 'avance': {'montant': 30000}})
        self.assertNotIn('avance', reponse)
        self.assertEqual(reponse['paiement']['montant'], 57200.0)
        paiement = PaiementCampement.objects.get()
        self.assertFalse(hasattr(paiement, 'est_avance'))
        self.assertEqual(Depense.objects.get().statut, 'PAYEE')
        etat = self.etat()
        self.assertEqual((etat['du_mois'], etat['paye_mois'], etat['reste']), (57200.0, 57200.0, 0.0))
        self.assertNotIn('est_avance', etat['paiements'][0])

    def test_unite_par_personne(self):
        """27 nov. 2026 : l'unité « personnes » (par personne) existe dans tous les champs unité : travaux, dépenses, achats."""
        from apps.core import formats

        self.assertIn('personnes', [u['code'] for u in self.get('unites/')['unites']])
        self.assertEqual(formats.prix(2500, 'personnes'), f'2{chr(0x202f)}500{chr(0x202f)}FCFA / personne')
        donnees = {'campement_id': self.campement['id'], 'activite': 'PEPINIERE', 'date_travail': AUJ, 'unite': 'personnes',
                   'prix_unitaire': 2500, 'lignes': [{'bloc_id': self.bloc['id'], 'quantite': 3}]}
        reponse = self.post('travaux/saisie-groupee/', donnees)
        self.assertEqual((reponse['travaux'][0]['unite'], reponse['travaux'][0]['montant_total']), ('personnes', 7500.0))
        depense = self.post('depenses/', {'designation': 'Salaire ouvriers', 'categorie_libelle': 'Salaires', 'campement_id': None,
                                          'date': AUJ, 'quantite': 4, 'unite': 'personnes', 'prix_unitaire': 45000})
        self.assertEqual((depense['unite'], depense['montant_total'], depense['campement_nom']), ('personnes', 180000.0, 'Tous les campements'))
        achat = self.post('achats-particuliers/', {'particulier_nom': 'Test Vendeur', 'designation': "Main d'oeuvre", 'poids': 2,
                                                   'unite_poids': 'personnes', 'prix_unitaire': 5000, 'date_achat': AUJ,
                                                   'campement_id': self.campement['id'], 'montant_verse': 0})
        self.assertEqual(achat['unite_poids'], 'personnes')

    def test_activite_autre_avec_precision(self):
        """21 nov. 2026 : « Autre » dans la liste des activités, avec un champ pour préciser le nom."""
        donnees = {'campement_id': self.campement['id'], 'type_travail_id': self.activite('AUTRE'), 'date_travail': AUJ,
                   'unite': 'jours', 'prix_unitaire': 2500, 'lignes': [{'bloc_id': self.bloc['id'], 'quantite': 4}]}
        self.assertIn('activite_autre', self.post('travaux/saisie-groupee/', donnees, status=400))
        reponse = self.post('travaux/saisie-groupee/', {**donnees, 'activite_autre': '  trouaison '})
        travail = reponse['travaux'][0]
        self.assertEqual((travail['activite'], travail['precision_requise'], travail['montant_total']), ('trouaison', True, 10000.0))
        self.assertEqual(Depense.objects.get(travail_id=travail['id']).designation.split(' — ')[0], 'trouaison')

    def test_saisie_d_un_mois_passe(self):
        """21 nov. 2026 : travaux et dépenses s'enregistrent aussi sur un mois passé (non clôturé) ; ils comptent dans ce mois."""
        mois_passe = (date.today().replace(day=1) - timedelta(days=1)).replace(day=10).isoformat()
        donnees = {'campement_id': self.campement['id'], 'activite': 'RABATAGE', 'date_travail': mois_passe,
                   'unite': 'plantes', 'prix_unitaire': 20, 'lignes': [{'bloc_id': self.bloc['id'], 'quantite': 100}]}
        reponse = self.post('travaux/saisie-groupee/', donnees)
        self.assertEqual(reponse['travaux'][0]['periode'], mois_passe[:7])
        # Payée dans ce mois-là : le mois passé n'a rien à payer, le paiement est daté du jour des travaux
        self.assertEqual(PaiementCampement.objects.get(pk=reponse['paiement']['id']).date_paiement.isoformat(), mois_passe)
        situation = self.get(f"etat-campements/?campement_id={self.campement['id']}&periode={mois_passe[:7]}")['campements'][0]
        self.assertEqual((situation['du_mois'], situation['paye_mois'], situation['reste']), (2000.0, 2000.0, 0.0))
        depense = self.post('depenses/', {'designation': 'Gasoil', 'categorie_libelle': 'Carburant', 'campement_id': self.campement['id'],
                                          'date': mois_passe, 'quantite': 10, 'unite': 'litre', 'prix_unitaire': 700})
        self.assertEqual(depense['date'], mois_passe)
        kpis = self.get(f'tableau-de-bord/?periode={mois_passe[:7]}')['kpis']
        self.assertEqual(kpis['totalDepenses'], 2000.0 + 7000.0)

    def test_sans_avance_la_saisie_est_payee_en_totalite(self):
        """18 nov. 2026 : une saisie sans avance est payée en totalité (statut et dépense « Payée ») ; son paiement la suit."""
        donnees = {'campement_id': self.campement['id'], 'type_travail_id': self.activite('RABATAGE'), 'date_travail': AUJ,
                   'unite': 'plantes', 'prix_unitaire': 20, 'type_paiement': 'MOBILE_MONEY',
                   'lignes': [{'bloc_id': self.bloc['id'], 'quantite': 1000}, {'bloc_id': self.bloc2['id'], 'quantite': 500}]}
        reponse = self.post('travaux/saisie-groupee/', donnees)
        self.assertEqual(reponse['paiement']['montant'], 30000.0)
        paiement = PaiementCampement.objects.get()
        self.assertEqual((paiement.type_paiement, paiement.reference, paiement.beneficiaire_nom),
                         ('MOBILE_MONEY', 'Payé à la saisie', 'Test Resp'))
        self.assertEqual(set(Depense.objects.values_list('statut', flat=True)), {'PAYEE'})
        self.assertEqual([(t['paiement_statut'], t['paiement_statut_libelle']) for t in reponse['travaux']], [('PAYEE', 'Payée')] * 2)
        self.assertEqual(self.etat()['reste'], 0.0)
        statut = lambda t: Depense.objects.get(travail_id=t['id']).statut  # noqa: E731
        # Modifiée, la saisie reste payée : son paiement suit le nouveau montant
        premier, second = reponse['travaux']
        self.patch(f"travaux/{premier['id']}/", {'quantite': 1200})
        paiement.refresh_from_db()
        self.assertEqual((paiement.montant, statut(premier), self.etat()['reste']), (34000, 'PAYEE', 0.0))
        # Annulée, son paiement baisse d'autant ; toutes annulées, il est annulé ; rétablie, il revient
        self.post(f"travaux/{premier['id']}/annuler/", {}, status=200)
        paiement.refresh_from_db()
        self.assertEqual((paiement.montant, paiement.annule), (10000, False))
        self.post(f"travaux/{second['id']}/annuler/", {}, status=200)
        paiement.refresh_from_db()
        self.assertTrue(paiement.annule)
        self.assertEqual(self.etat()['reste'], 0.0)
        self.post(f"travaux/{second['id']}/retablir/", {}, status=200)
        paiement.refresh_from_db()
        self.assertEqual((paiement.montant, paiement.annule, statut(second), self.etat()['reste']), (10000, False, 'PAYEE', 0.0))

    def test_le_prix_change_a_chaque_saisie_une_ligne_par_prix(self):
        self.saisir('RABATAGE', [(self.bloc, 1000)], 20)
        self.saisir('RABATAGE', [(self.bloc, 500)], 25)
        lignes = [(l['activite'], l['quantite'], l['prix_unitaire'], l['montant']) for l in self.etat()['lignes']]
        self.assertEqual(lignes, [('RABATAGE', 1000.0, [20.0], 20000.0), ('RABATAGE', 500.0, [25.0], 12500.0)])


# Mois précédent (le plafond est mensuel ; une saisie n'est jamais dans le futur)
MOIS_PRECEDENT_JOUR = (AUJOURDHUI.replace(day=1) - timedelta(days=1)).isoformat()
MOIS_PRECEDENT = MOIS_PRECEDENT_JOUR[:7]


class CompteEtCoherenceTests(OutilsCampements):
    """Raccordement aux besoins du client (13 nov. 2026) : un seul calcul du reste, compte et relevé du campement,
    dernier prix proposé, unité proposée par l'activité, tableau par bloc au format de la feuille du client."""

    def test_le_tableau_de_bord_donne_le_meme_reste_que_le_bilan(self):
        self.saisir('RABATAGE', [(self.bloc, 1000)], 20, date=MOIS_PRECEDENT_JOUR)   # 20 000 le mois précédent
        self.saisir('OUVERTURES', [(self.bloc, 1000)], 10)                            # 10 000 ce mois-ci
        self.payer(15000)  # règle d'abord le mois précédent : le mois en cours n'est pas « payé »
        etat = self.etat()
        self.assertEqual((etat['reste_precedent'], etat['du_mois'], etat['paye_mois'], etat['reste']), (20000.0, 10000.0, 15000.0, 15000.0))
        kpis = self.get(f'tableau-de-bord/?periode={MOIS}')['kpis']
        self.assertEqual((kpis['remunerationDuee'], kpis['remunerationPayee'], kpis['restePrecedent'], kpis['resteAPayer']),
                         (10000.0, 15000.0, 20000.0, 15000.0))
        self.assertEqual(kpis['tauxPaiement'], 50)  # 15 000 payés sur 30 000 à payer
        # Filtré sur le campement : même situation
        par_campement = self.get(f"tableau-de-bord/?periode={MOIS}&campement_id={self.campement['id']}")['kpis']
        self.assertEqual(par_campement['resteAPayer'], 15000.0)
        # L'Excel donne le même reste
        _, textes, feuilles = lire_classeur(self.client.get(f'/api/v1/rapport/?periode={MOIS}').content)
        self.assertIn('Reste des mois précédents', textes)
        self.assertIn('<v>15000</v>', feuilles['Campements'])

    def test_compte_du_campement_et_releve_pdf(self):
        self.saisir('RABATAGE', [(self.bloc, 1000)], 20, date=MOIS_PRECEDENT_JOUR)
        self.saisir('OUVERTURES', [(self.bloc, 1000)], 10)
        paye = self.payer(5000)
        annule = self.payer(1000)
        self.post(f"paiements-campement/{annule['id']}/annuler/", {}, status=200)
        compte = self.get(f"compte-campement/{self.campement['id']}/")
        self.assertEqual(compte['campement']['responsable_nom'], 'Test Resp')
        self.assertEqual(compte['totaux'], {'du': 30000.0, 'paye': 5000.0, 'reste': 25000.0})
        self.assertEqual([(m['periode'], m['reste_precedent'], m['du_mois'], m['paye_mois'], m['reste']) for m in compte['mois']],
                         [(MOIS, 20000.0, 10000.0, 5000.0, 25000.0), (MOIS_PRECEDENT, 0.0, 20000.0, 0.0, 20000.0)])
        # Tous les paiements, annulés compris (historique), du plus récent au plus ancien
        self.assertEqual([(p['numero'], p['annule']) for p in compte['paiements']], [(annule['numero'], True), (paye['numero'], False)])
        releve = self.client.get(f"/api/v1/compte-campement/{self.campement['id']}/releve/?debut={MOIS_PRECEDENT}&fin={MOIS}")
        self.assertEqual((releve.status_code, releve['Content-Type']), (200, 'application/pdf'))
        self.assertTrue(releve.content.startswith(b'%PDF'))
        self.assertIn('Releve_Camp_A_', releve['Content-Disposition'])
        self.assertEqual(self.client.get(f"/api/v1/compte-campement/{self.campement['id']}/releve/").status_code, 200)
        self.assertEqual(self.client.get(f"/api/v1/compte-campement/{self.campement['id']}/releve/?debut={MOIS}&fin={MOIS_PRECEDENT}").status_code, 400)
        self.assertEqual(self.client.get(f"/api/v1/compte-campement/{self.campement['id']}/releve/?debut=2026-13").status_code, 400)
        self.assertEqual(self.client.get('/api/v1/compte-campement/999999/').status_code, 404)

    def test_fiches_et_releves_de_tous_les_campements_en_un_seul_pdf(self):
        """21 nov. 2026 : un seul PDF, une page par campement actif, pour imprimer d'un coup les fiches et les relevés."""
        import re

        pages = lambda reponse: len(re.findall(rb'/Type /Page(?!s)', reponse.content))  # noqa: E731
        self.saisir('RABATAGE', [(self.bloc, 1000)], 20)
        autre = self.post('campements/', {'nom': 'Camp B', 'plantation_id': self.plantation['id'], 'responsable_id': self.responsable.pk})
        fiches = self.client.get('/api/v1/fiche-travaux/?tous=1')
        self.assertEqual((fiches.status_code, fiches['Content-Type']), (200, 'application/pdf'))
        self.assertIn('Fiches_travaux_tous_les_campements.pdf', fiches['Content-Disposition'])
        self.assertEqual(pages(fiches), 2)
        releves = self.client.get('/api/v1/releves-campements/')
        self.assertEqual((releves.status_code, releves['Content-Type']), (200, 'application/pdf'))
        self.assertIn(f'Releves_tous_les_campements_{MOIS}_{MOIS}.pdf', releves['Content-Disposition'])
        self.assertGreaterEqual(pages(releves), 2)
        # Un campement désactivé n'est pas imprimé
        self.patch(f"campements/{autre['id']}/", {'actif': False})
        self.assertEqual(pages(self.client.get('/api/v1/fiche-travaux/?tous=1')), 1)
        # Périodes invalides ou à l'envers ; plus aucun campement actif : refus clair
        self.assertEqual(self.client.get('/api/v1/releves-campements/?debut=2026-13').status_code, 400)
        self.assertEqual(self.client.get(f'/api/v1/releves-campements/?debut={MOIS}&fin=2020-01').status_code, 400)
        self.patch(f"campements/{self.campement['id']}/", {'actif': False})
        self.assertEqual(self.client.get('/api/v1/fiche-travaux/?tous=1').status_code, 400)
        self.assertEqual(self.client.get('/api/v1/releves-campements/').status_code, 400)

    def test_fiche_des_travaux_vierge_a_remettre_au_responsable(self):
        """19 nov. 2026 : fiche vierge (PDF) remise au début du mois ; responsable, contact et dates à remplir à la main."""
        from unittest import mock

        from apps.finances import fiche_travaux as module

        self.saisir('RABATAGE', [(self.bloc, 1000)], 20)
        fiche = self.client.get(f"/api/v1/fiche-travaux/?campement_id={self.campement['id']}")
        self.assertEqual((fiche.status_code, fiche['Content-Type']), (200, 'application/pdf'))
        self.assertTrue(fiche.content.startswith(b'%PDF'))
        self.assertIn('Fiche_travaux_Camp_A.pdf', fiche['Content-Disposition'])
        # Contenu de la fiche (texte de chaque cellule, avant la mise en page PDF)
        with mock.patch.object(module, 'construire', side_effect=lambda titre, numero, elements, *a, **k: elements):
            elements = module.fiche_travaux(Campement.objects.get(pk=self.campement['id']))

        def textes(objet):
            if hasattr(objet, 'getPlainText'):
                yield objet.getPlainText()
            for ligne in getattr(objet, '_cellvalues', []):
                for cellule in ligne:
                    yield from (textes(c) for c in (cellule if isinstance(cellule, list) else [cellule]))
        texte = ' '.join(str(x) for e in elements for x in _aplatir(textes(e)))
        for attendu in ('Camp A', 'Nom du responsable', 'Contact du responsable', 'Total (FCFA)', 'Observations'):
            self.assertIn(attendu, texte)
        # Rien de prérempli : ni le responsable, ni son téléphone, ni les travaux déjà saisis
        for absent in ('Test Resp', 'RABATAGE', '000' + chr(0x202f) + 'FCFA', '000' + chr(0xa0) + 'FCFA'):
            self.assertNotIn(absent, texte)
        vierge = self.client.get('/api/v1/fiche-travaux/')
        self.assertEqual((vierge.status_code, vierge['Content-Type']), (200, 'application/pdf'))
        self.assertEqual(self.client.get('/api/v1/fiche-travaux/?campement_id=abc').status_code, 400)
        self.assertEqual(self.client.get('/api/v1/fiche-travaux/?campement_id=999999').status_code, 404)

    def test_le_dernier_prix_est_propose_a_la_saisie(self):
        url = (f"travaux/disponibilites/?campement_id={self.campement['id']}&type_travail_id={self.activite('RABATAGE')}"
               f"&unite=plantes&date={AUJ}")
        self.assertIsNone(self.get(url)['dernier_prix'])
        self.saisir('RABATAGE', [(self.bloc, 100)], 20)
        self.saisir('RABATAGE', [(self.bloc, 100)], 25)
        self.assertEqual(self.get(url)['dernier_prix'], 25.0)
        self.assertIsNone(self.get(url.replace('unite=plantes', 'unite=ha'))['dernier_prix'])  # propre à l'unité

    def test_unite_proposee_par_l_activite(self):
        activite = self.get(f"types-travaux/{self.activite('RABATAGE')}/")
        self.assertEqual(activite['unite_par_defaut'], 'plantes')
        self.assertEqual(self.patch(f"types-travaux/{activite['id']}/", {'unite_par_defaut': 'ha'})['unite_par_defaut'], 'ha')
        refus = self.patch(f"types-travaux/{activite['id']}/", {'unite_par_defaut': 'tonne'}, status=400)
        self.assertIn('unité de la liste', str(refus))
        self.assertEqual(self.patch(f"types-travaux/{activite['id']}/", {'unite_par_defaut': 'kg'})['unite_par_defaut'], 'kg')

    def test_feuille_blocs_au_format_de_la_feuille_du_client(self):
        self.feuille_du_client()
        noms, textes, feuilles = lire_classeur(self.client.get(f'/api/v1/rapport/?periode={MOIS}').content)
        self.assertEqual(noms[1:5], ['Rapport du mois', 'Bilan financier', 'Campements', 'Blocs'])
        # Une seule base : une colonne par activité (le prix est dans la feuille Travaux)
        self.assertIn('RABATAGE', textes)
        self.assertIn('OUVERTURES', textes)
        self.assertIn('<v>140100.0</v>', feuilles['Blocs'])  # total (formule)


def _aplatir(valeurs):
    for v in valeurs:
        if isinstance(v, str):
            yield v
        else:
            yield from _aplatir(v)
