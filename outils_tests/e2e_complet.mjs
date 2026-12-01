// Test de bout en bout de la refonte (Edge sans fenêtre + vraie API Django sur la base de démonstration).
// Usage : node e2e_refonte.mjs [url de base]
import puppeteer from 'puppeteer-core';
import { mkdirSync, readdirSync, rmSync, existsSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
const MDP_DEMO = process.env.ALLAKRO_DEMO_MOT_DE_PASSE;
if (!MDP_DEMO) { console.error('Définissez la variable d\'environnement ALLAKRO_DEMO_MOT_DE_PASSE (mot de passe du compte de démonstration).'); process.exit(1); }

const DOSSIER = dirname(fileURLToPath(import.meta.url));
const BASE = process.argv[2] || 'http://localhost:5180';
const TELECHARGEMENTS = join(DOSSIER, 'telechargements_e2e');
const ECRANS = join(DOSSIER, 'ecrans_e2e');
for (const d of [TELECHARGEMENTS, ECRANS]) { if (existsSync(d)) rmSync(d, { recursive: true, force: true }); mkdirSync(d, { recursive: true }); }

const pause = (ms) => new Promise((r) => setTimeout(r, ms));
const resultats = [];
const ok = (etape, detail = '') => { resultats.push(['OK', etape, detail]); console.log('OK  ', etape, detail); };
const ko = (etape, detail = '') => { resultats.push(['ÉCHEC', etape, detail]); console.log('ÉCHEC', etape, detail); };
const verifier = (condition, etape, detail = '') => (condition ? ok(etape, detail) : ko(etape, detail));

// Edge est lancé à part (sans fenêtre, port de débogage 9333)
const navigateur = await puppeteer.connect({ browserURL: 'http://127.0.0.1:9333', defaultViewport: null });
const page = await navigateur.newPage();
await page.setCacheEnabled(false);
await page.bringToFront();
await page.setViewport({ width: 1440, height: 900 });
const cdp = await page.createCDPSession();
await cdp.send('Browser.setDownloadBehavior', { behavior: 'allow', downloadPath: TELECHARGEMENTS }).catch(async () => {
  await cdp.send('Page.setDownloadBehavior', { behavior: 'allow', downloadPath: TELECHARGEMENTS });
});

const erreursJs = [];
const erreursServeur = [];
page.on('pageerror', (e) => erreursJs.push(String(e.message || e)));
page.on('console', (m) => { if (m.type() === 'error' && !/Failed to load resource/.test(m.text())) erreursJs.push(m.text()); });
page.on('response', (r) => { if (r.status() >= 500) erreursServeur.push(`${r.status()} ${r.url()}`); });

// --- Aides ---
const attendreReseau = () => page.waitForNetworkIdle({ idleTime: 400, timeout: 15000 }).catch(() => undefined);
const aller = async (chemin) => { await page.goto(BASE + chemin, { waitUntil: 'networkidle0', timeout: 30000 }); await pause(400); };
const ecran = async (nom, pleinePage = false) => { await page.screenshot({ path: join(ECRANS, `${nom}.png`), fullPage: pleinePage }); };
// Appel de l'API depuis la page, comme le fait l'application : cookies de session + jeton CSRF (cookie « csrftoken » renvoyé dans X-CSRFToken)
const api = (methode, chemin, corps, { sansCsrf = false } = {}) => page.evaluate(async (methode, chemin, corps, sansCsrf) => {
  const cookie = () => (document.cookie.split('; ').find((c) => c.startsWith('csrftoken=')) || '').slice(10);
  if (methode !== 'GET' && !sansCsrf && !cookie()) await fetch('/api/v1/auth/csrf/', { credentials: 'include' });
  const r = await fetch(`/api/v1${chemin}`, {
    method: methode, credentials: 'include',
    headers: {
      Accept: 'application/json',
      ...(corps ? { 'Content-Type': 'application/json' } : {}),
      ...(methode !== 'GET' && !sansCsrf ? { 'X-CSRFToken': decodeURIComponent(cookie()) } : {}),
    },
    body: corps ? JSON.stringify(corps) : undefined,
  });
  let donnees = null;
  try { donnees = await r.json(); } catch { /* vide */ }
  return { statut: r.status, donnees };
}, methode, chemin, corps ?? null, sansCsrf);
// Les montants sont formatés avec des espaces insécables : on les remplace par des espaces simples
const espaces = (t) => (t || '').replace(/[\u202f\u00a0]/g, ' ');
const toasts = async () => espaces(await page.evaluate(() => document.querySelector('div.fixed[class*="z-"][class*="100"]')?.innerText || ''));
const fermerToasts = () => page.evaluate(() => document.querySelectorAll('[aria-label="Fermer la notification"]').forEach((b) => b.click()));
const dialogueTexte = async () => espaces(await page.evaluate(() => { const d = [...document.querySelectorAll('[role=dialog]')]; return d.length ? d[d.length - 1].innerText : ''; }));
const texteMain = async () => espaces(await page.evaluate(() => document.querySelector('main').innerText));
// Débordement horizontal des tableaux (colonne Actions coupée)
const debordementTableaux = () => page.evaluate(() => [...document.querySelectorAll('main .overflow-x-auto')]
  .filter((d) => d.offsetParent && d.querySelector('table')).map((d) => d.scrollWidth - d.clientWidth));
const nbDialogues = () => page.evaluate(() => document.querySelectorAll('[role=dialog]').length);

// Champ d'un formulaire (dans le dernier dialogue ouvert) retrouvé par son libellé
const idChamp = (libelle) => page.evaluate((libelle) => {
  const d = [...document.querySelectorAll('[role=dialog]')];
  const portee = d[d.length - 1] || document;
  const norm = (t) => t.replace(/\*/g, '').replace(/\s+/g, ' ').trim();
  const l = [...portee.querySelectorAll('label')].find((x) => norm(x.textContent) === libelle);
  return l?.htmlFor || null;
}, libelle);
// Ouvre les blocs « Plus d'options » fermés du dernier dialogue (champs facultatifs repliés)
const deplierOptions = () => page.evaluate(() => {
  const d = [...document.querySelectorAll('[role=dialog]')];
  const portee = d[d.length - 1] || document;
  let ouverts = 0;
  portee.querySelectorAll('button[aria-expanded="false"]').forEach((b) => {
    if (b.textContent.includes("Plus d'options")) { b.click(); ouverts += 1; }
  });
  return ouverts;
});
const remplir = async (libelle, valeur) => {
  let id = await idChamp(libelle);
  if (!id && (await deplierOptions())) { await pause(200); id = await idChamp(libelle); }
  if (!id) throw new Error(`Champ introuvable : ${libelle}`);
  await page.evaluate((id, valeur) => {
    const el = document.getElementById(id);
    const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, valeur);
    el.dispatchEvent(new Event('input', { bubbles: true }));
  }, id, valeur);
  await pause(120);
};
const valeurChamp = async (libelle) => {
  const id = await idChamp(libelle);
  return id ? page.evaluate((id) => document.getElementById(id).value, id) : null;
};
// Liste déroulante avec recherche : on tape puis Entrée (première proposition)
const choisir = async (libelle, texte) => {
  const id = await idChamp(libelle);
  if (!id) throw new Error(`Liste introuvable : ${libelle}`);
  await page.focus(`[id="${id}"]`);
  await page.keyboard.type(texte, { delay: 15 });
  await pause(250);
  await page.keyboard.press('Enter');
  await pause(250);
};
const cliquerBouton = async (texte, { exact = false, dansDialogue = true } = {}) => {
  const fait = await page.evaluate((texte, exact, dansDialogue) => {
    const d = [...document.querySelectorAll('[role=dialog]')];
    const portee = dansDialogue && d.length ? d[d.length - 1] : document;
    const norm = (t) => t.replace(/\s+/g, ' ').trim();
    const b = [...portee.querySelectorAll('button')].find((x) => (exact ? norm(x.textContent) === texte : norm(x.textContent).startsWith(texte)) && !x.disabled);
    if (!b) return false;
    b.click();
    return true;
  }, texte, exact, dansDialogue);
  if (!fait) throw new Error(`Bouton introuvable : ${texte}`);
  await pause(250);
};
// Action sur la ligne de tableau qui contient un texte : bouton visible, sinon élément du menu « ⋯ »
const actionLigne = async (texteLigne, aria) => {
  // Les listes viennent du serveur (délai de recherche, réponse tardive) : la ligne peut mettre un instant à apparaître
  let mode = null;
  for (let essai = 0; essai < 10 && !mode; essai++) {
    if (essai) await pause(500);
    mode = await page.evaluate((texteLigne, aria) => {
    const lignes = [...document.querySelectorAll('table tbody tr')].filter((tr) => tr.offsetParent && tr.innerText.includes(texteLigne));
    for (const tr of lignes) {
      const b = [...tr.querySelectorAll('button')].find((x) => (x.getAttribute('aria-label') || '').startsWith(aria) || x.textContent.trim().startsWith(aria));
      if (b && !b.disabled) { b.click(); return 'direct'; }
    }
    for (const tr of lignes) {
      const plus = tr.querySelector('button[aria-label="Plus d\'actions"]');
      if (plus) { plus.click(); return 'menu'; }
    }
    return null;
    }, texteLigne, aria);
  }
  if (!mode) throw new Error(`Action « ${aria} » introuvable sur la ligne « ${texteLigne} »`);
  if (mode === 'menu') {
    await pause(300);
    const fait = await page.evaluate((aria) => {
      const item = [...document.querySelectorAll('[role=menu] [role=menuitem]')].find((x) => x.textContent.trim().startsWith(aria) && !x.disabled);
      if (!item) return false;
      item.click();
      return true;
    }, aria);
    if (!fait) throw new Error(`Élément « ${aria} » absent du menu de la ligne « ${texteLigne} »`);
  }
  await pause(300);
};
// Liste déroulante sans libellé (filtres des tableaux) : on la repère par son texte indicatif
const choisirFiltre = async (indicatifs, option) => {
  await page.evaluate((liste) => {
    const champ = [...document.querySelectorAll('input[role=combobox]')].find((i) => i.offsetParent && liste.some((p) => i.placeholder.startsWith(p)));
    champ?.click();
    champ?.focus();
  }, [].concat(indicatifs));
  await pause(250);
  const fait = await page.evaluate((l) => {
    const o = [...document.querySelectorAll('[role=option]')].find((x) => x.textContent.trim().startsWith(l));
    if (!o) return false;
    o.dispatchEvent(new MouseEvent('mousedown', { bubbles: true, cancelable: true }));
    return true;
  }, option);
  if (!fait) throw new Error(`Option introuvable : ${option}`);
  await pause(900);
  await attendreReseau();
};
const regler = (selecteur, valeur) => page.evaluate((selecteur, valeur) => {
  const el = document.querySelector(selecteur);
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(el, valeur);
  el.dispatchEvent(new Event('input', { bubbles: true }));
}, selecteur, valeur);
const cocherPersonne = async (nom) => {
  const fait = await page.evaluate((nom) => {
    const d = [...document.querySelectorAll('[role=dialog]')];
    const portee = d[d.length - 1] || document;
    const l = [...portee.querySelectorAll('li label')].find((x) => x.innerText.trim().startsWith(nom));
    if (!l) return false;
    l.querySelector('input[type=checkbox]').click();
    return true;
  }, nom);
  if (!fait) throw new Error(`Personne introuvable dans la liste : ${nom}`);
  await pause(150);
};
const fichiersTelecharges = () => readdirSync(TELECHARGEMENTS).filter((f) => !f.endsWith('.crdownload') && !f.endsWith('.tmp'));
const attendreFichier = async (prefixe) => {
  for (let i = 0; i < 30; i++) {
    const f = fichiersTelecharges().find((x) => x.startsWith(prefixe));
    if (f) return f;
    await pause(300);
  }
  return null;
};
const aujourdhui = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; };
const dansJours = (n) => { const d = new Date(); d.setDate(d.getDate() + n); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; };
const moisPrecedent = () => { const d = new Date(); d.setDate(1); d.setMonth(d.getMonth() - 1); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`; };
const etape = async (nom, fn) => {
  try { await fn(); } catch (e) { ko(nom, e.message); await ecran(`erreur_${nom.replace(/[^a-z0-9]+/gi, '_')}`).catch(() => undefined); }
};
const connexion = async (email, motDePasse) => {
  await aller('/login');
  await page.evaluate(() => { localStorage.setItem('allakro_startup_seen', 'true'); localStorage.setItem('allakro_theme', 'light'); });
  await page.reload({ waitUntil: 'networkidle0' });
  await page.type('input[type=email]', email);
  await page.type('input[autocomplete="current-password"]', motDePasse);
  await page.evaluate(() => [...document.querySelectorAll('button')].find((b) => b.textContent.includes('Se connecter')).click());
  await page.waitForFunction(() => location.pathname === '/dashboard', { timeout: 20000 });
  await attendreReseau();
};

// ================================================================== Superviseur (compte principal)
let contexte = {};
await etape('Connexion Superviseur', async () => {
  await connexion('admin@allakro.com', MDP_DEMO);
  ok('Connexion Superviseur', await page.evaluate(() => location.pathname));
});

await etape('Menu latéral', async () => {
  const menu = await page.evaluate(() => [...document.querySelectorAll('aside nav a, aside nav button')].map((e) => e.innerText.trim()).filter(Boolean));
  const ouvrir = await page.evaluate(() => {
    [...document.querySelectorAll('aside nav button')].forEach((b) => { if (b.getAttribute('aria-expanded') === 'false') b.click(); });
    return true;
  });
  await pause(300);
  const liens = await page.evaluate(() => [...document.querySelectorAll('aside nav a')].map((e) => e.innerText.trim()));
  verifier(liens.includes('Gestion du quotidien') && liens.includes('Activités') && liens.includes('Travaux effectués') && liens.includes('Dépenses') && !liens.includes('Avancement'),
    'Menu : Gestion du quotidien, Travaux et Dépenses (gardés dans le menu) ; plus d’Avancement', liens.join(' | '));
  verifier(!liens.some((l) => ['Exploitation', 'Bilan mensuel', 'Rapports à imprimer'].includes(l)) && !menu.includes('Rapports'),
    'Menu : plus d’« Exploitation » ni de liste Rapports (déplacée dans la barre de la gestion)', menu.join(' | '));
  verifier(!liens.some((l) => ['Personnes', 'Salaires', 'Équipes', 'Paiements', 'Rémunérations'].includes(l)),
    'Menu : plus de Personnes, Salaires, Équipes ni Rémunérations (refonte client)', ouvrir && menu.length);
  verifier(!liens.includes('Prévisions'), 'Menu : plus de section Prévisions', liens.join(' | '));
  const couleurs = await page.evaluate(() => ({
    sidebar: getComputedStyle(document.querySelector('aside.app-sidebar')).backgroundImage,
    header: getComputedStyle(document.querySelector('header.app-header')).backgroundColor,
  }));
  // Refonte du 17 nov. 2026 : barre latérale verte (identité), en-tête blanc
  verifier(/rgb\(23, 58, 38\)/.test(couleurs.sidebar) && /rgba?\(255, 255, 255/.test(couleurs.header), 'Identité verte (barre latérale), en-tête blanc', JSON.stringify(couleurs));
  await ecran('01_dashboard_clair');
});

// ------------------------------------------------------------------ Gestion du quotidien (21 nov. 2026)
await etape('Gestion du quotidien : barre commune, liste des campements, fiche, personnel', async () => {
  await aller('/exploitation');
  await pause(600);
  verifier(await page.evaluate(() => location.pathname === '/campements'), 'Ancienne adresse /exploitation → Campements');
  const barre = await page.evaluate(() => {
    const nav = document.querySelector('nav[aria-label="Gestion du quotidien"]');
    const onglets = [...nav.querySelectorAll('[role=tab]')];
    return { libelles: onglets.map((o) => o.textContent.trim()), xRapports: nav.querySelector('[data-testid=gestion-rapports]').getBoundingClientRect().left,
      xDernier: onglets[onglets.length - 1].getBoundingClientRect().right };
  });
  verifier(barre.libelles.join('|') === 'Campements|Travaux|Dépenses|Blocs|Personnel|Plantations', 'Barre : onglets du plus au moins utilisé', barre.libelles.join(' | '));
  verifier(barre.xRapports > barre.xDernier, 'Barre : « Rapports » reste à droite');
  await page.click('[data-testid=gestion-rapports]');
  await pause(300);
  const liensRapports = await page.evaluate(() => [...document.querySelectorAll('[role=menuitem]')].map((a) => `${a.textContent.trim()}=${a.getAttribute('href')}`));
  verifier(liensRapports.join('|') === 'Bilan mensuel=/bilan|Rapports à imprimer=/rapport-mois', 'Rapports : liste déroulante dans la barre', liensRapports.join(' | '));
  await page.click('[role=menuitem][href="/bilan"]');
  await pause(900);
  verifier(await page.evaluate(() => !!document.querySelector('nav[aria-label="Gestion du quotidien"]') && location.pathname === '/bilan'), 'Bilan mensuel : la barre reste affichée');
  for (const [chemin, onglet] of [['/travaux', 'Travaux'], ['/depenses', 'Dépenses']]) {
    await aller(chemin);
    await pause(700);
    const actif = await page.evaluate(() => document.querySelector('nav[aria-label="Gestion du quotidien"] [role=tab][aria-current=page]')?.textContent.trim());
    verifier(actif === onglet, `${onglet} : onglet de la barre actif (page aussi dans le menu latéral)`, String(actif));
  }

  // Liste des campements : essentiel et situation du mois sur chaque ligne
  // (le choix Cartes / Liste est mémorisé dans le navigateur : on repart de la présentation par défaut)
  await page.evaluate(() => { try { localStorage.removeItem('allakro.vue-campements'); } catch { /* ignoré */ } });
  await aller('/campements');
  await pause(1200);
  const api5 = (await api('GET', '/campements-apercu/')).donnees;
  // Cartes par défaut (30 nov. 2026) : une carte par campement ; puis la liste en tableau
  const nbCartes = await page.evaluate(() => document.querySelectorAll('[data-testid=carte-campement]').length);
  verifier(nbCartes === api5.campements.length, 'Campements : une carte par campement (présentation par défaut)', String(nbCartes));
  await page.click('[data-testid=vue-liste]');
  await pause(500);
  const lignes = await page.evaluate(() => [...document.querySelectorAll('main table tbody tr')].map((x) => x.innerText.replace(/\s+/g, ' ')));
  verifier(lignes.length === api5.campements.length && lignes.every((l) => /bloc/.test(l) && /FCFA/.test(l) && /plants/.test(l)),
    'Campements : une ligne par campement (responsable, blocs, plants, montants du mois)', String(lignes.length));
  const sud = api5.campements.find((c) => c.nom === 'Campement Sud');
  verifier(lignes.some((l) => l.includes('Campement Sud') && l.includes(sud.responsable_nom)), 'Campements : le responsable de chaque campement est sur sa ligne', sud.responsable_nom);
  await ecran('06_liste_campements');

  // Fiche : statistiques, travaux du mois et résumé des mois passés
  await page.evaluate(() => [...document.querySelectorAll('main table tbody tr')].find((x) => x.innerText.includes('Campement Sud')).click());
  await page.waitForFunction(() => /\/campements\/\d+/.test(location.pathname), { timeout: 10000 });
  await pause(1500);
  let texte = await texteMain();
  verifier(['Travaux et résumé', 'Mois passés', 'Reste à payer', 'Dépenses du mois', 'Terrain'].every((x) => texte.includes(x)), 'Fiche campement : statistiques, travaux et mois passés');
  const resume = (await api('GET', `/campements-apercu/${sud.id}/`)).donnees;
  verifier(resume.mois_passes.length >= 2 && resume.mois_passes.every((m) => m.periode < resume.campement.periode), 'API : mois passés (les mois sans activité sont absents)', String(resume.mois_passes.length));
  const passe = resume.mois_passes[0];
  const nbPasses = await page.evaluate(() => document.querySelectorAll('[data-testid=mois-passes] li button').length);
  verifier(nbPasses === resume.mois_passes.length, 'Fiche : un bloc par mois passé avec ses dépenses', `${nbPasses}`);
  await page.evaluate(() => document.querySelector('[data-testid=mois-passes] li button').click());
  await pause(1500);
  const [anneePasse, moisPasse] = passe.periode.split('-').map(Number);
  const finPasse = `${passe.periode}-${String(new Date(anneePasse, moisPasse, 0).getDate()).padStart(2, '0')}`;
  const travauxPasse = (await api('GET', `/travaux/?campement_id=${sud.id}&date_debut=${passe.periode}-01&date_fin=${finPasse}`)).donnees;
  const lignesPasse = await page.evaluate(() => [...document.querySelectorAll('main table tbody tr')].filter((x) => x.offsetParent).length);
  verifier(travauxPasse.length > 0 && lignesPasse === Math.min(travauxPasse.length, 10), 'Clic sur un mois passé : ses travaux s’affichent', `${lignesPasse} / ${travauxPasse.length}`);
  await ecran('07_fiche_campement');
  await page.evaluate(() => [...document.querySelectorAll('[role=tab]')].find((b) => b.textContent.includes('Paiements'))?.click());
  await pause(900);
  texte = await texteMain();
  verifier(texte.includes('Imprimer le relevé') && !texte.includes('Payer '), 'Fiche campement : onglet Paiements (relevé), sans bouton Payer');

  // Personnel : ajouter, modifier, supprimer
  await aller('/personnel');
  await pause(1200);
  texte = await texteMain();
  verifier(texte.includes('Responsable ·') && texte.includes('Superviseur'), 'Personnel : responsables de campement et compte de connexion');
  await cliquerBouton('Nouvelle personne', { dansDialogue: false });
  await pause(400);
  await remplir('Prénom', 'Essai');
  await remplir('Nom', 'Personnel E2E');
  await remplir('Téléphone', '07 55 44 33 22');
  await cliquerBouton('Enregistrer', { exact: true });
  await attendreReseau();
  await pause(1200);
  verifier((await texteMain()).includes('Essai Personnel E2E') && (await texteMain()).includes('Sans campement'), 'Personnel : nouvelle personne ajoutée (sans campement)');
  await actionLigne('Essai Personnel E2E', 'Modifier');
  await pause(500);
  await remplir('Téléphone', '07 55 44 33 99');
  await cliquerBouton('Enregistrer', { exact: true });
  await attendreReseau();
  await pause(1000);
  verifier((await texteMain()).includes('07 55 44 33 99'), 'Personnel : téléphone modifié');
  await actionLigne('Essai Personnel E2E', 'Supprimer');
  await pause(400);
  await cliquerBouton('Supprimer', { exact: true });
  await attendreReseau();
  await pause(1000);
  verifier(!(await texteMain()).includes('Essai Personnel E2E'), 'Personnel : personne supprimée');

  // Stock : un produit se crée sans campement
  await aller('/stock');
  await pause(900);
  await cliquerBouton('Nouveau produit', { dansDialogue: false });
  await pause(400);
  const champsProduit = await page.evaluate(() => [...[...document.querySelectorAll('[role=dialog]')].pop().querySelectorAll('label')].map((l) => l.textContent.replace(/\*/g, '').trim()));
  verifier(!champsProduit.some((l) => /Campement|Quantité de départ/.test(l)), 'Nouveau produit : ni campement ni quantité de départ', champsProduit.join(' | '));
  await cliquerBouton('Annuler', { exact: true });
});

// Données de référence du test : le bloc C2 (Campement Central), sans saisie ce mois-ci dans les données de démonstration
await etape('Données de référence', async () => {
  const blocs = (await api('GET', '/blocs/')).donnees;
  contexte = { bloc: blocs.find((b) => b.nom === 'Bloc C2' && b.actif) };
  if (!contexte.bloc) throw new Error('bloc « Bloc C2 » introuvable (base de démonstration rechargée ?)');
  ok('Données de référence', `${contexte.bloc.nom} · ${contexte.bloc.campement_nom}`);
});

// ------------------------------------------------------------------ Travaux
// Saisie d'activité (refonte client, phase 2) : campement → blocs cochés → activité, unité, prix → quantité par bloc
// Attend que la ligne du bloc soit affichée (les blocs se chargent après le choix de l'activité et de l'unité)
const attendreBloc = (nom) => page.waitForFunction((nom) => [...document.querySelectorAll('[role=dialog]')].pop()
  ?.querySelector(`[data-bloc="${nom}"] input[type=checkbox]`), { timeout: 8000 }, nom);
const cocherBloc = async (nom) => {
  await attendreBloc(nom); // les blocs se chargent après le choix de l'activité : on attend la ligne avant de cocher
  await page.evaluate((nom) => {
    const d = [...document.querySelectorAll('[role=dialog]')].pop();
    d.querySelector(`[data-bloc="${nom}"] input[type=checkbox]`).click();
  }, nom);
};
const quantiteBloc = async (nom, valeur) => {
  // La ligne du bloc se charge après le choix de l'activité : on attend le champ (machine chargée) avant d'y écrire
  await page.waitForFunction((nom) => [...document.querySelectorAll('[role=dialog]')].pop()?.querySelector(`input[aria-label="Quantité, ${nom}"]`), { timeout: 10000 }, nom);
  await page.evaluate((nom, valeur) => {
    const el = [...document.querySelectorAll('[role=dialog]')].pop().querySelector(`input[aria-label="Quantité, ${nom}"]`);
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(el, valeur);
    el.dispatchEvent(new Event('input', { bubbles: true }));
  }, nom, valeur);
};
const valeurQuantite = (nom) => page.evaluate((nom) => [...document.querySelectorAll('[role=dialog]')].pop()
  .querySelector(`input[aria-label="Quantité, ${nom}"]`)?.value, nom);
const boutonEnregistrerActif = () => page.evaluate(() => {
  const b = [...[...document.querySelectorAll('[role=dialog]')].pop().querySelectorAll('button')].find((x) => x.textContent.trim() === 'Enregistrer');
  return !!b && !b.disabled;
});

await etape('Saisie d’activité : campement, blocs cochés, plafond et total', async () => {
  await aller('/travaux');
  await cliquerBouton('Nouvelle saisie', { dansDialogue: false });
  await pause(300);
  let texte = await dialogueTexte();
  verifier(!texte.includes(contexte.bloc.nom) && !texte.includes('Le plafond suit') && !(await boutonEnregistrerActif()),
    'Saisie vide au départ (sans texte d’aide) : aucun bloc avant le choix du campement, Enregistrer inactif');
  await choisir('Campement', contexte.bloc.campement_nom);
  await choisir('Activité', 'RABATAGE');
  await pause(900);
  texte = await dialogueTexte();
  const plants = contexte.bloc.nombre_plantes;
  verifier(texte.includes(contexte.bloc.nom) && texte.includes('À compléter') && texte.includes('au moins un bloc'),
    'Campement choisi : ses blocs apparaissent, aucun coché ; ce qui manque est signalé tout de suite');
  await cocherBloc(contexte.bloc.nom);
  await pause(300);
  verifier(Number(await valeurQuantite(contexte.bloc.nom)) === plants, 'Bloc coché : quantité proposée = plants restants du bloc', await valeurQuantite(contexte.bloc.nom));
  await quantiteBloc(contexte.bloc.nom, String(plants + 1));
  await pause(300);
  texte = await dialogueTexte();
  verifier(texte.includes(`Plants dépassés : ${(plants + 1).toLocaleString('fr-FR').replace(/\s/g, ' ')}`) && !(await boutonEnregistrerActif()),
    'Plafond en plants : message explicite, enregistrement bloqué', texte.slice(texte.indexOf('Plants dépassés'), texte.indexOf('Plants dépassés') + 110));
  // Une activité = une seule unité, modifiable (18 nov. 2026) : RABATAGE propose la sienne ; en choisir une autre la change
  const uniteActive = await page.evaluate(() => {
    const l = [...[...document.querySelectorAll('[role=dialog]')].pop().querySelectorAll('label')].find((x) => x.textContent.replace('*', '').trim() === 'Unité');
    return !document.getElementById(l.htmlFor).disabled;
  });
  verifier(uniteActive && (await valeurChamp('Unité')) === 'Plants', 'Activité connue : son unité est proposée, modifiable');
  await choisir('Unité', 'kg');
  await pause(900);
  verifier((await dialogueTexte()).includes("L'activité passera en kg"), 'Autre unité choisie : « L’activité passera en kg »');
  await choisir('Unité', 'Plants');
  await pause(900);
  // Activité en hectares (OUVERTURES) : plafond = superficie du bloc
  await remplir('Activité', 'OUVERTURES');
  await pause(1200);
  if (!(await valeurQuantite(contexte.bloc.nom))) await cocherBloc(contexte.bloc.nom);
  await pause(300);
  verifier(Number(await valeurQuantite(contexte.bloc.nom)) === Number(contexte.bloc.superficie), 'Activité en hectares : quantité = superficie restante', await valeurQuantite(contexte.bloc.nom));
  await quantiteBloc(contexte.bloc.nom, String(Number(contexte.bloc.superficie) + 5));
  await pause(300);
  texte = await dialogueTexte();
  verifier(texte.includes('Superficie dépassée') && texte.includes(`qui n'en compte que ${Number(contexte.bloc.superficie).toLocaleString('fr-FR')} ha`),
    'Plafond en hectares : message explicite', texte.slice(texte.indexOf('Superficie dépassée'), texte.indexOf('Superficie dépassée') + 110));
  await remplir('Activité', 'RABATAGE');
  await pause(1200);
  if (!(await valeurQuantite(contexte.bloc.nom))) await cocherBloc(contexte.bloc.nom);
  await quantiteBloc(contexte.bloc.nom, '1000');
  await remplir('Prix (FCFA / plant)', '20');
  await pause(300);
  texte = await dialogueTexte();
  verifier(texte.includes('20 000 FCFA') && texte.includes('Total : 20 000 FCFA (1 bloc)') && (await boutonEnregistrerActif()),
    'Montant = quantité × prix (1 000 × 20) et total du campement', texte.match(/Total :[^)]*\)/)?.[0]);
  // Paiement : la saisie est toujours payée en totalité (l'option d'avance est retirée le 21 nov. 2026)
  verifier(/Statut : Payée \(20.000.FCFA\)/.test(await dialogueTexte()) && !(await dialogueTexte()).includes('avance'),
    'Saisie payée en totalité, sans option d’avance', (await dialogueTexte()).match(/Statut[^\n]*/)?.[0]);
  await ecran('02_saisie_activite');
  await cliquerBouton('Enregistrer', { exact: true });
  await attendreReseau();
  await pause(600);
  verifier((await nbDialogues()) === 0, 'Saisie enregistrée, fenêtre fermée', (await toasts()).slice(0, 160));
  const travaux = (await api('GET', `/travaux/?bloc_id=${contexte.bloc.id}`)).donnees;
  const t = travaux.find((x) => x.activite === 'RABATAGE' && x.unite === 'plantes');
  verifier(t && t.quantite === 1000 && t.prix_unitaire === 20 && t.montant_total === 20000 && !t.responsable_id && !t.remuneration,
    'Base : saisie de 1 000 plants à 20 F = 20 000, sans personne ni rémunération', t ? `${t.quantite} ${t.prix_unitaire} ${t.montant_total}` : 'absente');
  contexte.saisie = t;
  verifier(t?.paiement_statut === 'PAYEE', 'Base : saisie payée, statut « Payée »', t?.paiement_statut);
  // Même activité ce mois-ci : le reste diminue, l'unité est imposée
  await cliquerBouton('Nouvelle saisie', { dansDialogue: false });
  await choisir('Campement', contexte.bloc.campement_nom);
  await choisir('Activité', 'RABATAGE');
  await pause(900);
  texte = await dialogueTexte();
  verifier(texte.includes(`${(plants - 1000).toLocaleString('fr-FR').replace(/\s/g, ' ')} plants`), 'Reste à traiter diminué de la saisie précédente');
  verifier(await valeurChamp('Prix (FCFA / plant)') === '20', 'Dernier prix de l’activité proposé (20 F), modifiable', await valeurChamp('Prix (FCFA / plant)'));
  verifier(await valeurChamp('Unité') !== null, 'Même activité : unité toujours imposée (plants)');
  await cliquerBouton('Annuler', { exact: true });
  // Modification d'une saisie : sa propre quantité ne compte pas dans le plafond
  await actionLigne('RABATAGE', 'Modifier');
  await pause(900);
  verifier((await dialogueTexte()).includes('Modifier la saisie'), 'Modifier une saisie ouvre la fenêtre de saisie');
  await quantiteBloc(contexte.bloc.nom, String(plants));
  await pause(300);
  await cliquerBouton('Enregistrer', { exact: true });
  await attendreReseau();
  await pause(600);
  const modifiee = (await api('GET', `/travaux/${contexte.saisie.id}/`)).donnees;
  verifier(modifiee.quantite === plants && modifiee.montant_total === plants * 20, 'Saisie modifiée jusqu’au total du bloc (elle ne se compte pas elle-même)', `${modifiee.quantite} ${modifiee.montant_total}`);
});

await etape('Bilan mensuel : état du campement, paiement partiel, reçu et annulation', async () => {
  const campementId = contexte.bloc.campement_id;
  // Un travail resté dû (comme une ancienne saisie, enregistrée par l'API sans paiement) : le Bilan permet de le payer
  const dette = await api('POST', '/travaux/', { activite: 'DEFRICHAGE', bloc_id: contexte.bloc.id, date_travail: aujourdhui(),
    unite: 'jours', quantite: 1, prix_unitaire: 30000 });
  verifier(dette.statut === 201, 'Travail dû créé pour l’essai (30 000)', String(dette.statut));
  const du = contexte.bloc.nombre_plantes * 20 + 30000;  // la saisie de l'étape précédente (plants × 20 F) et ce travail
  const etatApi = async () => (await api('GET', `/etat-campements/?campement_id=${campementId}`)).donnees.campements[0];
  const avant = await etatApi();
  const reste = avant.reste;
  verifier(avant.du_mois === du && avant.paiements.every((p) => !('est_avance' in p)) && reste >= 30000,
    'API : dû du mois = saisies du campement ; seul le travail non payé reste dû', `${avant.du_mois} / ${avant.paye_mois} / ${avant.reste}`);
  await aller('/bilan');
  await choisirFiltre(['Campement'], contexte.bloc.campement_nom);
  await pause(1200);
  let texte = await texteMain();
  verifier(texte.includes(`État du ${contexte.bloc.campement_nom}`) && texte.includes('Reste des mois précédents'), 'Bilan : état du campement en tête (quatre chiffres)');
  const ligne = await page.evaluate(() => [...document.querySelectorAll('[data-testid=etat-campements] tbody tr')].map((tr) => tr.innerText.replace(/\s+/g, ' ')));
  verifier(ligne.some((l) => l.includes(contexte.bloc.nom) && l.includes('RABATAGE') && l.includes('20 F')), 'Tableau : bloc, activité, quantité × prix', ligne[0]);
  verifier(texte.includes('coût par bloc') && texte.includes('coût par activité'), 'Graphiques du campement affichés');
  await ecran('04_bilan_etat_campement');
  // Plus de bouton « Payer » (21 nov. 2026) : un ancien reste dû se règle encore par l'API (reçu, annulation)
  verifier(!/Payer /.test(texte), 'Bilan : plus de bouton « Payer »');
  const trop = await api('POST', '/paiements-campement/', { campement_id: campementId, montant: reste + 1, date: aujourdhui(), type_paiement: 'ESPECES' });
  verifier(trop.statut === 400 && JSON.stringify(trop.donnees).includes('dépasse le reste à payer'), 'Paiement supérieur au reste : refusé');
  await api('POST', '/paiements-campement/', { campement_id: campementId, montant: 10000, date: aujourdhui(), type_paiement: 'ESPECES', reference: 'E2E caisse' });
  await page.reload();
  await pause(1500);
  await choisirFiltre(['Campement'], contexte.bloc.campement_nom);
  await pause(1200);
  const apres = await etatApi();
  verifier(apres.paye_mois === avant.paye_mois + 10000 && apres.reste === reste - 10000 && apres.paiements[0]?.beneficiaire_nom,
    'Paiement partiel : payé 10 000, reste diminué, versé au responsable', `${apres.paye_mois} ${apres.reste} ${apres.paiements[0]?.beneficiaire_nom}`);
  const paiement = apres.paiements[0];
  const dep = (await api('GET', '/depenses/')).donnees.find((d) => d.numero_justificatif === paiement.numero);
  const travaux = (await api('GET', '/depenses/')).donnees.filter((d) => d.origine?.type === 'TRAVAIL' && d.campement_id === campementId);
  verifier(!dep && travaux.some((d) => d.statut !== 'A_PAYER'), 'Le paiement ne crée pas de dépense ; il règle les travaux (statut Avance ou Payée)',
    travaux.map((d) => d.statut).join(','));
  const recu = await page.evaluate(async (id) => (await fetch(`/api/v1/paiements-campement/${id}/recu/`)).headers.get('content-type'), paiement.id);
  verifier(recu === 'application/pdf', 'Reçu PDF du paiement', recu);
  texte = await texteMain();
  verifier(!texte.includes(paiement.numero) && texte.includes('10 000') && texte.includes('E2E caisse'), 'Paiements du mois : le paiement est listé (sans numéro)');
  // Le paiement « E2E caisse » (et non le premier de la liste : l'ordre dépend des autres paiements du jour)
  await page.evaluate(() => [...document.querySelectorAll('main ul li')].find((l) => l.innerText.includes('E2E caisse'))
    ?.querySelector('button:last-of-type')?.click());
  await pause(400);
  await cliquerBouton('Annuler le paiement', { exact: true });
  await attendreReseau();
  await pause(900);
  const annule = await etatApi();
  verifier(annule.paye_mois === avant.paye_mois && annule.reste === reste, 'Paiement annulé : le reste remonte', `${annule.paye_mois} ${annule.reste}`);
  verifier(!(await api('GET', '/depenses/')).donnees.some((d) => d.numero_justificatif === paiement.numero), 'Sa dépense a disparu');
  verifier((await texteMain()).includes('Paiements annulés ce mois-ci'), 'Le paiement annulé reste visible (réactivable)');
});

await etape('Compte du campement : situation mois par mois, paiements, relevé PDF', async () => {
  const campementId = contexte.bloc.campement_id;
  const compte = (await api('GET', `/compte-campement/${campementId}/`)).donnees;
  const etat = (await api('GET', `/etat-campements/?campement_id=${campementId}`)).donnees.campements[0];
  verifier(compte.totaux.reste === etat.reste && compte.mois[0].reste === etat.reste, 'Compte : même reste que le Bilan mensuel', `${compte.totaux.reste} / ${etat.reste}`);
  const tableau = (await api('GET', '/tableau-de-bord/')).donnees.kpis;
  const tous = (await api('GET', '/etat-campements/')).donnees.totaux;
  verifier(tableau.resteAPayer === tous.reste, 'Tableau de bord : même reste à payer que le Bilan (mois précédents compris)', `${tableau.resteAPayer} / ${tous.reste}`);
  await aller(`/campements/${campementId}`);
  await pause(900);
  // Onglet « Paiements » (compte du campement : situation mois par mois, paiements, relevé)
  await page.evaluate(() => [...document.querySelectorAll('[role=tab]')].find((b) => b.textContent.includes('Paiements'))?.click());
  await pause(900);
  const texte = await texteMain();
  verifier(texte.includes('Situation mois par mois') && texte.includes('Reste à payer') && texte.includes('Imprimer le relevé'),
    'Fiche du campement : onglet Paiements (situation, reste, relevé)');
  const codeCampement = (await api('GET', `/campements/${campementId}/`)).donnees.code;
  verifier(!texte.includes(`${codeCampement} — `), 'Fiche du campement : titre sans code', codeCampement);
  verifier(!texte.includes(`Payer ${contexte.bloc.campement_nom}`), 'Fiche du campement : plus de bouton Payer');
  const lignesPaiements = await page.evaluate(() => document.querySelectorAll('[data-testid=compte-paiements] li').length);
  verifier(lignesPaiements === compte.paiements.length, 'Fiche du campement : tous les paiements (annulés compris)', `${lignesPaiements}`);
  const releve = await page.evaluate(async (id) => {
    const r = await fetch(`/api/v1/compte-campement/${id}/releve/`);
    return `${r.status} ${r.headers.get('content-type')}`;
  }, campementId);
  verifier(releve === '200 application/pdf', 'Relevé de situation PDF', releve);
  // Fiche des travaux à remettre au responsable (19 nov. 2026) : depuis la fiche du campement
  verifier(texte.includes('Fiche des travaux'), 'Fiche du campement : bouton « Fiche des travaux »');
  const fiche = await page.evaluate(async (id) => {
    const r = await fetch(`/api/v1/fiche-travaux/?campement_id=${id}`);
    return `${r.status} ${r.headers.get('content-type')}`;
  }, campementId);
  verifier(fiche === '200 application/pdf', 'Fiche des travaux vierge (PDF) pour le responsable', fiche);
  await aller(`/rapport-mois?onglet=fiche&campement=${campementId}`);
  await pause(900);
  const ficheTexte = await texteMain();
  verifier(ficheTexte.includes('Fiche des travaux à remplir') && ficheTexte.includes('Imprimer la fiche (PDF)') && !ficheTexte.includes('Lignes à remplir'),
    'Documents à imprimer : carte « Fiche des travaux » (campement du lien présélectionné)');
  verifier(ficheTexte.includes(contexte.bloc.campement_nom), 'Documents à imprimer : le campement du lien est présélectionné', contexte.bloc.campement_nom);
  await ecran('05_compte_campement');
});

await etape('Saisie payée en totalité, activité « Autre », mois passé ; tableau sans sous-totaux', async () => {
  const campementId = contexte.bloc.campement_id;
  const etatApi = async () => (await api('GET', `/etat-campements/?campement_id=${campementId}`)).donnees.campements[0];
  const apres = await etatApi();
  await aller('/travaux');
  // Payée en totalité à l'enregistrement, le reste du campement ne bouge pas
  await cliquerBouton('Nouvelle saisie', { dansDialogue: false });
  await choisir('Campement', contexte.bloc.campement_nom);
  await choisir('Activité', 'PLANTING');
  await pause(900);
  await cocherBloc(contexte.bloc.nom);
  await pause(300);
  await quantiteBloc(contexte.bloc.nom, '100');
  await remplir('Prix (FCFA / plant)', '50');
  await pause(300);
  await cliquerBouton('Enregistrer', { exact: true });
  await attendreReseau();
  await pause(900);
  const payee = await etatApi();
  const paiementSaisie = payee.paiements.find((p) => p.reference === 'Payé à la saisie' && p.montant === 5000);
  verifier(paiementSaisie && payee.du_mois === apres.du_mois + 5000 && payee.reste === apres.reste,
    'Saisie payée en totalité (paiement de 5 000 au responsable), reste inchangé', `${payee.reste}/${apres.reste}`);
  const derniere = (await api('GET', `/travaux/?bloc_id=${contexte.bloc.id}`)).donnees.find((x) => x.activite === 'PLANTING' && x.paiement_statut === 'PAYEE');
  verifier(derniere, 'Base : la saisie a le statut « Payée »');
  const dep = (await api('GET', '/depenses/')).donnees.find((d) => d.origine?.type === 'TRAVAIL' && d.origine.id === derniere?.id);
  verifier(dep?.statut === 'PAYEE', 'Sa dépense est « Payée »', dep?.statut);
  verifier((await texteMain()).includes('Payée') && !(await texteMain()).includes('Avance'), 'Liste des travaux : statut « Payée », plus d’« Avance »');

  // Activité « Autre » (21 nov. 2026) : proposée dans la liste, avec un champ pour préciser
  await cliquerBouton('Nouvelle saisie', { dansDialogue: false });
  await choisir('Campement', contexte.bloc.campement_nom);
  await remplir('Activité', 'AUTRE');
  await pause(600);
  verifier((await dialogueTexte()).includes("Préciser l'activité") && (await dialogueTexte()).includes("le nom de l'activité (Autre)"),
    '« Autre » : champ « Préciser l’activité », demandé tout de suite');
  await remplir("Préciser l'activité", 'Trouaison E2E');
  await choisir('Unité', 'Jours');
  await attendreBloc(contexte.bloc.nom);
  await cocherBloc(contexte.bloc.nom);
  await pause(300);
  await quantiteBloc(contexte.bloc.nom, '3');
  await remplir('Prix (FCFA / jour)', '2500');
  await pause(300);
  await ecran('05_saisie_autre');
  await cliquerBouton('Enregistrer', { exact: true });
  await attendreReseau();
  await pause(900);
  const autre = (await api('GET', `/travaux/?bloc_id=${contexte.bloc.id}`)).donnees.find((x) => x.activite === 'Trouaison E2E');
  verifier(autre && autre.precision_requise && autre.montant_total === 7500 && autre.paiement_statut === 'PAYEE',
    'Base : saisie « Autre » précisée (Trouaison E2E, 3 × 2 500), payée', autre ? `${autre.activite} ${autre.montant_total}` : 'absente');

  // Mois passé (21 nov. 2026) : la saisie s'enregistre sur ce mois et la liste passe à ce mois-là
  const d = new Date();
  const passe = new Date(d.getFullYear(), d.getMonth() - 1, 12);
  const datePasse = `${passe.getFullYear()}-${String(passe.getMonth() + 1).padStart(2, '0')}-12`;
  await cliquerBouton('Nouvelle saisie', { dansDialogue: false });
  await choisir('Campement', contexte.bloc.campement_nom);
  await remplir('Date', datePasse);
  await remplir('Activité', 'TRAITEMENT');
  await pause(600);
  await choisir('Unité', 'Jours');
  await pause(900);
  verifier((await dialogueTexte()).includes('Saisie sur'), 'Date d’un mois passé : le mois de la saisie est rappelé');
  await attendreBloc(contexte.bloc.nom);
  await cocherBloc(contexte.bloc.nom);
  await pause(300);
  await quantiteBloc(contexte.bloc.nom, '2');
  await remplir('Prix (FCFA / jour)', '1500');
  await pause(300);
  await cliquerBouton('Enregistrer', { exact: true });
  await attendreReseau();
  await pause(1200);
  const anciens = (await api('GET', `/travaux/?bloc_id=${contexte.bloc.id}&date_debut=${datePasse}&date_fin=${datePasse}`)).donnees;
  verifier(anciens.some((x) => x.activite === 'TRAITEMENT' && x.montant_total === 3000), 'Base : saisie enregistrée sur le mois passé', datePasse);
  verifier((await texteMain()).includes('TRAITEMENT'), 'Après la saisie, la liste montre le mois de la saisie');

  await aller('/bilan');
  await pause(1500);
  const texte = await texteMain();
  verifier(texte.includes('Total de tous les campements') && !texte.includes('Sous-total'), 'Tableau « tous les campements » : total sans sous-totaux');
  verifier(!texte.includes('Avance à la saisie'), 'Paiements du mois : plus de mention d’avance');
});

// ------------------------------------------------------------------ Dépenses
await etape('Dépenses : origine, création, modification, suppression', async () => {
  await aller('/depenses');
  const texte = await texteMain();
  verifier(texte.includes('Travaux des campements') && !/PCP-\d+/.test(texte) && !/Toutes les origines|Origine/.test(texte),
    'Dépenses : les travaux y figurent, plus de dépense de paiement (17 nov. 2026)');
  verifier(/Catégorie \/ période/.test(texte) || /période/i.test(texte), 'Dépenses : la période remplace l’origine');
  const lienTravail = await page.evaluate(() => [...document.querySelectorAll('main table a')].some((a) => a.getAttribute('href') === '/travaux'));
  verifier(lienTravail, 'Dépenses : la dépense d’un travail se gère depuis Travaux (lien)');
  await cliquerBouton('Nouvelle dépense', { dansDialogue: false });
  await remplir('Désignation', 'Carburant E2E');
  await choisir('Catégorie', 'a');
  await remplir('Prix (FCFA / unité)', '12000');
  await choisir('Campement', contexte.bloc.campement_nom);
  await cliquerBouton('Enregistrer', { exact: true });
  await attendreReseau();
  let d = (await api('GET', '/depenses/')).donnees.find((x) => x.designation === 'Carburant E2E');
  verifier(d && d.montant_total === 12000 && d.modifiable && d.campement_id === contexte.bloc.campement_id && !d.bloc_nom,
    'Dépense créée, rattachée au campement (pas de bloc)', d?.categorie);
  await actionLigne('Carburant E2E', 'Modifier');
  await remplir('Prix (FCFA / unité)', '15000');
  await cliquerBouton('Enregistrer', { exact: true });
  await attendreReseau();
  d = (await api('GET', '/depenses/')).donnees.find((x) => x.designation === 'Carburant E2E');
  verifier(d?.montant_total === 15000, 'Dépense modifiée (15 000)', d?.montant_total);
  await actionLigne('Carburant E2E', 'Supprimer');
  const confirmation = await dialogueTexte();
  verifier(confirmation.includes('Supprimer la dépense'), 'Suppression : confirmation demandée');
  await cliquerBouton('Supprimer', { exact: true });
  await attendreReseau();
  d = (await api('GET', '/depenses/')).donnees.find((x) => x.designation === 'Carburant E2E');
  verifier(!d, 'Dépense supprimée');
  // Une seule dépense pour tous les campements (27 nov. 2026), unité « personnes » (par personne)
  await cliquerBouton('Nouvelle dépense', { dansDialogue: false });
  await remplir('Désignation', 'Salaire équipe E2E');
  await remplir('Catégorie', 'Salaires');
  await remplir('Quantité', '4');
  await choisir('Unité', 'Personnes');
  await remplir('Prix (FCFA / personne)', '45000');
  await choisir('Campement', 'Tous les campements');
  await cliquerBouton('Enregistrer', { exact: true });
  await attendreReseau();
  const pourTous = (await api('GET', '/depenses/')).donnees.find((x) => x.designation === 'Salaire équipe E2E');
  verifier(pourTous && pourTous.campement_id === null && pourTous.campement_nom === 'Tous les campements' && pourTous.rubrique === 'PLANTATION'
    && pourTous.unite === 'personnes' && pourTous.montant_total === 180000,
    'Une seule dépense pour tous les campements (4 personnes × 45 000), rubrique Dépenses plantation', JSON.stringify([pourTous?.campement_nom, pourTous?.unite, pourTous?.montant_total]));
  await actionLigne('Salaire équipe E2E', 'Supprimer');
  await cliquerBouton('Supprimer', { exact: true });
  await attendreReseau();
  // Un seul bouton pour tout (27 nov. 2026) : plus de bouton « Ajouter une prévision » ; la catégorie de la rubrique Prévisions
  // règle la rubrique du formulaire, et la prévision peut valoir pour tous les campements
  const boutonsAjout = await page.evaluate(() => [...document.querySelectorAll('main button')].map((b) => b.textContent.trim()).filter((t) => /^(Nouvelle|Ajouter)/.test(t)));
  verifier(boutonsAjout.length === 1 && boutonsAjout[0] === 'Nouvelle dépense', 'Dépenses : un seul bouton d’ajout (dépense, prévision, salaire…)', boutonsAjout.join(' | '));
  await cliquerBouton('Nouvelle dépense', { dansDialogue: false });
  const ordre = await page.evaluate(() => [...[...document.querySelectorAll('[role=dialog]')].pop().querySelectorAll('legend')].map((l) => l.textContent.trim()));
  verifier(ordre.join('|') === '1 · Quoi|2 · Combien|3 · Où et quand', 'Formulaire en trois étapes dans l’ordre : quoi, combien, où et quand', ordre.join(' | '));
  verifier(await page.evaluate(() => ![...document.querySelectorAll('[role=dialog] button')].some((b) => /Prévision/.test(b.textContent)) && ![...document.querySelectorAll('[role=dialog] [role=radio]')].length),
    'Formulaire : aucun bouton « Prévision » (toutes les dépenses se gèrent ensemble)');
  await remplir('Désignation', 'Prévision E2E');
  await remplir('Catégorie', 'Carburant');
  await pause(300);
  verifier((await dialogueTexte()).includes('Rubrique du rapport : Prévisions'), 'Catégorie « Carburant » : la rubrique Prévisions est rappelée sous le champ');
  await remplir('Prix (FCFA / unité)', '30000');
  await choisir('Campement', 'Tous les campements');
  await cliquerBouton('Enregistrer', { exact: true });
  await attendreReseau();
  const p = (await api('GET', '/depenses/')).donnees.find((x) => x.designation === 'Prévision E2E');
  verifier(p && p.campement_id === null && p.campement_nom === 'Tous les campements' && p.rubrique === 'PREVISIONS',
    'Prévision enregistrée pour tous les campements (rubrique Prévisions)', JSON.stringify([p?.campement_nom, p?.rubrique]));
  verifier((await texteMain()).includes('Tous les campements'), 'Dépenses : la prévision affiche « Tous les campements »');
  const refus = await api('DELETE', `/depenses/${(await api('GET', '/depenses/')).donnees.find((x) => x.origine?.type === 'TRAVAIL').id}/`);
  verifier(refus.statut === 400, 'API : la dépense d’un travail ne se supprime pas directement (elle suit la saisie)', JSON.stringify(refus.donnees));
});

// ------------------------------------------------------------------ Blocs, achats, activités
await etape('Codes : aucun code (bloc, campement, plantation, achat) affiché à l’écran', async () => {
  const exemples = [];
  for (const chemin of ['/blocs/', '/campements/', '/plantations/', '/achats-particuliers/']) {
    const liste = (await api('GET', chemin)).donnees;
    exemples.push(...(Array.isArray(liste) ? liste : liste.results || []).map((x) => x.code || x.reference).filter(Boolean));
  }
  for (const chemin of ['/blocs', '/travaux', '/depenses', '/stock', '/particuliers', '/exploitation', '/plantations', '/campements', '/categories',
    '/types-travaux', `/blocs/${contexte.bloc.id}`, `/campements/${contexte.bloc.campement_id}`]) {
    await aller(chemin);
    await pause(900);
    const texte = await page.evaluate(() => document.querySelector('main')?.innerText || '');
    const vus = exemples.filter((c) => texte.includes(c));
    verifier(vus.length === 0, `${chemin} : aucun code affiché`, vus.slice(0, 3).join(', '));
  }
});

await etape('Blocs : nombre de plantes modifiable', async () => {
  await aller('/blocs');
  await actionLigne(contexte.bloc.nom, 'Modifier');
  await remplir('Nombre de plantes', '');
  await cliquerBouton('Enregistrer', { exact: true });
  verifier((await dialogueTexte()).includes('Le nombre de plantes est obligatoire'), 'Blocs : nombre de plantes obligatoire');
  // Refonte client : le nombre de plants est le plafond des saisies ; il ne descend pas sous ce qui est déjà saisi
  await remplir('Nombre de plantes', '1');
  await cliquerBouton('Enregistrer', { exact: true });
  await attendreReseau();
  verifier(/Minimum .* plants : déjà saisis sur ce bloc/.test(await dialogueTexte()), 'Blocs : impossible de descendre sous les plants déjà saisis');
  const nouveau = Number(contexte.bloc.nombre_plantes) + 1;
  await remplir('Nombre de plantes', String(nouveau));
  await cliquerBouton('Enregistrer', { exact: true });
  await attendreReseau();
  const b = (await api('GET', `/blocs/${contexte.bloc.id}/`)).donnees;
  verifier(b.nombre_plantes === nouveau, 'Base : nombre de plantes enregistré', b.nombre_plantes);
  const refus = await api('PATCH', `/blocs/${contexte.bloc.id}/`, { nombre_plantes: -5 });
  verifier(refus.statut === 400, 'API : nombre de plantes négatif refusé');
});

await etape('Achats particuliers : reçu, modification, suppression', async () => {
  await aller('/particuliers');
  await cliquerBouton('Nouvel achat', { dansDialogue: false });
  await choisir('Nom du vendeur', 'Vendeur E2E');
  await remplir('Produit acheté', 'Régimes E2E');
  await remplir('Poids / Quantité', '100');
  await remplir('Prix unitaire (FCFA)', '75');
  await choisir('Campement', contexte.bloc.campement_nom);
  await cliquerBouton('Enregistrer', { exact: true });
  await attendreReseau();
  verifier((await dialogueTexte()).includes('Achat enregistré'), 'Achat : confirmation affichée');
  // Aperçu du reçu (1er déc. 2026) : le PDF s'affiche dans une fenêtre avant d'être téléchargé
  await cliquerBouton('Aperçu', { exact: true });
  await page.waitForSelector('[data-testid=apercu-pdf]', { timeout: 15000 }).catch(() => null);
  verifier(await page.evaluate(() => !!document.querySelector('[data-testid=apercu-pdf]')), 'Achat : aperçu du reçu affiché avant téléchargement');
  await page.keyboard.press('Escape');
  await pause(500);
  verifier(!(await page.evaluate(() => !!document.querySelector('[data-testid=apercu-pdf]'))) && (await dialogueTexte()).includes('Achat enregistré'), 'Achat : l’aperçu se ferme, la confirmation reste');
  await cliquerBouton('Télécharger le reçu', {});
  const fichier = await attendreFichier('Recu_ACH');
  verifier(!!fichier, 'Achat : reçu PDF téléchargé', fichier || fichiersTelecharges().join(','));
  await cliquerBouton('Fermer', { exact: true });
  await actionLigne('Vendeur E2E', 'Modifier');
  await remplir('Poids / Quantité', '120');
  await cliquerBouton('Enregistrer', { exact: true });
  await attendreReseau();
  const achat = (await api('GET', '/achats-particuliers/')).donnees.find((a) => a.particulier_nom.includes('Vendeur E2E'));
  verifier(achat?.montant_total === 9000, 'Achat modifié (9 000) — dépense mise à jour', achat?.montant_total);
  await actionLigne('Vendeur E2E', 'Supprimer');
  await cliquerBouton('Supprimer', { exact: true });
  await attendreReseau();
  verifier(!(await api('GET', '/achats-particuliers/')).donnees.some((a) => a.particulier_nom.includes('Vendeur E2E')), 'Achat supprimé');
});

await etape('Activités : liste et modification', async () => {
  await aller('/types-travaux');
  const activites = (await api('GET', '/types-travaux/')).donnees.filter((a) => a.actif).map((a) => a.libelle);
  const attendues = ['OUVERTURES', 'RABATAGE', 'PLANTING', 'PIQUETAGE', 'PIQUETS', 'ABATTAGE', 'DECOUPAGE', 'TAPAGE', 'GREFFAGE', 'J.B.G',
    'PEPINIERE', 'TCEK', 'DEFRICHAGE', 'PONPAGE', 'PLANT TAILLE', 'ROUTE', 'TRAITEMENT', 'SAIGNEE', 'RAMASSAGE', 'TRACAGE', 'AUTRE'];
  verifier(attendues.every((a) => activites.includes(a)), 'Activités : les 21 activités métier sont actives', `${activites.length} actives`);
  await page.type('main input[type=text]', 'J.B.G');
  await pause(300);
  verifier((await texteMain()).includes('J.B.G'), 'Activités : recherche dans la liste');
  const doublon = await api('POST', '/types-travaux/', { libelle: 'ouvertures' });
  verifier(doublon.statut === 400, 'API : activité en double refusée (casse ignorée)', JSON.stringify(doublon.donnees).slice(0, 100));
});

// ------------------------------------------------------------------ 11 octobre 2026 : nouvelles règles
await etape('Prévisions retirées', async () => {
  await aller('/previsions');
  verifier(await page.evaluate(() => location.pathname) === '/dashboard', 'Prévisions : l’ancienne adresse renvoie au tableau de bord');
  verifier((await api('GET', '/previsions/')).statut === 404, 'Prévisions : plus d’API');
  await aller('/dashboard');
  verifier(!(await texteMain()).includes('Prévu et réalisé'), 'Tableau de bord : plus de graphique « Prévu et réalisé »');
  await aller('/rapports');
  verifier(await page.evaluate(() => location.pathname) === '/rapport-mois' && !(await texteMain()).includes('Budget prévu'), 'Rapports : centralisés, plus de feuille Prévisions');
  verifier((await api('GET', '/tableau-de-bord/')).donnees.previsionsData === undefined, 'API tableau de bord : plus de données de prévisions');
});

await etape('Travaux : fiche d’une saisie, annulation, rétablissement, suppression', async () => {
  const activiteId = (await api('GET', '/types-travaux/')).donnees.find((a) => a.libelle === 'AUTRE').id;
  const creation = await api('POST', '/travaux/', { type_travail_id: activiteId, activite_autre: 'Essai E2E annulation', bloc_id: contexte.bloc.id,
    date_travail: aujourdhui(), unite: 'ha', quantite: 1, prix_unitaire: 40000 });
  verifier(creation.statut === 201 && !('remuneration' in creation.donnees) && !('equipe_id' in creation.donnees),
    'Saisie créée par l’API, sans équipe ni rémunération', String(creation.statut));
  const saisie = creation.donnees;
  verifier((await api('POST', '/travaux/', { type_travail_id: activiteId, activite_autre: 'Futur', bloc_id: contexte.bloc.id,
    date_travail: dansJours(3), unite: 'ha', quantite: 1, prix_unitaire: 1 })).statut === 400, 'API : saisie dans le futur refusée');
  await aller('/travaux');
  const entetes = await page.evaluate(() => [...document.querySelectorAll('main table thead th')].map((th) => th.innerText.trim()));
  verifier(entetes.includes('Statut') && !entetes.some((e) => /équipe|responsable|paiement/i.test(e)), 'Travaux : plus de colonne équipe / responsable', entetes.join(' | '));
  await page.evaluate(() => [...document.querySelectorAll('table tbody tr')].find((x) => x.offsetParent && x.innerText.includes('Essai E2E annulation')).click());
  await pause(800);
  const fiche = await dialogueTexte();
  // Saisie créée par l'API simple : pas de paiement automatique → le texte renvoie au compte du campement
  verifier(fiche.includes('40 000 FCFA') && fiche.includes('compte du campement') && !fiche.includes('Paiement du campement') && !/Équipe|Rémunération/.test(fiche),
    'Fiche : quantité × prix = montant, plus de bouton « Paiement du campement »', fiche.slice(0, 160).replace(/\n/g, ' '));
  // Saisie payée (faite par le formulaire) : « payée à l'enregistrement »
  await page.keyboard.press('Escape'); await pause(400);
  await page.evaluate(() => [...document.querySelectorAll('table tbody tr')].find((x) => x.offsetParent && /Payée/.test(x.innerText)).click());
  await pause(800);
  const fichePayee = await dialogueTexte();
  verifier(fichePayee.includes("payée à l'enregistrement") && !fichePayee.includes('Paiement du campement'), 'Fiche d’une saisie payée : « payée à l’enregistrement »', fichePayee.slice(-140).replace(/\n/g, ' '));
  await page.keyboard.press('Escape'); await pause(400);
  await page.evaluate(() => [...document.querySelectorAll('table tbody tr')].find((x) => x.offsetParent && x.innerText.includes('Essai E2E annulation')).click());
  await pause(800);
  await ecran('10_fiche_travail');
  await page.evaluate(() => [...document.querySelectorAll('[role=dialog] button[aria-label="Plus d\'actions"]')].pop().click());
  await pause(300);
  await page.evaluate(() => [...document.querySelectorAll('[role=menu] [role=menuitem]')].find((x) => x.textContent.trim().startsWith('Annuler la saisie')).click());
  await pause(400);
  verifier((await dialogueTexte()).includes('ne compte plus dans le dû'), 'Annulation : confirmation claire');
  await cliquerBouton('Annuler la saisie', { exact: true });
  await attendreReseau();
  verifier((await api('GET', `/travaux/${saisie.id}/`)).donnees.statut === 'ANNULE', 'Base : saisie annulée');
  await aller('/travaux');
  await actionLigne('Essai E2E annulation', 'Rétablir la saisie');
  await attendreReseau();
  verifier((await api('GET', `/travaux/${saisie.id}/`)).donnees.statut === 'VALIDE', 'Saisie rétablie');
  await actionLigne('Essai E2E annulation', 'Supprimer');
  verifier((await dialogueTexte()).includes('irréversible'), 'Suppression : confirmation claire demandée');
  await cliquerBouton('Supprimer', { exact: true });
  await attendreReseau();
  verifier((await api('GET', `/travaux/${saisie.id}/`)).statut === 404, 'Base : saisie supprimée');
});

// ------------------------------------------------------------------ Annulations, suppressions, bilan
const creerTravailApi = async (corps = {}) => {
  const activiteId = (await api('GET', '/types-travaux/')).donnees.find((a) => a.libelle === 'OUVERTURES').id;
  const r = await api('POST', '/travaux/', { type_travail_id: activiteId, bloc_id: contexte.bloc.id, date_travail: aujourdhui(),
    unite: 'ha', quantite: 1, prix_unitaire: 10000, ...corps });
  if (r.statut !== 201) throw new Error(`création de saisie : ${r.statut} ${JSON.stringify(r.donnees)}`);
  return r.donnees;
};
const payerApi = async (montant) => {
  const r = await api('POST', '/paiements-campement/', { campement_id: contexte.bloc.campement_id, montant, type_paiement: 'ESPECES' });
  if (r.statut !== 201) throw new Error(`paiement : ${r.statut} ${JSON.stringify(r.donnees)}`);
  return r.donnees;
};

await etape('Stock : retirer un produit du stock et le remettre', async () => {
  const produit = (await api('POST', '/produits/', { nom: 'Produit E2E retrait', unite: 'kg', stock_minimum: 500, prix_unitaire: 200 })).donnees;
  verifier((await api('GET', '/tableau-de-bord/')).donnees.stockAlerts.some((a) => a.id === produit.id), 'Produit sous le seuil : présent dans les alertes');
  await aller('/stock');
  await actionLigne('Produit E2E retrait', 'Retirer du stock');
  await attendreReseau();
  await pause(700);
  verifier((await api('GET', `/produits/${produit.id}/`)).donnees.actif === false, 'Base : produit retiré du stock (conservé)');
  verifier(!(await api('GET', '/tableau-de-bord/')).donnees.stockAlerts.some((a) => a.id === produit.id), 'Produit retiré : plus d’alerte de stock ni de valeur comptée');
  const ligne = await page.evaluate(() => [...document.querySelectorAll('table tbody tr')].find((x) => x.offsetParent && x.innerText.includes('Produit E2E retrait'))?.innerText || '');
  verifier(ligne.includes('Retiré du stock'), 'Liste du stock : produit marqué « Retiré du stock »', ligne.replace(/\n/g, ' ').slice(0, 80));
  await actionLigne('Produit E2E retrait', 'Remettre en stock');
  await attendreReseau();
  await pause(700);
  verifier((await api('GET', `/produits/${produit.id}/`)).donnees.actif === true, 'Base : produit remis en stock');
  await api('DELETE', `/produits/${produit.id}/`);
});

await etape('Compte unique : plus de page Utilisateurs ; responsable de campement sans compte', async () => {
  await aller('/utilisateurs');
  await pause(600);
  verifier(await page.evaluate(() => location.pathname) === '/dashboard', 'L’adresse /utilisateurs renvoie au tableau de bord');
  const menu = await page.evaluate(() => ({ utilisateurs: !!document.querySelector('a[href="/utilisateurs"]'),
    administration: [...document.querySelectorAll('button')].some((b) => b.offsetParent && b.textContent.trim() === 'Administration') }));
  verifier(!menu.utilisateurs && menu.administration, 'Menu : plus d’entrée « Utilisateurs » (section Administration conservée pour le Journal)', JSON.stringify(menu));
  verifier((await api('GET', '/utilisateurs/')).statut === 404 && (await api('GET', '/roles/')).statut === 404, 'API : plus de gestion des comptes (404)');
  const moi = (await api('GET', '/auth/me/')).donnees;
  verifier(moi.role === 'big_boss', 'Compte principal : rôle interne inchangé (big_boss)', moi.role);
  const entete = await page.evaluate(() => document.querySelector('header')?.innerText || '');
  verifier(entete.includes('Superviseur') && !entete.includes('Super admin'), 'En-tête : le compte s’appelle « Superviseur »', entete.replace(/\s+/g, ' ').slice(0, 120));
  // Un responsable de campement est une personne (prénom, nom, téléphone), sans compte
  const creation = await api('POST', '/personnes/', { prenom: 'Awa', nom: 'Responsable E2E', telephone: '07 55 44 33 22' });
  verifier(creation.statut === 201 && creation.donnees.compte === null, 'Base : responsable créé sans compte', String(creation.statut));
  const personne = creation.donnees;
  const ancien = (await api('GET', `/campements/${contexte.bloc.campement_id}/`)).donnees.responsable_id;
  const confie = await api('PATCH', `/campements/${contexte.bloc.campement_id}/`, { responsable_id: personne.id });
  verifier(confie.statut === 200 && confie.donnees.responsable_id === personne.id, 'Campement confié : elle en est la responsable', String(confie.statut));
  const refus = await api('PATCH', `/personnes/${personne.id}/`, { actif: false });
  verifier(refus.statut === 400 && JSON.stringify(refus.donnees).includes('actif'), 'Désactivation refusée tant qu’elle gère un campement', JSON.stringify(refus.donnees).slice(0, 140));
  await api('PATCH', `/campements/${contexte.bloc.campement_id}/`, { responsable_id: ancien });
  verifier((await api('PATCH', `/personnes/${personne.id}/`, { actif: false })).statut === 200, 'Base : responsable désactivé après changement de responsable');
});

await etape('Dépenses : travaux comptés (statut selon les paiements) ; dépense d’achat supprimée avec confirmation', async () => {
  const travail = await creerTravailApi();
  const depenseDe = async () => (await api('GET', '/depenses/')).donnees.find((d) => d.origine?.type === 'TRAVAIL' && d.origine.id === travail.id);
  const d = await depenseDe();
  verifier(d && d.categorie === 'Travaux des campements' && d.montant_total === travail.montant_total && !d.modifiable,
    'Base : un travail crée sa dépense « Travaux des campements », non modifiable ici', JSON.stringify([d?.categorie, d?.statut, d?.montant_total]));
  const paiement = await payerApi(2500);
  verifier(!(await api('GET', '/depenses/')).donnees.some((x) => x.origine?.reference === paiement.numero), 'Base : un paiement de campement ne crée plus de dépense');
  await api('POST', `/paiements-campement/${paiement.id}/annuler/`, { motif: 'Essai E2E' });
  // Achat : la dépense disparaît avec l'achat
  const achat = await api('POST', '/achats-particuliers/', { particulier_nom: 'Vendeur E2E bis', designation: 'Régimes E2E bis', poids: 10, unite_poids: 'kg', prix_unitaire: 100,
    date_achat: aujourdhui(), campement_id: contexte.bloc.campement_id, montant_verse: 400 });
  verifier(achat.statut === 201 && achat.donnees.depense_id !== null, 'Achat créé pour l’essai avec une avance : sa dépense apparaît', String(achat.statut));
  const depenseAchat = (await api('GET', '/depenses/')).donnees.find((d) => d.origine?.reference === achat.donnees.reference);
  verifier(depenseAchat?.montant_total === 400 && depenseAchat?.statut === 'AVANCE', 'Dépense d’un achat : seule l’avance versée (400 sur 1 000) est comptée, statut Avance', JSON.stringify([depenseAchat?.montant_total, depenseAchat?.statut]));
  await api('POST', `/achats-particuliers/${achat.donnees.id}/payer/`, { montant: 600, type_paiement: 'ESPECES' });
  const soldee = (await api('GET', '/depenses/')).donnees.find((d) => d.origine?.reference === achat.donnees.reference);
  verifier(soldee?.montant_total === 1000 && soldee?.statut === 'PAYEE', 'Achat soldé : la dépense passe à 1 000 et au statut Payée', JSON.stringify([soldee?.montant_total, soldee?.statut]));
  const sansVersement = await api('POST', '/achats-particuliers/', { particulier_nom: 'Vendeur E2E ter', designation: 'Bois E2E', poids: 2, unite_poids: 'kg', prix_unitaire: 100, date_achat: aujourdhui(), campement_id: contexte.bloc.campement_id, montant_verse: 0 });
  verifier(sansVersement.donnees.depense_id === null, 'Achat sans versement : aucune dépense tant que rien n’est versé');
  await aller('/depenses');
  await actionLigne(achat.donnees.reference, 'Supprimer');
  verifier((await dialogueTexte()).includes('supprime aussi cet achat'), 'Dépense d’achat : confirmation « supprime aussi l’achat »');
  await cliquerBouton('Supprimer la dépense', { exact: true });
  await attendreReseau();
  verifier((await api('GET', `/achats-particuliers/${achat.donnees.id}/`)).statut === 404, 'Base : l’achat et sa dépense sont supprimés');
  // Dépense saisie directement : suppression avec confirmation (déjà couverte plus haut) ; réservée au Super admin
});

await etape('Stock tenu par campement (21 nov. 2026)', async () => {
  const campements = (await api('GET', '/campements/')).donnees.filter((c) => c.actif);
  const [a, b] = campements;
  const produit = (await api('POST', '/produits/', { nom: 'Produit E2E campements', unite: 'L', stock_minimum: 5, prix_unitaire: 100 })).donnees;
  const mvt = { produit_id: produit.id, date: aujourdhui(), motif: 'Essai E2E' };
  await api('POST', '/mouvements-stock/', { ...mvt, campement_id: a.id, type_mouvement: 'ENTREE', quantite: 40 });
  await api('POST', '/mouvements-stock/', { ...mvt, campement_id: b.id, type_mouvement: 'ENTREE', quantite: 3 });
  const refus = await api('POST', '/mouvements-stock/', { ...mvt, campement_id: b.id, type_mouvement: 'SORTIE', quantite: 4 });
  verifier(refus.statut === 400 && String(refus.donnees.quantite).includes(`Stock insuffisant à ${b.nom}`), 'Sortie bornée par le stock du campement', String(refus.donnees.quantite));
  await aller('/stock');
  await pause(900);
  let texte = await texteMain();
  verifier(texte.includes('par campement') && texte.includes(`${a.nom} : 40`) && texte.includes(`${b.nom} : 3`), 'Stock : détail par campement sous le total', '');
  verifier(texte.includes(`Produit E2E campements à ${b.nom}`), 'Alerte de stock : par campement (sous le seuil à B)');
  await choisirFiltre(['Campement'], b.nom);
  await pause(600);
  texte = await texteMain();
  const ligne = await page.evaluate(() => [...document.querySelectorAll('main table tbody tr')].map((x) => x.innerText).find((t) => t.includes('Produit E2E campements')) || '');
  verifier(/(^|\s)3 L(\s|$)/.test(ligne) && !ligne.includes('43'), 'Filtre campement : stock du campement seul', ligne.replace(/\s+/g, ' '));
  await cliquerBouton('Mouvement', { dansDialogue: false, exact: true });
  await pause(400);
  const champs = await page.evaluate(() => [...[...document.querySelectorAll('[role=dialog]')].pop().querySelectorAll('label')].map((l) => l.textContent.trim()));
  verifier(champs[0]?.startsWith('Campement') && champs[1]?.startsWith('Produit'), 'Mouvement : le campement d’abord, puis le produit', champs.slice(0, 3).join(' | '));
  await cliquerBouton('Annuler', { exact: true });
  await api('DELETE', `/produits/${produit.id}/`);
});

await etape('Stock : supprimer un mouvement et un produit (avec ses mouvements)', async () => {
  const produit = (await api('POST', '/produits/', { nom: 'Produit E2E suppression', unite: 'kg', stock_minimum: 5, prix_unitaire: 200 })).donnees;
  const mvt = { produit_id: produit.id, campement_id: contexte.bloc.campement_id, date: aujourdhui(), motif: 'Essai E2E' };
  const entree = (await api('POST', '/mouvements-stock/', { ...mvt, type_mouvement: 'ENTREE', quantite: 100 })).donnees;
  await api('POST', '/mouvements-stock/', { ...mvt, type_mouvement: 'SORTIE', quantite: 30 });
  await aller('/stock');
  await cliquerBouton('Mouvements', { dansDialogue: false });
  await pause(500);
  await actionLigne('Produit E2E suppression', 'Supprimer');
  const texte = await dialogueTexte();
  verifier(texte.includes(`Le stock à ${contexte.bloc.campement_nom} passera de 70 à 100`), 'Mouvement : la confirmation annonce le nouveau stock du campement', texte.slice(0, 160).replace(/\n/g, ' '));
  await ecran('14_confirmation_mouvement');
  await cliquerBouton('Supprimer', { exact: true });
  await attendreReseau();
  await pause(600);
  const restants = (await api('GET', `/mouvements-stock/?produit_id=${produit.id}`)).donnees;
  verifier(restants.length === 1 && restants[0].id === entree.id, 'Base : un mouvement a été supprimé, le stock est recalculé');
  await cliquerBouton('Produits', { dansDialogue: false });
  await pause(500);
  await actionLigne('Produit E2E suppression', 'Supprimer');
  const confirmationProduit = await dialogueTexte();
  verifier(confirmationProduit.includes('unique mouvement') && confirmationProduit.includes('irréversible'), 'Produit : la confirmation annonce la suppression de ses mouvements', confirmationProduit.slice(0, 140).replace(/\n/g, ' '));
  await cliquerBouton('Supprimer', { exact: true });
  await attendreReseau();
  verifier((await api('GET', `/produits/${produit.id}/`)).statut === 404 && (await api('GET', `/mouvements-stock/?produit_id=${produit.id}`)).donnees.length === 0,
    'Base : le produit est supprimé avec ses mouvements');
});

await etape('Bilan mensuel : dépenses par campement, rubrique, catégorie et nature', async () => {
  await aller('/bilan');
  const donnees = (await api('GET', '/tableau-de-bord/')).donnees;
  const texte = await texteMain();
  verifier(['Campement', 'Rubrique', 'Catégorie', 'Nature'].every((t) => texte.includes(t)) && texte.includes('Répartition des dépenses'), 'Bilan : les quatre regroupements sont proposés');
  const lire = (a) => (a || []).map((x) => x.label || x.name);
  for (const [onglet, cles, nom] of [['Campement', donnees.depensesParCampement.filter((c) => c.value > 0), 'campement'], ['Rubrique', donnees.depensesParRubrique, 'rubrique'],
    ['Catégorie', donnees.depensesParCategorie, 'catégorie'], ['Nature', donnees.depensesParActivite, 'nature']]) {
    await page.evaluate((o) => [...document.querySelectorAll('[role=tab]')].find((b) => b.textContent.trim() === o)?.click(), onglet);
    await pause(350);
    const t = await texteMain();
    const attendus = lire(cles).slice(0, 3);
    verifier(attendus.length > 0 && attendus.every((n) => t.includes(n)), `Bilan : répartition par ${nom} conforme à l’API`, attendus.join(' | '));
  }
  verifier(donnees.depensesParActivite.every((a) => ['Hors travaux', 'Travaux des campements'].includes(a.name)), 'Bilan : dépenses rangées en travaux des campements ou hors travaux');
  for (const [cles, nom] of [[donnees.depensesParRubrique, 'rubrique'], [donnees.depensesParCampement, 'campement']]) {
    const total = cles.reduce((t, b) => t + b.value, 0);
    verifier(Math.abs(total - donnees.kpis.totalDepenses) < 1, `Bilan : la répartition par ${nom} totalise les dépenses du mois`, `${total} / ${donnees.kpis.totalDepenses}`);
  }
  verifier(!('depensesParBloc' in donnees), 'Bilan : plus de répartition par bloc (tout se rattache au campement)');
  await ecran('15_bilan_repartition');
});

await etape('Tri : le plus récent d’abord (API et écran)', async () => {
  const categorie = (await api('GET', '/categories-depenses/')).donnees.find((c) => !c.systeme && c.actif);
  const premiere = (await api('POST', '/depenses/', { designation: 'Tri E2E A (date récente)', categorie_id: categorie.id, campement_id: contexte.bloc.campement_id, date: aujourdhui(), montant_total: 1000 })).donnees;
  const seconde = (await api('POST', '/depenses/', { designation: 'Tri E2E B (date ancienne, saisie après)', categorie_id: categorie.id, campement_id: contexte.bloc.campement_id, date: '2025-01-15', montant_total: 2000 })).donnees;
  const liste = (await api('GET', '/depenses/')).donnees;
  verifier(liste[0].id === seconde.id && liste[1].id === premiere.id, 'Dépenses : la dernière saisie est en tête, même avec une date d’opération plus ancienne', `${liste[0].designation}`);
  await aller('/depenses');
  const premiereLigne = await page.evaluate(() => [...document.querySelectorAll('main table tbody tr')].find((x) => x.offsetParent)?.innerText || '');
  // Par défaut, seul le mois en cours est affiché (19 nov. 2026) : B (janvier 2025) n'apparaît pas, A est en tête
  verifier(premiereLigne.includes('Tri E2E A') && !(await texteMain()).includes('Tri E2E B'),
    'Dépenses : mois en cours par défaut, la plus récemment créée en tête', premiereLigne.slice(0, 60).replace(/\n/g, ' '));
  await choisirFiltre(['Période', 'Mois en cours'], 'Toutes les périodes');
  await attendreReseau();
  await pause(600);
  const premiereToutes = await page.evaluate(() => [...document.querySelectorAll('main table tbody tr')].find((x) => x.offsetParent)?.innerText || '');
  verifier(premiereToutes.includes('Tri E2E B'), 'Dépenses : « Toutes les périodes » → la dernière saisie est en tête', premiereToutes.slice(0, 60).replace(/\n/g, ' '));
  const non_tries = [];
  for (const ressource of ['plantations', 'campements', 'blocs', 'travaux', 'depenses', 'paiements-campement', 'produits',
    'mouvements-stock', 'achats-particuliers', 'particuliers', 'categories-depenses']) {
    const ids = ((await api('GET', `/${ressource}/`)).donnees || []).map((x) => x.id);
    if (!ids.every((v, i) => i === 0 || ids[i - 1] > v)) non_tries.push(ressource);
  }
  verifier(non_tries.length === 0, 'API : toutes les listes sont triées du plus récent au plus ancien', non_tries.join(', ') || '11 listes');
  const activites = (await api('GET', '/types-travaux/')).donnees.map((a) => a.libelle);
  verifier(activites[0] === 'OUVERTURES' && activites[activites.length - 1] === 'AUTRE', 'Activités : l’ordre métier fixé est conservé (exception documentée)');
  for (const d of [premiere, seconde]) await api('DELETE', `/depenses/${d.id}/`);
});

await etape('Dépenses : filtre de période (écran et API)', async () => {
  await aller('/depenses');
  // Attend (jusqu'à 8 s) que les indicateurs affichent le total attendu, puis répond
  const kpiContient = async (texte) => {
    await page.waitForFunction((t) => (document.querySelector('main .grid, main .card')?.innerText || '').replace(/[\u202f\u00a0\s]+/g, ' ').includes(t),
      { timeout: 8000 }, texte).catch(() => undefined);
    return espaces(await page.evaluate(() => document.querySelector('main .grid, main .card')?.innerText || '')).replace(/\s+/g, ' ').includes(texte);
  };
  const sommeApi = async (params) => (await api('GET', `/depenses/${params}`)).donnees.reduce((t, d) => t + d.montant_total, 0);
  const formate = (n) => espaces(new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 0 }).format(n));
  const totalTout = await sommeApi('');
  const d = new Date();
  const debutMois = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-01`;
  const finMois = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(new Date(d.getFullYear(), d.getMonth() + 1, 0).getDate()).padStart(2, '0')}`;
  const totalCourant = await sommeApi(`?date_debut=${debutMois}&date_fin=${finMois}`);
  verifier(await kpiContient(formate(totalCourant)), 'Dépenses : à l’ouverture, total du mois en cours seulement (API)', formate(totalCourant));
  await choisirFiltre(['Période', 'Mois en cours'], 'Toutes les périodes');
  verifier(await kpiContient(formate(totalTout)), 'Dépenses : « Toutes les périodes » → total de toutes les dépenses', formate(totalTout));
  await choisirFiltre(['Période', 'Mois précédent'], 'Mois précédent');
  const dp = new Date(d.getFullYear(), d.getMonth() - 1, 1);
  const debutPrec = `${dp.getFullYear()}-${String(dp.getMonth() + 1).padStart(2, '0')}-01`;
  const finPrec = `${dp.getFullYear()}-${String(dp.getMonth() + 1).padStart(2, '0')}-${String(new Date(dp.getFullYear(), dp.getMonth() + 1, 0).getDate()).padStart(2, '0')}`;
  const totalPrec = await sommeApi(`?date_debut=${debutPrec}&date_fin=${finPrec}`);
  verifier(await kpiContient(formate(totalPrec)), 'Dépenses : « Mois précédent » → total du mois précédent (API)', formate(totalPrec));
  await choisirFiltre(['Période', 'Mois précédent'], 'Période personnalisée');
  await regler('input[aria-label="Date de début"]', '2025-09-01');
  await regler('input[aria-label="Date de fin"]', '2025-09-30');
  await pause(1200);
  await attendreReseau();
  const totalSept = await sommeApi('?date_debut=2025-09-01&date_fin=2025-09-30');
  verifier(await kpiContient(formate(totalSept)) && totalSept > 0 && totalSept < totalTout, 'Dépenses : période personnalisée → total conforme à l’API', `${formate(totalSept)} sur ${formate(totalTout)}`);
  await ecran('11_depenses_periode');
  // Combiné à la recherche et aux autres filtres : tout est cohérent
  const lignesPeriode = await page.evaluate(() => [...document.querySelectorAll('main table tbody tr')].filter((x) => x.offsetParent).length);
  const dansPeriode = (await api('GET', '/depenses/?date_debut=2025-09-01&date_fin=2025-09-30')).donnees.length;
  verifier(lignesPeriode === Math.min(dansPeriode, 10), 'Dépenses : les lignes affichées correspondent à la période (page de 10)', `${lignesPeriode} / ${dansPeriode}`);
  await page.type('main input[aria-label="Rechercher une dépense..."]', 'Paiement');
  await pause(900);
  await attendreReseau();
  const lignesRecherche = await page.evaluate(() => [...document.querySelectorAll('main table tbody tr')].filter((x) => x.offsetParent).map((x) => x.innerText));
  verifier(lignesRecherche.length > 0 && lignesRecherche.every((t) => /Paiement/.test(t)), 'Dépenses : la recherche se combine à la période', String(lignesRecherche.length));
  await page.evaluate(() => { const c = document.querySelector('main input[aria-label="Rechercher une dépense..."]'); Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(c, ''); c.dispatchEvent(new Event('input', { bubbles: true })); });
  // Dates incohérentes : message, aucune requête invalide
  await regler('input[aria-label="Date de début"]', '2025-10-31');
  await regler('input[aria-label="Date de fin"]', '2025-10-01');
  await pause(500);
  verifier((await texteMain()).includes('La date de fin doit être postérieure'), 'Dépenses : dates incohérentes signalées');
  // Réinitialiser
  await cliquerBouton('Réinitialiser', { dansDialogue: false });
  await attendreReseau();
  verifier(await kpiContient(formate(totalCourant)), 'Dépenses : « Réinitialiser » revient au mois en cours', formate(totalCourant));
});

// ------------------------------------------------------------------ Mobile et thème sombre
await etape('Accessibilité : le focus clavier reste dans la fenêtre ouverte', async () => {
  await connexion('admin@allakro.com', MDP_DEMO);
  await aller('/depenses');
  await page.evaluate(() => [...document.querySelectorAll('main button')].find((b) => b.textContent.includes('Nouvelle dépense')).focus());
  await cliquerBouton('Nouvelle dépense', { dansDialogue: false });
  await pause(300);
  let sorti = 0;
  for (let i = 0; i < 30; i++) {
    await page.keyboard.press('Tab');
    if (!(await page.evaluate(() => !!document.activeElement?.closest('[role=dialog]')))) sorti += 1;
  }
  verifier(sorti === 0, 'Fenêtre modale : 30 Tab de suite, le focus ne sort jamais de la fenêtre', String(sorti));
  await page.keyboard.down('Shift');
  let sortiArriere = 0;
  for (let i = 0; i < 30; i++) {
    await page.keyboard.press('Tab');
    if (!(await page.evaluate(() => !!document.activeElement?.closest('[role=dialog]')))) sortiArriere += 1;
  }
  await page.keyboard.up('Shift');
  verifier(sortiArriere === 0, 'Fenêtre modale : 30 Maj+Tab de suite, le focus ne sort jamais de la fenêtre', String(sortiArriere));
  await page.keyboard.press('Escape');
  await pause(400);
  verifier(await page.evaluate(() => document.activeElement?.textContent?.includes('Nouvelle dépense')), 'Fenêtre fermée : le focus revient au bouton qui l’avait ouverte');
});

await etape('Affichage mobile', async () => {
  await page.setViewport({ width: 390, height: 844, isMobile: true, hasTouch: true });
  await aller('/bilan');
  await pause(1200);
  const debord = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  verifier(debord <= 1, 'Mobile : pas de débordement horizontal (Bilan mensuel)', `${debord}px`);
  await ecran('10_mobile_bilan', true);
  await aller('/travaux');
  await cliquerBouton('Nouvelle saisie', { dansDialogue: false });
  await ecran('11_mobile_travail_formulaire');
  await cliquerBouton('Annuler', { exact: true });
  await page.click('button[aria-label="Ouvrir le menu"]');
  await pause(500);
  await ecran('12_mobile_menu');
  await page.setViewport({ width: 1440, height: 900 });
});

await etape('Thème sombre', async () => {
  await aller('/parametres');
  await cliquerBouton('Sombre', { exact: true, dansDialogue: false });
  await pause(300);
  await aller('/bilan');
  await pause(1200);
  const theme = await page.evaluate(() => document.documentElement.dataset.theme);
  verifier(theme === 'dark', 'Thème sombre appliqué', theme);
  await ecran('13_bilan_sombre');
  await aller('/parametres');
  await cliquerBouton('Clair', { exact: true, dansDialogue: false });
  await pause(300);
});

await etape('Travaux : affichage du tableau', async () => {
  await aller('/travaux');
  const debord = await debordementTableaux();
  verifier(debord.every((x) => x <= 1), 'Travaux : tableau sans débordement à 1440 px', debord.join(','));
  await ecran('14_travaux');
});

// ================================================================== Compte unique : sécurité de la session
await etape('Compte unique : ancien compte de responsable refusé ; sécurité de la session', async () => {
  await api('POST', '/auth/logout/');
  // L'ancien compte de responsable de la démonstration n'existe plus : seul le Superviseur se connecte
  const ancien = await api('POST', '/auth/login/', { username: 'k.jean@allakro.com', password: 'Superviseur@2025' });
  verifier(ancien.statut === 401, 'Ancien compte de responsable : connexion refusée', String(ancien.statut));
  await connexion('admin@allakro.com', MDP_DEMO);
  const moi = (await api('GET', '/auth/me/')).donnees;
  // Sécurité du navigateur : le jeton de session n'est pas lisible par les scripts de la page
  const lisibles = await page.evaluate(() => document.cookie);
  verifier(!/allakro_access|allakro_refresh/.test(lisibles), 'Cookies de session httpOnly : invisibles pour JavaScript', lisibles.replace(/csrftoken=[^;]*/, 'csrftoken=…'));
  // CSRF : une requête qui modifie des données sans le jeton est refusée
  const sansJeton = await api('POST', '/depenses/', { designation: 'x' }, { sansCsrf: true });
  verifier(sansJeton.statut === 403 && sansJeton.donnees?.code === 'csrf', 'CSRF : requête sans jeton refusée (403)', JSON.stringify(sansJeton.donnees));
  // En-têtes de sécurité de l'API
  const entetes = await page.evaluate(async () => {
    const r = await fetch('/api/v1/auth/me/', { credentials: 'include' });
    return ['content-security-policy', 'x-content-type-options', 'x-frame-options', 'referrer-policy'].map((n) => r.headers.get(n));
  });
  verifier(entetes.every(Boolean) && entetes[0].includes("default-src 'none'"), 'En-têtes de sécurité présents sur l’API (CSP, nosniff, anti-cadre, referrer)', entetes.join(' | ').slice(0, 120));
  // Déconnexion : le jeton est révoqué, la session ne revient pas
  await api('POST', '/auth/logout/');
  verifier((await api('GET', '/auth/me/')).statut === 401, 'Après déconnexion, la session est refusée (401)');
  verifier(moi.role === 'big_boss', 'Compte Superviseur confirmé avant déconnexion');
});

// ================================================================== Limitation des tentatives de connexion
await etape('Anti brute force', async () => {
  await api('POST', '/auth/logout/');
  const statuts = [];
  for (let i = 0; i < 7; i++) {
    const r = await api('POST', '/auth/login/', { username: 'inconnu.e2e@allakro.com', password: 'mauvais-mot-de-passe' });
    statuts.push(r.statut);
  }
  verifier(statuts.includes(429), 'Connexion : blocage après plusieurs échecs (429)', statuts.join(','));
});

verifier(erreursServeur.length === 0, 'Aucune erreur serveur (5xx)', erreursServeur.join(' | '));
verifier(erreursJs.length === 0, 'Aucune erreur JavaScript dans la page', erreursJs.slice(0, 5).join(' | '));
await page.close();
await navigateur.disconnect();
const echecs = resultats.filter((r) => r[0] !== 'OK');
console.log(`\n${resultats.length - echecs.length} vérifications réussies, ${echecs.length} échec(s)`);
for (const e of echecs) console.log(' -', e[1], ':', e[2]);
