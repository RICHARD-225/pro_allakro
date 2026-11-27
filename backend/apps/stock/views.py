from django.db import transaction
from django.db.models import Count, Q

from apps.accounts.audit import BaseViewSet, log_action

from .models import MouvementStock, Produit, stocks_par_campement
from .serializers import MouvementStockSerializer, ProduitSerializer


class ProduitViewSet(BaseViewSet):
    """Produits et stock par campement : ?campement_id= donne le stock de ce campement, sinon le total."""

    queryset = Produit.objects.avec_stock()
    serializer_class = ProduitSerializer
    audit_label = 'Produit'

    def campement_filtre(self):
        valeur = self.request.query_params.get('campement_id', '') if getattr(self, 'request', None) else ''
        return int(valeur) if valeur.isdigit() else None

    def get_queryset(self):
        # Stock du campement filtré ; l'ordre (le plus récent d'abord) et les filtres restent ceux de BaseViewSet
        self.queryset = Produit.objects.avec_stock(self.campement_filtre())
        return super().get_queryset()

    def get_serializer_context(self):
        contexte = super().get_serializer_context()
        contexte['campement_id'] = self.campement_filtre()
        if getattr(self, 'action', None) == 'list':
            contexte['stocks'] = stocks_par_campement(campement_id=contexte['campement_id'])
        return contexte

    @transaction.atomic
    def perform_destroy(self, instance):
        """Supprime le produit avec tous ses mouvements (confirmation demandée à l.écran) ; la suppression est tracée au journal."""
        mouvements = instance.mouvements.count()
        if mouvements:
            instance.mouvements.all().delete()
            log_action(self.request, 'Suppression', 'Mouvement de stock', None,
                       f"{mouvements} mouvement(s) supprimé(s) avec le produit {instance.nom}")
        super().perform_destroy(instance)


class MouvementStockViewSet(BaseViewSet):
    """Les mouvements forment un registre : ils ne se modifient pas."""

    queryset = MouvementStock.objects.select_related('produit', 'campement')
    serializer_class = MouvementStockSerializer
    audit_label = 'Mouvement de stock'
    http_method_names = ['get', 'post', 'delete', 'head', 'options']

    filter_map = {
        'produit_id': 'produit_id',
        'campement_id': 'campement_id',
        'type_mouvement': 'type_mouvement',
    }
    periode_field = 'date_mouvement'
    search_fields = ('produit__nom', 'motif', 'reference', 'campement__nom')
    ordering_fields = {'produit_nom': 'produit__nom', 'quantite': 'quantite', 'date': 'date_mouvement'}
    totaux_agregats = {
        'nombre': Count('id'),
        'entrees': Count('id', filter=Q(type_mouvement='ENTREE')),
        'sorties': Count('id', filter=Q(type_mouvement='SORTIE')),
        'ajustements': Count('id', filter=Q(type_mouvement='AJUSTEMENT')),
    }

    def describe(self, instance):
        return f"{instance.get_type_mouvement_display()} {instance.quantite} {instance.produit.unite} — {instance.produit.nom}"

    @transaction.atomic
    def perform_destroy(self, instance):
        """Supprime un mouvement après confirmation ; le stock du campement est recalculé (la confirmation l'annonce)."""
        produit = Produit.objects.select_for_update().get(pk=instance.produit_id)
        campement = instance.campement
        avant = produit.stock_actuel(campement)
        apres = avant - instance.quantite_signee
        super().perform_destroy(instance)
        from apps.accounts.notifications import alerte_stock
        alerte_stock(produit, avant, apres, self.request.user, campement)
        if apres < 0:
            log_action(self.request, 'Modification', 'Produit', produit,
                       f"Stock de {produit.nom} à {campement.nom} négatif ({apres} {produit.unite}) après suppression "
                       "d'un mouvement : à corriger par un ajustement")
