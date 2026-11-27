"""
Format unique des chiffres (reçus, fiches, rapports, messages) — le même que l'interface (`frontend/src/utils/format.js`) :
- nombre : séparateur de milliers (espace insécable), virgule décimale, 2 décimales au plus, sans zéros inutiles
  (« 1 000 », « 12,5 », « 23,33 ») ;
- montant : arrondi au franc (« 150 000 FCFA ») ;
- prix unitaire : 2 décimales au plus (« 12,5 FCFA / plant »).
"""
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from .unites import nom_unite, par_unite

# Espace fine insécable : la même que l'interface (Intl fr-FR) ; un nombre ne se coupe jamais en fin de ligne
ESPACE = '\u202f'
ESPACE_PDF = '\u00a0'  # les polices des PDF n'ont pas l'espace fine : espace insécable ordinaire


def _decimal(valeur):
    try:
        return Decimal(str(valeur if valeur not in (None, '') else 0))
    except (InvalidOperation, ValueError):
        return Decimal('0')


def nombre(valeur, decimales=2):
    """1 000 / 12,5 / 23,33 (arrondi à `decimales`, sans zéros inutiles)."""
    valeur = _decimal(valeur).quantize(Decimal(1).scaleb(-decimales), rounding=ROUND_HALF_UP)
    signe = '-' if valeur < 0 else ''
    entier, _, fraction = f"{abs(valeur):f}".partition('.')
    fraction = fraction.rstrip('0')
    entier = f"{int(entier):,}".replace(',', ESPACE)
    return f"{signe}{entier},{fraction}" if fraction else f"{signe}{entier}"


def montant(valeur):
    """Montant arrondi au franc, sans « FCFA » (colonnes dont l'en-tête porte l'unité)."""
    return nombre(valeur, 0)


def fcfa(valeur):
    """150 000 FCFA."""
    return f"{montant(valeur)}{ESPACE}FCFA"


def prix(valeur, unite=None):
    """Prix unitaire : 20 FCFA, 12,5 FCFA / plant."""
    texte = f"{nombre(valeur)}{ESPACE}FCFA"
    return f"{texte} / {par_unite(unite)}" if unite else texte


def quantite(valeur, unite):
    """1 000 plants, 12,5 ha."""
    return f"{nombre(valeur)}{ESPACE}{nom_unite(unite)}".rstrip()


def pour_pdf(texte):
    """Même texte, avec l'espace que les polices des PDF savent afficher."""
    return str(texte).replace(ESPACE, ESPACE_PDF)
