// Unités communes (travaux, dépenses, achats) : mêmes codes que le serveur (`core/unites.py`). « plantes » = plants ; « personnes » : par personne.
export const UNITES = [
  { value: 'plantes', label: 'Plants' },
  { value: 'kg', label: 'kg' },
  { value: 'ha', label: 'Hectare (ha)' },
  { value: 'jours', label: 'Jours' },
  { value: 'm²', label: 'm²' },
  { value: 'litre', label: 'Litre' },
  { value: 'personnes', label: 'Personnes (par personne)' },
];
// Seules ces unités ont un plafond : le nombre de plants ou la superficie du bloc
export const UNITES_PLAFONNEES = ['plantes', 'ha'];
// « 1 430 plants », « 20 F / plant »
export const nomUnite = (u) => ({ plantes: 'plants', litre: 'litres' }[u] ?? u ?? '');
export const parUnite = (u) => ({ plantes: 'plant', jours: 'jour', personnes: 'personne' }[u] ?? u ?? '');
