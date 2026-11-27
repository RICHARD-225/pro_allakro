"""Période (AAAA-MM) et périmètre (toute l'exploitation ou un campement) d'un rapport, lus dans les paramètres de la requête."""
from django.utils.text import slugify
from rest_framework import serializers

from apps.core.models import Campement
from apps.core.utils import ids_campements, parse_periode
from apps.core.validators import libelle_periode


class Perimetre:
    """Filtres communs à toutes les feuilles (par campement : plus de filtre par bloc) ; sans période = tout l'historique."""

    bloc = None  # plus de périmètre « bloc » (19 nov. 2026)

    def __init__(self, periode=None, campement_id=None):
        self.periode = periode or None
        self.debut = self.fin = None
        if self.periode:
            try:
                self.debut, self.fin = parse_periode(self.periode)
            except Exception:
                raise serializers.ValidationError({'periode': 'Période invalide (format attendu : AAAA-MM).'})

        # « Tous mes campements » (responsable de plusieurs campements) : une liste d'identifiants
        liste = campement_id if isinstance(campement_id, (list, tuple)) else None
        if liste is not None:
            campement_id = None
        if campement_id and not str(campement_id).isdigit():
            raise serializers.ValidationError({'campement_id': 'Identifiant invalide.'})

        self.campement = None
        self.campements = None  # plusieurs campements (vue globale d'un responsable) ; None sinon
        if campement_id:
            self.campement = Campement.objects.filter(pk=campement_id).first()
            if self.campement is None:
                raise serializers.ValidationError({'campement_id': 'Élément introuvable.'})
        elif liste:
            self.campements = list(Campement.objects.filter(pk__in=ids_campements(liste)).order_by('nom'))

    @classmethod
    def depuis_parametres(cls, params):
        return cls(params.get('periode'), params.get('campement_id'))

    # --- Libellés ---
    @property
    def libelle_periode(self):
        return libelle_periode(self.periode) if self.periode else 'Toutes les périodes'

    @property
    def libelle_perimetre(self):
        if self.campement:
            return self.campement.nom
        if self.campements:
            return "Mes campements : " + ", ".join(c.nom for c in self.campements)
        return "Toute l'exploitation"

    @property
    def nom_fichier(self):
        suffixe = f"_{slugify(self.campement.nom)}" if self.campement else ('_mes-campements' if self.campements else '')
        return f"ALLAKRO_Rapport_{self.periode or 'complet'}{suffixe}.xlsx"

    # --- Filtres ---
    def filtrer(self, queryset, bloc=None, campement='campement_id'):
        if self.campement:
            return queryset.filter(**{campement: self.campement.pk})
        if self.campements:
            return queryset.filter(**{f'{campement}__in': [c.pk for c in self.campements]})
        return queryset

    def sur_periode(self, queryset, champ):
        return queryset.filter(**{f'{champ}__range': (self.debut, self.fin)}) if self.debut else queryset
