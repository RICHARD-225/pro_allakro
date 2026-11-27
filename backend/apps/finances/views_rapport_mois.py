"""Rapport du mois : à l'écran (JSON) et en PDF à imprimer ou partager (le classeur Excel l'a en première feuille)."""
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.audit import log_action
from apps.core.utils import periode_courante

from . import rapport_mois
from .rapports.perimetre import Perimetre
from .tableau_de_bord import periodes_disponibles


def _perimetre(request):
    p = Perimetre.depuis_parametres(request.query_params)
    return p, p.periode or periode_courante()


def _signature(request):
    """
    « Fait à …, le … » et nom du signataire (pied du rapport, comme la feuille du client). Lieu et signataire viennent des
    réglages enregistrés sur le serveur (Paramètres) ; le nom du compte sert de signataire tant que rien n'est réglé. Un
    paramètre d'adresse (lieu, signataire) prime, pour un tirage particulier.
    """
    from datetime import date

    from rest_framework import serializers

    from apps.core import parametres

    q = request.query_params
    jour = None
    if q.get('date_signature'):
        try:
            jour = date.fromisoformat(q['date_signature'])
        except ValueError:
            raise serializers.ValidationError({'date_signature': 'Date invalide (AAAA-MM-JJ).'})
    reglages = parametres.reglages_rapports()
    lieu = q['lieu'] if 'lieu' in q else reglages['lieu']
    signataire = q['signataire'] if 'signataire' in q else (reglages['signataire'] or getattr(request.user, 'nom_complet', '') or '')
    return {'lieu': lieu.strip()[:80], 'signataire': signataire.strip()[:80], 'date_signature': jour}


class RapportMoisView(APIView):
    """GET rapport-mois/?periode=AAAA-MM&campement_id= : rubriques, désignations, coûts, total, cumul, campements."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        p, periode = _perimetre(request)
        donnees = rapport_mois.en_json(rapport_mois.rapport(p, periode, **_signature(request)))
        donnees['periodes'] = periodes_disponibles()
        return Response(donnees)


class RapportMoisPdfView(APIView):
    """GET rapport-mois/pdf/?periode=AAAA-MM&campement_id= : le même rapport en PDF."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        from .views import reponse_pdf

        p, periode = _perimetre(request)
        log_action(request, 'Consultation', 'Rapport', None, f"Rapport du mois {periode} — {p.libelle_perimetre}")
        return reponse_pdf(rapport_mois.pdf(p, periode, request.user, **_signature(request)), f"Rapport_du_mois_{periode}.pdf")
