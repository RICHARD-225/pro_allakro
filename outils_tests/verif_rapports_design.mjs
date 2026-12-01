// Demande du 17 nov. 2026 : une activité = une unité, travaux dans les dépenses, documents à imprimer centralisés,
// rapport du mois au format de la feuille du client, refonte visuelle. Captures dans captures/ ; PDF dans telechargements_e2e/.
// Usage : node verif_rapports_design.mjs   (serveurs de test lancés, base de démonstration chargée)
import puppeteer from 'puppeteer-core';
import fs from 'node:fs';
const MDP_DEMO = process.env.ALLAKRO_DEMO_MOT_DE_PASSE;
if (!MDP_DEMO) { console.error('Définissez la variable d\'environnement ALLAKRO_DEMO_MOT_DE_PASSE (mot de passe du compte de démonstration).'); process.exit(1); }

const BASE = 'http://localhost:5180';
const pause = (ms) => new Promise((r) => setTimeout(r, ms));
fs.mkdirSync('captures', { recursive: true });
fs.mkdirSync('telechargements_e2e', { recursive: true });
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
await page.evaluate(() => { localStorage.setItem('allakro_startup_seen', 'true'); localStorage.setItem('allakro_theme', 'light'); });
await page.reload({ waitUntil: 'networkidle0' });
await page.type('input[type=email]', 'admin@allakro.com');
await page.type('input[autocomplete="current-password"]', MDP_DEMO);
await page.evaluate(() => [...document.querySelectorAll('button')].find((b) => b.textContent.includes('Se connecter')).click());
await page.waitForFunction(() => location.pathname === '/dashboard', { timeout: 20000 });
connecte = true;
const api = (chemin) => page.evaluate(async (c) => (await fetch(`/api/v1${c}`)).json(), chemin);
const texte = () => page.evaluate(() => document.querySelector('main').innerText);
const ecran = async (nom, plein = true) => { await pause(700); await page.screenshot({ path: `captures/${nom}.png`, fullPage: plein }); };

await pause(1200);
await ecran('design_dashboard_1440', false);

// --- Dépenses : les travaux y figurent ---
await page.goto(`${BASE}/depenses`, { waitUntil: 'networkidle0' });
let t = await texte();
const depensesTravaux = (await api('/depenses/')).filter((d) => d.origine?.type === 'TRAVAIL');
verifier(depensesTravaux.length > 0 && depensesTravaux.every((d) => d.categorie === 'Travaux des campements') && t.includes('Pas encore payées'),
  'Dépenses : les travaux y figurent (catégorie Travaux des campements) ; indicateur « Pas encore payées »', `${depensesTravaux.length} travaux`);
verifier(/À payer|Avance|Payée/.test(t), 'Dépenses : statut des travaux (À payer / Avance / Payée)');
await ecran('design_depenses_1440', false);

// --- Saisie : unité verrouillée pour une activité connue ---
await page.goto(`${BASE}/travaux`, { waitUntil: 'networkidle0' });
await page.evaluate(() => [...document.querySelectorAll('main button')].find((b) => b.textContent.includes('Nouvelle saisie')).click());
await pause(500);
const idActivite = await page.evaluate(() => [...document.querySelectorAll('[role=dialog] label')].find((l) => l.textContent.replace('*', '').trim() === 'Activité')?.htmlFor);
await page.focus(`[id="${idActivite}"]`);
await page.keyboard.type('OUVERTURES', { delay: 10 });
await page.keyboard.press('Enter');
await pause(500);
const unite = await page.evaluate(() => {
  const l = [...document.querySelectorAll('[role=dialog] label')].find((x) => x.textContent.replace('*', '').trim() === 'Unité');
  const champ = document.getElementById(l.htmlFor);
  return { valeur: champ?.value || champ?.innerText, desactive: champ?.disabled, texte: l.parentElement.innerText };
});
verifier(!unite.desactive && /Hectare/.test(unite.valeur), 'Saisie : OUVERTURES propose son unité (hectare), modifiable (18 nov. 2026)', JSON.stringify(unite).slice(0, 120));
await ecran('design_saisie_1440', false);
await page.keyboard.press('Escape');

// --- Rapports : un seul endroit pour tout imprimer ---
await page.goto(`${BASE}/rapports`, { waitUntil: 'networkidle0' });
await page.click('[data-testid=gestion-rapports]');
await pause(300);
const menu = await page.evaluate(() => ({ nouveau: !!document.querySelector('[role=menuitem][href="/rapport-mois"]'), ancien: !!document.querySelector('[role=menuitem][href="/rapports"]'), lateral: !!document.querySelector('aside a[href="/rapport-mois"]') }));
verifier(menu.nouveau && !menu.ancien && !menu.lateral, 'Rapports : « Rapports à imprimer » dans la liste déroulante de la barre (plus dans le menu latéral)', JSON.stringify(menu));
await page.keyboard.press('Escape');
verifier(await page.evaluate(() => location.pathname + location.search) === '/rapport-mois?onglet=excel', 'Ancienne adresse /rapports → onglet Classeur Excel');
await page.goto(`${BASE}/rapport-mois`, { waitUntil: 'networkidle0' });
await pause(800);
// Documents rangés par destinataire et par moment, une carte chacun (21 nov. 2026)
const sections = await page.evaluate(() => [...document.querySelectorAll('main h2')].map((h) => h.textContent.trim()));
verifier(sections.join('|') === 'Fin de mois · pour le patron|Pour les responsables de campement', 'Rapports : deux blocs, pour le patron et pour les responsables', sections.join(' | '));
const cartes = await page.evaluate(() => ['rapport', 'excel', 'fiche', 'releve'].map((c) => [c, !!document.querySelector(`[data-testid=doc-${c}]`)]));
verifier(cartes.every(([, present]) => present), 'Rapports : une carte par document (rapport du mois, Excel, fiche, relevé)', JSON.stringify(cartes));
verifier(await page.evaluate(() => ![...document.querySelectorAll('main [role=tab]')].some((b) => !b.closest('nav'))), 'Rapports : plus d’onglets de documents (seule la barre de navigation garde ses onglets)');
const rapport = await api('/rapport-mois/');
// Aperçu replié par défaut : on le demande
verifier(!(await texte()).includes('Rubriques'), 'Rapport : aperçu replié à l’ouverture');
await page.evaluate(() => [...document.querySelectorAll('main button')].find((b) => b.textContent.includes("Afficher l'aperçu")).click());
await pause(700);
t = await texte();
verifier(['Rubriques', 'Désignations', 'Coûts unitaires', 'Nombres', 'Coûts totaux', 'Coût / rubrique', 'Cumul'].every((x) => t.includes(x)), 'Rapport : colonnes de la feuille du client');
verifier(!t.includes('Cumul par catégorie de dépense') && !('cumuls_categories' in rapport), 'Rapport : plus de « Cumul par catégorie de dépense »');
verifier(!t.includes('Cumul par activité') && !t.includes('Cumul depuis') && !('cumuls_activites' in rapport) && !('cumul' in rapport), 'Rapport : plus de cumul par activité ni de cumul depuis janvier');
verifier(Math.round(rapport.rubriques.reduce((s, r) => s + r.total, 0)) === Math.round(rapport.total), 'Rapport : le Cumul du tableau = somme des totaux des rubriques');
const cumulAffiche = await page.evaluate(() => document.querySelector('[data-testid=rapport-total]')?.innerText);
verifier(Number((cumulAffiche || '').replace(/\D/g, '')) === Math.round(rapport.total), 'Rapport : un seul Cumul, celui de tout le tableau', cumulAffiche);
verifier(rapport.rubriques.length && rapport.rubriques.every((r) => ['Dépenses plantation', 'Prévisions'].includes(r.nom)), 'Rapport : deux rubriques, Dépenses plantation et Prévisions', rapport.rubriques.map((r) => r.nom).join(', '));
const septembre = await api('/rapport-mois/?periode=2025-09');
const plantationSept = septembre.rubriques.find((r) => r.code === 'PLANTATION');
const previsionsSept = septembre.rubriques.find((r) => r.code === 'PREVISIONS');
const categoriesSept = plantationSept.groupes.map((g) => g.nom);
const iTravaux = categoriesSept.indexOf('Travaux des campements');
const iSalaires = categoriesSept.indexOf('Salaires');
verifier(iSalaires >= 0 && iSalaires === (iTravaux >= 0 ? iTravaux + 1 : 0), 'Rapport : dans Dépenses plantation, Salaires juste après les travaux', categoriesSept.join(' > '));
verifier(previsionsSept.groupes[0].nom === 'Carburant' && previsionsSept.total_par_groupe && !plantationSept.total_par_groupe, 'Rapport : Prévisions commence par Carburant, un total par catégorie ; un seul total pour Dépenses plantation', previsionsSept.groupes.map((g) => g.nom).join(' > '));
verifier(septembre.rubriques.map((r) => r.nom).join('|') === 'Dépenses plantation|Prévisions', 'Rapport de septembre 2025 : les deux rubriques', septembre.rubriques.map((r) => r.nom).join(', '));
const kpis = (await api(`/tableau-de-bord/?periode=${rapport.periode}`)).kpis;
verifier(Math.round(rapport.total) === Math.round(kpis.totalDepenses), 'Rapport : total = dépenses du mois (tableau de bord)', `${rapport.total} / ${kpis.totalDepenses}`);
// « Fait à » et signataire : réglés une fois dans les Paramètres, enregistrés sur le serveur
await page.goto(`${BASE}/parametres`, { waitUntil: 'networkidle0' });
await pause(600);
await page.evaluate(() => {
  const champ = (l) => document.getElementById([...document.querySelectorAll('#rapports label')].find((x) => x.textContent.replace('*', '').trim() === l).htmlFor);
  for (const [l, v] of [['Fait à', 'Daoukro'], ['Signataire', 'KADIO']]) {
    const el = champ(l);
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(el, v);
    el.dispatchEvent(new Event('input', { bubbles: true }));
  }
  [...document.querySelectorAll('#rapports button')].find((b) => b.textContent.trim() === 'Enregistrer').click();
});
await pause(1200);
const reglages = await api('/reglages-rapports/');
verifier(reglages.lieu === 'Daoukro' && reglages.signataire === 'KADIO', 'Paramètres : « Fait à » et signataire enregistrés sur le serveur', JSON.stringify(reglages));
await page.goto(`${BASE}/rapport-mois`, { waitUntil: 'networkidle0' });
await pause(900);
const carte = await page.evaluate(() => document.querySelector('[data-testid=doc-rapport]').innerText.replace(/\s+/g, ' '));
verifier(carte.includes('Fait à Daoukro') && carte.includes('KADIO') && carte.includes('Modifier'), 'Carte du rapport : rappelle le lieu et le signataire des Paramètres', carte.slice(0, 160));
await page.evaluate(() => [...document.querySelectorAll('main button')].find((b) => b.textContent.includes("Afficher l'aperçu")).click());
await pause(700);
t = await texte();
verifier(t.includes('Fait à Daoukro, le') && t.includes('KADIO'), 'Rapport : « Fait à Daoukro, le … » et signataire (aperçu)');
await ecran('design_rapport_mois_1440');
// PDF : enregistré pour en vérifier le rendu
const pdf = await page.evaluate(async (p) => {
  const r = await fetch(`/api/v1/rapport-mois/pdf/?periode=${p}`);
  const b = new Uint8Array(await r.arrayBuffer());
  return { statut: r.status, type: r.headers.get('content-type'), octets: Array.from(b) };
}, rapport.periode);
fs.writeFileSync('telechargements_e2e/rapport_du_mois.pdf', Buffer.from(pdf.octets));
verifier(pdf.statut === 200 && pdf.type === 'application/pdf', 'Rapport : PDF généré', `${pdf.octets.length} octets`);

t = await texte();
verifier(t.includes('Relevé de situation') && t.includes('Classeur Excel complet') && t.includes('Fiche des travaux à remplir'), 'Cartes : relevé, classeur Excel et fiche affichés ensemble');
verifier(['Pour le patron', 'Pour les responsables', 'Au début du mois', 'À la fin du mois'].every((x) => t.includes(x)), 'Cartes : à qui et quand imprimer');
// Tous les campements d'un coup : un seul PDF, une page par campement actif
const nbActifs = (await api('/campements/')).filter((c) => c.actif).length;
const lot = await page.evaluate(async () => {
  const lire = async (u) => { const r = await fetch(u); const b = new Uint8Array(await r.arrayBuffer()); return { statut: r.status, type: r.headers.get('content-type'), pages: (new TextDecoder('latin1').decode(b).match(/\/Type \/Page(?!s)/g) || []).length }; };
  return { fiches: await lire('/api/v1/fiche-travaux/?tous=1'), releves: await lire('/api/v1/releves-campements/') };
});
verifier(lot.fiches.statut === 200 && lot.fiches.type === 'application/pdf' && lot.fiches.pages === nbActifs, 'Fiches de tous les campements : un PDF, une page par campement', JSON.stringify(lot.fiches));
verifier(lot.releves.statut === 200 && lot.releves.type === 'application/pdf' && lot.releves.pages >= nbActifs, 'Relevés de tous les campements : un PDF', JSON.stringify(lot.releves));
const choix = await page.evaluate(() => ['fiche', 'releve'].map((c) => document.querySelector(`[data-testid=doc-${c}]`).innerText.includes('Tous les campements') || !!document.querySelector(`[data-testid=doc-${c}] input[role=combobox]`)));
verifier(choix.every(Boolean), 'Fiche et relevé : choix de campement avec « Tous les campements »');
await ecran('design_documents_1440');

// Fiche campement : le relevé renvoie vers Rapports
const campement = (await api('/campements/'))[0];
await page.goto(`${BASE}/campements/${campement.id}`, { waitUntil: 'networkidle0' });
await pause(900);
await page.evaluate(() => [...document.querySelectorAll('[role=tab]')].find((b) => b.textContent.includes('Paiements'))?.click());
await pause(700);
const lien = await page.evaluate(() => [...document.querySelectorAll('main a')].find((a) => a.textContent.includes('Imprimer le relevé'))?.getAttribute('href'));
verifier(lien === `/rapport-mois?onglet=releve&campement=${campement.id}`, 'Fiche campement : « Imprimer le relevé » mène à Rapports', lien);
await page.goto(`${BASE}${lien}`, { waitUntil: 'networkidle0' });
await pause(1200);
verifier(await page.evaluate((n) => document.querySelector('[data-testid=doc-releve]').innerText.includes(n), campement.nom), 'Lien direct : la carte du relevé s’ouvre avec le campement choisi', campement.nom);
await ecran('design_campement_1440', false);

// Bilan, mobile, sombre
await page.goto(`${BASE}/bilan`, { waitUntil: 'networkidle0' });
await ecran('design_bilan_1440', false);
await page.setViewport({ width: 390, height: 844 });
for (const [chemin, nom] of [['/rapport-mois', 'design_rapport_mois_390'], ['/dashboard', 'design_dashboard_390'], ['/depenses', 'design_depenses_390']]) {
  await page.goto(`${BASE}${chemin}`, { waitUntil: 'networkidle0' });
  await pause(700);
  const debord = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  verifier(debord <= 1, `Mobile 390 px ${chemin} : pas de débordement`, `${debord}px`);
  await ecran(nom, false);
}
await page.evaluate(() => localStorage.setItem('allakro_theme', 'dark'));
await page.setViewport({ width: 1440, height: 900 });
await page.setCacheEnabled(false);
for (const [chemin, nom] of [['/dashboard', 'design_dashboard_sombre'], ['/rapport-mois', 'design_rapport_mois_sombre']]) {
  await page.goto(`${BASE}${chemin}`, { waitUntil: 'networkidle0' });
  await ecran(nom, false);
}
await page.evaluate(() => localStorage.setItem('allakro_theme', 'light'));

verifier(!erreurs.some((e) => e.startsWith('API') || e.startsWith('JavaScript')), 'Aucune erreur API ni JavaScript', erreurs.filter((e) => e.startsWith('API') || e.startsWith('JavaScript')).join(' | '));
console.log(`${ok} vérifications réussies, ${erreurs.length} échec(s)`);
await page.close();
await navigateur.disconnect();
