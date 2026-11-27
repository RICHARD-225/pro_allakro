// Central design tokens and app constants

export const APP_NAME = 'ALLAKRO';
export const APP_TAGLINE = 'Gestion des plantations';

export const COLORS = {
  primary: 'forest',
  secondary: 'leaf',
  accent: 'olive',
  neutral: 'ink',
  surface: 'cream',
  warning: 'earth',
};

// Status colors for badges
export const STATUS_STYLES = {
  active: 'bg-leaf-100 text-leaf-700',
  inactive: 'bg-ink-100 text-ink-500',
  pending: 'bg-olive-100 text-olive-700',
  paid: 'bg-leaf-100 text-leaf-700',
  partial: 'bg-olive-100 text-olive-700',
  unpaid: 'bg-earth-100 text-earth-700',
  low: 'bg-earth-100 text-earth-700',
  ok: 'bg-leaf-100 text-leaf-700',
  draft: 'bg-ink-100 text-ink-500',
  done: 'bg-forest-100 text-forest-700',
  in_progress: 'bg-olive-100 text-olive-700',
  planned: 'bg-sage-100 text-sage-700',
  
  VALIDE: 'bg-forest-100 text-forest-700',
  ANNULE: 'bg-ink-100 text-ink-500',
  ANNULEE: 'bg-ink-100 text-ink-500',
  NON_PAYEE: 'bg-earth-100 text-earth-700',
  A_PAYER: 'bg-earth-100 text-earth-700',
  PARTIELLE: 'bg-olive-100 text-olive-700',
  PAYEE: 'bg-leaf-100 text-leaf-700',
  AVANCE: 'bg-olive-100 text-olive-700',
};

// Refonte client : un seul compte, le Superviseur (code interne big_boss)
export const ROLE_LABELS = {
  big_boss: 'Superviseur',
};

// Chart color palette (cohesive nature tones)
export const CHART_COLORS = [
  '#2f6142', // forest-600
  '#519744', // leaf-500
  '#97902f', // olive-500
  '#5e8767', // sage-500
  '#ad6e47', // earth-500
  '#73b063', // leaf-400
  '#c8c45e', // olive-300
  '#7fa385', // sage-400
];

// Catégorie de dépense alimentée automatiquement par les achats aux particuliers (créée par le serveur)
export const CATEGORIE_ACHAT_PARTICULIERS = 'Achat de produits particuliers';

// Statuts d'une saisie d'activité (alignés backend) : un travail déjà fait est valide, ou annulé sur décision
export const STATUT_TRAVAIL = {
  VALIDE: 'VALIDE',
  ANNULE: 'ANNULE',
};
export const STATUT_TRAVAIL_LABELS = {
  VALIDE: 'Valide',
  ANNULE: 'Annulé',
};

// Statuts des dépenses (alignés backend) : une dépense saisie ou un travail (payé à la saisie) est « Payée » ; un achat
// réglé en plusieurs fois est « Payée en partie » jusqu'au solde ; « À payer » ne reste que pour d'anciennes saisies.
export const STATUT_DEPENSE = {
  A_PAYER: 'A_PAYER',
  AVANCE: 'AVANCE',
  PAYEE: 'PAYEE',
};
export const STATUT_DEPENSE_LABELS = {
  A_PAYER: 'À payer',
  AVANCE: 'Payée en partie',
  PAYEE: 'Payée',
};
// Rubriques du rapport du mois (feuille du client)
export const RUBRIQUES = [{ value: 'PLANTATION', label: 'Dépenses plantation' }, { value: 'PREVISIONS', label: 'Prévisions' }];

// Règlement d'un achat aux particuliers (distinct du statut de sa dépense)
export const STATUT_ACHAT_LABELS = {
  NON_PAYEE: 'Non payé',
  PARTIELLE: 'Partiellement payé',
  PAYEE: 'Payé',
};

// Statuts des rémunérations (section Salaires)
export const STATUT_SALAIRE_LABELS = {
  NON_PAYEE: 'À payer',
  PARTIELLE: 'Partiellement payé',
  PAYEE: 'Payé',
  ANNULEE: 'Annulé',
};

// Rôles dans l'équipe d'un travail
// Types de paiement (alignés backend)
export const TYPE_PAIEMENT = {
  ESPECES: 'ESPECES',
  MOBILE_MONEY: 'MOBILE_MONEY',
  VIREMENT: 'VIREMENT',
  AUTRE: 'AUTRE',
};
export const TYPE_PAIEMENT_LABELS = {
  ESPECES: 'Espèces',
  MOBILE_MONEY: 'Mobile Money',
  VIREMENT: 'Virement',
  AUTRE: 'Autre',
};

// Months
export const MONTHS = [
  'Janvier', 'Février', 'Mars', 'Avril', 'Mai', 'Juin',
  'Juillet', 'Août', 'Septembre', 'Octobre', 'Novembre', 'Décembre',
];

export const MONTHS_SHORT = [
  'Jan', 'Fév', 'Mar', 'Avr', 'Mai', 'Jun',
  'Jul', 'Aoû', 'Sep', 'Oct', 'Nov', 'Déc',
];

// Pagination
export const DEFAULT_PAGE_SIZE = 10;
export const PAGE_SIZE_OPTIONS = [10, 25, 50, 100];

