from decimal import Decimal

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import serializers

from apps.core import validators as v
from apps.core.models import Campement
from apps.core.unites import CODES_UNITES
from apps.core.utils import cle_comparaison, normaliser_espaces

from .models import CategorieDepense, Depense

ZERO = Decimal('0')


class CategorieDepenseSerializer(serializers.ModelSerializer):
    systeme = serializers.BooleanField(read_only=True)
    rubrique_libelle = serializers.CharField(source='get_rubrique_display', read_only=True)

    class Meta:
        model = CategorieDepense
        fields = ['id', 'code', 'libelle', 'actif', 'systeme', 'rubrique', 'rubrique_libelle']
        read_only_fields = ['code']

    def validate_libelle(self, value):
        value = v.texte_obligatoire(value, 'Le libellé')
        return v.unique_insensible(CategorieDepense.objects, 'libelle', value, self.instance, 'Cette catégorie existe déjà.')

    def validate(self, attrs):
        if self.instance and self.instance.systeme:
            if attrs.get('actif') is False or ('libelle' in attrs and attrs['libelle'] != self.instance.libelle):
                raise serializers.ValidationError({'detail': (
                    "Cette catégorie est alimentée automatiquement (achats aux particuliers ou paiements de campement) : "
                    "elle ne peut être ni renommée ni désactivée.")})
        return attrs


def categorie_saisie(texte, rubrique=None):
    """
    Catégorie tapée ou choisie (demande du 16 nov. 2026) : une catégorie existante est reprise (sans tenir compte des
    majuscules ni des accents), sinon une nouvelle est préparée et créée à l'enregistrement de la dépense.
    """
    nom = normaliser_espaces(texte or '')
    if not nom:
        raise serializers.ValidationError({'categorie': 'Saisissez la catégorie.'})
    if len(nom) > 150:
        raise serializers.ValidationError({'categorie': 'Catégorie trop longue (150 caractères au plus).'})
    cle = cle_comparaison(nom)
    existante = CategorieDepense.objects.filter(libelle__iexact=nom).first() or next(
        (c for c in CategorieDepense.objects.all() if cle_comparaison(c.libelle) == cle), None)
    return existante or CategorieDepense(libelle=nom[:1].upper() + nom[1:],
                                         rubrique=rubrique or CategorieDepense.Rubrique.PLANTATION)


def enregistrer_categorie(categorie):
    """Crée la nouvelle catégorie ou réactive la catégorie choisie."""
    if categorie.pk is not None and categorie.actif:
        return categorie
    categorie.actif = True
    try:
        with transaction.atomic():
            categorie.save()
    except IntegrityError:
        return CategorieDepense.objects.get(libelle__iexact=categorie.libelle)
    return categorie


def origine_depense(depense):
    """Saisie d'activité, achat aux particuliers ou (ancien) paiement de campement à l'origine de la dépense."""
    travail = getattr(depense, 'travail', None)
    if travail is not None:
        return {'type': 'TRAVAIL', 'id': travail.pk, 'reference': travail.activite_libelle, 'campement_id': depense.campement_id}
    achat = getattr(depense, 'achat_particulier', None)
    if achat:
        return {'type': 'ACHAT', 'id': achat.pk, 'reference': achat.reference}
    paiement = getattr(depense, 'paiement_campement', None)
    if paiement:
        return {'type': 'CAMPEMENT', 'id': paiement.pk, 'reference': paiement.numero, 'campement_id': paiement.campement_id,
                'beneficiaire_nom': paiement.beneficiaire_nom}
    return None


class DepenseSerializer(serializers.ModelSerializer):
    categorie_id = v.RelatedField(source='categorie', queryset=CategorieDepense.objects.all(), required=False)
    categorie = serializers.CharField(source='categorie.libelle', read_only=True)
    # Catégorie tapée ou choisie (nom) : remplace categorie_id ; un nom nouveau crée la catégorie à l'enregistrement
    categorie_libelle = serializers.CharField(write_only=True, required=False, allow_blank=True, max_length=200)
    # Rubrique du rapport du mois pour une catégorie nouvelle tapée ici
    categorie_rubrique = serializers.ChoiceField(choices=CategorieDepense.Rubrique.choices, write_only=True, required=False)
    # Une dépense se fait par campement (19 nov. 2026) ; vide = une seule dépense pour tous les campements (27 nov. 2026)
    campement_id = v.RelatedField(source='campement', queryset=Campement.objects.all(), required=False, allow_null=True)
    campement_nom = serializers.SerializerMethodField()
    # Bloc : seulement pour la dépense d'un travail (lecture)
    bloc_nom = serializers.CharField(source='bloc.nom', read_only=True, default=None)
    rubrique = serializers.CharField(source='categorie.rubrique', read_only=True)
    date = serializers.DateField(source='date_depense', default=timezone.localdate)
    periode = serializers.CharField(read_only=True)
    achat_id = serializers.SerializerMethodField()
    created_at = serializers.DateTimeField(source='date_creation', read_only=True)

    class Meta:
        model = Depense
        fields = ['id', 'designation', 'categorie_id', 'categorie', 'categorie_libelle', 'categorie_rubrique', 'rubrique',
                  'campement_id', 'campement_nom', 'bloc_nom', 'date', 'periode', 'quantite', 'unite', 'prix_unitaire', 'montant_total',
                  'statut', 'numero_justificatif', 'observation', 'achat_id', 'created_at']
        # Le statut n'est jamais saisi : « Payée » pour une dépense saisie ; « Avance » puis « Payée » pour les dépenses
        # automatiques (paiements de salaire, achats), tenu à jour par le serveur
        read_only_fields = ['statut']
        extra_kwargs = {'prix_unitaire': {'required': False}, 'quantite': {'required': False}}

    TOUS_LES_CAMPEMENTS = 'Tous les campements'

    def get_campement_nom(self, obj):
        return obj.campement.nom if obj.campement_id else self.TOUS_LES_CAMPEMENTS

    def get_achat_id(self, obj):
        achat = getattr(obj, 'achat_particulier', None)
        return achat.pk if achat else None

    def to_representation(self, instance):
        data = super().to_representation(instance)
        origine = origine_depense(instance)
        data['origine'] = origine
        data['modifiable'] = origine is None
        return data

    def validate_designation(self, value):
        return v.texte_obligatoire(value, 'La désignation')

    def validate_date(self, value):
        return v.pas_dans_le_futur(value, 'La date de la dépense')

    def validate_quantite(self, value):
        return v.strictement_positif(value, 'La quantité')

    def validate_prix_unitaire(self, value):
        return v.positif_ou_nul(value, 'Le prix unitaire')

    def validate_unite(self, value):
        if value and value not in CODES_UNITES and not self.context.get('depuis_achat'):
            raise serializers.ValidationError('Choisissez une unité de la liste.')
        return value

    def validate(self, attrs):
        texte = attrs.pop('categorie_libelle', '')
        rubrique = attrs.pop('categorie_rubrique', None)
        if texte and texte.strip():
            attrs['categorie'] = categorie_saisie(texte, rubrique)
        elif self.instance is None and attrs.get('categorie') is None:
            raise serializers.ValidationError({'categorie': 'Saisissez la catégorie.'})
        categorie = attrs.get('categorie')
        if categorie is not None and categorie.pk is None:
            pass  # nouvelle catégorie : créée à l'enregistrement
        elif categorie is not None and (self.instance is None or self.instance.categorie_id != categorie.pk):
            if categorie.systeme and not self.context.get('depuis_achat'):
                raise serializers.ValidationError({'categorie_id': (
                    "Catégorie automatique : les achats aux particuliers et les paiements de campement s'enregistrent depuis leurs pages.")})
            if not texte:
                v.actif(categorie, 'Cette catégorie')
        # Campement : un seul, ou aucun (« Tous les campements » : une seule dépense, prévision ou non, pour l'ensemble)
        campement = attrs['campement'] if 'campement' in attrs else getattr(self.instance, 'campement', None)
        if campement is not None and 'campement' in attrs and (self.instance is None or self.instance.campement_id != campement.pk):
            if not campement.actif:
                raise serializers.ValidationError({'campement_id': 'Ce campement est désactivé.'})
        prix = attrs.get('prix_unitaire', getattr(self.instance, 'prix_unitaire', Decimal('0')))
        montant = attrs.get('montant_total', getattr(self.instance, 'montant_total', Decimal('0')))
        if not prix and (montant is None or montant <= 0):
            raise serializers.ValidationError({'montant_total': 'Le montant doit être supérieur à 0.'})
        if self.instance is not None and 'montant_total' in attrs and 'prix_unitaire' not in attrs:
            # Un nouveau montant saisi seul redéfinit le prix unitaire (quantité inchangée)
            quantite = attrs.get('quantite', self.instance.quantite) or Decimal('1')
            attrs['prix_unitaire'] = (attrs['montant_total'] / quantite).quantize(Decimal('0.01'))
        return attrs

    def create(self, validated_data):
        validated_data['categorie'] = enregistrer_categorie(validated_data['categorie'])
        return super().create(validated_data)

    def update(self, instance, validated_data):
        if 'categorie' in validated_data:
            validated_data['categorie'] = enregistrer_categorie(validated_data['categorie'])
        return super().update(instance, validated_data)
