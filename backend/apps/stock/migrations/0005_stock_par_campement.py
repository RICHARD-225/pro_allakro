"""
Le stock se tient par campement (21 nov. 2026) : chaque mouvement a un campement. Un ancien mouvement sans campement
(il n'y en a plus depuis stock.0004) est rattaché au premier campement, par nom, pour ne perdre aucune quantité.
"""
import django.db.models.deletion
from django.db import migrations, models


def rattacher(apps, schema_editor):
    MouvementStock = apps.get_model('stock', 'MouvementStock')
    Campement = apps.get_model('core', 'Campement')
    orphelins = MouvementStock.objects.filter(campement__isnull=True)
    if orphelins.exists():
        premier = Campement.objects.order_by('nom', 'pk').first()
        if premier is None:
            orphelins.delete()
        else:
            orphelins.update(campement=premier)


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0012_refonte_suppression_personnel'),
        ('stock', '0004_mouvements_par_campement'),
    ]

    operations = [
        migrations.RunPython(rattacher, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='mouvementstock', name='campement',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='mouvements_stock',
                                    to='core.campement'),
        ),
    ]
