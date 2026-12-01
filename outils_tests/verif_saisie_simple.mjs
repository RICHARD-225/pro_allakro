// Demande du 16 nov. 2026 : saisie d'activité simple (tout visible, activité tapée, unités libres), dépense avec catégorie
// tapée (quantité × prix), rapport du mois (écran, mobile, sombre, PDF). Captures dans captures/.
// Usage : node verif_saisie_simple.mjs   (serveurs de test lancés, base de démonstration chargée)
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
const verifier = (cond, libelle, detail = '') => { if (cond) ok++; else erreurs.push(`${libelle} ${detail}`); console.log(`${cond ? 'OK  ' : 'ÉCHEC'} ${libelle} ${detail}`); };
page.on('response', (r) => { if (r.url().includes('/api/') && r.status() >= 400 && !r.url().includes('/auth/')) erreurs.push(`API ${r.status()} ${r.url()}`); });
page.on('pageerror', (e) => erreurs.push(`JavaScript ${String(e).slice(0, 160)}`));
let connecte = false;
page.on('console', (m) => { if (connecte && m.type() === 'error') erreurs.push(`JavaScript ${m.text().slice(0, 160)}`); });
await page.goto(`${BASE}/login`, { waitUntil: 'networkidle0' });
await page.evaluate(() => { localStorage.setItem('allakro_startup_seen', 'true'); localStorage.setItem('allakro_theme', 'light'); });
await page.reload({ waitUntil: 'networkidle0' });
await page.type('input[type=email]', 'admin@allakro.com');
await page.type('input[autocomplete="current-password"]', MDP_DEMO);
await page.evaluate(() => [...document.querySelectorAll('button')].find((b) => b.textContent.includes('Se connecter')).click());
await page.waitForFunction(() => location.pathname === '/dashboard', { timeout: 20000 });
connecte = true;

const api = (chemin) => page.evaluate(async (c) => (await fetch(`/api/v1${c}`)).json(), chemin);
const dialogue = () => page.evaluate(() => [...document.querySelectorAll('[role=dialog]')].pop()?.innerText || '');
const idChamp = (libelle) => page.evaluate((l) => {
  const d = [...document.querySelectorAll('[role=dialog]')].pop() || document;
  return [...d.querySelectorAll('label')].find((x) => x.textContent.replace(/\*/g, '').trim() === l)?.htmlFor;
}, libelle);
const taper = async (libelle, texte) => {
  const id = await idChamp(libelle);
  await page.evaluate((i) => { const el = document.getElementById(i); Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(el, ''); el.dispatchEvent(new Event('input', { bubbles: true })); }, id);
  await page.focus(`[id="${id}"]`); await page.keyboard.type(texte, { delay: 10 }); await pause(300);
};
const choisir = async (libelle, texte) => { const id = await idChamp(libelle); await page.focus(`[id="${id}"]`); await page.keyboard.type(texte, { delay: 15 }); await pause(250); await page.keyboard.press('Enter'); await pause(300); };
const bouton = (texte) => page.evaluate((t) => [...document.querySelectorAll('[role=dialog] button')].find((b) => b.textContent.trim() === t)?.click(), texte);

// --- Saisie d'activité : tout visible, activité nouvelle tapée, unité kg sans plafond ---
const campement = (await api('/campements/'))[0];
await page.goto(`${BASE}/travaux`, { waitUntil: 'networkidle0' });
await page.evaluate(() => [...document.querySelectorAll('main button')].find((b) => b.textContent.includes('Nouvelle saisie')).click());
await pause(500);
let texte = await dialogue();
verifier(['Campement', 'Date', 'Activité', 'Unité', 'Prix'].every((l) => texte.includes(l)), 'Saisie : tous les champs visibles dès l’ouverture');
verifier(texte.includes('À compléter : le campement, l’activité, le prix unitaire'.replace(/’/g, "'")), 'Saisie : ce qui manque est affiché tout de suite', texte.match(/À compléter[^\n]*/)?.[0]);
const unites = await page.evaluate(async (id) => id, null);
await choisir('Campement', campement.nom);
await pause(900);
await taper('Activité', 'Fumure essai');
await pause(400);
texte = await dialogue();
verifier(texte.includes('Nouvelle activité : « Fumure essai »'), 'Activité nouvelle tapée : signalée comme nouvelle');
await choisir('Unité', 'kg');
await pause(1000);
await page.evaluate(() => [...document.querySelectorAll('[role=dialog] [data-bloc] input[type=checkbox]')][0].click());
await pause(300);
await page.evaluate(() => {
  const el = [...document.querySelectorAll('[role=dialog] [data-bloc] input[type=number]')][0];
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(el, '999999');
  el.dispatchEvent(new Event('input', { bubbles: true }));
});
await taper('Prix (FCFA / kg)', '0');
texte = await dialogue();
verifier(texte.includes('Le prix doit être supérieur à 0.'), 'Prix à 0 : erreur affichée dès la frappe');
await taper('Prix (FCFA / kg)', '2');
texte = await dialogue();
verifier(!/dépass/.test(texte) && texte.includes('Total : 1 999 998 FCFA'.replace(/ /g, ' ')) || /Total : 1.999.998/.test(texte), 'Unité kg : pas de plafond, total calculé', texte.match(/Total[^\n]*/)?.[0]);
await page.screenshot({ path: 'captures/saisie_simple_1440.png' });
await bouton('Enregistrer');
await pause(1500);
const activite = (await api('/types-travaux/')).find((a) => a.libelle === 'FUMURE ESSAI');
verifier(activite && activite.unite_par_defaut === 'kg', 'Base : activité FUMURE ESSAI créée (unité kg) à l’enregistrement');

// --- Activités : code masqué, libellé + unité ---
await page.goto(`${BASE}/types-travaux`, { waitUntil: 'networkidle0' });
texte = await page.evaluate(() => document.querySelector('main').innerText);
verifier(!/TRV-\d+/.test(texte) && !texte.includes('Code'), 'Activités : code masqué');

// --- Dépense : catégorie tapée, quantité × prix ---
await page.goto(`${BASE}/depenses`, { waitUntil: 'networkidle0' });
await page.evaluate(() => [...document.querySelectorAll('main button')].find((b) => b.textContent.includes('Nouvelle dépense')).click());
await pause(600);
await taper('Désignation', 'Gasoil essai');
await taper('Catégorie', 'Carburant essai');
await taper('Quantité', '40');
await choisir('Unité', 'Litre');
await taper('Prix (FCFA / litre)', '650');
texte = await dialogue();
verifier(texte.includes('Nouvelle catégorie') && /Montant : 26.000.FCFA/.test(texte), 'Dépense : catégorie nouvelle, montant = 40 × 650', texte.match(/Montant[^\n]*/)?.[0]);
await choisir('Campement', campement.nom);
await pause(300);
await page.screenshot({ path: 'captures/depense_simple_1440.png' });
await bouton('Enregistrer');
await pause(1500);
const depense = (await api('/depenses/?search=Gasoil%20essai')).results?.[0] || (await api('/depenses/')).find?.((d) => d.designation === 'Gasoil essai');
verifier(depense && depense.categorie === 'Carburant essai' && depense.montant_total === 26000, 'Base : dépense enregistrée avec sa nouvelle catégorie', depense ? `${depense.categorie} ${depense.montant_total}` : 'absente');

// --- Rapport du mois ---
const rapport = await api('/rapport-mois/');
await page.goto(`${BASE}/rapport-mois`, { waitUntil: 'networkidle0' });
await pause(800);
// L'aperçu du rapport est replié tant qu'on ne le demande pas (21 nov. 2026)
verifier(await page.evaluate(() => !document.querySelector('[data-testid=rapport-total]')), 'Rapport : aperçu replié à l’ouverture de la page');
await page.evaluate(() => [...document.querySelectorAll('main button')].find((b) => b.textContent.includes("Afficher l'aperçu")).click());
await pause(600);
texte = await page.evaluate(() => document.querySelector('main').innerText);
await page.click('[data-testid=gestion-rapports]');
await pause(300);
const menu = await page.evaluate(() => [...document.querySelectorAll('[role=menuitem]')].map((a) => a.textContent.trim()));
verifier(menu.includes('Rapports à imprimer'), 'Barre : entrée « Rapports à imprimer » dans la liste Rapports');
await page.keyboard.press('Escape');
verifier(['Rubriques', 'Désignations', 'Coûts unitaires', 'Nombres', 'Coûts totaux', 'Coût / rubrique', 'Cumul'].every((t) => texte.includes(t)), 'Rapport : colonnes de la feuille du client');
verifier(rapport.rubriques.every((r) => texte.includes(r.nom)) && texte.includes('FUMURE ESSAI') && texte.includes('Gasoil essai'), 'Rapport : toutes les rubriques, dont les saisies du jour', rapport.rubriques.map((r) => r.nom).join(', '));
const total = await page.evaluate(() => document.querySelector('[data-testid=rapport-total]').innerText);
verifier(Number(total.replace(/\D/g, '')) === Math.round(rapport.total), 'Rapport : total affiché = API', `${total} / ${rapport.total}`);
await page.screenshot({ path: 'captures/rapport_mois_1440.png', fullPage: true });
const pdf = await page.evaluate(async () => { const r = await fetch('/api/v1/rapport-mois/pdf/'); return [r.status, r.headers.get('content-type')]; });
verifier(pdf[0] === 200 && pdf[1] === 'application/pdf', 'Rapport : PDF généré', pdf.join(' '));
await page.setViewport({ width: 390, height: 844 });
await page.reload({ waitUntil: 'networkidle0' });
await pause(800);
const debord = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
verifier(debord <= 1, 'Rapport mobile 390 px : pas de débordement', `${debord}px`);
await page.screenshot({ path: 'captures/rapport_mois_390.png', fullPage: true });
await page.goto(`${BASE}/travaux`, { waitUntil: 'networkidle0' });
await page.evaluate(() => [...document.querySelectorAll('main button')].find((b) => b.textContent.includes('Nouvelle saisie') || b.getAttribute('aria-label')?.includes('Nouvelle saisie'))?.click());
await pause(600);
const debordSaisie = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
verifier(debordSaisie <= 1, 'Saisie mobile 390 px : pas de débordement', `${debordSaisie}px`);
await page.screenshot({ path: 'captures/saisie_simple_390.png' });
await page.evaluate(() => localStorage.setItem('allakro_theme', 'dark'));
await page.setViewport({ width: 1440, height: 900 });
await page.setCacheEnabled(false);
await page.goto(`${BASE}/rapport-mois`, { waitUntil: 'networkidle0' });
await pause(800);
await page.screenshot({ path: 'captures/rapport_mois_sombre.png', fullPage: false });
await page.evaluate(() => localStorage.setItem('allakro_theme', 'light'));
void unites;

verifier(!erreurs.some((e) => e.startsWith('API') || e.startsWith('JavaScript')), 'Aucune erreur API ni JavaScript', erreurs.filter((e) => e.startsWith('API') || e.startsWith('JavaScript')).join(' | '));
console.log(`${ok} vérifications réussies, ${erreurs.length} échec(s)`);
await page.close();
await navigateur.disconnect();
