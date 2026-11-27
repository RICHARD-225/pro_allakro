from django.contrib.auth.hashers import make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers


from .models import Journal, Utilisateur


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(write_only=True)


class ChangementMotDePasseSerializer(serializers.Serializer):
    ancien_mot_de_passe = serializers.CharField(write_only=True)
    nouveau_mot_de_passe = serializers.CharField(write_only=True)
    confirmation = serializers.CharField(write_only=True)

    def validate_ancien_mot_de_passe(self, value):
        from django.contrib.auth.hashers import check_password
        if not check_password(value, self.context['request'].user.password_hash):
            raise serializers.ValidationError('Mot de passe actuel incorrect.')
        return value

    def validate(self, attrs):
        nouveau = attrs['nouveau_mot_de_passe']
        if nouveau != attrs['confirmation']:
            raise serializers.ValidationError({'confirmation': 'La confirmation ne correspond pas au nouveau mot de passe.'})
        if nouveau == attrs['ancien_mot_de_passe']:
            raise serializers.ValidationError({'nouveau_mot_de_passe': "Le nouveau mot de passe doit être différent de l'actuel."})
        try:
            validate_password(nouveau)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({'nouveau_mot_de_passe': list(exc.messages)})
        return attrs

    def save(self):
        user = self.context['request'].user
        user.password_hash = make_password(self.validated_data['nouveau_mot_de_passe'])
        user.save(update_fields=['password_hash'])
        return user


class MotDePasseOublieSerializer(serializers.Serializer):
    email = serializers.CharField(max_length=150)


class ReinitialiserMotDePasseSerializer(serializers.Serializer):
    token = serializers.CharField(max_length=200)
    nouveau_mot_de_passe = serializers.CharField(write_only=True, max_length=128)
    confirmation = serializers.CharField(write_only=True, max_length=128)

    def validate(self, attrs):
        if attrs['nouveau_mot_de_passe'] != attrs['confirmation']:
            raise serializers.ValidationError({'confirmation': 'La confirmation ne correspond pas au nouveau mot de passe.'})
        return attrs


class MeSerializer(serializers.ModelSerializer):
    """Profil de l'utilisateur connecté, au format attendu par le frontend."""

    email = serializers.CharField(source='username')
    name = serializers.CharField(source='personne.nom_complet')
    role = serializers.CharField(source='role.code')
    role_libelle = serializers.CharField(source='role.libelle')
    personne_id = serializers.IntegerField()

    class Meta:
        model = Utilisateur
        fields = ['id', 'username', 'email', 'name', 'role', 'role_libelle', 'personne_id', 'derniere_connexion']


class JournalSerializer(serializers.ModelSerializer):
    utilisateur = serializers.SerializerMethodField()
    entite = serializers.CharField(source='table_concernee')
    timestamp = serializers.DateTimeField(source='date_action')

    class Meta:
        model = Journal
        fields = ['id', 'timestamp', 'utilisateur', 'action', 'entite', 'objet_id', 'details', 'adresse_ip']

    def get_utilisateur(self, obj):
        return obj.utilisateur.nom_complet if obj.utilisateur else 'Système'
