// Couche services : accès à l'API Django REST (données réelles en base).
// Les calculs (montants, soldes, stock, codes automatiques) et les validations sont faits par le serveur.
import api from '@/api/client';

function resource(path) {
  return {
    getAll: (params) => api.get(`/${path}/`, params),
    // Liste paginée par le serveur (params : page, page_size, q, ordering + filtres) → { count, page, pages, results }
    page: (params) => api.get(`/${path}/`, params),
    // Indicateurs de la page sur toutes les lignes filtrées (même filtres et recherche que la liste)
    totaux: (params) => api.get(`/${path}/totaux/`, params),
    getById: (id) => api.get(`/${path}/${id}/`),
    create: (data) => api.post(`/${path}/`, data),
    update: (id, data) => api.patch(`/${path}/${id}/`, data),
    remove: (id) => api.delete(`/${path}/${id}/`),
  };
}

// Exploitation
export const plantationsService = resource('plantations');
export const campementsService = {
  ...resource('campements'),
  // Personnes actives proposées comme responsables (avec ou sans compte, avec les campements qu'elles gèrent)
  responsables: () => api.get('/campements/responsables/'),
};
export const blocsService = resource('blocs');
// Vue d'ensemble des campements : situation du mois de chacun, et fiche (mois en cours, activités, mois passés)
export const apercuCampementsService = {
  liste: () => api.get('/campements-apercu/'),
  resume: (id) => api.get(`/campements-apercu/${id}/`),
};
// Situation de chaque bloc (travaux du mois, activités, dernière saisie) : pour la ligne du bloc
export const apercuBlocsService = { liste: (params) => api.get('/blocs-apercu/', params) };
// Liste d'unités réutilisable (travaux, achats) ; unité par défaut : ha
export const unitesService = { getAll: () => api.get('/unites/') };

// Responsables de campement (prénom, nom, téléphone, sans compte)
export const personnesService = resource('personnes');

// Travaux = saisies d'activité (refonte client) : payées par campement
export const typesTravauxService = resource('types-travaux');
export const activitesService = typesTravauxService;
export const travauxService = {
  ...resource('travaux'),
  getByBloc: (blocId) => api.get('/travaux/', { bloc_id: blocId }),
  annuler: (id) => api.post(`/travaux/${id}/annuler/`),
  retablir: (id) => api.post(`/travaux/${id}/retablir/`),
  // Saisie d'activité (refonte client) : reste à traiter de chaque bloc, puis saisie de plusieurs blocs en une fois
  disponibilites: (params) => api.get('/travaux/disponibilites/', params),
  saisieGroupee: (data) => api.post('/travaux/saisie-groupee/', data),
};

// Finances
export const categoriesDepensesService = resource('categories-depenses');
export const depensesService = {
  ...resource('depenses'),
  // Désignations déjà saisies (avec catégorie, unité et dernier prix), proposées pendant la frappe
  designations: () => api.get('/depenses/designations/'),
};
// Rapport du mois : rubriques, désignations, coûts, total et cumul ; PDF à imprimer
export const rapportMoisService = {
  get: (params) => api.get('/rapport-mois/', params),
  telechargerPdf: (params) => api.download('/rapport-mois/pdf/', params),
  voirPdf: (params) => api.blob('/rapport-mois/pdf/', params),
};
// « Fait à … » et signataire des rapports imprimés : réglés une fois (Paramètres), enregistrés sur le serveur
export const reglagesRapportsService = {
  get: () => api.get('/reglages-rapports/'),
  update: (data) => api.patch('/reglages-rapports/', data),
};

// Paiements par campement et état mensuel (refonte client) : dû = saisies d'activité, payé au responsable du campement
export const paiementsCampementService = {
  ...resource('paiements-campement'),
  annuler: (id, motif = '') => api.post(`/paiements-campement/${id}/annuler/`, { motif }),
  reactiver: (id) => api.post(`/paiements-campement/${id}/reactiver/`),
  telechargerRecu: (id) => api.download(`/paiements-campement/${id}/recu/`),
  voirRecu: (id) => api.blob(`/paiements-campement/${id}/recu/`),
  etat: (params) => api.get('/etat-campements/', params),
  // Compte d'un campement : dû, payé, reste, situation de chaque mois et tous ses paiements ; relevé PDF pour le responsable
  compte: (campementId) => api.get(`/compte-campement/${campementId}/`),
  telechargerReleve: (campementId, params) => api.download(`/compte-campement/${campementId}/releve/`, params),
  voirReleve: (campementId, params) => api.blob(`/compte-campement/${campementId}/releve/`, params),
  // Relevés de tous les campements actifs dans un seul PDF
  telechargerReleves: (params) => api.download('/releves-campements/', params),
  voirReleves: (params) => api.blob('/releves-campements/', params),
  telechargerFicheTravaux: (params) => api.download('/fiche-travaux/', params),
  voirFicheTravaux: (params) => api.blob('/fiche-travaux/', params),
};
// Notifications du compte (cloche de l'en-tête)
export const notificationsService = {
  get: () => api.get('/notifications/'),
  lire: (id) => api.post(`/notifications/${id}/lire/`),
  toutLire: () => api.post('/notifications/lire-tout/'),
};
// Clôture mensuelle : chiffres du mois figés, plus d'écriture sur ses données
export const cloturesService = {
  getAll: () => api.get('/clotures/'),
  cloturer: (periode, commentaire = '') => api.post('/clotures/', { periode, commentaire }),
  rouvrir: (periode) => api.post(`/clotures/${periode}/rouvrir/`),
};
export const dashboardService = {
  get: (params) => api.get('/tableau-de-bord/', params),
};
export const rapportsService = {
  // Télécharge le rapport de gestion Excel (une feuille par thème) ; renvoie le nom du fichier
  telecharger: (params) => api.download('/rapport/', params),
  // Contenu du classeur (premières lignes de chaque feuille), pour l'aperçu à l'écran
  apercu: (params) => api.get('/rapport/apercu/', params),
};

// Stock
export const produitsService = resource('produits');
export const mouvementsService = resource('mouvements-stock');

// Achats aux particuliers
export const particuliersService = resource('particuliers');
export const achatsParticuliersService = {
  ...resource('achats-particuliers'),
  payer: (id, data) => api.post(`/achats-particuliers/${id}/payer/`, data),
  telechargerRecu: (id) => api.download(`/achats-particuliers/${id}/recu/`),
  voirRecu: (id) => api.blob(`/achats-particuliers/${id}/recu/`),
};

// Administration (refonte client : un seul compte, plus de gestion des utilisateurs)
export const journalService = resource('journal');
