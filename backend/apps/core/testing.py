"""Base commune des tests de l'API (base de test PostgreSQL isolée, créée par les migrations)."""
import html
import io
import re
import zipfile
from datetime import timedelta

from django.contrib.auth.hashers import make_password
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import RoleUtilisateur, Utilisateur
from apps.core.models import Personne
from apps.exploitation.models import TypeTravail

AUJOURDHUI = timezone.localdate()
DEMAIN = (AUJOURDHUI + timedelta(days=1)).isoformat()
HIER = (AUJOURDHUI - timedelta(days=1)).isoformat()
XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


def jour(decalage):
    return (AUJOURDHUI + timedelta(days=decalage)).isoformat()


def lire_classeur(contenu):
    """Noms des feuilles, textes partagés et XML de chaque feuille d'un fichier .xlsx."""
    with zipfile.ZipFile(io.BytesIO(contenu)) as archive:
        noms = re.findall(r'<sheet name="([^"]+)"', archive.read('xl/workbook.xml').decode('utf-8'))
        textes = html.unescape(archive.read('xl/sharedStrings.xml').decode('utf-8'))
        feuilles = {nom: archive.read(f'xl/worksheets/sheet{i}.xml').decode('utf-8') for i, nom in enumerate(noms, start=1)}
    return noms, textes, feuilles


class ApiTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        # Refonte client : un seul compte (le Superviseur) ; un responsable de campement est une personne sans compte
        boss = RoleUtilisateur.objects.create(code='big_boss', libelle='Superviseur')
        p_admin = Personne.objects.create(nom='Admin', prenom='Test')
        cls.admin = Utilisateur.objects.create(personne=p_admin, role=boss, username='admin@test.ci', password_hash=make_password('Motdepasse@1'))
        cls.responsable = Personne.objects.create(nom='Resp', prenom='Test')

    @classmethod
    def creer_second_compte(cls, username='client@test.ci'):
        """Second compte Superviseur (la production peut en avoir deux : le gérant et le client)."""
        personne = Personne.objects.create(nom='Client', prenom='Second')
        return Utilisateur.objects.create(personne=personne, role=cls.admin.role, username=username,
                                          password_hash=make_password('Motdepasse@1'))

    @classmethod
    def creer_ancien_compte(cls, username='ancien@test.ci', actif=True):
        """Ancien compte de responsable de campement (avant la refonte) : il existe en base mais ne se connecte plus."""
        role, _ = RoleUtilisateur.objects.get_or_create(code=RoleUtilisateur.ANCIEN_RESPONSABLE, defaults={'libelle': 'Ancien compte de responsable'})
        personne = Personne.objects.create(nom='Ancien', prenom='Compte')
        return Utilisateur.objects.create(personne=personne, role=role, username=username, actif=actif,
                                          password_hash=make_password('Motdepasse@1'))

    def setUp(self):
        cache.clear()  # compteurs de limitation du débit remis à zéro entre les tests
        self.client = APIClient()
        self.login(self.admin.username)

    def login(self, username, password='Motdepasse@1'):
        self.client.cookies.clear()
        return self.client.post('/api/v1/auth/login/', {'username': username, 'password': password}, format='json')

    def post(self, url, data, status=201):
        response = self.client.post(f'/api/v1/{url}', data, format='json')
        self.assertEqual(response.status_code, status, response.content.decode())
        return response.json()

    def patch(self, url, data, status=200):
        response = self.client.patch(f'/api/v1/{url}', data, format='json')
        self.assertEqual(response.status_code, status, response.content.decode())
        return response.json()

    def get(self, url):
        response = self.client.get(f'/api/v1/{url}')
        self.assertEqual(response.status_code, 200, response.content.decode())
        return response.json()

    def delete(self, url, status=204):
        response = self.client.delete(f'/api/v1/{url}')
        self.assertEqual(response.status_code, status, response.content.decode())
        return response

    @staticmethod
    def activite(libelle):
        return TypeTravail.objects.get(libelle=libelle).pk

    @staticmethod
    def unite_activite(libelle, unite):
        """Une activité = une seule unité (17 nov. 2026) : fixe l'unité d'une activité avant de la saisir dans celle-ci."""
        TypeTravail.objects.filter(libelle=libelle).update(unite_par_defaut=unite)

    # Petit référentiel : 1 plantation, 1 campement (responsable : une personne sans compte),
    # 2 blocs : A1 (20 ha, 2 860 plants) et A2 (20 ha, 2 000 plants). Refonte client : plus de personnel ni d'équipes.
    def referentiel(self):
        self.plantation = self.post('plantations/', {'nom': 'Nord', 'superficie': 100})
        self.campement = self.post('campements/', {'nom': 'Camp A', 'plantation_id': self.plantation['id'], 'superficie': 60,
                                                   'responsable_id': self.responsable.pk})
        self.bloc = self.post('blocs/', {'nom': 'A1', 'campement_id': self.campement['id'], 'superficie': 20, 'nombre_plantes': 2860})
        self.bloc2 = self.post('blocs/', {'nom': 'A2', 'campement_id': self.campement['id'], 'superficie': 20, 'nombre_plantes': 2000})

    def categorie_depense(self, libelle):
        """Catégorie de dépense proposée d'office (Carburant, Salaires…) ou déjà créée, par son libellé."""
        return next(c for c in self.get('categories-depenses/') if c['libelle'] == libelle)

    def creer_travail(self, activite='OUVERTURES', status=201, **valeurs):
        """Saisie d'activité sur un bloc (par défaut : A1, hier, 10 plants × 1 000 = 10 000 FCFA)."""
        donnees = {'type_travail_id': self.activite(activite), 'bloc_id': self.bloc['id'], 'date_travail': HIER,
                   'unite': 'plantes', 'quantite': 10, 'prix_unitaire': 1000}
        donnees.update(valeurs)
        return self.post('travaux/', donnees, status=status)
