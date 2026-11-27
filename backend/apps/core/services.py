"""Règles des personnes (responsables de campement, titulaires de compte) : une personne n'existe qu'une fois."""
from .models import Personne, telephone_normalise_sql
from .utils import normaliser_espaces, normaliser_telephone


def personnes_queryset():
    return Personne.objects.prefetch_related('campements_responsable')


def personne_en_double(nom, prenom, exclure=None):
    """Personne déjà enregistrée sous ce nom et ce prénom (majuscules et espaces ignorés)."""
    doublons = Personne.objects.filter(nom__iexact=normaliser_espaces(nom), prenom__iexact=normaliser_espaces(prenom))
    if exclure is not None:
        doublons = doublons.exclude(pk=exclure.pk)
    return doublons.first()


def telephone_attribue(telephone, exclure=None):
    """Personne qui a déjà ce numéro, quelle que soit sa mise en forme (espaces, tirets, points)."""
    numero = normaliser_telephone(telephone)
    if not numero:
        return None
    doublons = Personne.objects.annotate(numero=telephone_normalise_sql()).filter(numero=numero)
    if exclure is not None:
        doublons = doublons.exclude(pk=exclure.pk)
    return doublons.first()
