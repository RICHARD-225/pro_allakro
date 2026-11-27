"""Sécurité : CSRF, sessions (révocation, rotation), blocage de connexion, en-têtes, compte unique, injections, contraintes."""
from io import StringIO
from unittest import mock

from django.core.management import CommandError, call_command
from django.db import IntegrityError, transaction
from django.test import override_settings
from rest_framework.test import APIClient

from apps.accounts.models import JetonRevoque, TentativeConnexion, Utilisateur
from apps.core.testing import AUJOURDHUI, HIER, ApiTestCase


class CsrfEtSessionsTests(ApiTestCase):
    def test_csrf_obligatoire_pour_modifier_des_donnees(self):
        client = APIClient(enforce_csrf_checks=True)
        # Sans jeton : refusé, même pour la connexion
        refus = client.post('/api/v1/auth/login/', {'username': self.admin.username, 'password': 'Motdepasse@1'}, format='json')
        self.assertEqual((refus.status_code, refus.json()['code']), (403, 'csrf'))
        jeton = client.get('/api/v1/auth/csrf/').json()['csrfToken']
        self.assertTrue(client.cookies['csrftoken'].value)
        ok = client.post('/api/v1/auth/login/', {'username': self.admin.username, 'password': 'Motdepasse@1'}, format='json',
                         HTTP_X_CSRFTOKEN=jeton)
        self.assertEqual(ok.status_code, 200)
        # Connecté (cookie de session) mais sans en-tête CSRF : une requête d'un site tiers serait refusée
        self.assertEqual(client.post('/api/v1/plantations/', {'nom': 'X', 'superficie': 1}, format='json').status_code, 403)
        self.assertEqual(client.post('/api/v1/plantations/', {'nom': 'X', 'superficie': 1}, format='json',
                                     HTTP_X_CSRFTOKEN='faux').status_code, 403)
        cree = client.post('/api/v1/plantations/', {'nom': 'Avec jeton', 'superficie': 1}, format='json', HTTP_X_CSRFTOKEN=jeton)
        self.assertEqual(cree.status_code, 201)
        # La lecture ne demande pas de jeton
        self.assertEqual(client.get('/api/v1/plantations/').status_code, 200)

    def test_origine_non_autorisee_refusee(self):
        client = APIClient(enforce_csrf_checks=True)
        jeton = client.get('/api/v1/auth/csrf/').json()['csrfToken']
        reponse = client.post('/api/v1/auth/login/', {'username': 'a', 'password': 'b'}, format='json', HTTP_X_CSRFTOKEN=jeton,
                              HTTP_ORIGIN='https://site-pirate.example')
        self.assertEqual(reponse.status_code, 403)

    def test_deconnexion_revoque_les_jetons(self):
        ancien = self.client.cookies['allakro_access'].value
        self.assertEqual(self.client.get('/api/v1/auth/me/').status_code, 200)
        self.assertEqual(self.client.post('/api/v1/auth/logout/').status_code, 200)
        self.assertGreaterEqual(JetonRevoque.objects.count(), 1)
        # Le jeton copié avant la déconnexion ne sert plus
        copie = APIClient()
        copie.cookies['allakro_access'] = ancien
        self.assertEqual(copie.get('/api/v1/auth/me/').status_code, 401)

    def test_rotation_du_jeton_de_rafraichissement_et_detection_de_reutilisation(self):
        premier_refresh = self.client.cookies['allakro_refresh'].value
        self.assertEqual(self.client.post('/api/v1/auth/refresh/').status_code, 200)
        nouveau_refresh = self.client.cookies['allakro_refresh'].value
        self.assertNotEqual(premier_refresh, nouveau_refresh)
        # Le jeton déjà utilisé est refusé, et toutes les sessions du compte sont alors invalidées
        voleur = APIClient()
        voleur.cookies['allakro_refresh'] = premier_refresh
        self.assertEqual(voleur.post('/api/v1/auth/refresh/').status_code, 401)
        self.assertEqual(self.client.get('/api/v1/auth/me/').status_code, 401)
        self.assertEqual(self.client.post('/api/v1/auth/refresh/').status_code, 401)

    def test_un_jeton_de_rafraichissement_ne_sert_pas_d_acces(self):
        refresh = self.client.cookies['allakro_refresh'].value
        copie = APIClient()
        copie.cookies['allakro_access'] = refresh
        self.assertEqual(copie.get('/api/v1/auth/me/').status_code, 401)

    def test_changement_de_mot_de_passe_ferme_les_autres_sessions(self):
        autre = APIClient()
        autre.post('/api/v1/auth/login/', {'username': self.admin.username, 'password': 'Motdepasse@1'}, format='json')
        self.assertEqual(autre.get('/api/v1/auth/me/').status_code, 200)
        self.post('auth/mot-de-passe/', {'ancien_mot_de_passe': 'Motdepasse@1', 'nouveau_mot_de_passe': 'Nouveau@Pass2026',
                                         'confirmation': 'Nouveau@Pass2026'}, status=200)
        self.assertEqual(autre.get('/api/v1/auth/me/').status_code, 401)
        self.assertEqual(self.client.get('/api/v1/auth/me/').status_code, 200)  # la session courante continue

    def test_compte_desactive_ferme_les_sessions(self):
        second = self.creer_second_compte()
        session = APIClient()
        session.post('/api/v1/auth/login/', {'username': second.username, 'password': 'Motdepasse@1'}, format='json')
        self.assertEqual(session.get('/api/v1/auth/me/').status_code, 200)
        Utilisateur.objects.filter(pk=second.pk).update(actif=False)
        self.assertEqual(session.get('/api/v1/auth/me/').status_code, 401)

    def test_politique_de_mot_de_passe(self):
        for faible in ('abcdefghij', 'ABCDEFGH12', 'Court1a', '12345678901', 'motdepasse1A'[:9]):
            erreurs = self.post('auth/mot-de-passe/', {'ancien_mot_de_passe': 'Motdepasse@1', 'nouveau_mot_de_passe': faible,
                                                       'confirmation': faible}, status=400)
            self.assertIn('nouveau_mot_de_passe', erreurs, faible)


class BlocageDeConnexionTests(ApiTestCase):
    def connexion(self, mot_de_passe, ip, compte=None, **extra):
        return self.client.post('/api/v1/auth/login/', {'username': compte or self.admin.username, 'password': mot_de_passe},
                                format='json', REMOTE_ADDR=ip, **extra)

    @override_settings(TRUSTED_PROXY_COUNT=0)
    def test_l_en_tete_x_forwarded_for_est_ignore_sans_mandataire_de_confiance(self):
        for i in range(5):
            self.assertEqual(self.connexion('mauvais', '10.0.0.9', HTTP_X_FORWARDED_FOR=f'1.2.3.{i}').status_code, 401)
        # Changer d'adresse annoncée ne contourne pas le blocage
        self.assertEqual(self.connexion('Motdepasse@1', '10.0.0.9', HTTP_X_FORWARDED_FOR='8.8.8.8').status_code, 429)
        self.assertEqual(TentativeConnexion.objects.filter(adresse_ip='10.0.0.9').count(), 5)

    @override_settings(TRUSTED_PROXY_COUNT=1)
    def test_adresse_lue_chez_le_mandataire_de_confiance(self):
        self.connexion('mauvais', '10.0.0.1', HTTP_X_FORWARDED_FOR='6.6.6.6, 203.0.113.7')
        self.assertTrue(TentativeConnexion.objects.filter(adresse_ip='203.0.113.7').exists())

    def test_un_tiers_ne_peut_pas_verrouiller_le_compte_d_autrui(self):
        for _ in range(5):
            self.assertEqual(self.connexion('mauvais', '198.51.100.20').status_code, 401)
        self.assertEqual(self.connexion('Motdepasse@1', '198.51.100.20').status_code, 429)  # l'attaquant est bloqué
        self.assertEqual(self.connexion('Motdepasse@1', '203.0.113.50').status_code, 200)   # le vrai titulaire se connecte

    def test_deblocage_par_la_commande_debloquer_compte(self):
        """Un seul compte : plus d'écran Utilisateurs ; le blocage cesse seul (15 min) ou par la commande du serveur."""
        for _ in range(5):
            self.connexion('mauvais', '198.51.100.21')
        self.assertEqual(self.connexion('Motdepasse@1', '198.51.100.21').status_code, 429)
        sortie = StringIO()
        call_command('debloquer_compte', self.admin.username.upper(), stdout=sortie)
        self.assertIn('5 échec(s) effacé(s)', sortie.getvalue())
        self.assertEqual(self.connexion('Motdepasse@1', '198.51.100.21').status_code, 200)

    def test_definir_le_mot_de_passe_depuis_le_serveur(self):
        """Secours sans courrier : nouveau mot de passe (jamais affiché), sessions fermées, blocage levé."""
        for _ in range(5):
            self.connexion('mauvais', '198.51.100.22')
        self.assertEqual(self.client.get('/api/v1/auth/me/').status_code, 200)
        with mock.patch.dict('os.environ', {'MDP_TEST': 'Faible1'}), self.assertRaises(CommandError):
            call_command('definir_mot_de_passe', self.admin.username, '--depuis-variable', 'MDP_TEST', stdout=StringIO())
        sortie = StringIO()
        with mock.patch.dict('os.environ', {'MDP_TEST': 'Nouveau@Pass2026'}):
            call_command('definir_mot_de_passe', self.admin.username, '--depuis-variable', 'MDP_TEST', stdout=sortie)
        self.assertNotIn('Nouveau@Pass2026', sortie.getvalue())
        self.assertEqual(self.client.get('/api/v1/auth/me/').status_code, 401)  # session fermée
        self.assertEqual(self.connexion('Nouveau@Pass2026', '198.51.100.22').status_code, 200)

    def test_message_identique_pour_compte_inconnu_ou_mot_de_passe_faux(self):
        inconnu = self.connexion('x', '198.51.100.30', compte='inconnu@test.ci')
        faux = self.connexion('x', '198.51.100.31')
        self.assertEqual((inconnu.status_code, inconnu.json()), (faux.status_code, faux.json()))


class EnTetesEtExpositionTests(ApiTestCase):
    def test_en_tetes_de_securite(self):
        reponse = self.client.get('/api/v1/auth/me/')
        self.assertEqual(reponse['X-Content-Type-Options'], 'nosniff')
        self.assertEqual(reponse['X-Frame-Options'], 'DENY')
        self.assertEqual(reponse['Referrer-Policy'], 'same-origin')
        self.assertEqual(reponse['Cross-Origin-Opener-Policy'], 'same-origin')
        csp = reponse['Content-Security-Policy']
        for directive in ("default-src 'none'", "frame-ancestors 'none'", "base-uri 'none'", "form-action 'none'"):
            self.assertIn(directive, csp)

    def test_cookies_de_session_httponly_et_jeton_csrf_lisible(self):
        self.assertTrue(self.client.cookies['allakro_access']['httponly'])
        self.assertTrue(self.client.cookies['allakro_refresh']['httponly'])
        self.assertEqual(self.client.cookies['allakro_refresh']['path'], '/api/v1/auth/')
        self.assertEqual(self.client.cookies['allakro_access']['samesite'], 'Lax')

    def test_interface_d_administration_django_absente(self):
        self.assertEqual(self.client.get('/admin/').status_code, 404)

    def test_sonde_de_sante_publique_sans_donnee(self):
        anonyme = APIClient()
        reponse = anonyme.get('/api/v1/sante/')
        self.assertEqual((reponse.status_code, reponse.json()), (200, {'ok': True}))

    def test_seul_le_json_est_accepte(self):
        reponse = self.client.post('/api/v1/plantations/', {'nom': 'X'}, format='multipart')
        self.assertEqual(reponse.status_code, 415)

    def test_toute_route_de_donnees_exige_une_connexion(self):
        anonyme = APIClient()
        for url in ('plantations', 'campements', 'blocs', 'personnes', 'types-travaux', 'travaux', 'paiements-campement',
                    'etat-campements', 'depenses', 'categories-depenses', 'produits', 'mouvements-stock', 'particuliers',
                    'achats-particuliers', 'journal', 'tableau-de-bord', 'rapport', 'auth/me'):
            self.assertEqual(anonyme.get(f'/api/v1/{url}/').status_code, 401, url)

    def test_limitation_du_rapport(self):
        reponses = [self.client.get('/api/v1/rapport/') for _ in range(14)]
        self.assertIn(429, [r.status_code for r in reponses])


class InjectionsEtContraintesTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.referentiel()

    def test_octet_nul_refuse_en_entree_au_lieu_d_une_erreur_500(self):
        for url in ('depenses/?page=1&q=%00', 'travaux/?statut=a%00b', 'depenses/?ordering=%00', 'plantations/%00/'):
            self.assertEqual(self.client.get(f'/api/v1/{url}').status_code, 400, url)
        self.assertEqual(self.post('plantations/', {'nom': 'A\u0000B', 'superficie': 1}, status=400).get('nom') is not None, True)

    def test_parametres_d_url_malveillants_refuses_sans_toucher_la_base(self):
        for url in ("travaux/?bloc_id=1 OR 1=1", "travaux/?campement_id=1;DROP TABLE travail", "depenses/?periode=2025-01'; DELETE FROM depense;--",
                    "depenses/?date_debut=2025-01-01' OR '1'='1", "paiements-campement/?campement_id=1 UNION SELECT * FROM utilisateur",
                    "travaux/?type_travail_id=%27%20OR%20%271%27=%271"):
            reponse = self.client.get(f'/api/v1/{url}')
            self.assertEqual(reponse.status_code, 400, url)
        # Un filtre texte reçoit la valeur comme paramètre SQL, jamais comme code : aucun résultat, aucune erreur
        reponse = self.client.get("/api/v1/travaux/?statut=' OR '1'='1")
        self.assertEqual((reponse.status_code, reponse.json()), (200, []))
        self.assertEqual(self.client.get("/api/v1/produits/?produit_id=1;SELECT pg_sleep(5)").status_code, 200)
        self.assertEqual(self.client.get('/api/v1/plantations/').status_code, 200)  # les tables existent toujours

    def test_texte_html_stocke_tel_quel_et_renvoye_en_json_inerte(self):
        categorie = self.categorie_depense('Carburant')
        piege = '<script>alert(document.cookie)</script><img src=x onerror=alert(1)>'
        depense = self.post('depenses/', {'designation': piege, 'categorie_id': categorie['id'], 'campement_id': self.campement['id'],
                                          'date': HIER, 'montant_total': 100})
        self.assertEqual(depense['designation'], piege)  # jamais interprété côté serveur ; React l'affiche comme du texte
        reponse = self.client.get('/api/v1/depenses/')
        self.assertEqual(reponse['Content-Type'], 'application/json')
        self.assertEqual(reponse['X-Content-Type-Options'], 'nosniff')

    def test_recu_pdf_avec_texte_html_dans_les_champs(self):
        self.creer_travail(date_travail=AUJOURDHUI.isoformat())
        paiement = self.post('paiements-campement/', {'campement_id': self.campement['id'], 'montant': 1000, 'type_paiement': 'ESPECES',
                                                      'reference': '<b>&</b>', 'observation': '<script>x</script> & <i>'})
        reponse = self.client.get(f"/api/v1/paiements-campement/{paiement['id']}/recu/")
        self.assertEqual((reponse.status_code, reponse['Content-Type']), (200, 'application/pdf'))


    def test_la_base_refuse_les_valeurs_aberrantes_meme_hors_application(self):
        from apps.finances.models import CategorieDepense, Depense, PaiementCampement
        from apps.stock.models import MouvementStock, Produit
        categorie = CategorieDepense.objects.create(libelle='Test')
        base = {'campement_id': self.campement['id'], 'categorie': categorie, 'date_depense': AUJOURDHUI, 'designation': 'x'}
        for valeurs in ({'montant_total': -5}, {'montant_total': 5, 'quantite': -1}):
            with self.assertRaises(IntegrityError), transaction.atomic():
                Depense.objects.bulk_create([Depense(**base, **valeurs)])
        produit = Produit.objects.create(nom='P', unite='kg')
        for valeurs in ({'type_mouvement': 'ENTREE', 'quantite': -3}, {'type_mouvement': 'SORTIE', 'quantite': 0}):
            with self.assertRaises(IntegrityError), transaction.atomic():
                MouvementStock.objects.create(produit=produit, date_mouvement=AUJOURDHUI, **valeurs)
        with self.assertRaises(IntegrityError), transaction.atomic():
            PaiementCampement.objects.create(campement_id=self.campement['id'], montant=0, date_paiement=AUJOURDHUI,
                                             type_paiement='ESPECES', beneficiaire_nom='X')


class ResponsablesSansCompteTests(ApiTestCase):
    """Refonte client : un responsable de campement est une personne sans compte ; un campement a toujours un responsable."""

    def setUp(self):
        super().setUp()
        self.referentiel()

    def test_un_campement_a_toujours_un_responsable(self):
        donnees = {'nom': 'Camp Z', 'plantation_id': self.plantation['id'], 'superficie': 0}
        self.assertIn('responsable_id', self.post('campements/', donnees, status=400))
        cree = self.post('campements/', {**donnees, 'responsable_id': self.admin.personne_id})  # le Superviseur peut l'être
        self.assertEqual(cree['responsable_id'], self.admin.personne_id)
        # On ne retire jamais le responsable : on en désigne un autre
        self.assertEqual(self.client.patch(f"/api/v1/campements/{cree['id']}/", {'responsable_id': None}, format='json').status_code, 400)
        self.assertEqual(self.patch(f"campements/{cree['id']}/", {'responsable_id': self.responsable.pk})['responsable_id'],
                         self.responsable.pk)

    def test_toute_personne_active_peut_etre_responsable(self):
        sans_compte = self.post('personnes/', {'prenom': 'Awa', 'nom': 'Koné', 'telephone': '07 33 33 33 33'})
        self.assertEqual({p['id'] for p in self.get('campements/responsables/')},
                         {self.responsable.pk, self.admin.personne_id, sans_compte['id']})
        autre = self.post('personnes/', {'prenom': 'Yao', 'nom': 'Kan'})
        self.patch(f"personnes/{autre['id']}/", {'actif': False})
        self.assertNotIn(autre['id'], {p['id'] for p in self.get('campements/responsables/')})

    def test_un_ancien_compte_de_responsable_reste_responsable_de_ses_campements(self):
        """Désactivé par la refonte, il ne se connecte plus, mais sa personne garde ses campements et ses paiements."""
        ancien = self.creer_ancien_compte(actif=False)
        self.patch(f"campements/{self.campement['id']}/", {'responsable_id': ancien.personne_id})
        self.assertEqual(self.login(ancien.username).status_code, 403)
        self.login(self.admin.username)
        self.assertEqual(self.get(f"campements/{self.campement['id']}/")['responsable_nom'], 'Compte Ancien')
