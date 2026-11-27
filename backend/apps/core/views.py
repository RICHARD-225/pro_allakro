from decimal import Decimal

from django.db.models import Count, DecimalField, OuterRef, Subquery, Sum, Value
from django.db.models.functions import Coalesce
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from rest_framework import serializers

from apps.accounts.audit import BaseViewSet, log_action
from apps.core.utils import normaliser_espaces

from . import parametres, services
from .models import Bloc, Campement, Personne, Plantation
from .serializers import BlocSerializer, CampementSerializer, PersonneSerializer, PlantationSerializer
from .unites import UNITE_PAR_DEFAUT, UNITES


def somme_blocs(champ):
    """Sous-requête : somme des superficies des blocs dont `champ` (ex. campement) désigne la ligne courante (0 s'il n'y en a pas)."""
    total = Bloc.objects.filter(**{champ: OuterRef('pk')}).order_by().values(champ).annotate(t=Sum('superficie')).values('t')[:1]
    decimal = DecimalField(max_digits=14, decimal_places=2)
    return Coalesce(Subquery(total, output_field=decimal), Value(Decimal('0')), output_field=decimal)


class PlantationViewSet(BaseViewSet):
    queryset = Plantation.objects.annotate(
        nb_campements=Count('campements', distinct=True), superficie_calculee=somme_blocs('campement__plantation'),
    ).order_by('nom')
    serializer_class = PlantationSerializer
    audit_label = 'Plantation'
    ordre_defaut = ('-date_creation', '-id')


class CampementViewSet(BaseViewSet):
    queryset = Campement.objects.select_related('plantation', 'responsable').annotate(
        nb_blocs=Count('blocs', distinct=True), superficie_calculee=somme_blocs('campement'),
    ).order_by('nom')
    serializer_class = CampementSerializer
    audit_label = 'Campement'
    filter_map = {'plantation_id': 'plantation_id'}
    ordre_defaut = ('-date_creation', '-id')

    @action(detail=False, methods=['get'])
    def responsables(self, request):
        """
        Personnes proposées comme responsables (refonte client) : toute personne active, avec ou sans compte, et les
        campements qu'elle gère déjà. Une personne se crée depuis la fenêtre du campement (prénom, nom, téléphone).
        """
        donnees = []
        for p in Personne.objects.filter(actif=True).select_related('utilisateur__role').prefetch_related('campements_responsable').order_by('nom', 'prenom'):
            compte = getattr(p, 'utilisateur', None)
            donnees.append({'id': p.pk, 'prenom': p.prenom, 'nom': p.nom, 'telephone': p.telephone,
                            'role': compte.role.code if compte else None,
                            'role_libelle': compte.role.libelle if compte else 'Responsable de campement',
                            'campements': sorted(c.nom for c in p.campements_responsable.all())})
        return Response(donnees)


class BlocViewSet(BaseViewSet):
    queryset = Bloc.objects.select_related('campement__plantation').order_by('code')
    serializer_class = BlocSerializer
    audit_label = 'Bloc'
    filter_map = {'campement_id': 'campement_id'}
    ordre_defaut = ('-date_creation', '-id')

    def describe(self, instance):
        return f"{instance.nom} ({instance.campement.nom}, {instance.nombre_plantes} plantes)"


class PersonneViewSet(BaseViewSet):
    """Responsables de campement (prénom, nom, téléphone). L'écran « Personnes » a disparu : ils se gèrent depuis les campements."""

    serializer_class = PersonneSerializer
    audit_label = 'Personne'
    ordre_defaut = ('nom', 'prenom')
    search_fields = ('nom', 'prenom', 'telephone')
    ordering_fields = {'nom': ('nom', 'prenom')}

    def get_queryset(self):
        self.queryset = services.personnes_queryset()
        queryset = super().get_queryset()
        actif = self.request.query_params.get('actif')
        if actif in ('true', 'false'):
            queryset = queryset.filter(actif=actif == 'true')
        return queryset

    def describe(self, instance):
        return instance.nom_complet


class ReglagesRapportsView(APIView):
    """
    GET / PATCH reglages-rapports/ : « Fait à … » et signataire des rapports imprimés, réglés une fois dans les Paramètres
    (valeurs vides acceptées : le rapport porte alors la date seule et le nom du compte).
    """

    permission_classes = [IsAuthenticated]

    class Entree(serializers.Serializer):
        lieu = serializers.CharField(required=False, allow_blank=True, max_length=parametres.LONGUEUR_MAX)
        signataire = serializers.CharField(required=False, allow_blank=True, max_length=parametres.LONGUEUR_MAX)

    def get(self, request):
        return Response(parametres.reglages_rapports())

    def patch(self, request):
        entree = self.Entree(data=request.data)
        entree.is_valid(raise_exception=True)
        cles = {'lieu': parametres.LIEU_RAPPORT, 'signataire': parametres.SIGNATAIRE_RAPPORT}
        for champ, valeur in entree.validated_data.items():
            parametres.ecrire(cles[champ], normaliser_espaces(valeur))
        reglages = parametres.reglages_rapports()
        log_action(request, 'Modification', 'Paramètres', None,
                   f"Rapports : fait à « {reglages['lieu']} », signataire « {reglages['signataire']} »")
        return Response(reglages)


class UnitesView(APIView):
    """Liste d'unités réutilisable (travaux, achats) ; l'unité par défaut est l'hectare."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({'defaut': UNITE_PAR_DEFAUT, 'unites': [{'code': code, 'libelle': libelle} for code, libelle in UNITES]})
