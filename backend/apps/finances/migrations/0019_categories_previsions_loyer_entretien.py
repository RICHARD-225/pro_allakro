"""
Catégories de la rubrique « Prévisions » comme la feuille du client (27 nov. 2026) : Loyer, Carburant, Communication,
Entretien. Seules les catégories absentes sont créées (une catégorie du même nom, quelle que soit sa rubrique, est gardée
telle quelle : on change sa rubrique depuis « Catégories dépenses »).
"""
from django.db import migrations


def installer_categories(apps, schema_editor):
    from apps.core.utils import next_code
    from apps.finances.categories import installer

    installer(apps.get_model('finances', 'CategorieDepense'), next_code)


class Migration(migrations.Migration):

    dependencies = [
        ('finances', '0018_sans_avance_a_la_saisie'),
    ]

    operations = [
        migrations.RunPython(installer_categories, migrations.RunPython.noop),
    ]
