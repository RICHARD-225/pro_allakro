
from django.db.models import Count, Q, Sum
from django.http import HttpResponse
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core import formats
from apps.accounts.audit import BaseViewSet, log_action
from apps.accounts.notifications import destinataires, notifier
from apps.core.validators import libelle_periode
from . import clotures
from .models import CategorieDepense, ClotureMensuelle, Depense
from .serializers import CategorieDepenseSerializer, DepenseSerializer


def reponse_pdf(contenu, nom_fichier):
    response = HttpResponse(contenu, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{nom_fichier}"'
    return response


class CategorieDepenseViewSet(BaseViewSet):
    queryset = CategorieDepense.objects.all()
    serializer_class = CategorieDepenseSerializer
    audit_label = 'Catégorie de dépense'

    def perform_destroy(self, instance):
        if instance.systeme:
            raise serializers.ValidationError({'detail': 'Cette catégorie système ne peut pas être supprimée.'})
        super().perform_destroy(instance)


class DepenseViewSet(BaseViewSet):
    queryset = Depense.objects.select_related(
        'categorie', 'bloc', 'campement', 'achat_particulier', 'paiement_campement', 'travail__type_travail',
    )
    serializer_class = DepenseSerializer
    audit_label = 'Dépense'
    ordre_defaut = ('-date_creation', '-id')
    search_fields = ('designation', 'categorie__libelle', 'campement__nom', 'numero_justificatif')
    ordering_fields = {'designation': 'designation', 'categorie': 'categorie__libelle', 'date': 'date_depense', 'montant_total': 'montant_total'}
    totaux_agregats = {
        'nombre': Count('id'),
        'total': Sum('montant_total'),
        'payees': Sum('montant_total', filter=Q(statut='PAYEE')),
        'avances': Sum('montant_total', filter=Q(statut='AVANCE')),
    }
    filter_map = {
        'campement_id': 'campement_id',
        'categorie_id': 'categorie_id',
        'statut': 'statut',
        # Dépenses plantation ou prévisions (rubrique de la catégorie)
        'rubrique': 'categorie__rubrique',
    }
    periode_field = 'date_depense'

    def describe(self, instance):
        return f"{instance.designation} ({formats.fcfa(instance.montant_total)})"

    @action(detail=False, methods=['get'])
    def designations(self, request):
        """Désignations des dépenses saisies (les plus récentes d'abord, sans doublon) avec catégorie, unité et prix."""
        vues, resultat = set(), []
        recentes = (Depense.objects.filter(achat_particulier__isnull=True, paiement_campement__isnull=True, travail__isnull=True)
                    .select_related('categorie').order_by('-date_creation', '-id')[:3000])
        for d in recentes:
            cle = d.designation.strip().lower()
            if cle in vues:
                continue
            vues.add(cle)
            resultat.append({'designation': d.designation, 'categorie': d.categorie.libelle, 'unite': d.unite,
                             'prix_unitaire': float(d.prix_unitaire)})
            if len(resultat) >= 300:
                break
        return Response(resultat)

    def _refuser_si_liee(self, instance):
        if getattr(instance, 'travail', None):
            raise serializers.ValidationError({'detail': (
                "Cette dépense est une saisie d'activité : modifiez, annulez ou supprimez la saisie dans Travaux.")})
        if getattr(instance, 'achat_particulier', None):
            raise serializers.ValidationError({'detail': (
                "Cette dépense provient d'un achat particulier : modifiez ou supprimez l'achat lui-même.")})
        if getattr(instance, 'paiement_campement', None):
            raise serializers.ValidationError({'detail': (
                "Cette dépense provient d'un paiement de campement : annulez le paiement depuis le Bilan mensuel.")})

    def perform_update(self, serializer):
        self._refuser_si_liee(serializer.instance)
        super().perform_update(serializer)

    def perform_destroy(self, instance):
        self._refuser_si_liee(instance)
        super().perform_destroy(instance)


class ClotureView(APIView):
    """GET : mois clôturés, avec leur résumé chiffré ; POST {periode, commentaire} : clôturer."""

    permission_classes = [IsAuthenticated]

    @staticmethod
    def representer(cloture, avec_resume):
        donnees = {'periode': cloture.periode, 'cloturee': cloture.cloturee, 'date_cloture': cloture.date_cloture,
                   'cloturee_par': cloture.cloturee_par.nom_complet if cloture.cloturee_par_id else None,
                   'commentaire': cloture.commentaire, 'date_reouverture': cloture.date_reouverture,
                   'reouverte_par': cloture.reouverte_par.nom_complet if cloture.reouverte_par_id else None}
        if avec_resume:
            donnees['kpis'] = cloture.resume.get('kpis', {})
        return donnees

    def get(self, request):
        clotures_ = ClotureMensuelle.objects.select_related('cloturee_par__personne', 'reouverte_par__personne')
        return Response([self.representer(c, True) for c in clotures_])

    def post(self, request):
        cloture = clotures.cloturer(str(request.data.get('periode', '')), request.user, request.data.get('commentaire', ''))
        log_action(request, 'Clôture', 'Clôture mensuelle', None, f"Mois {cloture.periode} clôturé")
        notifier(destinataires(exclure=request.user), 'cloture', f'Mois clôturé : {libelle_periode(cloture.periode)}',
                 "Les données de ce mois ne peuvent plus être modifiées.", '/bilan')
        return Response(self.representer(cloture, True), status=status.HTTP_201_CREATED)


class ClotureRouvrirView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, periode):
        cloture = clotures.rouvrir(periode, request.user)
        log_action(request, 'Réouverture', 'Clôture mensuelle', None, f"Mois {cloture.periode} rouvert")
        notifier(destinataires(exclure=request.user), 'cloture', f'Mois rouvert : {libelle_periode(cloture.periode)}',
                 f'Rouvert par {request.user.nom_complet}.', '/bilan')
        return Response(ClotureView.representer(cloture, True))
