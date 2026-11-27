from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from apps.core import formats
from apps.core import validators as v
from apps.core.models import Campement

from .models import MouvementStock, Produit, stocks_par_campement


class ProduitSerializer(serializers.ModelSerializer):
    """
    Produit et son stock, tenu par campement (21 nov. 2026). `stock_calcule` : stock du campement filtré (?campement_id=)
    ou total de tous les campements ; `stocks` : le détail par campement. Un produit est « faible » quand le stock d'un
    campement (ou du campement filtré) passe sous le seuil minimum.

    Un produit se crée sans campement (21 nov. 2026) : son stock entre ensuite par des mouvements « Entrée », chacun dans
    un campement.
    """

    class Meta:
        model = Produit
        fields = ['id', 'nom', 'categorie', 'unite', 'prix_unitaire', 'stock_minimum', 'actif', 'description']

    def to_representation(self, instance):
        data = super().to_representation(instance)
        campement_id = self.context.get('campement_id')
        stock = getattr(instance, 'stock_calcule', None)
        if stock is None:
            stock = instance.stock_actuel(campement_id)
        tous = self.context.get('stocks')
        stocks = tous.get(instance.pk, []) if tous is not None else stocks_par_campement([instance], campement_id).get(instance.pk, [])
        faible = stock < instance.stock_minimum if campement_id or not stocks else any(s['stock'] < instance.stock_minimum for s in stocks)
        data.update({
            'stock_calcule': float(stock),
            'stocks': [{**s, 'stock': float(s['stock']), 'faible': s['stock'] < instance.stock_minimum} for s in stocks],
            'status': 'low' if faible else 'ok',
            'valeur_stock': float(stock * instance.prix_unitaire),
            # Annoncé dans la confirmation de suppression : le produit part avec ses mouvements
            'nb_mouvements': getattr(instance, 'nb_mouvements', None) if hasattr(instance, 'nb_mouvements') else instance.mouvements.count(),
        })
        return data

    def validate_nom(self, value):
        value = v.texte_obligatoire(value, 'Le nom')
        return v.unique_insensible(Produit.objects, 'nom', value, self.instance, 'Un produit porte déjà ce nom.')

    def validate_unite(self, value):
        return v.texte_obligatoire(value, "L'unité")

    def validate_stock_minimum(self, value):
        return v.positif_ou_nul(value, 'Le seuil minimum')

    def validate_prix_unitaire(self, value):
        return v.positif_ou_nul(value, 'Le prix unitaire')


class MouvementStockSerializer(serializers.ModelSerializer):
    produit_id = v.RelatedField(source='produit', queryset=Produit.objects.all())
    produit_nom = serializers.CharField(source='produit.nom', read_only=True)
    unite = serializers.CharField(source='produit.unite', read_only=True)
    # Campement où se trouve le stock (le stock se tient par campement)
    campement_id = v.RelatedField(source='campement', queryset=Campement.objects.all())
    campement_nom = serializers.CharField(source='campement.nom', read_only=True, default=None)
    date = serializers.DateField(source='date_mouvement', default=timezone.localdate)

    class Meta:
        model = MouvementStock
        fields = ['id', 'produit_id', 'produit_nom', 'unite', 'type_mouvement', 'quantite',
                  'prix_unitaire', 'date', 'motif', 'reference', 'observation',
                  'campement_id', 'campement_nom']
        extra_kwargs = {'prix_unitaire': {'required': False}}

    def validate_date(self, value):
        return v.pas_dans_le_futur(value, 'La date du mouvement')

    def validate_motif(self, value):
        return v.texte_obligatoire(value, 'Le motif')

    def validate(self, attrs):
        produit, campement, quantite = attrs['produit'], attrs['campement'], attrs['quantite']
        v.actif(produit, 'Ce produit')
        if not campement.actif:
            raise serializers.ValidationError({'campement_id': 'Ce campement est désactivé.'})
        if attrs['type_mouvement'] == MouvementStock.TypeMouvement.AJUSTEMENT:
            if quantite == 0:
                raise serializers.ValidationError({'quantite': "La quantité d'un ajustement ne peut pas être nulle."})
        elif quantite <= 0:
            raise serializers.ValidationError({'quantite': 'La quantité doit être supérieure à 0.'})
        if not attrs.get('prix_unitaire'):
            attrs['prix_unitaire'] = produit.prix_unitaire
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        # Verrou sur le produit : deux sorties simultanées ne peuvent pas rendre négatif le stock du campement
        produit = Produit.objects.select_for_update().get(pk=validated_data['produit'].pk)
        campement = validated_data['campement']
        stock = produit.stock_actuel(campement)
        variation = -validated_data['quantite'] if validated_data['type_mouvement'] == 'SORTIE' else validated_data['quantite']
        if stock + variation < 0:
            raise serializers.ValidationError({'quantite': [
                f"Stock insuffisant à {campement.nom} : {formats.nombre(stock)} {produit.unite} disponible(s)."]})
        validated_data['produit'] = produit
        mouvement = super().create(validated_data)
        from apps.accounts.notifications import alerte_stock
        alerte_stock(produit, stock, stock + variation, getattr(self.context.get('request'), 'user', None), campement)
        return mouvement
