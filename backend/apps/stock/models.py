from decimal import Decimal

from django.db import models
from django.db.models import Case, Count, DecimalField, F, Q, Sum, Value, When
from django.db.models.functions import Coalesce

from apps.core.models import Campement
from apps.core.utils import AutoCodeMixin

ZERO = Value(Decimal("0"), output_field=DecimalField(max_digits=15, decimal_places=3))


def stock_expression(prefix=""):
    """Stock = Σ entrées − Σ sorties + Σ ajustements (quantité signée), calculé en SQL."""
    signe = Case(
        When(**{f"{prefix}type_mouvement": "SORTIE"}, then=-F(f"{prefix}quantite")),
        default=F(f"{prefix}quantite"),
        output_field=DecimalField(max_digits=15, decimal_places=3),
    )
    return Coalesce(Sum(signe), ZERO)


def _ids(campement_id):
    """Un campement (id) ou plusieurs (liste d'ids)."""
    return list(campement_id) if isinstance(campement_id, (list, tuple, set)) else [campement_id]


class ProduitQuerySet(models.QuerySet):
    def avec_stock(self, campement_id=None):
        """Stock de chaque produit : dans un campement si campement_id est donné, sinon total de tous les campements."""
        signe = Case(
            When(mouvements__type_mouvement="SORTIE", then=-F("mouvements__quantite")),
            default=F("mouvements__quantite"),
            output_field=DecimalField(max_digits=15, decimal_places=3),
        )
        filtre = Q(mouvements__campement_id__in=_ids(campement_id)) if campement_id else None
        return self.annotate(stock_calcule=Coalesce(Sum(signe, filter=filtre), ZERO),
                             nb_mouvements=Count('mouvements', filter=filtre))


def stocks_par_campement(produits=None, campement_id=None):
    """
    Le stock se tient par campement (21 nov. 2026) : {produit_id: [{campement_id, campement_nom, stock}]} pour chaque
    campement où le produit a eu au moins un mouvement (campements par nom).
    """
    mouvements = MouvementStock.objects.all()
    if produits is not None:
        mouvements = mouvements.filter(produit_id__in=[getattr(p, 'pk', p) for p in produits])
    if campement_id:
        mouvements = mouvements.filter(campement_id__in=_ids(campement_id))
    resultat = {}
    for ligne in (mouvements.values('produit_id', 'campement_id', 'campement__nom')
                  .annotate(stock=stock_expression()).order_by('campement__nom', 'campement_id')):
        resultat.setdefault(ligne['produit_id'], []).append(
            {'campement_id': ligne['campement_id'], 'campement_nom': ligne['campement__nom'], 'stock': ligne['stock']})
    return resultat


class Produit(AutoCodeMixin, models.Model):
    code_prefix = "PRD-"

    code = models.CharField(max_length=50, unique=True, blank=True)
    nom = models.CharField(max_length=150)
    categorie = models.CharField(max_length=100, blank=True)
    unite = models.CharField(max_length=50)
    prix_unitaire = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    stock_minimum = models.DecimalField(max_digits=15, decimal_places=3, default=0)
    actif = models.BooleanField(default=True)
    description = models.TextField(blank=True)

    objects = ProduitQuerySet.as_manager()

    class Meta:
        db_table = "produit"
        ordering = ["nom"]
        constraints = [
            models.CheckConstraint(condition=models.Q(prix_unitaire__gte=0, stock_minimum__gte=0), name="ck_produit_valeurs_positives"),
        ]

    def __str__(self):
        return self.nom

    def stock_actuel(self, campement=None):
        """Stock du produit dans un campement (objet ou id), ou de tous les campements."""
        mouvements = self.mouvements.all()
        if campement is not None:
            mouvements = mouvements.filter(campement_id=getattr(campement, 'pk', campement))
        return mouvements.aggregate(total=stock_expression())["total"]


class MouvementStock(models.Model):
    class TypeMouvement(models.TextChoices):
        ENTREE = "ENTREE", "Entrée"
        SORTIE = "SORTIE", "Sortie"
        AJUSTEMENT = "AJUSTEMENT", "Ajustement"

    produit = models.ForeignKey(Produit, on_delete=models.PROTECT, related_name="mouvements")
    travail = models.ForeignKey("exploitation.Travail", on_delete=models.SET_NULL, null=True, blank=True, related_name="mouvements_stock")
    # Campement où se trouve le stock (21 nov. 2026 : le stock se tient par campement)
    campement = models.ForeignKey(Campement, on_delete=models.PROTECT, related_name="mouvements_stock")
    type_mouvement = models.CharField(max_length=15, choices=TypeMouvement.choices)
    # Toujours positive pour ENTREE/SORTIE ; signée pour un AJUSTEMENT
    quantite = models.DecimalField(max_digits=15, decimal_places=3)
    prix_unitaire = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    date_mouvement = models.DateField()
    motif = models.CharField(max_length=255, blank=True)
    reference = models.CharField(max_length=100, blank=True)
    observation = models.TextField(blank=True)

    class Meta:
        db_table = "mouvement_stock"
        ordering = ["-date_mouvement", "-id"]
        indexes = [
            models.Index(fields=["produit", "date_mouvement"], name="idx_stock_produit_date"),
            models.Index(fields=["campement", "date_mouvement"], name="idx_stock_campement_date"),
        ]
        constraints = [
            # Entrée et sortie : quantité strictement positive ; seul un ajustement peut être signé (jamais nul)
            models.CheckConstraint(
                condition=models.Q(type_mouvement="AJUSTEMENT", quantite__lt=0) | models.Q(quantite__gt=0),
                name="ck_mouvement_quantite_coherente"),
            models.CheckConstraint(condition=models.Q(prix_unitaire__gte=0), name="ck_mouvement_prix_positif"),
        ]

    @property
    def quantite_signee(self):
        return -self.quantite if self.type_mouvement == self.TypeMouvement.SORTIE else self.quantite
