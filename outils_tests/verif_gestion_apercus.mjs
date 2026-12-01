// Demande du 30 nov. 2026 : situation de chaque bloc sur sa ligne, design de « Gestion du quotidien » (cartes de campements),
// aperçu de chaque fiche (fiche des travaux, relevé, classeur Excel, reçu) et classeur Excel réorganisé.
// Captures dans captures/. Usage : node verif_gestion_apercus.mjs   (serveurs de test lancés, base de démonstration chargée)
import puppeteer from 'puppeteer-core';
import fs from 'node:fs';
const MDP_DEMO = process.env.ALLAKRO_DEMO_MOT_DE_PASSE;
if (!MDP_DEMO) { console.error('Définissez la variable d\'environnement ALLAKRO_DEMO_MOT_DE_PASSE (mot de passe du compte de démonstration).'); process.exit(1); }

const BASE = 'http://localhost:5180';
const pause = (ms) => new Promise((r) => setTimeout(r, ms));
fs.mkdirSync('captures', { recursive: true });
const navigateur = await puppeteer.connect({ browserURL: 'http://127.0.0.1:9333', defaultViewport: null });
const page = await navigateur.newPage();
await page.setViewport({ width: 1440, height: 900 });
await page.setCacheEnabled(false);
const erreurs = [];
let ok = 0;
let connecte = false;
const verifier = (cond, libelle, detail = '') => { if (cond) ok++; else erreurs.push(`${libelle} ${detail}`); console.log(`${cond ? 'OK  ' : 'ÉCHEC'} ${libelle} ${detail}`); };
page.on('response', (r) => { if (r.url().includes('/api/') && r.status() >= 400 && !r.url().includes('/auth/')) erreurs.push(`API ${r.status()} ${r.url()}`); });
page.on('pageerror', (e) => erreurs.push(`JavaScript ${String(e).slice(0, 160)}`));
page.on('console', (m) => { if (connecte && m.type() === 'error') erreurs.push(`JavaScript ${m.text().slice(0, 160)}`); });
await page.goto(`${BASE}/login`, { waitUntil: 'networkidle0' });
await page.evaluate(() => { localStorage.setItem('allakro_startup_seen', 'true'); localStorage.setItem('allakro_theme', 'light'); localStorage.removeItem('allakro.vue-campements'); });
await page.reload({ waitUntil: 'networkidle0' });
await page.type('input[type=email]', 'admin@allakro.com');
await page.type('input[autocomplete="current-password"]', MDP_DEMO);
await page.evaluate(() => [...document.querySelectorAll('button')].find((b) => b.textContent.includes('Se connecter')).click());
await page.waitForFunction(() => location.pathname === '/dashboard', { timeout: 20000 });
connecte = true;
const api = (chemin) => page.evaluate(async (c) => (await fetch(`/api/v1${c}`)).json(), chemin);
const texte = () => page.evaluate(() => document.querySelector('main').innerText);
const ecran = async (nom, plein = true) => { await pause(700); await page.screenshot({ path: `captures/${nom}.png`, fullPage: plein }); };
const debordement = () => page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1 || document.querySelector('main').scrollWidth > document.querySelector('main').clientWidth + 1);
const cliquer = (selecteurTexte, portee = 'main') => page.evaluate((s, p) => {
  const b = [...document.querySelectorAll(`${p} button, ${p} a`)].find((x) => x.textContent.trim().includes(s));
  if (!b) return false; b.click(); return true;
}, selecteurTexte, portee);

// --- Barre « Gestion du quotidien » et cartes de campements ---
await page.goto(`${BASE}/campements`, { waitUntil: 'networkidle0' });
await pause(800);
const nav = await page.evaluate(() => {
  const n = document.querySelector('nav[aria-label="Gestion du quotidien"]');
  return n ? { onglets: [...n.querySelectorAll('[role=tab]')].map((x) => x.textContent.trim()), actif: n.querySelector('[role=tab][aria-current=page]')?.textContent.trim() } : null;
});
verifier(nav && nav.onglets.join('|') === 'Campements|Travaux|Dépenses|Blocs|Personnel|Plantations' && nav.actif === 'Campements', 'Barre de gestion : pastilles dans l\'ordre, onglet actif repéré', JSON.stringify(nav));
const campements = await api('/campements-apercu/');
const nbCartes = await page.evaluate(() => document.querySelectorAll('[data-testid=carte-campement]').length);
verifier(nbCartes === campements.campements.length && nbCartes > 0, 'Campements : une carte par campement (vue par défaut)', `${nbCartes}/${campements.campements.length}`);
const carte = await page.evaluate(() => document.querySelector('[data-testid=carte-campement]').innerText);
verifier(/Blocs/.test(carte) && /Superficie/.test(carte) && /Plants/.test(carte) && /Travaux ·/.test(carte) && /Payé/.test(carte), 'Carte : terrain, travaux du mois et paiement', carte.replace(/\s+/g, ' ').slice(0, 110));
verifier(!(await debordement()), 'Campements (cartes) : pas de débordement à 1440 px');
await ecran('gestion_campements_cartes_1440', false);
await page.type('main input[placeholder="Rechercher..."]', 'zzzz');
await pause(300);
verifier((await texte()).includes('Aucun résultat'), 'Cartes : recherche sans résultat');
await page.evaluate(() => { const i = document.querySelector('main input[placeholder="Rechercher..."]'); i.focus(); });
await page.keyboard.down('Control'); await page.keyboard.press('KeyA'); await page.keyboard.up('Control'); await page.keyboard.press('Backspace');
await pause(300);
await page.click('[data-testid=vue-liste]');
await pause(500);
verifier(await page.evaluate(() => !!document.querySelector('main table') && !document.querySelector('[data-testid=carte-campement]')), 'Bouton Liste : le tableau remplace les cartes');
verifier(await page.evaluate(() => localStorage.getItem('allakro.vue-campements')) === 'liste', 'Le choix de présentation est mémorisé');
await page.reload({ waitUntil: 'networkidle0' });
await pause(600);
verifier(await page.evaluate(() => !!document.querySelector('main table')), 'Rechargement : la liste reste affichée');
await page.click('[data-testid=vue-cartes]');
await pause(400);
// ouvrir une carte
await page.evaluate(() => document.querySelector('[data-testid=carte-campement]').click());
await page.waitForFunction(() => /^\/campements\/\d+/.test(location.pathname), { timeout: 8000 });
const idCamp = (await page.evaluate(() => location.pathname)).split('/').pop();
verifier(true, 'Un clic sur la carte ouvre la fiche du campement', `/campements/${idCamp}`);

// --- Situation de chaque bloc ---
const situation = await api(`/blocs-apercu/?campement_id=${idCamp}`);
verifier(Array.isArray(situation.blocs) && situation.blocs.length > 0, 'API blocs-apercu : une situation par bloc', `${situation.blocs.length} blocs`);
await pause(600);
await cliquer('Blocs', 'main');
await pause(600);
let t = await texte();
verifier(/Travaux du mois/.test(t) && /Activités du mois/.test(t) && /ha/.test(t), 'Fiche campement, onglet Blocs : travaux et activités du mois');
verifier(!(await debordement()), 'Fiche campement (Blocs) : pas de débordement');
await ecran('gestion_campement_blocs_1440', false);
await page.goto(`${BASE}/blocs`, { waitUntil: 'networkidle0' });
await pause(800);
t = await texte();
const tousBlocs = await api('/blocs-apercu/');
const avecTravaux = tousBlocs.blocs.filter((b) => b.nb_travaux_mois > 0);
verifier(/Terrain/.test(t) && /Travaux du mois/.test(t) && /Activités du mois/.test(t) && /Dernière saisie/.test(t), 'Blocs : colonnes de situation (terrain, travaux, activités, dernière saisie)');
verifier(avecTravaux.length > 0 && t.includes(avecTravaux[0].activites_mois[0]), 'Blocs : les activités du mois s\'affichent sur la ligne', avecTravaux[0]?.activites_mois?.join(','));
verifier(!(await debordement()), 'Blocs : pas de débordement à 1440 px');
await ecran('gestion_blocs_1440', false);

// --- Aperçus des documents ---
await page.goto(`${BASE}/rapport-mois`, { waitUntil: 'networkidle0' });
await pause(1000);
// Fiche des travaux : aperçu d'une fiche vierge
await page.evaluate(() => [...document.querySelectorAll('[data-testid=doc-fiche] button')].find((b) => b.textContent.includes('Aperçu')).click());
await page.waitForSelector('[data-testid=apercu-pdf]', { timeout: 15000 });
const pdf = await page.evaluate(() => { const f = document.querySelector('[data-testid=apercu-pdf]'); return { src: f.src.startsWith('blob:'), titre: document.querySelector('[role=dialog]').innerText.slice(0, 60) }; });
verifier(pdf.src && /Aperçu · Fiche des travaux/.test(pdf.titre), 'Fiche des travaux : l\'aperçu PDF s\'ouvre dans une fenêtre', pdf.titre.replace(/\s+/g, ' '));
await ecran('apercu_fiche_1440', false);
verifier(await page.evaluate(() => [...document.querySelectorAll('[role=dialog] button')].some((b) => b.textContent.includes('Télécharger le PDF') && !b.disabled)), 'Aperçu PDF : bouton Télécharger actif');
await page.keyboard.press('Escape');
await pause(400);
verifier(!(await page.evaluate(() => !!document.querySelector('[role=dialog]'))), 'Aperçu PDF : Échap ferme la fenêtre');

// Relevé : choisir un campement puis aperçu
const idRel = await page.evaluate(() => [...document.querySelectorAll('[data-testid=doc-releve] label')].find((l) => l.textContent.replace('*', '').trim() === 'Campement')?.htmlFor);
await page.focus(`[id="${idRel}"]`);
await page.keyboard.type('Central', { delay: 15 });
await pause(250);
await page.keyboard.press('Enter');
await pause(600);
await page.evaluate(() => [...document.querySelectorAll('[data-testid=doc-releve] button')].find((b) => b.textContent.includes('Aperçu')).click());
await page.waitForSelector('[data-testid=apercu-pdf]', { timeout: 15000 });
verifier(true, 'Relevé de situation : l\'aperçu PDF s\'ouvre');
await page.keyboard.press('Escape');
await pause(400);

// Classeur Excel : aperçu, onglets des feuilles
await page.evaluate(() => [...document.querySelectorAll('[data-testid=doc-excel] button')].find((b) => b.textContent.includes('Aperçu')).click());
await page.waitForSelector('[data-testid=apercu-classeur]', { timeout: 15000 });
const onglets = await page.evaluate(() => [...document.querySelectorAll('[data-testid=apercu-classeur] [role=tab]')].map((x) => x.textContent.trim()));
verifier(onglets.join('|') === 'Synthèse|Rapport du mois|Bilan financier|Campements|Blocs|Travaux|Dépenses|Achats particuliers|Stock', 'Classeur : neuf feuilles de détail, plus de Journal', onglets.join(' | '));
await ecran('apercu_classeur_synthese_1440', false);
for (const nom of ['Campements', 'Blocs', 'Dépenses', 'Stock']) {
  await page.evaluate((n) => [...document.querySelectorAll('[data-testid=apercu-classeur] [role=tab]')].find((x) => x.textContent.trim() === n).click(), nom);
  await pause(300);
  const contenu = await page.evaluate(() => document.querySelector('[data-testid=apercu-classeur]').innerText);
  verifier(contenu.includes(nom === 'Stock' ? 'État du stock' : nom) && contenu.length > 120, `Classeur, feuille « ${nom} » : contenu affiché`);
  if (nom === 'Blocs') await ecran('apercu_classeur_blocs_1440', false);
}
await page.keyboard.press('Escape');
await pause(300);

// Reçu d'un paiement de campement : aperçu depuis le compte du campement
const paiementsApi = await api('/paiements-campement/');
const idAvecPaiement = (Array.isArray(paiementsApi) ? paiementsApi : paiementsApi.results || []).find((p) => !p.annule)?.campement_id || idCamp;
await page.goto(`${BASE}/campements/${idAvecPaiement}`, { waitUntil: 'networkidle0' });
await pause(600);
await cliquer('Paiements', 'main');
await pause(800);
await page.waitForFunction(() => [...document.querySelectorAll('main button')].some((b) => b.textContent.trim() === 'Aperçu'), { timeout: 10000 }).catch(() => {});
const apercuRecu = await cliquer('Aperçu', 'main');
if (apercuRecu) {
  await page.waitForSelector('[data-testid=apercu-pdf]', { timeout: 15000 });
  verifier(true, 'Reçu de paiement : aperçu PDF depuis le compte du campement');
  await page.keyboard.press('Escape');
} else verifier(false, 'Reçu de paiement : bouton Aperçu introuvable');

// --- Mobile 390 px ---
await page.setViewport({ width: 390, height: 844, isMobile: true, hasTouch: true });
for (const [chemin, nom] of [['/campements', 'campements'], ['/blocs', 'blocs'], [`/campements/${idCamp}`, 'campement'], ['/rapport-mois', 'rapports']]) {
  await page.goto(`${BASE}${chemin}`, { waitUntil: 'networkidle0' });
  await pause(900);
  verifier(!(await debordement()), `Mobile 390 px : ${nom} sans débordement horizontal`);
  await ecran(`gestion_${nom}_390`, false);
}
await page.goto(`${BASE}/rapport-mois`, { waitUntil: 'networkidle0' });
await pause(800);
await page.evaluate(() => [...document.querySelectorAll('[data-testid=doc-excel] button')].find((b) => b.textContent.includes('Aperçu')).click());
await page.waitForSelector('[data-testid=apercu-classeur]', { timeout: 15000 });
verifier(!(await debordement()), 'Mobile 390 px : aperçu du classeur sans débordement de la page');
await ecran('apercu_classeur_390', false);

console.log(`\n${ok} vérifications réussies, ${erreurs.length} problème(s)`);
erreurs.forEach((e) => console.log(`  - ${e}`));
await page.close();
await navigateur.disconnect();
process.exit(erreurs.length ? 1 : 0);
