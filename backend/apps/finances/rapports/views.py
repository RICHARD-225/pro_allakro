from django.http import HttpResponse
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.accounts.audit import log_action

from .apercu import apercu
from .classeur import XLSX, generer_classeur
from .perimetre import Perimetre


class RapportView(APIView):
    """GET /rapport/?periode=AAAA-MM&campement_id=&bloc_id= → rapport de gestion Excel (une feuille par thème)."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'rapport'

    def get(self, request):
        perimetre = Perimetre.depuis_parametres(request.query_params)
        response = HttpResponse(generer_classeur(perimetre, request.user), content_type=XLSX)
        response['Content-Disposition'] = f'attachment; filename="{perimetre.nom_fichier}"'
        log_action(request, 'Consultation', 'Rapport', None,
                   f"Rapport Excel — {perimetre.libelle_periode} — {perimetre.libelle_perimetre}")
        return response


class RapportApercuView(APIView):
    """GET /rapport/apercu/?periode=AAAA-MM&campement_id=&bloc_id= → le contenu du classeur (premières lignes de chaque feuille)."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'rapport'

    def get(self, request):
        perimetre = Perimetre.depuis_parametres(request.query_params)
        return Response(apercu(perimetre, request.user))
