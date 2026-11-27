from decimal import Decimal

from django.db import models

from apps.core.models import Bloc, Campement
from apps.core.utils import AutoCodeMixin, periode_of

CENT = Decimal("0.01")


class CategorieDepense(AutoCodeMixin, models.Model):
    # Rubrique du rapport du mois (feuille du client : « Dépenses plantation », « Prévisions »)
    class Rubrique(models.TextChoices):
        PLANTATION = "PLANTATION", "Dépenses plantation"
        PREVISIONS = "PREVISIONS", "Prévisions"

    code_prefix = "CAT-"
    # Catégories système alimentées automatiquement (achats aux particuliers, paiements des salaires)
    CODE_ACHAT_PARTICULIERS = "CAT-ACH"
    LIBELLE_ACHAT_PARTICULIERS = "Achat de produits particuliers"
    CODE_SALAIRES = "CAT-SAL"  # ancienne catégorie des paiements de campement (supprimée le 17 nov. 2026)
    LIBELLE_SALAIRES = "Paiements des campements"
    # Travaux des campements : une dépense par saisie d'activité valide (demande du 17 nov. 2026)
    CODE_TRAVAUX = "CAT-TRV"
    LIBELLE_TRAVAUX = "Travaux des campements"

    code = models.CharField(max_length=50, unique=True, blank=True)
    libelle = models.CharField(max_length=150)
    actif = models.BooleanField(default=True)
    rubrique = models.CharField(max_length=20, choices=Rubrique.choices, default=Rubrique.PLANTATION)

    class Meta:
        db_table = "categorie_depense"
        ordering = ["libelle"]

    def __str__(self):
        return self.libelle

    @property
    def systeme(self):
        return self.code in (self.CODE_ACHAT_PARTICULIERS, self.CODE_SALAIRES, self.CODE_TRAVAUX)

    @classmethod
    def achat_particuliers(cls):
        categorie, _ = cls.objects.get_or_create(
            code=cls.CODE_ACHAT_PARTICULIERS,
            defaults={"libelle": cls.LIBELLE_ACHAT_PARTICULIERS, "actif": True},
        )
        return categorie

    @classmethod
    def travaux(cls):
        categorie, _ = cls.objects.get_or_create(
            code=cls.CODE_TRAVAUX, defaults={"libelle": cls.LIBELLE_TRAVAUX, "actif": True},
        )
        return categorie

    @classmethod
    def salaires(cls):
        categorie, _ = cls.objects.get_or_create(
            code=cls.CODE_SALAIRES, defaults={"libelle": cls.LIBELLE_SALAIRES, "actif": True},
        )
        return categorie


class Tiers(models.Model):
    nom = models.CharField(max_length=255)
    telephone = models.CharField(max_length=30, blank=True)
    adresse = models.CharField(max_length=255, blank=True)
    type_tiers = models.CharField(max_length=100, blank=True)
    observation = models.TextField(blank=True)
    actif = models.BooleanField(default=True)

    class Meta:
        db_table = "tiers"
        ordering = ["nom"]

    def __str__(self):
        return self.nom


class Depense(models.Model):
    # Dépense saisie : « Payée ». Achat : « Payée en partie » puis « Payée ». Travail : « Payée » dès la saisie (payée en
    # totalité) ; « À payer » ou « Payée en partie » ne restent possibles que pour d'anciennes saisies.
    class Statut(models.TextChoices):
        A_PAYER = 'A_PAYER', 'À payer'
        AVANCE = 'AVANCE', 'Payée en partie'
        PAYEE = 'PAYEE', 'Payée'

    # Campement de la dépense ; vide = prévision pour tous les campements (19 nov. 2026)
    campement = models.ForeignKey(Campement, on_delete=models.PROTECT, null=True, blank=True, related_name="depenses")
    statut = models.CharField(
        max_length=15,
        choices=Statut.choices,
        default=Statut.PAYEE
    )
    # Bloc : seulement pour la dépense d'un travail (celui du travail) ; toute autre dépense se fait par campement
    bloc = models.ForeignKey(Bloc, on_delete=models.PROTECT, null=True, blank=True, related_name="depenses")
    categorie = models.ForeignKey(CategorieDepense, on_delete=models.PROTECT, related_name="depenses")
    tiers = models.ForeignKey(Tiers, on_delete=models.SET_NULL, null=True, blank=True, related_name="depenses")
    # Saisie d'activité dont la dépense est le coût (supprimée avec elle)
    travail = models.OneToOneField("exploitation.Travail", on_delete=models.CASCADE, null=True, blank=True, related_name="depense")
    date_depense = models.DateField()
    designation = models.CharField(max_length=255)
    quantite = models.DecimalField(max_digits=15, decimal_places=3, default=1)
    unite = models.CharField(max_length=50, blank=True)
    prix_unitaire = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    montant_total = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    numero_justificatif = models.CharField(max_length=100, blank=True)
    justificatif = models.TextField(blank=True)
    observation = models.TextField(blank=True)
    date_creation = models.DateTimeField(auto_now_add=True)
    date_modification = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "depense"
        ordering = ["-date_depense", "-id"]
        indexes = [
            models.Index(fields=["campement", "date_depense"], name="idx_depense_camp_date"),
            models.Index(fields=["bloc", "date_depense"], name="idx_depense_bloc_date"),
        ]
        constraints = [
            models.CheckConstraint(condition=models.Q(montant_total__gte=0), name="ck_depense_montant_positif"),
            models.CheckConstraint(condition=models.Q(quantite__gte=0, prix_unitaire__gte=0), name="ck_depense_qte_prix_positifs"),
        ]

    def __str__(self):
        return self.designation

    @property
    def periode(self):
        return periode_of(self.date_depense)

    @property
    def est_prevision(self):
        return self.categorie.rubrique == CategorieDepense.Rubrique.PREVISIONS

    def save(self, *args, **kwargs):
        # Dépense d'un travail : le campement est celui de son bloc
        if self.bloc_id:
            self.campement_id = self.bloc.campement_id
        quantite = Decimal(self.quantite or 0)
        prix = Decimal(self.prix_unitaire or 0)
        if prix > 0 and quantite > 0:
            self.montant_total = (quantite * prix).quantize(CENT)
        elif quantite > 0:
            self.prix_unitaire = (Decimal(self.montant_total or 0) / quantite).quantize(CENT)
        super().save(*args, **kwargs)


class TypePaiement(models.TextChoices):
    """Mode de paiement (paiements de campement, achats)."""
    ESPECES = "ESPECES", "Espèces"
    MOBILE_MONEY = "MOBILE_MONEY", "Mobile Money"
    VIREMENT = "VIREMENT", "Virement"
    AUTRE = "AUTRE", "Autre"


class PaiementCampement(AutoCodeMixin, models.Model):
    """
    Paiement d'un campement (refonte client) : versé au responsable du campement, total ou partiel, plusieurs fois si
    besoin ; il règle le dû du campement (ses saisies d'activité). Chaque paiement a son reçu. Depuis le 17 nov. 2026 il
    n'a plus de dépense : ce sont les travaux qui sont des dépenses, et le paiement les fait passer à « Payée ».
    Annulé, il reste dans l'historique mais ne compte plus ; il peut être réactivé.
    """

    code_field = "numero"
    code_prefix = "PCP-"
    code_width = 5

    numero = models.CharField(max_length=20, unique=True, blank=True)
    campement = models.ForeignKey(Campement, on_delete=models.PROTECT, related_name="paiements_campement")
    montant = models.DecimalField(max_digits=15, decimal_places=2)
    date_paiement = models.DateField()
    type_paiement = models.CharField(max_length=20, choices=TypePaiement.choices)
    reference = models.CharField(max_length=150, blank=True)
    observation = models.TextField(blank=True)
    # Bénéficiaire au moment du paiement (le responsable du campement) : figé pour le reçu, même s'il change ensuite
    beneficiaire_nom = models.CharField(max_length=200)
    beneficiaire_telephone = models.CharField(max_length=30, blank=True)
    depense = models.OneToOneField(Depense, on_delete=models.SET_NULL, null=True, blank=True, related_name="paiement_campement")
    annule = models.BooleanField(default=False)
    date_annulation = models.DateTimeField(null=True, blank=True)
    motif_annulation = models.CharField(max_length=255, blank=True)
    date_creation = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "paiement_campement"
        ordering = ["-date_paiement", "-id"]
        indexes = [models.Index(fields=["campement", "date_paiement"], name="idx_paiement_camp_date")]
        constraints = [models.CheckConstraint(condition=models.Q(montant__gt=0), name="ck_paiement_campement_montant_positif")]

    def __str__(self):
        return f"{self.numero} — {self.campement.nom}"

    @property
    def periode(self):
        return periode_of(self.date_paiement)

class ClotureMensuelle(models.Model):
    """
    Clôture d'un mois : les chiffres du mois sont figés (copie dans `resume`) et plus aucune écriture n'est possible sur ses
    données (travaux, dépenses, paiements, achats, mouvements de stock) tant que le Superviseur ne l'a pas rouvert.
    """

    periode = models.CharField(max_length=7, unique=True)  # AAAA-MM
    cloturee = models.BooleanField(default=True)
    date_cloture = models.DateTimeField(null=True, blank=True)
    cloturee_par = models.ForeignKey("accounts.Utilisateur", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    resume = models.JSONField(default=dict, blank=True)
    commentaire = models.CharField(max_length=255, blank=True)
    date_reouverture = models.DateTimeField(null=True, blank=True)
    reouverte_par = models.ForeignKey("accounts.Utilisateur", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")

    class Meta:
        db_table = "cloture_mensuelle"
        ordering = ["-periode"]

    def __str__(self):
        return f"{self.periode} ({'clôturé' if self.cloturee else 'rouvert'})"


# Conservée sans écran ni API : servira plus tard (décision du 13 nov. 2026)
class Prevision(models.Model):
    # Module « Prévisions » retiré le 11 octobre 2026 (plus d'écran, d'API, de rapport ni de tableau de bord).
    # La table et ses données sont conservées telles quelles : aucune suppression sans décision explicite.
    campement = models.ForeignKey(Campement, on_delete=models.PROTECT, related_name="previsions")
    bloc = models.ForeignKey(Bloc, on_delete=models.PROTECT, null=True, blank=True, related_name="previsions")
    categorie = models.ForeignKey(CategorieDepense, on_delete=models.PROTECT, null=True, blank=True, related_name="previsions")
    periode_debut = models.DateField()
    periode_fin = models.DateField()
    designation = models.CharField(max_length=255)
    montant_prevu = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    observation = models.TextField(blank=True)

    class Meta:
        db_table = "prevision"
        ordering = ["-periode_debut", "id"]
        indexes = [models.Index(fields=["campement", "periode_debut", "periode_fin"], name="idx_prevision_periode")]

    @property
    def periode(self):
        return periode_of(self.periode_debut)
