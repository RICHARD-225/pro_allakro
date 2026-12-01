"""
Catégories de dépense proposées d'office (19 nov. 2026) : « Salaires » (ouvriers, chef d'équipe…) et les charges
courantes, rangées dans la rubrique du rapport du mois (Dépenses plantation ou Prévisions). Une catégorie déjà présente
(même nom, sans tenir compte des majuscules ni des accents) n'est jamais recréée.
"""
from apps.core.utils import cle_comparaison

PLANTATION, PREVISIONS = 'PLANTATION', 'PREVISIONS'
CATEGORIES_PAR_DEFAUT = [
    ('Salaires', PLANTATION),
    ('Produits phytosanitaires', PLANTATION),
    ('Engrais', PLANTATION),
    ('Matériel et outillage', PLANTATION),
    ('Entretien et réparations', PLANTATION),
    # Prévisions : carburant, loyer, communication, équipement (puis transport et nourriture). L'entretien est une dépense
    # de plantation (1er déc. 2026). Une catégorie déjà présente garde sa rubrique.
    ('Loyer', PREVISIONS),
    ('Carburant', PREVISIONS),
    ('Communication', PREVISIONS),
    ('Équipement', PREVISIONS),
    ('Transport', PREVISIONS),
    ('Nourriture', PREVISIONS),
]


def installer(modele, next_code):
    """Crée les catégories manquantes (modèle réel ou historique de migration). Renvoie le nombre de catégories créées."""
    existantes = {cle_comparaison(libelle) for libelle in modele.objects.values_list('libelle', flat=True)}
    creees = 0
    for libelle, rubrique in CATEGORIES_PAR_DEFAUT:
        if cle_comparaison(libelle) in existantes:
            continue
        modele.objects.create(code=next_code(modele, 'code', 'CAT-', 3), libelle=libelle, rubrique=rubrique, actif=True)
        creees += 1
    return creees
