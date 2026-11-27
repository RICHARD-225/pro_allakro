"""
Plus d'avance à la saisie d'une activité (21 nov. 2026) : une saisie est toujours payée en totalité.

Les anciens paiements d'avance restent des paiements du campement (montant et reçu inchangés) mais ne sont plus
rattachés à leur saisie : ils règlent les travaux dus du campement, les plus anciens d'abord. Le statut « Avance » d'une
dépense s'appelle désormais « Payée en partie ».
"""
from django.db import migrations, models


def detacher_avances(apps, schema_editor):
    PaiementCampement = apps.get_model('finances', 'PaiementCampement')
    Travail = apps.get_model('exploitation', 'Travail')
    avances = PaiementCampement.objects.filter(est_avance=True).values_list('pk', flat=True)
    Travail.objects.filter(paiement_saisie_id__in=list(avances)).update(paiement_saisie=None)


class Migration(migrations.Migration):

    dependencies = [
        ('finances', '0017_depenses_par_campement_previsions'),
        ('exploitation', '0011_paiement_a_la_saisie'),
    ]

    operations = [
        migrations.RunPython(detacher_avances, migrations.RunPython.noop),
        migrations.RemoveField(model_name='paiementcampement', name='est_avance'),
        migrations.AlterField(
            model_name='depense', name='statut',
            field=models.CharField(choices=[('A_PAYER', 'À payer'), ('AVANCE', 'Payée en partie'), ('PAYEE', 'Payée')],
                                   default='PAYEE', max_length=15),
        ),
    ]
