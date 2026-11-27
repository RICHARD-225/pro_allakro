"""
Dépenses par campement (19 nov. 2026) : plus de bloc sur une dépense saisie ou d'achat (seule la dépense d'un travail
garde le bloc de son travail) ; campement facultatif pour une prévision commune à tous les campements ; catégories
proposées d'office, dont « Salaires ».
"""
import django.db.models.deletion
from django.db import migrations, models


def sans_bloc_et_categories(apps, schema_editor):
    from apps.core.utils import next_code
    from apps.finances.categories import installer

    Depense = apps.get_model('finances', 'Depense')
    Depense.objects.filter(travail__isnull=True, bloc__isnull=False).update(bloc=None)
    installer(apps.get_model('finances', 'CategorieDepense'), next_code)


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0012_refonte_suppression_personnel'),
        ('finances', '0016_travaux_dans_depenses'),
    ]

    operations = [
        migrations.AlterField(
            model_name='depense',
            name='campement',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='depenses', to='core.campement'),
        ),
        migrations.RunPython(sans_bloc_et_categories, migrations.RunPython.noop),
    ]
