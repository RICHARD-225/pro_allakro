"""
Notifications de l'application (cloche de l'en-tête).

Événements : stock passé sous le seuil, paiement ou travail annulé, compte bloqué après trop d'échecs de connexion, clôture ou
réouverture d'un mois, rémunérations restant à payer (rappel quotidien calculé à la consultation).
"""
from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from .models import Notification, RoleUtilisateur, Utilisateur

from apps.core import formats


def destinataires(exclure=None):
    """
    Comptes Superviseur actifs (refonte client : un seul rôle ; la production peut en avoir deux, ex. le gérant et le client),
    sans l'auteur de l'action.
    """
    comptes = Utilisateur.objects.filter(actif=True, role__code=RoleUtilisateur.BIG_BOSS)
    if exclure is not None:
        comptes = comptes.exclude(pk=getattr(exclure, 'pk', exclure))
    return comptes


def notifier(comptes, type_, titre, message='', lien='', cle=''):
    """Crée la notification pour chaque compte (une seule fois par compte quand `cle` est renseignée)."""
    creees = []
    for compte in comptes:
        if cle and Notification.objects.filter(utilisateur=compte, cle=cle).exists():
            continue
        creees.append(Notification(utilisateur=compte, type=type_, titre=titre[:150], message=message[:255], lien=lien[:150], cle=cle[:120]))
    Notification.objects.bulk_create(creees, ignore_conflicts=True)
    return len(creees)


def notifier_big_boss(type_, titre, message='', lien='', cle='', auteur=None):
    return notifier(destinataires(exclure=auteur), type_, titre, message, lien, cle)


def alerte_stock(produit, stock_avant, stock_apres, auteur=None, campement=None):
    """Notifie tous les comptes quand le stock d'un produit dans un campement passe SOUS son seuil (pas à chaque mouvement)."""
    if produit.stock_minimum > 0 and stock_avant >= produit.stock_minimum > stock_apres:
        lieu = f' à {campement.nom}' if campement is not None else ''
        notifier(destinataires(exclure=auteur), 'stock', f'Stock sous le seuil : {produit.nom}{lieu}',
                 f'{stock_apres.normalize():f} {produit.unite} en stock{lieu} (seuil {produit.stock_minimum.normalize():f}).', '/stock')


def rappel_remunerations(utilisateur):
    """
    Rappel quotidien au compte principal (refonte client) : campements dont les travaux de plus de 7 jours ne sont pas
    entièrement payés.
    """
    from apps.core.models import Campement
    from apps.finances import campements as regles

    if not getattr(utilisateur, 'is_big_boss', False):
        return
    aujourdhui = timezone.localdate()
    cle = f'campements-a-payer:{aujourdhui.isoformat()}'
    if Notification.objects.filter(utilisateur=utilisateur, cle=cle).exists():
        return
    limite = aujourdhui - timedelta(days=7)
    restes = [regles.du(c, jusqu_au=limite) - regles.paye(c) for c in Campement.objects.filter(actif=True)]
    restes = [r for r in restes if r > 0]
    if not restes:
        return
    total = sum(restes, Decimal('0'))
    notifier([utilisateur], 'salaires', 'Travaux à payer',
             f"{len(restes)} campement(s) ont des travaux de plus de 7 jours non payés : {formats.fcfa(total)}.",
             '/bilan', cle)
