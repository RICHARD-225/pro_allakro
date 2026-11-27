from django.apps import AppConfig


class FinancesConfig(AppConfig):
    name = 'apps.finances'

    def ready(self):
        # Travaux comptés dans les dépenses (17 nov. 2026) : dépense d'un travail et statuts tenus à jour
        from django.db.models.signals import post_delete, post_save

        from apps.exploitation.models import Travail

        from . import depenses_travaux as d
        from .models import PaiementCampement

        post_save.connect(d.travail_enregistre, sender=Travail, dispatch_uid='depense_travail')
        post_delete.connect(d.travail_supprime, sender=Travail, dispatch_uid='depense_travail_supprime')
        post_save.connect(d.paiement_change, sender=PaiementCampement, dispatch_uid='statuts_paiement')
        post_delete.connect(d.paiement_change, sender=PaiementCampement, dispatch_uid='statuts_paiement_supprime')
