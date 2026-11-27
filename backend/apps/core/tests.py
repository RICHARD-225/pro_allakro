"""Exploitation (plantations, campements, blocs) et responsables de campement : validations et unicité en base."""
from django.db import IntegrityError, transaction

from apps.core.models import Personne
from apps.core.testing import ApiTestCase


class ExploitationTests(ApiTestCase):
    def test_codes_automatiques(self):
        self.referentiel()
        self.assertEqual([self.bloc['code'], self.bloc2['code']], ['BLC-001', 'BLC-002'])
        personne = self.post('personnes/', {'prenom': 'Awa', 'nom': 'Koné'})
        self.assertEqual(personne['matricule'], 'MAT-0003')  # 2 personnes déjà créées pour les comptes

    def test_superficie_calculee_a_partir_des_blocs(self):
        """Plantation et campement n'ont pas de superficie saisie : c'est la somme de leurs blocs (aucune contrainte entre niveaux)."""
        self.referentiel()  # un campement avec deux blocs de 20 ha
        self.assertEqual(float(self.get(f"campements/{self.campement['id']}/")['superficie']), 40)
        self.assertEqual(float(self.get(f"plantations/{self.plantation['id']}/")['superficie']), 40)
        # Un second campement avec un bloc de 3 000 ha : aucune limite n'est imposée, les sommes suivent
        autre = self.post('campements/', {'nom': 'Camp B', 'plantation_id': self.plantation['id'], 'responsable_id': self.admin.personne_id})
        self.assertEqual(float(autre['superficie']), 0)
        self.post('blocs/', {'nom': 'B1', 'campement_id': autre['id'], 'superficie': 3000, 'nombre_plantes': 10})
        campements = {c['id']: c for c in self.get('campements/')}
        self.assertEqual(float(campements[self.campement['id']]['superficie']), 40)
        self.assertEqual(float(campements[autre['id']]['superficie']), 3000)
        self.assertEqual(campements[self.campement['id']]['nb_blocs'], 2)  # le comptage n'est pas multiplié par la jointure
        plantation = next(p for p in self.get('plantations/') if p['id'] == self.plantation['id'])
        self.assertEqual(float(plantation['superficie']), 3040)
        self.assertEqual(plantation['nb_campements'], 2)
        # Une superficie envoyée pour une plantation ou un campement est ignorée
        self.assertEqual(float(self.patch(f"plantations/{self.plantation['id']}/", {'superficie': 1})['superficie']), 3040)
        # Modifier un bloc met à jour les totaux
        self.patch(f"blocs/{self.bloc['id']}/", {'superficie': 30})
        self.assertEqual(float(self.get(f"campements/{self.campement['id']}/")['superficie']), 50)

    def test_nom_de_bloc_unique_dans_le_campement(self):
        self.referentiel()
        errors = self.post('blocs/', {'nom': 'a1', 'campement_id': self.campement['id'], 'superficie': 1, 'nombre_plantes': 1}, status=400)
        self.assertIn('nom', errors)

    def test_nombre_de_plantes_obligatoire_valide_et_modifiable(self):
        self.referentiel()
        base = {'nom': 'A3', 'campement_id': self.campement['id'], 'superficie': 10}
        self.assertIn('nombre_plantes', self.post('blocs/', base, status=400))
        self.assertIn('nombre_plantes', self.post('blocs/', {**base, 'nombre_plantes': -5}, status=400))
        self.assertIn('nombre_plantes', self.post('blocs/', {**base, 'nombre_plantes': 'beaucoup'}, status=400))
        bloc = self.post('blocs/', {**base, 'nombre_plantes': 1430})
        self.assertEqual(bloc['nombre_plantes'], 1430)
        self.assertEqual(self.patch(f"blocs/{bloc['id']}/", {'nombre_plantes': 1500})['nombre_plantes'], 1500)
        self.assertEqual(next(b for b in self.get('blocs/') if b['id'] == bloc['id'])['nombre_plantes'], 1500)

    def test_superficie_obligatoire_pour_un_bloc_et_localisation(self):
        self.referentiel()
        plantation = self.post('plantations/', {'nom': 'Sans surface'})
        self.assertEqual(float(plantation['superficie']), 0)  # aucun bloc : superficie calculée nulle
        campement = self.post('campements/', {'nom': 'Camp libre', 'plantation_id': plantation['id'],
                                              'responsable_id': self.admin.personne_id, 'localisation': 'Route de Daloa'})
        self.assertEqual(campement['localisation'], 'Route de Daloa')
        base = {'nom': 'B9', 'campement_id': campement['id'], 'nombre_plantes': 10}
        self.assertIn('superficie', self.post('blocs/', base, status=400))
        self.assertIn('superficie', self.post('blocs/', {**base, 'superficie': 0}, status=400))
        bloc = self.post('blocs/', {**base, 'superficie': 5, 'localisation': 'Secteur nord'})
        self.assertEqual(bloc['localisation'], 'Secteur nord')
        self.assertEqual(next(b for b in self.get('blocs/') if b['id'] == bloc['id'])['localisation'], 'Secteur nord')

    def test_modifier_et_supprimer_une_plantation(self):
        plantation = self.post('plantations/', {'nom': 'Sud', 'superficie': 10})
        self.assertEqual(self.patch(f"plantations/{plantation['id']}/", {'nom': 'Sud-Ouest'})['nom'], 'Sud-Ouest')
        self.delete(f"plantations/{plantation['id']}/")
        # Une plantation utilisée par un campement ne se supprime pas (message clair, pas d'erreur serveur)
        self.referentiel()
        response = self.delete(f"plantations/{self.plantation['id']}/", status=400)
        self.assertIn('Suppression impossible', response.json()['detail'])


class ResponsablesTests(ApiTestCase):
    """Refonte client : une personne est un responsable de campement (prénom, nom, téléphone), sans compte obligatoire."""

    def setUp(self):
        super().setUp()
        self.referentiel()

    def test_un_responsable_sans_compte_dirige_un_campement(self):
        responsable = self.post('personnes/', {'prenom': 'Awa', 'nom': 'Koné', 'telephone': '07 55 44 33 22'})
        self.assertEqual((responsable['nom_complet'], responsable['compte'], responsable['campements']), ('Awa Koné', None, []))
        for champ in ('bloc_id', 'campement_id', 'fonction_libelle', 'date_embauche'):
            self.assertNotIn(champ, responsable)
        campement = self.post('campements/', {'nom': 'Camp B', 'plantation_id': self.plantation['id'],
                                              'responsable_id': responsable['id']})
        self.assertEqual(campement['responsable_nom'], 'Awa Koné')
        proposes = {p['id']: p for p in self.get('campements/responsables/')}
        self.assertEqual((proposes[responsable['id']]['campements'], proposes[responsable['id']]['role']), (['Camp B'], None))
        self.assertIn(self.responsable.pk, proposes)

    def test_une_personne_n_existe_qu_une_fois(self):
        self.post('personnes/', {'prenom': 'Awa', 'nom': 'Koné', 'telephone': '07 00 00 00 01'})
        errors = self.post('personnes/', {'nom': ' KONÉ ', 'prenom': 'awa'}, status=400)
        self.assertIn('existe déjà', errors['nom'][0])
        errors = self.post('personnes/', {'nom': 'Autre', 'prenom': 'Personne', 'telephone': '0700000001'}, status=400)
        self.assertIn('telephone', errors)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Personne.objects.create(nom='koné', prenom='AWA')

    def test_un_responsable_ne_se_desactive_pas_tant_qu_il_gere_un_campement(self):
        responsable = self.post('personnes/', {'prenom': 'Awa', 'nom': 'Koné'})
        self.patch(f"campements/{self.campement['id']}/", {'responsable_id': responsable['id']})
        self.assertIn('actif', self.patch(f"personnes/{responsable['id']}/", {'actif': False}, status=400))
        self.patch(f"campements/{self.campement['id']}/", {'responsable_id': self.responsable.pk})
        self.assertFalse(self.patch(f"personnes/{responsable['id']}/", {'actif': False})['actif'])
        # Une personne désactivée ne peut pas devenir responsable
        self.assertIn('responsable_id', self.patch(f"campements/{self.campement['id']}/", {'responsable_id': responsable['id']}, status=400))
