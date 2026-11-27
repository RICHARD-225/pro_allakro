"""Refonte client (phase 5) : un seul compte, le Superviseur (code big_boss). Les anciens comptes de responsable de campement
sont désactivés (et leurs sessions ouvertes cessent de valoir), sans être supprimés : le journal garde leurs actions et la
personne reste responsable de ses campements. Le rôle est renommé « Ancien compte de responsable » (inutilisé)."""
from django.db import migrations
from django.db.models import F


def desactiver(apps, schema_editor):
    RoleUtilisateur = apps.get_model('accounts', 'RoleUtilisateur')
    Utilisateur = apps.get_model('accounts', 'Utilisateur')
    Utilisateur.objects.exclude(role__code='big_boss').update(actif=False, token_version=F('token_version') + 1)
    RoleUtilisateur.objects.filter(code='superviseur').update(
        libelle='Ancien compte de responsable', description='Désactivé : un seul compte depuis la refonte client')
    RoleUtilisateur.objects.filter(code='big_boss').update(description='Compte unique, accès complet')


def restaurer_libelles(apps, schema_editor):
    # Les comptes restent désactivés au retour arrière : on ne sait plus lesquels étaient actifs avant.
    RoleUtilisateur = apps.get_model('accounts', 'RoleUtilisateur')
    RoleUtilisateur.objects.filter(code='superviseur').update(libelle='Responsable de campement', description='Saisie des opérations de terrain')


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0006_libelles_roles'),
    ]

    operations = [
        migrations.RunPython(desactiver, restaurer_libelles),
    ]
