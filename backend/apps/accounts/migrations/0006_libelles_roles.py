"""Refonte client (phase 1) : le compte principal (code big_boss) s'appelle « Superviseur » ;
l'ancien rôle superviseur devient « Responsable de campement ». Seuls les libellés changent, pas les codes."""
from django.db import migrations

NOUVEAUX = {'big_boss': 'Superviseur', 'superviseur': 'Responsable de campement'}
ANCIENS = {'big_boss': 'Super admin', 'superviseur': 'Superviseur'}


def appliquer(libelles):
    def _appliquer(apps, schema_editor):
        RoleUtilisateur = apps.get_model('accounts', 'RoleUtilisateur')
        for code, libelle in libelles.items():
            RoleUtilisateur.objects.filter(code=code).update(libelle=libelle)
    return _appliquer


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0005_reinitialisation_notifications'),
    ]

    operations = [
        migrations.RunPython(appliquer(NOUVEAUX), appliquer(ANCIENS)),
    ]
