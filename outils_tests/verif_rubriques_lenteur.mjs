// Demande du 1er déc. 2026 : catégorie « Salaires » juste après les travaux dans Dépenses plantation, reçu d'achat avec
// aperçu, message « Connexion au serveur… » après 5 s d'attente. Captures dans captures/.
// Usage : node verif_rubriques_lenteur.mjs   (serveurs de test lancés, base de démonstration chargée)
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
let connecte = false;
const verifier = (cond, libelle, detail = '') => { if (!cond) erreurs.push(`${libelle} ${detail}`); console.log(`${cond ? 'OK  ' : 'ÉCHEC'} ${libelle} ${detail}`); };
page.on('pageerror', (e) => erreurs.push(`JavaScript ${String(e).slice(0, 160)}`));
page.on('console', (m) => { if (connecte && m.type() === 'error') erreurs.push(`JavaScript ${m.text().slice(0, 160)}`); });
await page.goto(`${BASE}/login`, { waitUntil: 'networkidle0' });
await page.evaluate(() => { localStorage.setItem('allakro_startup_seen', 'true'); localStorage.setItem('allakro_theme', 'light'); });
await page.reload({ waitUntil: 'networkidle0' });
await page.type('input[type=email]', 'admin@allakro.com');
await page.type('input[autocomplete="current-password"]', MDP_DEMO);
await page.evaluate(() => [...document.querySelectorAll('button')].find((b) => b.textContent.includes('Se connecter')).click());
await page.waitForFunction(() => location.pathname === '/dashboard', { timeout: 20000 });
connecte = true;
const appel = (methode, chemin, corps) => page.evaluate(async (m, c, b) => {
  const cookie = () => (document.cookie.split('; ').find((x) => x.startsWith('csrftoken=')) || '').slice(10);
  if (m !== 'GET' && !cookie()) await fetch('/api/v1/auth/csrf/', { credentials: 'include' });
  const r = await fetch(`/api/v1${c}`, {
    method: m, credentials: 'include',
    headers: { 'Content-Type': 'application/json', ...(m !== 'GET' ? { 'X-CSRFToken': decodeURIComponent(cookie()) } : {}) },
    body: b ? JSON.stringify(b) : undefined,
  });
  return { statut: r.status, donnees: await r.json().catch(() => null) };
}, methode, chemin, corps);

// --- Rapport du mois : Travaux, puis Salaires, puis le reste ---
const campement = (await appel('GET', '/campements-apercu/')).donnees.campements[0];
const aujourdhui = new Date().toISOString().slice(0, 10);
const creation = await appel('POST', '/depenses/', {
  designation: "Salaire chef d'équipe", categorie_libelle: 'Salaires', campement_id: campement.id,
  date: aujourdhui, quantite: 2, unite: 'jours', prix_unitaire: 45000,
});
verifier(creation.statut === 201, 'Salaire enregistré par l’API', String(creation.statut));
const periode = aujourdhui.slice(0, 7);
const rapport = (await appel('GET', `/rapport-mois/?periode=${periode}`)).donnees;
const noms = rapport.rubriques.map((r) => r.nom);
verifier(noms.length > 0 && noms.every((n) => ['Dépenses plantation', 'Prévisions'].includes(n)), 'Rapport : seulement Dépenses plantation et Prévisions', noms.join(' > '));
const plantation = rapport.rubriques.find((r) => r.code === 'PLANTATION');
const categories = plantation.groupes.map((g) => g.nom);
const iTravaux = categories.indexOf('Travaux des campements');
verifier(iTravaux === 0 && categories[1] === 'Salaires', 'Rapport : Travaux puis Salaires, chacun sa catégorie dans Dépenses plantation', categories.join(' > '));
const salaires = plantation.groupes.find((g) => g.nom === 'Salaires');
verifier(Math.round(salaires.total) === 90000 && salaires.lignes.length === 1, 'Rapport : total des salaires, séparé des travaux', String(salaires.total));
verifier(Math.round(rapport.rubriques.reduce((s, r) => s + r.total, 0)) === Math.round(rapport.total), 'Rapport : Cumul = somme des rubriques');
await page.goto(`${BASE}/rapport-mois`, { waitUntil: 'networkidle0' });
await pause(800);
await page.evaluate(() => [...document.querySelectorAll('main button')].find((b) => b.textContent.includes("Afficher l'aperçu")).click());
await pause(900);
const tableau = await page.evaluate(() => [...document.querySelectorAll('main table th[scope=rowgroup]')].map((x) => x.innerText.trim()));
verifier(tableau.join('|') === noms.join('|'), 'Aperçu à l’écran : une rubrique par bloc', tableau.join(' > '));
await page.screenshot({ path: 'captures/rapport_rubriques_1440.png', fullPage: true });
const pdf = await page.evaluate(async (p) => { const r = await fetch(`/api/v1/rapport-mois/pdf/?periode=${p}`, { credentials: 'include' }); return [r.status, r.headers.get('content-type')]; }, periode);
verifier(pdf[0] === 200 && pdf[1].includes('pdf'), 'Rapport : le PDF se construit avec les nouvelles rubriques', pdf.join(' '));
const excel = await appel('GET', `/rapport/apercu/?periode=${periode}`);
verifier(excel.statut === 200, 'Classeur : l’aperçu se construit', String(excel.statut));

// --- Achats particuliers : aperçu du reçu ---
await page.goto(`${BASE}/particuliers`, { waitUntil: 'networkidle0' });
await pause(1000);
const aBouton = await page.evaluate(() => document.querySelectorAll('main button[title="Aperçu du reçu"]').length > 0);
if (aBouton) {
  await page.evaluate(() => document.querySelector('main button[title="Aperçu du reçu"]').click());
  await page.waitForSelector('[data-testid=apercu-pdf]', { timeout: 15000 }).catch(() => null);
  verifier(await page.evaluate(() => !!document.querySelector('[data-testid=apercu-pdf]')), 'Achat particulier : l’aperçu du reçu s’ouvre');
  await page.screenshot({ path: 'captures/apercu_recu_achat.png' });
  await page.keyboard.press('Escape');
} else {
  console.log('--   Achats particuliers : aucun achat ce mois-ci dans la base de démonstration (l’aperçu du reçu est contrôlé par e2e_complet.mjs)');
}

// --- Message de connexion lente : une requête retardée de 6,5 s ---
await page.goto(`${BASE}/dashboard`, { waitUntil: 'networkidle0' });
await page.setRequestInterception(true);
let retardee = false;
page.on('request', async (req) => {
  if (req.isInterceptResolutionHandled()) return;
  if (req.url().includes('/api/v1/campements-apercu/') && !retardee) {
    retardee = true;
    await pause(6500);
  }
  if (!req.isInterceptResolutionHandled()) req.continue();
});
await page.evaluate(() => [...document.querySelectorAll('a')].find((a) => a.getAttribute('href') === '/campements')?.click());
await pause(2500);
const present = () => page.evaluate(() => !!document.querySelector('[data-testid=connexion-lente]'));
verifier(!(await present()), 'Connexion lente : pas de message avant 5 s');
await pause(3500);
verifier(await page.evaluate(() => (document.querySelector('[data-testid=connexion-lente]')?.innerText || '').includes('Connexion au serveur, quelques secondes')), 'Connexion lente : message affiché après 5 s');
await page.screenshot({ path: 'captures/connexion_lente.png' });
await pause(3500);
verifier(!(await present()), 'Connexion lente : le message disparaît quand la réponse arrive');
await page.setRequestInterception(false);

console.log(`\n${erreurs.length ? `${erreurs.length} échec(s) :\n - ${erreurs.join('\n - ')}` : 'Tout est OK'}`);
await page.close();
await navigateur.disconnect();
process.exit(erreurs.length ? 1 : 0);
