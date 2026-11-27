from django.db import models
from django.db.models import F, Func, Q, Value
from django.db.models.functions import Lower

from .utils import AutoCodeMixin, normaliser_espaces


def telephone_normalise_sql():
    """Téléphone réduit à ses chiffres (et +) en SQL : « 07 01 23 45 67 » et « 0701234567 » sont le même numéro."""
    return Func(F("telephone"), Value("[^0-9+]"), Value(""), Value("g"),
                function="REGEXP_REPLACE", output_field=models.CharField())


class Parametre(models.Model):
    """Réglage de l'application enregistré sur le serveur (clé / valeur texte) : le même sur tous les postes."""

    cle = models.CharField(max_length=60, primary_key=True)
    valeur = models.TextField(blank=True)
    date_modification = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "parametre"

    def __str__(self):
        return self.cle


class Plantation(AutoCodeMixin, models.Model):
    code_prefix = "PLT-"

    code = models.CharField(max_length=30, unique=True, blank=True)
    nom = models.CharField(max_length=255)
    localisation = models.CharField(max_length=255, blank=True)
    unite_superficie = models.CharField(max_length=30, default="ha")
    description = models.TextField(blank=True)
    actif = models.BooleanField(default=True)
    date_creation = models.DateTimeField(auto_now_add=True)
    date_modification = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "plantation"
        ordering = ["nom"]

    def superficie_totale(self):
        """Superficie calculée : somme des superficies des blocs de tous ses campements (rien n'est saisi à ce niveau)."""
        return Bloc.objects.filter(campement__plantation=self).aggregate(t=models.Sum('superficie'))['t'] or 0

    def __str__(self):
        return self.nom


class Campement(AutoCodeMixin, models.Model):
    code_prefix = "CMP-"

    plantation = models.ForeignKey(Plantation, on_delete=models.PROTECT, related_name="campements")
    # Un campement a toujours un responsable : une personne (sans compte obligatoire), payée pour les travaux du campement
    responsable = models.ForeignKey(
        'Personne',
        on_delete=models.PROTECT,
        related_name='campements_responsable',
        verbose_name='Responsable'
    )
    code = models.CharField(max_length=30, unique=True, blank=True)
    nom = models.CharField(max_length=255)
    localisation = models.CharField(max_length=255, blank=True)
    description = models.TextField(blank=True)
    actif = models.BooleanField(default=True)
    date_creation = models.DateTimeField(auto_now_add=True)
    date_modification = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "campement"
        ordering = ["nom"]

    def superficie_totale(self):
        """Superficie calculée : somme des superficies de ses blocs (rien n'est saisi à ce niveau)."""
        return self.blocs.aggregate(t=models.Sum('superficie'))['t'] or 0

    def __str__(self):
        return self.nom


class Bloc(AutoCodeMixin, models.Model):
    code_prefix = "BLC-"

    campement = models.ForeignKey(Campement, on_delete=models.PROTECT, related_name="blocs")
    code = models.CharField(max_length=50, unique=True, blank=True)
    nom = models.CharField(max_length=150)
    localisation = models.CharField(max_length=255, blank=True)
    superficie = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    unite_superficie = models.CharField(max_length=30, default="ha")
    # Nombre de plantes présentes sur la superficie du bloc
    nombre_plantes = models.PositiveIntegerField(default=0)
    description = models.TextField(blank=True)
    actif = models.BooleanField(default=True)
    date_creation = models.DateTimeField(auto_now_add=True)
    date_modification = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "bloc"
        ordering = ["code"]
        indexes = [models.Index(fields=["campement"], name="idx_bloc_campement")]
        constraints = [models.CheckConstraint(condition=models.Q(superficie__gte=0), name="ck_bloc_superficie_positive")]

    def __str__(self):
        # Le code du bloc n'est jamais affiché : le nom, avec son campement (deux campements peuvent avoir un « Bloc 2 »)
        return f"{self.nom} ({self.campement.nom})" if self.campement_id else self.nom


class Personne(AutoCodeMixin, models.Model):
    """
    Personne connue de l'application (refonte client) : responsable de campement (nom, prénom, téléphone, sans compte
    obligatoire) ou titulaire d'un compte de connexion. Plus d'ouvriers, de fonctions ni d'équipes.
    """

    code_field = "matricule"
    code_prefix = "MAT-"
    code_width = 4

    matricule = models.CharField(max_length=50, unique=True, blank=True)
    nom = models.CharField(max_length=100)
    prenom = models.CharField(max_length=100)
    telephone = models.CharField(max_length=30, blank=True)
    actif = models.BooleanField(default=True)
    adresse = models.CharField(max_length=250, blank=True)
    observation = models.TextField(blank=True)
    date_creation = models.DateTimeField(auto_now_add=True)
    date_modification = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "personne"
        ordering = ["nom", "prenom"]
        indexes = [
            models.Index(fields=["nom", "prenom"], name="idx_personne_nom"),
            models.Index(fields=["telephone"], name="idx_personne_tel"),
        ]
        constraints = [
            # Une personne n'existe qu'une fois : même nom et même prénom (sans tenir compte des majuscules)
            models.UniqueConstraint(Lower("nom"), Lower("prenom"), name="uniq_personne_nom_prenom"),
            # Un numéro de téléphone n'appartient qu'à une personne, quelle que soit sa mise en forme
            models.UniqueConstraint(telephone_normalise_sql(), condition=~Q(telephone=""), name="uniq_personne_telephone"),
        ]

    def __str__(self):
        return f"{self.prenom} {self.nom}"

    def save(self, *args, **kwargs):
        # Espaces normalisés : « Kouassi  Jean » et « Kouassi Jean » sont la même personne
        self.nom = normaliser_espaces(self.nom)
        self.prenom = normaliser_espaces(self.prenom)
        self.telephone = normaliser_espaces(self.telephone)
        super().save(*args, **kwargs)

    @property
    def nom_complet(self):
        return f"{self.prenom} {self.nom}"
