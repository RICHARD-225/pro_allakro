"""
Réglages de l'application enregistrés sur le serveur (21 nov. 2026) : « Fait à … » et signataire des rapports, saisis une
fois dans les Paramètres et repris sur tous les postes (plus mémorisés dans le navigateur).
"""
from .models import Parametre

LIEU_RAPPORT = 'rapport_lieu'
SIGNATAIRE_RAPPORT = 'rapport_signataire'
LONGUEUR_MAX = 80  # longueur reprise par le rapport imprimé


def lire(cle, defaut=''):
    valeur = Parametre.objects.filter(pk=cle).values_list('valeur', flat=True).first()
    return defaut if valeur is None else valeur


def ecrire(cle, valeur):
    Parametre.objects.update_or_create(pk=cle, defaults={'valeur': valeur})


def reglages_rapports():
    """{'lieu', 'signataire'} des rapports imprimés (vides tant que rien n'est réglé)."""
    return {'lieu': lire(LIEU_RAPPORT), 'signataire': lire(SIGNATAIRE_RAPPORT)}
