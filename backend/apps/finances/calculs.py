"""Statut de règlement d'un montant (achats aux particuliers)."""
from decimal import Decimal

ZERO = Decimal('0')


def statut_paiement(total, paye):
    """NON_PAYEE / PARTIELLE / PAYEE à partir du montant dû et du montant payé."""
    if paye <= 0:
        return 'NON_PAYEE'
    if paye >= total:
        return 'PAYEE'
    return 'PARTIELLE'
