"""
Lève le blocage de connexion d'un compte (trop d'échecs de mot de passe) sans attendre la fin du délai (15 minutes).
Refonte client : il n'y a plus d'écran Utilisateurs ; la commande se lance sur le serveur.

    python manage.py debloquer_compte admin@allakro.com
"""
from django.core.management.base import BaseCommand, CommandError

from apps.accounts.limitation import debloquer
from apps.accounts.models import Utilisateur


class Command(BaseCommand):
    help = "Lève le blocage de connexion d'un compte (identifiant = adresse e-mail)."

    def add_arguments(self, parser):
        parser.add_argument('identifiant')

    def handle(self, *args, identifiant, **options):
        compte = Utilisateur.objects.filter(username__iexact=identifiant.strip()).first()
        if compte is None:
            raise CommandError(f"Aucun compte {identifiant}.")
        effaces = debloquer(compte.username)
        self.stdout.write(self.style.SUCCESS(f"{compte.username} débloqué : {effaces} échec(s) effacé(s)."))
