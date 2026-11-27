from rest_framework import serializers

from . import services
from . import validators as v
from .models import Bloc, Campement, Personne, Plantation
from .utils import normaliser_espaces


def superficie_calculee(obj):
    """Superficie d'une plantation ou d'un campement = somme de ses blocs : valeur annotée par la vue, sinon calculée."""
    valeur = getattr(obj, 'superficie_calculee', None)
    return float(valeur if valeur is not None else obj.superficie_totale())


class PlantationSerializer(serializers.ModelSerializer):
    nb_campements = serializers.IntegerField(read_only=True, default=0)
    superficie = serializers.SerializerMethodField()
    created_at = serializers.DateTimeField(source='date_creation', read_only=True)

    class Meta:
        model = Plantation
        fields = ['id', 'code', 'nom', 'localisation', 'superficie', 'unite_superficie', 'description',
                  'actif', 'nb_campements', 'created_at']
        read_only_fields = ['code']

    def get_superficie(self, obj):
        return superficie_calculee(obj)

    def validate_nom(self, value):
        value = v.texte_obligatoire(value, 'Le nom')
        return v.unique_insensible(Plantation.objects, 'nom', value, self.instance, 'Une plantation porte déjà ce nom.')


class CampementSerializer(serializers.ModelSerializer):
    plantation_id = v.RelatedField(source='plantation', queryset=Plantation.objects.all())
    plantation_nom = serializers.CharField(source='plantation.nom', read_only=True)
    responsable_id = v.RelatedField(source='responsable', queryset=Personne.objects.all())
    responsable_nom = serializers.SerializerMethodField()
    nb_blocs = serializers.IntegerField(read_only=True, default=0)
    superficie = serializers.SerializerMethodField()
    created_at = serializers.DateTimeField(source='date_creation', read_only=True)

    class Meta:
        model = Campement
        fields = ['id', 'code', 'nom', 'plantation_id', 'plantation_nom', 'responsable_id', 'responsable_nom',
                  'localisation', 'superficie', 'description', 'actif', 'nb_blocs', 'created_at']
        read_only_fields = ['code']

    def get_responsable_nom(self, obj):
        return obj.responsable.nom_complet if obj.responsable else None

    def get_superficie(self, obj):
        return superficie_calculee(obj)

    def validate_nom(self, value):
        return v.texte_obligatoire(value, 'Le nom')

    def validate(self, attrs):
        plantation = attrs.get('plantation', getattr(self.instance, 'plantation', None))
        nom = attrs.get('nom', getattr(self.instance, 'nom', ''))

        if 'plantation' in attrs and (self.instance is None or self.instance.plantation_id != plantation.pk):
            v.actif(plantation, 'Cette plantation')
        responsable = attrs.get('responsable')
        if responsable and (self.instance is None or self.instance.responsable_id != responsable.pk):
            # Refonte client : le responsable est une personne (nom, téléphone), avec ou sans compte de connexion
            if not responsable.actif:
                raise serializers.ValidationError({'responsable_id': 'Le responsable choisi est désactivé.'})
        try:
            v.unique_insensible(plantation.campements, 'nom', nom, self.instance,
                                'Un campement de cette plantation porte déjà ce nom.')
        except serializers.ValidationError as exc:
            raise serializers.ValidationError({'nom': exc.detail})
        return attrs


class BlocSerializer(serializers.ModelSerializer):
    campement_id = v.RelatedField(source='campement', queryset=Campement.objects.all())
    campement_nom = serializers.CharField(source='campement.nom', read_only=True)
    plantation_id = serializers.IntegerField(source='campement.plantation_id', read_only=True)
    plantation_nom = serializers.CharField(source='campement.plantation.nom', read_only=True)
    created_at = serializers.DateTimeField(source='date_creation', read_only=True)

    class Meta:
        model = Bloc
        fields = ['id', 'code', 'nom', 'campement_id', 'campement_nom', 'plantation_id', 'plantation_nom', 'localisation',
                  'superficie', 'unite_superficie', 'nombre_plantes', 'description', 'actif', 'created_at']
        read_only_fields = ['code']
        extra_kwargs = {
            # La superficie est facultative pour une plantation et un campement, mais obligatoire pour un bloc
            'superficie': {'required': True, 'error_messages': {
                'required': 'La superficie est obligatoire.', 'invalid': 'Superficie invalide.', 'null': 'La superficie est obligatoire.',
            }},
            'nombre_plantes': {'required': True, 'error_messages': {
                'required': 'Le nombre de plantes est obligatoire.', 'invalid': 'Nombre de plantes invalide.',
                'min_value': 'Le nombre de plantes ne peut pas être négatif.',
            }},
        }

    def validate_nom(self, value):
        return v.texte_obligatoire(value, 'Le nom')

    def validate_superficie(self, value):
        v.positif_ou_nul(value, 'La superficie')
        if value is None or value <= 0:
            raise serializers.ValidationError('La superficie est obligatoire : indiquez-la en hectares.')
        return value

    def validate_nombre_plantes(self, value):
        if value is None or value < 0:
            raise serializers.ValidationError('Le nombre de plantes ne peut pas être négatif.')
        if value > 100_000_000:
            raise serializers.ValidationError('Nombre de plantes trop élevé : vérifiez la saisie.')
        return value

    def validate(self, attrs):
        campement = attrs.get('campement', getattr(self.instance, 'campement', None))
        nom = attrs.get('nom', getattr(self.instance, 'nom', ''))
        change_campement = self.instance is not None and 'campement' in attrs and self.instance.campement_id != campement.pk

        if self.instance is None or change_campement:
            v.actif(campement, 'Ce campement')
        if change_campement and self.instance.travaux.exists():
            raise serializers.ValidationError({'campement_id': (
                "Ce bloc a déjà des opérations enregistrées : il ne peut pas changer de campement.")})
        try:
            v.unique_insensible(campement.blocs, 'nom', nom, self.instance, 'Un bloc de ce campement porte déjà ce nom.')
        except serializers.ValidationError as exc:
            raise serializers.ValidationError({'nom': exc.detail})
        if self.instance is not None:
            self.verifier_saisies_couvertes(attrs)
        return attrs

    def verifier_saisies_couvertes(self, attrs):
        """
        Refonte client : la superficie et le nombre de plants d'un bloc sont les plafonds de ses saisies d'activité ;
        ils ne descendent pas sous ce qui a déjà été saisi dans un même mois (sinon le plafond serait dépassé après coup).
        """
        from apps.exploitation import plafonds
        for champ, unite, libelle in (('superficie', plafonds.HECTARE, 'ha'), ('nombre_plantes', plafonds.PLANTS, 'plants')):
            if champ not in attrs:
                continue
            deja = plafonds.plus_forte_saisie_mensuelle(self.instance, unite)
            if attrs[champ] is not None and deja > attrs[champ]:
                raise serializers.ValidationError({champ: f"Minimum {plafonds.nombre(deja)} {libelle} : déjà saisis sur ce bloc en un mois."})


class PersonneSerializer(serializers.ModelSerializer):
    """
    Responsable de campement (refonte client) : prénom, nom et téléphone, sans compte obligatoire.
    Une personne n'existe qu'une fois : nom + prénom et téléphone uniques (message clair ici, contraintes PostgreSQL en dernier rempart).
    """

    created_at = serializers.DateTimeField(source='date_creation', read_only=True)

    class Meta:
        model = Personne
        fields = ['id', 'matricule', 'nom', 'prenom', 'telephone', 'observation', 'actif', 'created_at']
        read_only_fields = ['matricule']

    def to_representation(self, instance):
        data = super().to_representation(instance)
        compte = getattr(instance, 'utilisateur', None)
        data.update({
            'nom_complet': instance.nom_complet,
            'campements': [c.nom for c in instance.campements_responsable.all()],
            'compte': compte.role.libelle if compte is not None else None,
        })
        return data

    def validate_nom(self, value):
        return normaliser_espaces(v.texte_obligatoire(value, 'Le nom'))

    def validate_prenom(self, value):
        return normaliser_espaces(v.texte_obligatoire(value, 'Le prénom'))

    def validate_telephone(self, value):
        value = v.telephone(value)
        doublon = services.telephone_attribue(value, exclure=self.instance)
        if doublon:
            raise serializers.ValidationError(f"Numéro déjà attribué à {doublon.nom_complet}.")
        return value

    def validate(self, attrs):
        nom = attrs.get('nom', getattr(self.instance, 'nom', ''))
        prenom = attrs.get('prenom', getattr(self.instance, 'prenom', ''))
        doublon = services.personne_en_double(nom, prenom, exclure=self.instance)
        if doublon:
            raise serializers.ValidationError({'nom': (
                f"Cette personne existe déjà : {doublon.nom_complet}. Pour un homonyme, ajoutez un second prénom ou une initiale.")})
        if self.instance is not None and attrs.get('actif') is False and self.instance.campements_responsable.exists():
            raise serializers.ValidationError({'actif': (
                "Cette personne est responsable de campement : désignez d'abord un autre responsable "
                "(fiche du campement) avant de la désactiver.")})
        return attrs
