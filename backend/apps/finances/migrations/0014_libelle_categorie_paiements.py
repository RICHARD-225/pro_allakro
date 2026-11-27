"""Refonte client (phase 4) : la catégorie système des salaires (code CAT-SAL) porte les paiements des campements."""
from django.db import migrations


def renommer(libelle):
    def _renommer(apps, schema_editor):
        CategorieDepense = apps.get_model('finances', 'CategorieDepense')
        CategorieDepense.objects.filter(code='CAT-SAL').update(libelle=libelle)
    return _renommer


class Migration(migrations.Migration):

    dependencies = [
        ('finances', '0013_refonte_suppression_personnel'),
    ]

    operations = [
        migrations.RunPython(renommer('Paiements des campements'), renommer('Salaires et rémunérations')),
    ]
