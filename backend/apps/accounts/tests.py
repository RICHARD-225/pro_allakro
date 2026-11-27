"""Authentification, compte unique, mots de passe, limitation des tentatives de connexion, journal."""
from django.core.cache import cache

from apps.accounts import jetons
from apps.accounts.models import Journal, TentativeConnexion, Utilisateur
from apps.core.testing import ApiTestCase


class AuthTests(ApiTestCase):
    def test_acces_refuse_sans_connexion(self):
        self.client.cookies.clear()
        self.assertEqual(self.client.get('/api/v1/plantations/').status_code, 401)

    def test_connexion_cookie_httponly_et_profil(self):
        response = self.login('ADMIN@test.ci')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.cookies['allakro_access']['httponly'])
        self.assertEqual(self.get('auth/me/')['role'], 'big_boss')
        self.assertTrue(Journal.objects.filter(action='Connexion').exists())

    def test_mauvais_mot_de_passe_et_compte_desactive(self):
        self.assertEqual(self.login(self.admin.username, 'faux').status_code, 401)
        Utilisateur.objects.filter(pk=self.admin.pk).update(actif=False)
        self.assertEqual(self.login(self.admin.username).status_code, 403)

    def test_rafraichissement_du_jeton(self):
        self.assertEqual(self.client.post('/api/v1/auth/refresh/').status_code, 200)

    def test_un_seul_compte_les_anciens_comptes_de_responsable_ne_se_connectent_plus(self):
        """Refonte client : seul le Superviseur se connecte ; un ancien compte de responsable est refusé, même actif."""
        ancien = self.creer_ancien_compte()
        reponse = self.login(ancien.username)
        self.assertEqual(reponse.status_code, 403)
        self.assertIn('désactivé', reponse.json()['detail'])
        # Un jeton émis avant la refonte ne vaut plus rien non plus
        _, acces = jetons.emettre(ancien)
        self.client.cookies.clear()
        self.assertEqual(self.client.get('/api/v1/plantations/', HTTP_AUTHORIZATION=f'Bearer {acces}').status_code, 401)

    def test_plus_de_gestion_des_comptes(self):
        for url in ('utilisateurs/', 'roles/'):
            self.assertEqual(self.client.get(f'/api/v1/{url}').status_code, 404)
        self.assertEqual(self.client.post('/api/v1/utilisateurs/', {'email': 'x@test.ci'}, format='json').status_code, 404)

    def test_le_superviseur_a_tous_les_droits(self):
        self.referentiel()
        categorie = self.categorie_depense('Carburant')
        self.assertEqual(self.client.get('/api/v1/journal/').status_code, 200)
        self.delete(f"categories-depenses/{categorie['id']}/")
        self.delete(f"blocs/{self.bloc2['id']}/")

    def test_changement_de_mot_de_passe(self):
        url = 'auth/mot-de-passe/'
        errors = self.post(url, {'ancien_mot_de_passe': 'faux', 'nouveau_mot_de_passe': 'Nouveau@2025', 'confirmation': 'Nouveau@2025'}, status=400)
        self.assertIn('ancien_mot_de_passe', errors)
        errors = self.post(url, {'ancien_mot_de_passe': 'Motdepasse@1', 'nouveau_mot_de_passe': 'Nouveau@2025', 'confirmation': 'Autre@2025'}, status=400)
        self.assertIn('confirmation', errors)
        self.post(url, {'ancien_mot_de_passe': 'Motdepasse@1', 'nouveau_mot_de_passe': 'Nouveau@2025', 'confirmation': 'Nouveau@2025'}, status=200)
        self.assertEqual(self.login(self.admin.username, 'Motdepasse@1').status_code, 401)
        self.assertEqual(self.login(self.admin.username, 'Nouveau@2025').status_code, 200)

    def test_mot_de_passe_trop_faible_refuse(self):
        errors = self.post('auth/mot-de-passe/', {'ancien_mot_de_passe': 'Motdepasse@1', 'nouveau_mot_de_passe': '1234',
                                                  'confirmation': '1234'}, status=400)
        self.assertIn('nouveau_mot_de_passe', errors)

    def test_journal_des_actions(self):
        self.referentiel()
        actions = set(Journal.objects.values_list('action', flat=True))
        self.assertTrue({'Connexion', 'Création'} <= actions)


class LimitationTests(ApiTestCase):
    def test_compte_bloque_apres_cinq_echecs(self):
        for _ in range(5):
            self.assertEqual(self.login(self.admin.username, 'mauvais').status_code, 401)
        # Même avec le bon mot de passe, le compte est bloqué temporairement
        response = self.login(self.admin.username)
        self.assertEqual(response.status_code, 429)
        self.assertIn('Trop de tentatives', response.json()['detail'])
        self.assertTrue(response.has_header('Retry-After'))
        self.assertEqual(TentativeConnexion.objects.filter(identifiant=self.admin.username, reussie=False).count(), 5)

    def test_reussite_remet_le_compteur_a_zero(self):
        for _ in range(4):
            self.login(self.admin.username, 'mauvais')
        self.assertEqual(self.login(self.admin.username).status_code, 200)
        cache.clear()  # on ne teste ici que le blocage par compte, pas le débit par adresse IP
        for _ in range(4):
            self.assertEqual(self.login(self.admin.username, 'mauvais').status_code, 401)
        self.assertEqual(self.login(self.admin.username).status_code, 200)

    def test_debit_limite_par_adresse_ip(self):
        cache.clear()
        statuts = [self.login(f'inconnu{i}@test.ci', 'x').status_code for i in range(11)]
        self.assertEqual(statuts[:10], [401] * 10)
        self.assertEqual(statuts[10], 429)
