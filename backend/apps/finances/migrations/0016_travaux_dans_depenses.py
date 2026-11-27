"""
Travaux comptés dans les dépenses (17 nov. 2026) : une dépense par saisie d'activité valide (catégorie « Travaux des
campements »), statut À payer / Avance / Payée selon les paiements du campement ; les paiements n'ont plus de dépense.
Rubrique du rapport du mois sur les catégories.
"""
from decimal import Decimal

import django.db.models.deletion
from django.db import migrations, models


def travaux_en_depenses(apps, schema_editor):
    Depense = apps.get_model('finances', 'Depense')
    Categorie = apps.get_model('finances', 'CategorieDepense')
    Paiement = apps.get_model('finances', 'PaiementCampement')
    Travail = apps.get_model('exploitation', 'Travail')
    # 1. Les paiements ne sont plus des dépenses
    ids = list(Paiement.objects.exclude(depense=None).values_list('depense_id', flat=True))
    Paiement.objects.update(depense=None)
    Depense.objects.filter(pk__in=ids).delete()
    ancienne = Categorie.objects.filter(code='CAT-SAL').first()
    if ancienne is not None and not Depense.objects.filter(categorie=ancienne).exists():
        ancienne.delete()
    # 2. Une dépense par travail valide
    categorie, _ = Categorie.objects.get_or_create(code='CAT-TRV', defaults={'libelle': 'Travaux des campements', 'actif': True})
    campements = set()
    for t in Travail.objects.exclude(statut='ANNULE').select_related('type_travail', 'bloc'):
        nom = t.activite_autre if (t.activite_autre and t.type_travail.precision_requise) else t.type_travail.libelle
        Depense.objects.create(
            travail=t, categorie=categorie, bloc=t.bloc, campement_id=t.bloc.campement_id, date_depense=t.date_travail,
            designation=f"{nom} — {t.bloc.nom}"[:255], quantite=t.quantite, unite=t.unite, prix_unitaire=t.prix_unitaire,
            montant_total=t.montant_total, observation=t.observation, statut='A_PAYER')
        campements.add(t.bloc.campement_id)
    # 3. Statuts : paiements valides imputés aux travaux les plus anciens d'abord
    for campement_id in campements:
        reste = sum((p.montant for p in Paiement.objects.filter(campement_id=campement_id, annule=False)), Decimal('0'))
        for d in Depense.objects.filter(campement_id=campement_id, travail__isnull=False).order_by('date_depense', 'travail_id'):
            d.statut = 'PAYEE' if reste >= d.montant_total else ('AVANCE' if reste > 0 else 'A_PAYER')
            reste = max(reste - d.montant_total, Decimal('0'))
            d.save(update_fields=['statut'])


class Migration(migrations.Migration):

    dependencies = [
        ('exploitation', '0010_une_unite_par_activite'),
        ('finances', '0015_suppression_bilan_mensuel'),
    ]

    operations = [
        migrations.AddField(
            model_name='categoriedepense',
            name='rubrique',
            field=models.CharField(choices=[('PLANTATION', 'Dépenses plantation'), ('PREVISIONS', 'Prévisions')], default='PLANTATION', max_length=20),
        ),
        migrations.AddField(
            model_name='depense',
            name='travail',
            field=models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='depense', to='exploitation.travail'),
        ),
        migrations.AlterField(
            model_name='depense',
            name='statut',
            field=models.CharField(choices=[('A_PAYER', 'À payer'), ('AVANCE', 'Avance'), ('PAYEE', 'Payée')], default='PAYEE', max_length=15),
        ),
        migrations.RunPython(travaux_en_depenses, migrations.RunPython.noop),
    ]
