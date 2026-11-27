"""Mouvements de stock rattachés au campement, plus au bloc (19 nov. 2026)."""

import django.db.models.deletion
from django.db import migrations, models


def campement_du_bloc(apps, schema_editor):
    """Chaque mouvement passe du bloc à son campement (19 nov. 2026 : plus aucun enregistrement par bloc)."""
    Mouvement = apps.get_model('stock', 'MouvementStock')
    for mouvement in Mouvement.objects.filter(bloc__isnull=False).select_related('bloc'):
        Mouvement.objects.filter(pk=mouvement.pk).update(campement_id=mouvement.bloc.campement_id)


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0012_refonte_suppression_personnel'),
        ('exploitation', '0011_paiement_a_la_saisie'),
        ('stock', '0003_contraintes_stock'),
    ]

    operations = [
        migrations.RemoveIndex(
            model_name='mouvementstock',
            name='idx_stock_bloc_date',
        ),
        migrations.AddField(
            model_name='mouvementstock',
            name='campement',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='mouvements_stock', to='core.campement'),
        ),
        migrations.AddIndex(
            model_name='mouvementstock',
            index=models.Index(fields=['campement', 'date_mouvement'], name='idx_stock_campement_date'),
        ),
        migrations.RunPython(campement_du_bloc, migrations.RunPython.noop),
        migrations.RemoveField(
            model_name='mouvementstock',
            name='bloc',
        ),
    ]
