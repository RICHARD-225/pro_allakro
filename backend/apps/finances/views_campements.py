"""API des paiements par campement et de l'état mensuel par campement (refonte client, phase 3). Règles : `campements.py`."""
from django.utils import timezone
from rest_framework import exceptions, serializers
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core import formats
from apps.accounts.audit import BaseViewSet, log_action
from apps.accounts.notifications import notifier_big_boss
from apps.core import validators as v
from apps.core.models import Campement
from apps.core.utils import parse_periode, periode_courante

from . import apercu_campements, campements as regles
from .models import PaiementCampement, TypePaiement

MODES = dict(TypePaiement.choices)


class PaiementCampementSerializer(serializers.ModelSerializer):
    campement_id = v.RelatedField(source='campement', queryset=Campement.objects.select_related('responsable'))
    campement_nom = serializers.CharField(source='campement.nom', read_only=True)
    date = serializers.DateField(source='date_paiement', default=timezone.localdate)
    mode_libelle = serializers.SerializerMethodField()
    periode = serializers.CharField(read_only=True)

    class Meta:
        model = PaiementCampement
        fields = ['id', 'numero', 'campement_id', 'campement_nom', 'montant', 'date', 'periode', 'type_paiement', 'mode_libelle',
                  'reference', 'observation', 'beneficiaire_nom', 'beneficiaire_telephone', 'annule', 'date_annulation',
                  'motif_annulation', 'depense_id', 'date_creation']
        read_only_fields = ['numero', 'beneficiaire_nom', 'beneficiaire_telephone', 'annule', 'date_annulation',
                            'motif_annulation', 'depense_id', 'date_creation']

    def get_mode_libelle(self, obj):
        return MODES.get(obj.type_paiement, obj.type_paiement)

    def validate_montant(self, value):
        return v.strictement_positif(value, 'Le montant')

    def create(self, validated_data):
        return regles.enregistrer_paiement(
            validated_data['campement'], validated_data['montant'], validated_data['date_paiement'],
            validated_data['type_paiement'], validated_data.get('reference', ''), validated_data.get('observation', ''))


class PaiementCampementViewSet(BaseViewSet):
    """Paiements d'un campement : création (total ou partiel), annulation, réactivation, reçu PDF. Pas de modification."""

    queryset = PaiementCampement.objects.select_related('campement')
    serializer_class = PaiementCampementSerializer
    audit_label = 'Paiement de campement'
    http_method_names = ['get', 'post', 'head', 'options']
    filter_map = {'campement_id': 'campement_id'}
    periode_field = 'date_paiement'
    search_fields = ('numero', 'campement__nom', 'beneficiaire_nom', 'reference')
    ordering_fields = {'numero': 'numero', 'date': 'date_paiement', 'montant': 'montant'}

    def describe(self, instance):
        return f"{instance.numero} — {instance.campement.nom} : {formats.fcfa(instance.montant)} à {instance.beneficiaire_nom}"

    def perform_create(self, serializer):
        # La date et la clôture sont contrôlées par les règles (date du mois en cours, jamais dans le futur)
        instance = serializer.save()
        log_action(self.request, 'Paiement', self.audit_label, instance, self.describe(instance))

    @action(detail=True, methods=['post'])
    def annuler(self, request, pk=None):
        paiement = regles.annuler_paiement(self.get_object(), str(request.data.get('motif', '') or ''))
        log_action(request, 'Annulation', self.audit_label, paiement,
                   f"{self.describe(paiement)} : annulé{f' ({paiement.motif_annulation})' if paiement.motif_annulation else ''}")
        notifier_big_boss('annulation', f'Paiement {paiement.numero} annulé',
                          f'{paiement.campement.nom} : {formats.fcfa(paiement.montant)}, par {request.user.nom_complet}.',
                          '/bilan', auteur=request.user)
        return Response(self.get_serializer(self.get_queryset().get(pk=paiement.pk)).data)

    @action(detail=True, methods=['post'])
    def reactiver(self, request, pk=None):
        paiement = regles.reactiver_paiement(self.get_object())
        log_action(request, 'Modification', self.audit_label, paiement, f"{self.describe(paiement)} : réactivé")
        return Response(self.get_serializer(self.get_queryset().get(pk=paiement.pk)).data)

    @action(detail=True, methods=['get'])
    def recu(self, request, pk=None):
        from .recus import recu_paiement_campement
        from .views import reponse_pdf

        paiement = self.get_object()
        log_action(request, 'Consultation', 'Reçu', paiement, f"Reçu du paiement {paiement.numero}")
        return reponse_pdf(recu_paiement_campement(paiement, request.user), f"Recu_{paiement.numero}.pdf")


def nombre(valeur):
    return float(valeur)


class EtatCampementsView(APIView):
    """
    GET ?periode=AAAA-MM[&campement_id=] : état du mois de chaque campement (ou d'un seul) : dû, payé, reste des mois
    précédents, reste ; lignes (bloc × activité), montants par activité, paiements du mois ; totaux de la sélection.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        periode = request.query_params.get('periode') or periode_courante()
        try:
            debut, fin = parse_periode(periode)
        except Exception:
            raise serializers.ValidationError({'periode': 'Période invalide (format attendu : AAAA-MM).'})
        campements = Campement.objects.select_related('responsable').order_by('nom', 'pk')
        campement_id = request.query_params.get('campement_id')
        if campement_id:
            if not str(campement_id).isdigit():
                raise serializers.ValidationError({'campement_id': 'Identifiant invalide.'})
            campements = campements.filter(pk=campement_id)
            if not campements.exists():
                raise exceptions.NotFound("Campement introuvable.")
        resultat, totaux = [], {'du_mois': 0.0, 'paye_mois': 0.0, 'reste_precedent': 0.0, 'reste': 0.0}
        for campement in campements:
            s = regles.situation(campement, periode)
            lignes = regles.lignes_etat(campement, periode)
            par_activite = {}
            for l in lignes:
                par_activite[l['activite']] = par_activite.get(l['activite'], 0) + l['montant']
            paiements = regles.paiements_valides([campement.pk]).filter(date_paiement__range=(debut, fin)).order_by('date_paiement', 'pk')
            entree = {
                'id': campement.pk, 'nom': campement.nom,
                'responsable_nom': campement.responsable.nom_complet if campement.responsable_id else '',
                'responsable_telephone': (campement.responsable.telephone or '') if campement.responsable_id else '',
                **{cle: nombre(s[cle]) for cle in ('du_mois', 'paye_mois', 'reste_precedent', 'reste')},
                'lignes': [{**l, 'superficie': nombre(l['superficie'] or 0), 'quantite': nombre(l['quantite']),
                            'prix_unitaire': [nombre(p) for p in l['prix_unitaire']], 'montant': nombre(l['montant'])} for l in lignes],
                'par_activite': [{'activite': a, 'montant': nombre(m)} for a, m in sorted(par_activite.items(), key=lambda x: -x[1])],
                'paiements': PaiementCampementSerializer(paiements, many=True).data,
            }
            for cle in totaux:
                totaux[cle] += entree[cle]
            resultat.append(entree)
        return Response({'periode': periode, 'campements': resultat, 'totaux': totaux})


def _campement(pk):
    campement = Campement.objects.select_related('responsable', 'plantation').filter(pk=pk).first()
    if campement is None:
        raise exceptions.NotFound("Campement introuvable.")
    return campement


def _campements_actifs():
    """Campements actifs par nom (pour les documents imprimés d'un coup) ; 400 s'il n'y en a aucun."""
    campements = list(Campement.objects.filter(actif=True).select_related('responsable', 'plantation').order_by('nom', 'pk'))
    if not campements:
        raise serializers.ValidationError({'detail': 'Aucun campement actif à imprimer.'})
    return campements


class ApercuCampementsView(APIView):
    """GET campements-apercu/ : pour chaque campement, l'essentiel (responsable, blocs, superficie, plants) et sa situation du mois en cours."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        campements = Campement.objects.select_related('responsable', 'plantation').order_by('nom', 'pk')
        return Response({'periode': periode_courante(), 'campements': [apercu_campements.apercu(c) for c in campements]})


class ApercuBlocsView(APIView):
    """GET blocs-apercu/?campement_id= : la situation de chaque bloc (travaux du mois, activités, dernière saisie) pour sa ligne."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        campement_id = request.query_params.get('campement_id')
        if campement_id and not campement_id.isdigit():
            raise serializers.ValidationError({'campement_id': 'Campement invalide.'})
        return Response(apercu_campements.apercu_blocs(campement_id=int(campement_id) if campement_id else None))


class ResumeCampementView(APIView):
    """GET campements-apercu/<id>/ : fiche d'un campement : situation du mois, activités du mois et résumé des mois passés."""

    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        return Response(apercu_campements.resume(_campement(pk)))


class CompteCampementView(APIView):
    """
    GET compte-campement/<id>/ : le « compte » d'un campement (refonte client) : dû, payé et reste à ce jour, situation de
    chaque mois depuis le premier mois d'activité, et tous ses paiements (annulés compris, pour l'historique).
    """

    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        campement = _campement(pk)
        du, paye = regles.du(campement), regles.paye(campement)
        paiements = PaiementCampement.objects.filter(campement=campement).select_related('campement').order_by('-date_paiement', '-pk')
        responsable = campement.responsable
        return Response({
            'campement': {'id': campement.pk, 'nom': campement.nom, 'plantation_nom': campement.plantation.nom,
                          'responsable_nom': responsable.nom_complet if responsable else '',
                          'responsable_telephone': (responsable.telephone or '') if responsable else ''},
            'totaux': {'du': nombre(du), 'paye': nombre(paye), 'reste': nombre(du - paye)},
            'mois': [{'periode': m['periode'], **{cle: nombre(m[cle]) for cle in ('du_mois', 'paye_mois', 'reste_precedent', 'reste')}}
                     for m in regles.historique(campement)],
            'paiements': PaiementCampementSerializer(paiements, many=True).data,
        })


class ReleveCampementView(APIView):
    """
    GET compte-campement/<id>/releve/?debut=AAAA-MM&fin=AAAA-MM : relevé de situation en PDF, à remettre au responsable
    (travaux, paiements, reste à payer de la période). Sans bornes : depuis le premier mois d'activité jusqu'au mois en cours.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        from .recus import releve_campement
        from .views import reponse_pdf

        campement = _campement(pk)
        mois = regles.mois_actifs(campement)
        debut = request.query_params.get('debut') or mois[-1]
        fin = request.query_params.get('fin') or mois[0]
        for nom, valeur in (('debut', debut), ('fin', fin)):
            try:
                parse_periode(valeur)
            except Exception:
                raise serializers.ValidationError({nom: 'Période invalide (format attendu : AAAA-MM).'})
        if debut > fin:
            raise serializers.ValidationError({'fin': 'Le mois de fin doit suivre le mois de début.'})
        log_action(request, 'Consultation', 'Relevé', campement, f"Relevé du campement {campement.nom} ({debut} à {fin})")
        nom = ''.join(ch if ch.isalnum() else '_' for ch in campement.nom)
        return reponse_pdf(releve_campement(campement, debut, fin, request.user), f"Releve_{nom}_{debut}_{fin}.pdf")


class ReleveTousView(APIView):
    """
    GET releves-campements/?debut=AAAA-MM&fin=AAAA-MM : le relevé de situation de TOUS les campements actifs dans un seul
    PDF (une page, ou plus, par campement), à remettre aux responsables en fin de mois. Sans bornes : le mois en cours.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        from .recus import releves_campements
        from .views import reponse_pdf

        debut = request.query_params.get('debut') or periode_courante()
        fin = request.query_params.get('fin') or debut
        for nom, valeur in (('debut', debut), ('fin', fin)):
            try:
                parse_periode(valeur)
            except Exception:
                raise serializers.ValidationError({nom: 'Période invalide (format attendu : AAAA-MM).'})
        if debut > fin:
            raise serializers.ValidationError({'fin': 'Le mois de fin doit suivre le mois de début.'})
        campements = _campements_actifs()
        log_action(request, 'Consultation', 'Relevé', None, f"Relevés de {len(campements)} campement(s) ({debut} à {fin})")
        return reponse_pdf(releves_campements(campements, debut, fin, request.user), f"Releves_tous_les_campements_{debut}_{fin}.pdf")


class FicheTravauxView(APIView):
    """
    GET fiche-travaux/[?campement_id=] : fiche des travaux VIERGE en PDF, remise au responsable au début du mois pour
    noter à la main les travaux du campement (responsable, contact et dates à remplir). Sans campement : tout est à remplir.
    `?tous=1` : une fiche par campement actif dans un seul PDF.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        from .fiche_travaux import fiche_travaux, fiches_travaux
        from .views import reponse_pdf

        if request.query_params.get('tous') in ('1', 'true'):
            campements = _campements_actifs()
            log_action(request, 'Consultation', 'Fiche des travaux', None, f"Fiches des travaux de {len(campements)} campement(s)")
            return reponse_pdf(fiches_travaux(campements, request.user), 'Fiches_travaux_tous_les_campements.pdf')
        identifiant = request.query_params.get('campement_id') or ''
        if identifiant and not identifiant.isdigit():
            raise serializers.ValidationError({'campement_id': 'Identifiant invalide.'})
        campement = _campement(identifiant) if identifiant else None
        log_action(request, 'Consultation', 'Fiche des travaux', campement,
                   f"Fiche des travaux {'de ' + campement.nom if campement else 'vierge'}")
        nom = ''.join(ch if ch.isalnum() else '_' for ch in campement.nom) if campement else 'vierge'
        return reponse_pdf(fiche_travaux(campement, request.user), f"Fiche_travaux_{nom}.pdf")
