"""
Définit un nouveau mot de passe pour un compte, depuis le serveur (secours quand le courrier « mot de passe oublié » n'est pas
configuré). Refonte client : il n'y a plus d'écran Utilisateurs pour le faire dans l'application.

    python manage.py definir_mot_de_passe admin@allakro.com                       # mot de passe demandé (non affiché)
    python manage.py definir_mot_de_passe admin@allakro.com --depuis-variable MDP  # lu dans la variable d'environnement MDP

Le mot de passe n'est jamais affiché ; il respecte la règle de l'application. Les sessions ouvertes du compte sont fermées
et son blocage de connexion éventuel est levé.
"""
import os
from getpass import getpass

from django.contrib.auth.hashers import make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db.models import F

from apps.accounts.limitation import debloquer
from apps.accounts.models import Utilisateur


class Command(BaseCommand):
    help = "Définit le mot de passe d'un compte (identifiant = adresse e-mail) ; le mot de passe n'est jamais affiché."

    def add_arguments(self, parser):
        parser.add_argument('identifiant')
        parser.add_argument('--depuis-variable', metavar='NOM', help="Lit le mot de passe dans cette variable d'environnement.")

    def handle(self, *args, identifiant, depuis_variable=None, **options):
        compte = Utilisateur.objects.filter(username__iexact=identifiant.strip()).first()
        if compte is None:
            raise CommandError(f"Aucun compte {identifiant}.")
        if depuis_variable:
            mot_de_passe = os.environ.get(depuis_variable, '')
            if not mot_de_passe:
                raise CommandError(f"La variable {depuis_variable} est vide ou absente.")
        else:
            mot_de_passe = getpass('Nouveau mot de passe : ')
            if getpass('Confirmation : ') != mot_de_passe:
                raise CommandError("Les deux saisies diffèrent : rien n'a changé.")
        try:
            validate_password(mot_de_passe)
        except ValidationError as erreur:
            raise CommandError(f"Mot de passe refusé : {' '.join(erreur.messages)}")
        Utilisateur.objects.filter(pk=compte.pk).update(password_hash=make_password(mot_de_passe),
                                                        token_version=F('token_version') + 1)
        debloquer(compte.username)
        self.stdout.write(self.style.SUCCESS(f"Mot de passe de {compte.username} modifié ; ses sessions ouvertes sont fermées."))
