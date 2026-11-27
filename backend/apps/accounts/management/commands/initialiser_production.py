"""
Premier démarrage d'une base vide (hébergement sans terminal, ex. Render gratuit) : crée le rôle et les comptes Superviseur
décrits par des variables d'environnement. Sans danger à chaque démarrage : un compte déjà présent n'est jamais modifié.

    BIG_BOSS_1_EMAIL, BIG_BOSS_1_MOT_DE_PASSE, BIG_BOSS_1_PRENOM, BIG_BOSS_1_NOM
    BIG_BOSS_2_EMAIL, BIG_BOSS_2_MOT_DE_PASSE, BIG_BOSS_2_PRENOM, BIG_BOSS_2_NOM   (facultatif : second compte, ex. le client)

Les mots de passe ne sont jamais affichés. Ils doivent respecter la règle de l'application (10 caractères, majuscule,
minuscule, chiffre) ; sinon le compte n'est pas créé et la commande échoue avec un message clair.

Mot de passe oublié sans courrier ni terminal (refonte client : plus d'écran Utilisateurs) : mettre
BIG_BOSS_n_REINITIALISER=oui avec le nouveau BIG_BOSS_n_MOT_DE_PASSE, redémarrer, PUIS retirer BIG_BOSS_n_REINITIALISER
(sinon le mot de passe est remis à chaque démarrage). Les sessions ouvertes du compte sont fermées et son blocage levé.
"""
import os

from django.contrib.auth.hashers import make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import F

from apps.accounts.limitation import debloquer
from apps.accounts.models import RoleUtilisateur, Utilisateur
from apps.core.models import Personne

# Refonte client : un seul compte, le Superviseur ; les responsables de campement n'ont pas de compte
ROLES = (
    (RoleUtilisateur.BIG_BOSS, 'Superviseur', 'Compte unique, accès complet'),
)


class Command(BaseCommand):
    help = "Crée le rôle et les comptes Superviseur d'une base vide à partir des variables BIG_BOSS_1_* et BIG_BOSS_2_*."

    def handle(self, *args, **options):
        for code, libelle, description in ROLES:
            # update_or_create : un libellé changé dans le code (ex. « Super admin » devenu « Superviseur ») est repris à chaque démarrage
            _, cree = RoleUtilisateur.objects.update_or_create(code=code, defaults={'libelle': libelle, 'description': description})
            if cree:
                self.stdout.write(f"Rôle créé : {libelle}")
        role = RoleUtilisateur.objects.get(code=RoleUtilisateur.BIG_BOSS)

        configures = 0
        for numero in (1, 2):
            lire = lambda nom: os.environ.get(f'BIG_BOSS_{numero}_{nom}', '').strip()  # noqa: E731
            email = lire('EMAIL').lower()
            if not email:
                continue
            configures += 1
            mot_de_passe = os.environ.get(f'BIG_BOSS_{numero}_MOT_DE_PASSE', '')
            existant = Utilisateur.objects.filter(username=email).first()
            if existant is not None and lire('REINITIALISER').lower() != 'oui':
                self.stdout.write(f"Compte Superviseur {numero} déjà présent : inchangé.")
                continue
            if not mot_de_passe:
                raise CommandError(f"BIG_BOSS_{numero}_MOT_DE_PASSE est obligatoire pour le compte {email}.")
            try:
                validate_password(mot_de_passe)
            except ValidationError as erreur:
                raise CommandError(f"Mot de passe du compte Superviseur {numero} refusé : {' '.join(erreur.messages)}")
            if existant is not None:
                Utilisateur.objects.filter(pk=existant.pk).update(password_hash=make_password(mot_de_passe), actif=True,
                                                                  token_version=F('token_version') + 1)
                debloquer(existant.username)
                self.stdout.write(self.style.WARNING(
                    f"Mot de passe du compte Superviseur {numero} réinitialisé ({email}) : retirez BIG_BOSS_{numero}_REINITIALISER."))
                continue
            with transaction.atomic():
                personne = Personne.objects.create(prenom=lire('PRENOM') or 'Super', nom=lire('NOM') or 'admin')
                Utilisateur.objects.create(personne=personne, role=role, username=email, password_hash=make_password(mot_de_passe))
            self.stdout.write(self.style.SUCCESS(f"Compte Superviseur {numero} créé : {email}"))

        if not configures and not Utilisateur.objects.exists():
            self.stdout.write(self.style.WARNING(
                "Aucun compte n'existe et aucune variable BIG_BOSS_1_EMAIL n'est définie : personne ne pourra se connecter."))
