"""
Unités communes (travaux, dépenses, achats aux particuliers) : plants, kg, ha, jours, m², litre (demande du 16 nov. 2026),
personnes (« par personne », demande du 27 nov. 2026). « plantes » est le code historique des plants.
"""
UNITES = [
    ('plantes', 'plants'),
    ('kg', 'kg'),
    ('ha', 'ha (hectare)'),
    ('jours', 'jours'),
    ('m²', 'm² (mètre carré)'),
    ('litre', 'litre'),
    ('personnes', 'personnes (par personne)'),
]
UNITE_PAR_DEFAUT = 'ha'
CODES_UNITES = [code for code, _ in UNITES]
# Nom au pluriel (« 1 430 plants ») et au singulier (« 20 F / plant »)
_PLURIEL = {'plantes': 'plants', 'litre': 'litres'}
_SINGULIER = {'plantes': 'plant', 'jours': 'jour', 'personnes': 'personne'}


def nom_unite(code):
    return _PLURIEL.get(code, code or '')


def par_unite(code):
    return _SINGULIER.get(code, code or '')
