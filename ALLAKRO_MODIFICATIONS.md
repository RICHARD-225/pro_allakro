# ALLAKRO — Modifications du 11 octobre 2026

> Corrections fonctionnelles et règles de gestion demandées le 11 octobre 2026 : modules Prévisions, travaux, rémunérations, paiements et reçus, tri des listes, périodes.
> Ce document décrit ce qui a changé, où, comment cela a été vérifié, ce qui reste ouvert et les règles à confirmer.
> Le document de référence général reste `ALLAKRO_DOC.md` (mis à jour le même jour).

- **Priorité suivie :** cohérence financière, simplicité d'utilisation, conservation de l'historique.
- **Migrations :** aucune pour la première série ; **une seule pour la seconde** (`finances.0007_paiement_annulation`, trois colonnes ajoutées sur les paiements, voir partie 3). **Aucune donnée existante n'a été supprimée ni modifiée** dans `allakro_db` : tous les essais ont eu lieu sur une base de démonstration séparée.
- **Deux séries le même jour :** parties 1 à 7 = première série ; **partie 8 = seconde série** (reçu redessiné, listes encadrées, annulation des paiements, suppressions, Excel rattaché au lieu, bilan par campement / bloc / catégorie / activité).

---

## 1. Fonctionnalités modifiées

### 1.1 Module Prévisions retiré

- Retiré : l'entrée du menu, la page, la route (l'ancienne adresse `/previsions` renvoie au tableau de bord), le service et l'API (`/previsions/` répond 404), le graphique « Prévu et réalisé » du tableau de bord (les deux graphiques restants, « Travaux par activité » et « Alertes stock », se partagent la ligne), la feuille « Prévisions » et les indicateurs de budget du rapport Excel (11 feuilles au lieu de 12, ou 10 sans le journal), les données de démonstration.
- **Conservé :** le modèle `Prevision` et la table `prevision` avec leurs données (votre base contient **8 prévisions**). Aucune migration, aucune suppression : la table n'est simplement plus exposée. Voir la question Q6.
- Conséquence à connaître : tant que ces 8 lignes existent, elles référencent un campement, un bloc ou une catégorie ; supprimer l'un d'eux est refusé avec le message « utilisé par d'autres enregistrements ». On désactive plutôt (règle déjà en place).

### 1.2 Une rémunération par travail, automatiquement

- **Déjà en place et vérifié :** à l'enregistrement d'un travail (avec au moins une personne), sa rémunération est créée dans Salaires : montant du travail (quantité × prix unitaire), au nom du chef d'équipe ou de la personne seule, même bloc, mêmes dates. Elle suit le travail à chaque modification. **Jamais de doublon** : une contrainte PostgreSQL (une rémunération par travail) l'interdit, et le test enregistre le même travail plusieurs fois.
- **Le travail n'a que son statut opérationnel** (À venir, En cours, Terminé, Annulé). L'API du travail n'expose plus que `remuneration: {id, montant_du}` ; le statut de paiement, le payé et le reste ont disparu de la liste et de la fiche des travaux. La colonne « Statut / paiement » devient « Statut ». Le suivi de la rémunération se fait dans Salaires ; la fiche du travail propose un bouton « Rémunération » qui y renvoie.
- **Annulation d'un travail :** sa rémunération passe en « Annulé » : elle n'est plus payable (l'API refuse un paiement), n'est plus proposée dans « Nouveau paiement », sort des totaux, mais **reste consultable** avec son historique. Le journal garde une ligne « Rémunération … annulée avec le travail » (et « rétablie » si le travail est rétabli).
- **Travaux anciens sans rémunération :** voir la partie 6 (14 travaux de votre base, décision demandée). Une commande fournie les traite sans risque : `manage.py generer_remunerations` (simulation par défaut) puis `--appliquer`.

### 1.3 Annuler ou supprimer un travail

- Depuis la liste **et** depuis la fiche (menu « ⋯ ») : consulter, modifier, annuler / rétablir, supprimer (Big Boss).
- **Annulation :** confirmation claire (« sa rémunération n'est plus payable… »), refusée si le travail est terminé ou a déjà des paiements.
- **Suppression :** confirmation claire et irréversible ; **refusée dès qu'un paiement (avance comprise) est rattaché** (le bouton est grisé avec l'explication, l'API répond 400) : on annule alors le travail. Sans paiement, la rémunération (jamais payée) disparaît avec le travail, et la suppression est tracée au journal. L'API indique `peut_supprimer` et `peut_annuler`.
- Les mouvements de stock ne sont pas rattachés aux travaux dans le modèle actuel : rien à protéger de ce côté.
- Les messages de réussite et d'erreur du serveur s'affichent tels quels.

### 1.4 Paiements

- **Nouveau paiement :** la fenêtre affiche directement la liste des rémunérations à payer (solde positif, hors annulées) avec la personne, la période, le montant de la rémunération, le déjà payé, le reste et un bouton **Payer**. Une recherche retrouve une personne (ou un membre d'équipe), une activité, un bloc, une période. Le bouton ouvre le paiement pré-rempli (bénéficiaire, montant = reste) ; **paiement partiel possible**, jamais au-delà du reste (contrôle dans l'interface et dans l'API, avec verrou en base).
- **Référence et observation (facultatives)** : saisies dans « Plus d'options », **enregistrées par le serveur dans `paiement_salaire`** (colonnes `reference`, `observation`), renvoyées par l'API, affichées dans la fiche de la rémunération, l'aperçu du reçu, le reçu PDF, et modifiables ensuite.
- **Reçu :** après chaque paiement, deux actions distinctes : **Aperçu du reçu** et **Imprimer le reçu** (plus le fichier PDF). Le reçu comporte : ALLAKRO, n° de reçu, bénéficiaire (nom et matricule), période concernée, activité et bloc, montant payé, date, mode, référence, observation, situation après paiement (montant de la rémunération, total payé, **reste à payer** ou « rémunération soldée »), signatures.
- **Impression :** l'aperçu et l'impression utilisent **le même composant et la même feuille de style** : l'aperçu est exactement ce qui sort sur papier. À l'impression, seul le reçu est imprimé (une page A4 portrait, sans menu, bouton ni fenêtre), quel que soit le thème de l'application. Vérifié en générant le PDF d'impression du navigateur (une page).
- Le reçu décrit la situation **juste après le paiement concerné** (un reçu ancien reste exact même si d'autres paiements suivent).
- **Groupement :** l'ancienne sélection de plusieurs rémunérations payées ensemble n'est plus proposée dans l'interface (remplacée par la liste avec « Payer »). L'API `paiements-salaire/lot/` existe toujours. Voir Q5.
- Dans l'onglet « Paiements effectués », un clic sur une ligne ouvre l'aperçu du reçu (qui sert de fiche du paiement, avec « Modifier le paiement »).

### 1.5 Rémunérations non modifiables

- Plus de bouton « Modifier » (liste, fiche), plus de formulaire de modification ; **l'API refuse PUT et PATCH (405)**. La saisie « Nouvelle rémunération » (hors travail) est conservée mais ne se corrige plus : on l'annule (si elle n'a aucun paiement) puis on la ressaisit.
- Une rémunération de travail se corrige **en modifiant le travail** (quantité, prix, personnes) : son montant suit, sans jamais descendre sous ce qui est déjà payé.
- Conséquence : la **ponction** d'une rémunération de travail n'est plus modifiable (elle valait 0). Voir Q4.

### 1.6 Listes triées par création

- Toutes les listes de l'API sont triées par **date de création décroissante, puis identifiant décroissant** (tri stable), côté serveur (`BaseViewSet.ordre_defaut`) : plantations, campements, blocs, personnes, équipes, travaux, dépenses, rémunérations, utilisateurs. Un élément saisi après un autre apparaît avant, même si sa date d'opération est plus ancienne.
- **Modèles sans date de création** (paiements, achats, vendeurs, produits, mouvements de stock, catégories, fonctions) : tri par **identifiant décroissant**, qui reflète exactement l'ordre de saisie (aucune date inventée, aucune migration). Voir Q7.
- **Exception documentée :** la liste des **Activités** garde l'ordre métier fixé (OUVERTURES … AUTRE).
- L'interface n'applique aucun tri par défaut : elle affiche l'ordre du serveur (le tri par colonne reste possible).
- **Listes plus aérées :** lignes plus hautes, marges latérales, en-têtes sur fond doux, cartes de téléphone plus espacées, barre d'outils et pied de tableau plus respirants.

### 1.7 Dépenses par période

- Nouveau filtre **Période** (composant `FiltrePeriode`) : « Période en cours » (mois civil), « Mois précédent », « Période personnalisée » (date de début et date de fin), « Toutes les périodes », et **Réinitialiser**.
- Il est **appliqué par l'API** (`date_debut` et `date_fin`, bornes incluses, sur la **date de la dépense** et non la date de saisie) : la liste est rechargée à chaque choix. Les indicateurs (total, payé, reste) se calculent sur les lignes reçues et rappellent la plage (« du 01 sept. 2025 au 30 sept. 2025 »). Il se combine à la recherche, à la catégorie, au statut et au bloc. Des dates incohérentes sont signalées sans requête.
- Le même filtre existe dans **Salaires** (rémunérations : date de début ; paiements : date de paiement) et fonctionne côté API pour toutes les ressources qui ont une date d'opération (travaux, achats, mouvements de stock…).

### 1.8 « Origine » remplacée par « Période »

- **Constat :** « Origine » n'était **pas une colonne enregistrée** : c'était une valeur calculée (saisie directe, achat, salaire pour les dépenses ; travail ou saisie manuelle pour les rémunérations). Aucune donnée, aucune migration.
- Dépenses : le filtre « Origine » disparaît (remplacé par le filtre Période) ; la colonne « Catégorie / origine » devient « Catégorie / période ». Le numéro du paiement ou de l'achat à la source reste lisible sous la désignation, et le lien « Paiement ↗ » / « Achat ↗ » demeure pour les dépenses automatiques.
- Salaires : le filtre « Origine » disparaît (remplacé par Période) ; la sous-ligne de la rémunération affiche « mois · bloc ».
- La période repose sur des dates (`date_debut`, `date_fin`), jamais sur un texte libre.

### 1.9 Divers

- Les notifications s'affichent en haut sur téléphone (elles masquaient les boutons des fenêtres).
- Version du cache hors ligne : `allakro-v5`.

---

## 2. Fichiers concernés

### Backend (`backend/apps/`)

| Fichier | Changement |
|---|---|
| `accounts/audit.py` | `BaseViewSet` : tri par défaut (`ordre_defaut`), filtres `date_debut` / `date_fin` |
| `accounts/views.py` | Tri des utilisateurs et du journal |
| `core/utils.py` | `parse_date_filtre` |
| `core/views.py` | Tri des plantations, campements, blocs, personnes, équipes |
| `exploitation/views.py` | Tri ; annulation, rétablissement et suppression tracées pour la rémunération ; activités : ordre métier conservé |
| `exploitation/serializers.py` | Le travail n'expose plus de statut de paiement ; `peut_supprimer` |
| `exploitation/management/commands/generer_remunerations.py` | Nouvelle commande (simulation par défaut) |
| `finances/views.py` | API Prévisions retirée ; rémunérations sans PUT / PATCH ; tri ; préchargement |
| `finances/serializers.py` | Prévisions retirées ; rémunération en création seule ; situation après paiement ; référence et observation dans la fiche |
| `finances/calculs.py` | `situation_au_paiement` ; calcul du réalisé des prévisions retiré |
| `finances/recus.py` | Observation et situation après paiement sur le reçu PDF |
| `finances/urls.py`, `finances/tableau_de_bord.py`, `finances/rapports/donnees.py`, `finances/rapports/classeur.py` | Prévisions retirées du tableau de bord et du rapport Excel |
| `finances/models.py` | Commentaire sur `Prevision` (table conservée) |
| `core/management/commands/seed_allakro.py` | Plus de prévisions de démonstration |
| `finances/tests.py`, `exploitation/tests.py` | Tests adaptés et nouveaux |

### Frontend (`frontend/src/`)

| Fichier | Changement |
|---|---|
| `pages/PrevisionsPage.jsx` | **Supprimée** |
| `routes/AppRoutes.jsx`, `components/layouts/Sidebar.jsx`, `services/index.js`, `hooks/useDashboardData.js`, `pages/RapportsPage.jsx`, `pages/DashboardPage.jsx` | Prévisions retirées |
| `pages/TravauxPage.jsx`, `components/TravailDetail.jsx` | Statut du travail seul, annulation et suppression depuis la fiche, lien vers la rémunération |
| `pages/SalairesPage.jsx` | Plus de modification, filtre Période côté serveur, aperçu et impression du reçu, liens `?voir=` et `?payer=` |
| `components/salaires/NouveauPaiementModal.jsx` | Liste des rémunérations à payer avec « Payer » |
| `components/salaires/RemunerationModal.jsx` | Création seule |
| `components/salaires/SalaireDetail.jsx` | Sans « Modifier », référence et observation, aperçu du reçu |
| `components/salaires/RecusModal.jsx` | « Aperçu du reçu », « Imprimer le reçu », « PDF » |
| `components/salaires/RecuPaiement.jsx`, `components/salaires/ApercuRecuModal.jsx` | **Nouveaux** : reçu (aperçu = impression) et sa fenêtre |
| `pages/DepensesPage.jsx` | Filtre Période côté serveur ; plus d'« Origine » |
| `components/ui/FiltrePeriode.jsx` | **Nouveau** : filtre de période réutilisable |
| `components/ui/DataTable.jsx`, `components/ui/index.js` | Listes plus aérées ; export |
| `contexts/ToastContext.jsx` | Notifications en haut sur téléphone |
| `index.css` | Styles du reçu et de l'impression |
| `public/sw.js` | Version du cache |

---

## 3. Migrations créées

**Première série : aucune.** **Seconde série : `finances/migrations/0007_paiement_annulation.py`** — ajoute à `paiement_salaire` trois colonnes (`annule` booléen défaut faux, `date_annulation`, `motif_annulation`) ; rien n'est supprimé ni modifié. Avant de l'appliquer : sauvegarde `pg_dump` de `allakro_db` (`C:\Users\HP\Desktop\alakro_sauvegardes\allakro_db_avant_annulation_paiements_20261011_0224.dump`), essai sur une copie restaurée, puis application à `allakro_db` (48 paiements, aucun annulé). `manage.py makemigrations --check --dry-run` : « No changes detected ». Les colonnes `reference` et `observation` des paiements existaient déjà ; « Origine » n'était pas une colonne ; la table `prevision` est conservée ; le tri utilise `date_creation` (déjà présente) ou l'identifiant.

---

## 4. Tests réalisés et résultats

| Vérification | Résultat |
|---|---|
| Tests automatisés du backend (`manage.py test apps --parallel 1`) | **64 tests sur 64 réussis** (51 avant, 13 ajoutés : tri par création, filtres de période, référence et observation, situation après paiement, annulation et suppression de travaux, rémunération non modifiable, commande de génération, retrait des prévisions) |
| `manage.py check` et `makemigrations --check` | Aucun problème, aucune migration |
| `npm run build` | Build réussi, aucune erreur |
| Test de bout en bout dans le navigateur (Edge sans fenêtre, vraie API, base de démonstration séparée) | **123 vérifications sur 123 réussies**, deux passages consécutifs sur une base rechargée ; aucune erreur serveur (5xx), aucune erreur JavaScript |
| Contrôle dans PostgreSQL (base de démonstration) | Le paiement `PAY-00017` de l'essai figure dans `paiement_salaire` avec `reference = REF-E2E-1` et `observation = Acompte E2E sur le chantier` ; aucun travail n'a plus d'une rémunération (requête de contrôle : 0) |
| Impression | PDF d'impression du navigateur (média « print ») : 1 page A4 ; seul `#zone-impression` reste visible ; fond vert et texte conservés |
| Captures relues | Pages et fenêtres à 1 440 px et 390 px, clair et sombre ; aucun tableau ne déborde à 1 440 px |

Scénarios de la demande (partie 10) :

1. Créer un travail → sa rémunération apparaît (une seule, au bon bénéficiaire, avec l'avance) : **fait**.
2. Pas de doublon (modifications répétées, nouvelle tentative de création manuelle) : **fait** (test et contrainte base).
3. Annuler un travail → rémunération annulée, non payable, hors totaux, historique et journal conservés ; rétablir → de nouveau à payer : **fait**.
4. Nouveau paiement et recherche : **fait**.
5. Paiement avec référence et observation (partiel, puis solde) : **fait**.
6. Présence dans PostgreSQL : **fait** (tableau ci-dessus).
7. Aperçu du reçu et contenu : **fait**.
8. Impression et mise en page : **fait** (PDF d'impression). *Non testé : l'envoi réel à une imprimante, impossible dans un navigateur sans fenêtre.*
9. Modification directe d'une rémunération indisponible : **fait** (interface et API 405).
10. Tri, filtres de période et totaux : **fait** (API et écran).
11. Autres fonctionnalités : **fait** (suite complète, test de bout en bout).
12. Tests disponibles et `npm run build` : **fait**.

Le script de bout en bout reste dans le dossier temporaire de la session (il n'est pas dans le projet, voir `ALLAKRO_DOC.md`, partie 4).

---

## 5. Problèmes restants

- **Impression réelle** non testée sur imprimante ; le rendu a été vérifié par le PDF d'impression du navigateur. Selon l'imprimante, activer « Graphiques d'arrière-plan » pour conserver le bandeau vert.
- **Menu « ⋯ » d'une ligne** : il se referme si la liste se recharge pendant qu'il est ouvert (les actions de ligne sont recréées à chaque affichage de la page). Sans gravité, déjà présent avant ces modifications.
- **Libellé « Période en cours »** : c'est le mois civil en cours (les périodes de l'application sont mensuelles).
- **Listes volumineuses** : recherche et pagination restent dans le navigateur ; seul le filtre de période est appliqué par l'API.
- Les dropdowns de choix (campement, bloc, personne) suivent l'ordre du serveur, donc « le plus récent d'abord » comme les listes.

---

## 6. Règles de gestion à clarifier

| # | Question | Situation actuelle |
|---|---|---|
| Q1 | **Règles de rémunération.** Faut-il des tarifs ou formules propres (par activité, par personne, par jour, parts d'équipe) ? | La table `regle_remuneration` existe mais **est vide et inutilisée**. Aucun tarif n'a été inventé : la rémunération d'un travail vaut son montant (quantité × prix unitaire), versée entièrement au chef ou au responsable. À confirmer ou à préciser. |
| Q2 | **Les 14 travaux sans rémunération** de votre base (migrés le 6 octobre : 11 ont un responsable, 3 n'en ont pas) : faut-il leur générer une rémunération ? | Non fait. Cela ajouterait environ 2,5 millions de FCFA « à payer » et peut faire double emploi avec les 31 rémunérations saisies à la main qui existent déjà. `generer_remunerations` (simulation) liste précisément ce qui serait créé ; les 3 travaux sans responsable demandent d'abord de désigner les personnes. |
| Q3 | **Saisie manuelle d'une rémunération** (hors travail) : la conserver ? | Conservée (création, annulation, suppression Big Boss), mais plus modifiable. Si « les rémunérations viennent uniquement des travaux », on peut aussi retirer cette saisie. |
| Q4 | **Ponction** (retenue sur la rémunération) | Plus modifiable pour une rémunération de travail (valeur 0 par défaut). Faut-il une règle de ponction (taux, motif) ou un mécanisme de correction dédié (ex. ajustement daté) ? |
| Q5 | **Paiement groupé** de plusieurs rémunérations | Retiré de l'interface (remplacé par la liste avec « Payer »). L'API est conservée. Faut-il un moyen de payer plusieurs lignes d'un coup ? |
| Q6 | **Table des prévisions** (8 lignes) | Conservée sans écran. À supprimer définitivement (migration) ou à garder en archive ? |
| Q7 | **Date de création** manquante sur paiements, achats, produits, mouvements de stock, catégories, fonctions | Tri par ordre de saisie (identifiant). Faut-il ajouter une vraie date de création (migration) ? Les lignes déjà saisies recevraient la date de la migration. |
| Q8 | **Activités** | Gardent l'ordre métier fixé (exception au « plus récent d'abord »). OK ? |
| Q9 | **Suppression d'un travail ayant une rémunération non payée** | Autorisée (Big Boss) : la rémunération disparaît avec lui, avec une trace au journal. Faut-il l'interdire dès qu'une rémunération existe et imposer l'annulation ? |

---

## 7. Commandes utiles

```powershell
cd C:\Users\HP\Desktop\alakro\backend
..\env\Scripts\python.exe manage.py generer_remunerations              # simulation : liste ce qui serait créé
..\env\Scripts\python.exe manage.py generer_remunerations --appliquer  # crée les rémunérations manquantes (une par travail)
```

Avant `--appliquer` sur `allakro_db` : sauvegarder la base (`pg_dump`) et trancher la question Q2.

---

## 8. Seconde série (11 octobre 2026, suite)

Demande : reçu « très beau » ; listes encadrées et arrondies ; annuler ou supprimer un travail, annuler un paiement, supprimer une dépense avec confirmation ; Excel rattaché au campement, au responsable et au bloc ; suppression d'un mouvement et d'un produit de stock ; bilan mensuel par campement, bloc, catégorie et activité.

### 8.1 Reçu redessiné

- Bandeau vert dégradé avec logo, titre et numéro en pastille ; **montant en gros avec le montant en lettres** (« Arrêté à la somme de : Douze mille francs CFA »), étiquette **Soldé / Acompte / Avance / Annulé** ; puces date, mode et référence.
- Cartes **Bénéficiaire** (initiales, nom, matricule, rôle d'équipe) et **Rémunération concernée** ; encadré **Situation après ce paiement** (rémunération, total payé, reste) avec **barre d'avancement** ; observation en citation ; signatures sur lignes pointillées ; pied de page.
- Même composant pour l'**aperçu** et l'**impression** (une page A4) ; adapté au téléphone (cartes empilées). Le reçu d'un paiement **annulé** porte un bandeau, un filigrane « ANNULÉ » et un montant barré.
- Le **reçu PDF** affiche lui aussi le montant en lettres, l'observation et la mention « paiement annulé ». La conversion en lettres existe côté interface (`montantEnLettres`) et côté serveur (`montant_en_lettres`), avec les règles du français (« quatre-vingts », « et un », « cents », « un million de francs »).

### 8.2 Listes encadrées

Chaque ligne de tableau est une **carte bordée aux coins arrondis**, séparée de la suivante, sur un fond crème, avec une **barre verte à gauche** qui s'intensifie au survol ; sur téléphone, mêmes cartes avec barre verte. Rien ne déborde à 1 440 px.

### 8.3 Annulations et suppressions (toujours avec confirmation)

| Élément | Annuler | Supprimer |
|---|---|---|
| **Paiement** | **Nouveau.** « Annuler le paiement » (liste « Paiements effectués », fiche de la rémunération, aperçu du reçu), pour les deux rôles. Le paiement **reste dans l'historique** (numéro, reçu marqué annulé, motif), sa **dépense est supprimée**, le **reste à payer remonte**. Il ne compte plus dans les totaux, le tableau de bord, le rapport. Non modifiable ensuite ; la rémunération peut être payée de nouveau. | Big Boss (déjà en place) |
| **Travail** | Possible **même s'il est terminé** (saisie par erreur). S'il a des paiements valides : refus avec la marche à suivre (annuler d'abord les paiements). | Big Boss, tant qu'**aucun paiement n'a existé** (même annulé : l'historique financier est conservé) |
| **Dépense** | — | **Dépense saisie** : Big Boss, confirmation. **Dépense automatique** : « Supprimer » agit sur sa source, après une confirmation qui l'explique : un paiement de salaire est **annulé** (historique conservé), un achat est **supprimé** avec ses règlements |
| **Mouvement de stock** | — | Big Boss. La confirmation annonce le nouveau stock (« passera de 70 à 100 kg ») et avertit s'il deviendrait négatif (le journal le signale ; à corriger par un ajustement) |
| **Produit** | — | Big Boss. Il part **avec tous ses mouvements** (la confirmation en annonce le nombre ; « désactiver » reste possible pour l'archiver) ; la suppression des mouvements est tracée au journal |

Les menus « ⋯ » ne se referment plus d'eux-mêmes quand la page se réaffiche (une notification qui disparaît, une liste qui se recharge).

### 8.4 Excel rattaché au campement, au responsable et au bloc

Les feuilles **Dépenses, Achats particuliers, Rémunérations, Paiements, Travaux, Mouvements de stock** ont maintenant les colonnes **Campement, Responsable du campement, Bloc** (la feuille **Exploitation** gagne « Responsable du campement »). Pour une rémunération ou un paiement sans bloc, le campement de la personne est utilisé. La feuille Dépenses gagne **Période** et **Activité**, et sa colonne « Origine » devient « Source » (saisie directe, achat, salaire). Le **Bilan financier** gagne « Dépenses par bloc » et « Dépenses par activité » ; « Dépenses par campement » indique le responsable. *Le « responsable » est celui renseigné sur le campement (page Campements).*

### 8.5 Bilan mensuel

Nouvelle carte **« Répartition des dépenses »** avec quatre regroupements : **Campement** (avec son responsable), **Bloc** (avec son campement), **Catégorie**, **Activité** — pour chacun : libellé, montant, part en % et barre, avec le total. L'**activité** d'une dépense est celle du travail dont elle paie le salaire ; toute autre dépense est « Hors travaux ». L'API du tableau de bord ajoute `depensesParBloc` et `depensesParActivite`.

### 8.6 Fichiers de la seconde série

- **Backend :** `finances/models.py`, `finances/migrations/0007_paiement_annulation.py`, `finances/paiements.py` (`annuler_paiement`), `finances/views.py` (action `annuler`), `finances/serializers.py`, `finances/calculs.py`, `finances/historique.py`, `finances/recus.py`, `finances/tableau_de_bord.py`, `finances/rapports/donnees.py`, `exploitation/views.py`, `exploitation/serializers.py`, `stock/views.py`, `stock/models.py`, `stock/serializers.py`, `core/utils.py` (`montant_en_lettres`), tests.
- **Frontend :** `components/salaires/RecuPaiement.jsx`, `ApercuRecuModal.jsx`, `SalaireDetail.jsx`, `pages/SalairesPage.jsx`, `pages/DepensesPage.jsx`, `pages/StockPage.jsx`, `pages/TravauxPage.jsx`, `components/TravailDetail.jsx`, `pages/BilanPage.jsx`, `components/ui/DataTable.jsx`, `components/ui/RepartitionDepenses.jsx` (nouveau), `utils/format.js` (`montantEnLettres`), `services/index.js`, `hooks/useDashboardData.js`, `index.css`.

### 8.7 Vérifications de la seconde série

- Tests du backend : **71 tests sur 71 réussis** (nouveaux : annulation d'un paiement et ses effets, droits, travail terminé annulable, protection de l'historique, suppression de produit et de mouvement, répartition du bilan, Excel rattaché, montant en lettres).
- Test de bout en bout dans le navigateur : **155 vérifications sur 155**, dont l'annulation d'un paiement par l'écran (confirmation, base, liste, reçu annulé), l'annulation d'un travail terminé, la suppression d'une dépense de salaire et d'achat, la suppression d'un mouvement et d'un produit, le bilan (4 regroupements comparés à l'API).
- Captures relues à 1 440 px et 390 px (reçu, annulé, listes, bilan, confirmations).
- *Non testé :* l'ouverture du fichier Excel dans Excel lui-même (contrôle du contenu par les tests et par lecture du classeur).

### 8.8 Questions ouvertes de la seconde série

| # | Question | Situation |
|---|---|---|
| Q10 | **Qui peut annuler un paiement ?** | Les deux rôles (comme l'annulation d'un travail) ; la suppression reste au Big Boss. À restreindre au Big Boss ? |
| Q11 | **Rétablir un paiement annulé** | Non prévu : on enregistre un nouveau paiement. Faut-il un « rétablir » ? |
| Q12 | **Suppression d'un mouvement rendant le stock négatif** | Permise après confirmation (demande de la suppression), journalisée. Faut-il l'interdire sauf confirmation renforcée ? |
| Q13 | **Responsable dans l'Excel** | C'est le responsable du campement. Voulez-vous aussi le responsable du travail (chef d'équipe) — déjà dans la feuille Travaux ? |
| Q14 | **Rapport Excel et paiements annulés** | Ils n'y figurent pas (seuls les paiements valides). Les ajouter avec un statut « Annulé » ? |

---

## 9. Troisième série (11 octobre 2026, fin de journée)

Demande : annuler un travail **quel que soit son statut** sans fausser les chiffres ; **base nettoyée** avec des données de test cohérentes (3 lignes par élément) et des chiffres vérifiés ; une donnée **annulée ne compte plus et n'est plus payable** (sauf réactivation) ; paiements annulés **absents de l'Excel** ; **retirer ou supprimer un produit** du stock ; **filigrane « PAYÉ »** sur le reçu ; statut d'une dépense saisie **automatique** (plus de champ) ; **avance → statut « Avance »**, puis « Payée » quand la rémunération est soldée ; uniquement **Avance / Payée** ; le Big Boss **crée un superviseur et le suit**.

### 9.1 Annuler un travail, toujours

- « Annuler le travail » est disponible **dans tous les cas** (à venir, en cours, terminé, payé). L'annulation est une **cascade atomique** : le travail passe à « Annulé », sa **rémunération** est annulée (non payable, hors totaux), ses **paiements valides sont annulés** avec le motif « Travail annulé » et **leurs dépenses disparaissent**. L'historique (paiements, reçus, journal) reste consultable.
- La confirmation l'annonce : « Ses N paiement(s) (montant) sont annulés avec lui… ». L'API du travail expose `nb_paiements` et `montant_paiements`.
- **« Rétablir »** remet en vigueur le travail, sa rémunération **et les paiements annulés avec lui** (motif « Travail annulé ») ; un paiement annulé à la main reste annulé.
- Un paiement annulé se **réactive** à la main : « Réactiver le paiement » (liste des paiements, fiche de la rémunération, aperçu du reçu ; API `POST paiements-salaire/<id>/reactiver/`). Il compte de nouveau, sa dépense est recréée ; refusé si la rémunération est annulée ou si le reste à payer ne suffit plus.
- La suppression d'un travail reste réservée au Big Boss et refusée dès qu'un paiement a existé (historique financier).

### 9.2 Statuts des dépenses : Avance / Payée (migration `finances.0008`)

| Dépense | Statut |
|---|---|
| Saisie à la main | **Payée**, toujours. Le champ « Statut » a disparu du formulaire ; l'API ignore un statut envoyé (champ en lecture seule). |
| Paiement de salaire ordinaire | **Payée** |
| **Avance** (paiement fait à la création du travail) | **Avance** tant que la rémunération n'est pas soldée, puis **Payée** automatiquement (et inversement si un paiement est annulé ou le montant du travail augmente) |
| Achat aux particuliers | La dépense ne porte que **le montant versé** au vendeur (l'avance, puis le cumul des règlements, mis à jour à chaque règlement) : **Avance** tant que l'achat n'est pas soldé, **Payée** ensuite. **Aucune dépense tant que rien n'a été versé.** Le règlement de l'achat reste « Non payé / Partiel / Payé » sur sa propre page. |

Plus de statuts « Non payée » / « Partiellement payée » pour les dépenses. La migration convertit les anciens statuts (non payée, partielle → Avance). Dépenses : indicateurs « Total / Payées / Avances à solder » ; tableau de bord : `depensesAvances` (l'ancien `depensesEnAttente` reste en alias) ; Excel : « Avances (à solder) ».

### 9.3 Cohérence des chiffres et base nettoyée

- Commande **`manage.py verifier_coherence`** : recalcule indépendamment les règles financières et les compare aux valeurs enregistrées et au tableau de bord de chaque mois (montant du travail = quantité × prix ; rémunération = montant du travail ; net = brut − ponction ; payé ≤ net ; un paiement valide ↔ une dépense de même montant, date et statut attendu ; un paiement annulé n'a pas de dépense ; achats ; stock = somme des mouvements et jamais négatif ; sommes du tableau de bord, répartitions = total). Elle échoue au moindre écart.
- Commande **`manage.py reinitialiser_base --confirmer`** : efface **toutes** les données métier (sauf les comptes et leur fiche) et recharge un jeu de **3 lignes par élément** passant par les serializers de l'API, puis lance `verifier_coherence` (voir `ALLAKRO_DOC.md` 3.14 pour le scénario).
- **Exécutée sur `allakro_db` le 11 octobre 2026 à la demande de l'utilisateur**, après sauvegarde `allakro_db_avant_remise_a_zero_*.dump` (dossier `alakro_sauvegardes`). Les deux comptes (admin Big Boss et Jean Kouassi superviseur) sont conservés avec leurs mots de passe. Contrôle : 87 vérifications, aucune incohérence ; chiffres de septembre et d'octobre recalculés à la main (dépenses 795 000 / 375 000, rémunérations dues 575 000 / 150 000, valeur du stock 3 560 000) : conformes.

### 9.4 Excel, stock, reçu

- **Excel :** les paiements annulés n'y figurent pas (déjà le cas, maintenant testé) ; les travaux annulés non plus.
- **Stock :** « **Retirer du stock** » / « **Remettre en stock** » (menu « ⋯ » du produit) archive le produit sans rien supprimer : il ne compte plus dans la valeur du stock, les alertes ni les saisies de mouvements. « Supprimer » (Big Boss) reste possible et supprime le produit avec ses mouvements.
- **Reçu :** filigrane **« PAYÉ »** (vert) quand le paiement solde la rémunération (écran, impression et PDF), « ANNULÉ » (rouge) pour un paiement annulé. Le reçu d'achat porte « PAYÉ » quand l'achat est soldé. Le PDF tient de nouveau sur une page.

### 9.5 Utilisateurs : créer un superviseur et le suivre

- **Création** : prénom, nom, campement / bloc d'affectation, téléphone (facultatif), e-mail, rôle (Superviseur par défaut), mot de passe. La **fiche du personnel est créée en même temps** (fonction « Superviseur »). On peut encore rattacher le compte à une personne déjà enregistrée.
- **Suivi** (clic sur la ligne ou « Suivre l'activité ») : dernière connexion, nombre de connexions, actions au total et sur 7 jours, actions par type, 30 dernières actions du journal ; boutons Modifier et Désactiver / Réactiver. API `GET utilisateurs/<id>/activite/` (Big Boss).

### 9.6 Fichiers de la troisième série

- **Backend :** `finances/models.py`, `finances/migrations/0008_statuts_depenses_avance_payee.py`, `finances/paiements.py` (`reactiver_paiement`, `actualiser_statuts_depenses`), `finances/views.py`, `finances/serializers.py`, `finances/recus.py`, `finances/tableau_de_bord.py`, `finances/rapports/donnees.py`, `achats/serializers.py`, `exploitation/views.py` (annulation en cascade, rétablissement), `exploitation/serializers.py`, `exploitation/services.py`, `accounts/serializers.py` + `views.py` (création de superviseur, `activite`), `core/management/commands/reinitialiser_base.py` et `verifier_coherence.py` (nouveaux), `seed_allakro.py`, tests.
- **Frontend :** `constants/index.js`, `pages/DepensesPage.jsx`, `ParticuliersPage.jsx`, `BilanPage.jsx`, `TravauxPage.jsx`, `StockPage.jsx`, `SalairesPage.jsx`, `UtilisateursPage.jsx` (réécrite), `components/TravailDetail.jsx`, `components/salaires/{RecuPaiement,ApercuRecuModal,SalaireDetail}.jsx`, `services/index.js`, `hooks/useDashboardData.js`, `index.css`.
- **Outils :** `outils_tests/e2e_complet.mjs` (étapes ajoutées), `outils_tests/captures_serie3.mjs` (nouveau).

### 9.7 Vérifications de la troisième série

- Tests du backend : **83 tests sur 83 réussis** (nouveaux : annulation en cascade d'un travail payé et rétablissement, paiement annulé à la main non réactivé, statut Payée forcé, avance → Payée → Avance, réactivation, Excel sans paiement annulé, produit retiré du stock, remise à zéro propre, détection d'un écart par le contrôle, création et suivi d'un superviseur). `makemigrations --check` : aucune migration manquante.
- Test de bout en bout : **181 vérifications sur 181** (dont l'annulation d'un travail payé par l'écran avec sa confirmation, le rétablissement, l'avance qui passe à Payée, la réactivation, le filigrane PAYÉ, le retrait du stock, la création d'un superviseur et sa fiche de suivi).
- `verifier_coherence` : réussi sur la base propre **et** sur le jeu de démonstration complet (278 contrôles).
- Captures relues à 1 440 px et 390 px (suivi, création, dépenses, stock, reçu) : aucun débordement horizontal.
- *Non testé :* ouverture de l'Excel dans Excel ; impression sur une imprimante réelle.

### 9.8 Questions ouvertes de la troisième série

| # | Question | Situation |
|---|---|---|
| Q15 | Statut et montant de la dépense d'un achat non soldé | **Tranché (11 oct. 2026) :** « Avance » et seul le montant versé apparaît, mis à jour à chaque règlement (9.2, migration `achats.0003`). |
| Q16 | Qui peut annuler / réactiver un paiement | **Tranché :** les deux rôles ; la suppression reste au Big Boss. |
| Q17 | « Rétablir » un travail réactive les paiements annulés avec lui | **Tranché :** oui. |
| Q18 | **Journal effacé** par la remise à zéro | Le journal des essais a été supprimé avec les données. |


---

## 10. Série « sécurité renforcée » (12 octobre 2026)

Demande : régler tous les problèmes de sécurité de l'audit et les améliorations citées — HTTPS, CSP, CSRF, injection SQL, XSS, contrôle d'accès — **sans annoncer comme fait ce qui ne l'est pas**. Chaque point ci-dessous est classé : **Fait et testé**, **Fourni, non déployé** (fichier prêt, à mettre en place sur le serveur) ou **Non fait**.

### 10.1 Sécurité (points S1 à S9 de l'audit)

| # | Point de l'audit | État | Ce qui a été fait / vérifié |
|---|---|---|---|
| S1 | Production : HTTPS, HSTS, cookies sécurisés, CSP, journaux | **Fait et testé** (réglages) · **Fourni, non déployé** (serveur) | `settings.py` : redirection HTTPS, HSTS 1 an, cookies `Secure`, `X-Frame-Options`, `Referrer-Policy`, COOP, `nosniff`, CSP de l'API, limites de taille, journaux en rotation. `check --deploy` : aucune alerte. `deploy/nginx.conf` (TLS, en-têtes, CSP de l'interface, limites), `.env.production.exemple`, service systemd, `DEPLOIEMENT.md`. **Aucun HTTPS n'est actif tant que l'application n'est pas installée derrière nginx avec un certificat.** |
| S2 | Jetons non révocables | **Fait et testé** | Déconnexion qui révoque, rotation du jeton de rafraîchissement, détection de réutilisation, version de session (mot de passe, rôle, état du compte), jeton d'accès de 15 min, cookie de rafraîchissement limité à `/api/v1/auth/`. 5 tests. |
| S3 | Adresse IP falsifiable (X-Forwarded-For) | **Fait et testé** | Lue seulement derrière `TRUSTED_PROXY_COUNT` mandataires de confiance ; nginx la réécrit. 2 tests. |
| S4 | Verrouillage du compte d'autrui | **Fait et testé** | Blocage par couple compte + IP (5), compte (30), IP (20) ; « Débloquer la connexion » pour le Big Boss (bouton + API). 2 tests. |
| S5 | Pas de CSRF explicite | **Fait et testé** | Middleware CSRF sur tout `/api/`, jeton + origine ; géré par l'interface. 2 tests + navigateur. |
| S6 | `/admin/` exposée | **Fait et testé** | Route et application retirées (404). |
| S7 | Aucune contrainte CHECK | **Fait et testé** | 15 contraintes PostgreSQL (migrations testées sur une copie de la vraie base puis appliquées) ; 1 test de rejet direct en base. |
| S8 | Compteurs de débit en mémoire | **Fait (configurable)** | `CACHE_BACKEND` = `locmem` (développement), `db` ou `redis` (production, plusieurs processus). Par défaut reste `locmem` : **à régler à la mise en production**. |
| S9 | Devinette des comptes par la durée de réponse | **Fait et testé** | Faux calcul de hachage pour un identifiant inconnu ; message identique (test). |
| — | Contrôle d'accès par campement (droits des superviseurs) | **Fait et testé** | Voir 10.2. |
| — | Injection SQL | **Contrôlé et testé** | Aucune requête brute dans le code ; paramètres d'URL malveillants refusés (400) ou inertes ; tables intactes. |
| — | XSS | **Contrôlé, testé et renforcé** | Aucun `innerHTML` ; JSON seulement en entrée (415 sinon) ; CSP stricte ; reçus PDF avec HTML dans les champs. Build de production exécuté sous sa CSP : **0 violation** sur 9 écrans. |
| — | Politique de mot de passe | **Fait et testé** | 10 caractères, minuscule + majuscule + chiffre. |

### 10.2 Contrôle d'accès par campement

- Un superviseur est limité au **campement de sa fiche du personnel** (campement de son bloc d'affectation). Listes, détails, actions, tableau de bord, bilan, rapport Excel : tout est filtré côté serveur. Hors périmètre : 404 (lecture / action) ou **403 avec annulation** (écriture), y compris pour les personnes d'un travail et pour un changement d'affectation vers un autre campement.
- **Structure réservée au Big Boss :** plantations, campements, activités, catégories de dépenses (les écrans masquent les boutons pour un superviseur). `equipes`, `utilisateurs`, `journal` : Big Boss.
- **Conséquence à connaître :** un superviseur sans bloc d'affectation **ne voit rien**. Le compte de démonstration (Jean Kouassi) voit le campement Nord ; dans `allakro_db`, Jean Kouassi est affecté au Bloc A1 (Campement Nord).
- Restent communs à tous : produits de stock, vendeurs, fonctions (la décision 6.5 « stock par campement ? » est toujours ouverte).

### 10.3 Améliorations de l'audit

| Point | État |
|---|---|
| Commiter et pousser sur GitHub | **Non fait** (aucun commit sans votre demande ; le travail n'existe toujours que sur ce disque) |
| Retirer `db.sqlite3`, `accounts/backends.py`, `App.tsx` | **Fait** (supprimés ; aucune référence ; tests et build repassés) |
| Figer les versions, versionner `requirements.txt` | **Fait** (versions figées, retiré de `.gitignore`, `requests`/`pyyaml` inutilisés retirés ; `gunicorn`/`waitress` ajoutés avec marqueur de plate-forme, installation non testée ici) |
| Sauvegarde automatique | **Fait** : script + tâche planifiée quotidienne (20 h) créée sur ce poste et script testé (sauvegarde + vérification). **Copie hors machine non configurée** (`--copie`) |
| Contrôle automatique (CI) | **Fourni, non exécuté** : `.github/workflows/ci.yml` (tests sur PostgreSQL, migrations, `check --deploy`, pip-audit, ESLint, build, npm audit). Il tournera au premier envoi sur GitHub. |
| ESLint | **Fait** : `npm run lint`, 0 erreur ; détecte composants et identifiants non définis (vérifié par un faux cas) |
| Piège du focus dans les fenêtres | **Fait et testé** (navigateur : 30 Tab et 30 Maj+Tab, restitution du focus) |
| Nom du bouton de compte, ordre des titres, zone principale du login | **Fait** ; audit axe-core : **0 violation** sur 18 pages en bureau et mobile (avant : 4 types de violations, dont une « sérieuse ») |
| Effacer les erreurs d'un formulaire à la saisie | **Non fait** (demande une modification de chaque formulaire) |
| Journal : filtre par utilisateur | **Fait** (API `journal/?utilisateur_id=`) ; pas d'archivage |
| Pagination côté serveur | **Non fait** |
| Découper les gros fichiers de pages, TypeScript | **Non fait** |
| Mot de passe oublié par e-mail, notifications, ajustements de stock, clôture mensuelle, fournisseurs | **Non fait** |
| Double authentification (2FA) | **Non fait** |
| Mise à jour des outils de build vulnérables (tailwind/chokidar/braces) | **Non fait** : `npm audit fix` ne corrige que sans changement majeur (fait) ; il reste 8 avis sur des outils de développement (aucun en production : `npm audit --omit=dev` = 0) |
| Mise en ligne réelle (serveur, domaine, certificat) | **Non fait** : fichiers fournis (`deploy/`), à installer |

### 10.4 Fichiers

- **Backend :** `PRoAll/settings.py`, `PRoAll/urls.py`, `accounts/{csrf,jetons,securite,validators,authentication,limitation,permissions,audit,views,serializers,models,urls}.py`, migrations `accounts.0004`, `core.0007`, `exploitation.0006`, `finances.0009`, `stock.0003`, `achats.0004`, périmètre dans `core/views.py`, `exploitation/views.py`, `finances/views.py`, `finances/tableau_de_bord.py`, `finances/rapports/views.py`, `stock/views.py`, `achats/views.py`, `core/testing.py`, `accounts/tests_securite.py` (32 tests).
- **Frontend :** `api/client.js` (CSRF), `vite.config.js` (CSP de production), `components/ui/Modal.jsx`, `layouts/{Header,AuthLayout}.jsx`, pages de structure et `ReferentielPage.jsx` (lecture seule pour un superviseur), `UtilisateursPage.jsx`, `services/index.js`, `eslint.config.js`, `package.json`.
- **Déploiement et outils :** `deploy/` (nginx, systemd, variables, sauvegarde, guide), `.github/workflows/ci.yml`, `backend/requirements.txt`, `.gitignore`, `outils_tests/e2e_complet.mjs`.

### 10.5 Vérifications

- **115 tests backend sur 115 réussis** (83 + 32 nouveaux de sécurité) ; `makemigrations --check` : rien en attente ; `check --deploy` : aucune alerte ; `pip-audit` : aucune vulnérabilité.
- **Test de bout en bout dans le navigateur : 197 vérifications sur 197** (sur le **build de production**, à la deuxième exécution ; la première avait eu un échec isolé de temporisation sur le filtre de période de Salaires, non reproduit). Il couvre le CSRF dans le navigateur, le périmètre d'un superviseur, les cookies invisibles pour JavaScript, les en-têtes, la révocation à la déconnexion, le piège du focus.
- Contrôle du build de production sous sa CSP : 0 violation, tous les écrans et l'aperçu du reçu s'affichent.
- `verifier_coherence` : 93 contrôles sur `allakro_db`, aucune incohérence.
- **Non testé :** HTTPS et nginx réels, gunicorn / waitress, l'envoi réel de courrier, l'exécution de l'intégration continue sur GitHub, une attaque réelle (test d'intrusion externe), le comportement derrière un vrai mandataire (`TRUSTED_PROXY_COUNT=1` testé seulement par simulation d'en-têtes).

### 10.6 Effets pour vous (à savoir)

- **Tout le monde est déconnecté une fois** après la mise à jour (les anciens jetons n'ont pas la version de session) : se reconnecter suffit.
- **Mots de passe :** la nouvelle règle (10 caractères, majuscule, minuscule, chiffre) s'applique aux **nouveaux** mots de passe ; les anciens restent valables jusqu'à leur changement.
- **Superviseurs :** ils ne voient plus que leur campement ; vérifier que chacun a un bloc d'affectation (fiche Personnes).
- En développement, le serveur doit connaître l'origine de l'interface (`CSRF_TRUSTED_ORIGINS`, par défaut les origines CORS du `.env`) ; si l'interface tourne sur un autre port que 5173, l'ajouter.


---

## 11. Série « fonctions demandées » (12 octobre 2026, suite)

> Demande : cache Redis, commit et push GitHub, copie des sauvegardes hors de la machine, pagination côté serveur, découpage des gros fichiers, mot de passe oublié par e-mail, notifications, ajustements de stock, clôture mensuelle, effacement des erreurs de formulaire, avis de sécurité des outils de build, test d'intrusion. **La double authentification (2FA) est reportée à votre demande : non faite.**

### 11.1 Cache Redis

- Conteneur Docker `allakro-redis` (Redis 7, `127.0.0.1:6379`, mot de passe, `maxmemory 128mb`, redémarrage automatique avec Docker Desktop) ; réglages `CACHE_BACKEND=redis` et `CACHE_LOCATION` dans `backend/.env`. Script : `deploy/services_dev.ps1`.
- Il sert aux **compteurs de limitation de débit** (connexion, réinitialisation, etc.), désormais partagés entre processus et conservés au redémarrage. Clés vérifiées dans Redis (`allakro:1:throttle_connexion_<ip>`).
- **Redis en panne = l'application continue** : `apps/core/cache.py` (`CacheRedisTolerant`) intercepte les erreurs, coupe les appels 30 s (disjoncteur) et journalise dans `allakro.securite` au plus une fois par minute ; les limites sont alors suspendues, le blocage de connexion en base reste actif. Testé (2 tests).
- Les tests automatisés utilisent un cache mémoire (sauf `TEST_AVEC_REDIS=1`).
- **À faire par vous :** Docker Desktop doit être démarré ; **redémarrez votre serveur Django (port 8000)** pour qu'il lise les nouveaux réglages `.env` (Redis et courrier).

### 11.2 Mot de passe oublié par e-mail

- Pages `/mot-de-passe-oublie` et `/reinitialiser-mot-de-passe?jeton=…` ; lien « Mot de passe oublié ? » sur la connexion.
- Sécurité : jeton aléatoire, **seul son hachage sha256 est stocké**, valable 30 minutes, **à usage unique**, 3 demandes par heure et par compte au plus, les jetons précédents sont invalidés, **même réponse que le compte existe ou non** (pas d'énumération), limites de débit dédiées (5 et 10 par heure et par adresse IP), envoi dans un fil séparé (pas de différence de temps mesurable). Une réinitialisation déconnecte toutes les sessions du compte.
- Courrier : Mailpit en développement (SMTP `127.0.0.1:1025`, boîte de réception http://localhost:8025) ; en production un vrai serveur SMTP (`EMAIL_*`). **L'envoi vers une vraie boîte aux lettres n'a pas été vérifié** : seul Mailpit a reçu des messages.
- Modèle `ReinitialisationMotDePasse` (migration `accounts.0005`).

### 11.3 Notifications

- Cloche dans l'en-tête (interrogation toutes les 60 s) : lire une notification ou tout marquer comme lu.
- Déclencheurs : produit passé **sous son seuil** (au franchissement seulement), annulation d'un paiement ou d'un travail (au Big Boss, sans notifier l'auteur), compte bloqué après trop d'échecs, clôture ou réouverture d'un mois, rappel quotidien des rémunérations à payer (Big Boss).
- API : `GET /notifications/`, `POST /notifications/<id>/lire/`, `POST /notifications/lire-tout/` ; modèle `Notification` (migration `accounts.0005`), clé unique pour ne pas répéter une alerte.

### 11.4 Ajustements de stock (inventaire)

- Nouveau type de mouvement « Ajustement (inventaire) » : on saisit le **stock constaté**, la quantité du mouvement est calculée (constaté − enregistré, signée) ; la liste affiche le signe et un badge.

### 11.5 Clôture mensuelle

- Big Boss : « Clôturer le mois » (page Bilan) enregistre un **instantané des chiffres du mois** ; ensuite le mois est **verrouillé** : travaux, dépenses, achats et règlements, mouvements de stock, rémunérations et paiements de ce mois ne peuvent plus être créés, modifiés, annulés ni supprimés (message explicite). Un paiement est aussi refusé si le salaire ou l'achat concerné appartient à un mois clos.
- **Réouverture** par le Big Boss (journalisée, notification). API : `GET/POST /clotures/`, `POST /clotures/<période>/rouvrir/` ; modèle `ClotureMensuelle` (migration `finances.0010`).
- `manage.py verifier_coherence` compare maintenant l'instantané de chaque mois clos aux chiffres recalculés.

### 11.6 Pagination côté serveur

- L'API renvoie la liste complète comme avant, **sauf si `?page=` est fourni** : `{count, page, page_size, pages, results}` (taille maximale 200). Paramètres : `q` (recherche sans accent ni casse, extension PostgreSQL `unaccent`, migration `core.0008`), `ordering`, filtres propres à chaque liste (statut, à payer, fonction…), et `…/totaux/` pour les indicateurs calculés sur **tout** le résultat filtré (pas seulement la page).
- Passées en pagination serveur : Dépenses, Travaux, Rémunérations, Paiements, Achats aux particuliers, Personnes, Mouvements de stock, Journal. Interface : hook `useListeServeur` (délai de 300 ms sur la recherche, protection contre les réponses tardives) et `DataTable` en mode serveur.
- **Effet à connaître :** les tris par colonne se font côté serveur, sur les colonnes déclarées par chaque liste.

### 11.7 Effacement des erreurs de formulaire

- L'erreur d'un champ disparaît dès qu'on modifie ce champ (hook `useErreurVisible`, branché dans `Input`, `Select`, `Autocomplete`, `MultiSelect`).

### 11.8 Découpage des gros fichiers

- `TravauxPage`, `SalairesPage`, `ParticuliersPage`, `StockPage`, `DepensesPage`, `UtilisateursPage` : colonnes, formulaires et fenêtres déplacés dans des fichiers dédiés (`pages/travaux/`, `pages/salaires/`, `pages/particuliers/`, `pages/stock/`, `pages/depenses/`, `components/SuiviUtilisateur.jsx`). Comportement inchangé (E2E identique). **TypeScript : non fait.**
- ESLint (`npm run lint`) remplace `verif_imports.py` (supprimé) : 0 problème.

### 11.9 Copie des sauvegardes hors de la machine

- `deploy/sauvegarde_postgres.py --chiffrer --copie <dossier>` : copie **chiffrée** (Fernet par blocs, clé `SAUVEGARDE_CLE` créée dans `backend/.env`), **relue et vérifiée** après écriture, rotation (`--garder`). Déchiffrement : `deploy/dechiffrer_sauvegarde.py`. Aller-retour testé (une mauvaise clé est refusée).
- Tâche planifiée Windows « ALLAKRO sauvegarde PostgreSQL » (tous les jours à 20 h) réenregistrée avec `--chiffrer --copie` et **exécutée une fois avec succès** (code 0, deux fichiers chiffrés).
- Destination : `C:\Users\HP\OneDrive\Sauvegardes ALLAKRO`. **Je ne peux pas vérifier que OneDrive envoie bien les fichiers dans le cloud** ; vérifiez l'icône OneDrive. **Conservez `SAUVEGARDE_CLE` ailleurs** (gestionnaire de mots de passe) : sans elle les copies sont illisibles. Dépendance ajoutée : `cryptography`.

### 11.10 Test d'intrusion

- **Ce que j'ai fait :** `outils_tests/pentest.py`, test **automatisé interne** contre une instance en mode production : **77 contrôles repoussés** (accès sans jeton, rôles, périmètre par campement, injections SQL, XSS, CSRF, JWT falsifiés, limites de débit, énumération de comptes, chemins, en-têtes, entrées malformées). **Une vraie faille trouvée et corrigée :** un caractère NUL dans l'adresse provoquait une erreur 500 (filtre `EntreesSainesMiddleware`, test ajouté).
- **Ce que je n'ai pas fait et ne peux pas faire :** un **test d'intrusion externe indépendant**. Un test réalisé par moi, sur ma machine, avec mes outils ne remplace pas un audit par un tiers sur le serveur réellement exposé ; à commander avant une vraie mise en production.

### 11.11 Avis de sécurité des outils de build

- Avant : 8 avis `npm audit` sur la chaîne de développement de Tailwind 3 (aucun en production : `npm audit --omit=dev` = 0).
- **Fait sur une branche à part, `tailwind4` (non fusionnée dans `main`)** : migration vers Tailwind CSS 4 avec l'outil officiel de mise à jour. `npm audit` : **0 vulnérabilité** (sur `main`, avec Tailwind 3 : les 8 avis restent, tous sur des outils de développement).
- **Vérifié sur cette branche :** ESLint 0 problème ; build ; **test de bout en bout 197 vérifications sur 197** (sur le build) ; **axe : 0 violation** sur la connexion et 17 pages (script d audit en bureau et mobile) ; pas de débordement horizontal (contrôlé par le test).
- **Ce que la migration a cassé et que j'ai dû corriger :** (1) le **thème sombre** : avec Tailwind 3, les composants `@apply bg-white` (`.card`, `.input-base`…) recopiaient les surcharges sombres ; avec Tailwind 4 ce n'est plus vrai, les cartes restaient blanches avec du texte clair. J'ai ajouté les règles sombres explicites ; (2) un décalage de 6 px du séparateur de la barre latérale (marge redondante). Le test de bout en bout a aussi dû être adapté (une classe `z-[100]` devenue `z-100`).
- **Réserve honnête :** la comparaison de captures avec Tailwind 3 n'est pas parfaitement comparable (la base de démonstration n'était pas dans le même état) ; j'ai relu les images, la mise en page est la même, mais **je ne peux pas garantir l'absence de petits décalages de 1 à 2 px ailleurs** (Tailwind 4 change quelques valeurs par défaut : bordures, ombres, anneaux). Les pages que je n'ai pas vues à l'œil (fenêtres peu fréquentes, états d'erreur) sont à regarder avant de fusionner.
- **Pour l'adopter :** `git merge tailwind4` puis, dans `frontend`, `npm install` ; **arrêter puis relancer votre serveur de l'interface (5173)** (le serveur actuel utilise les dépendances de Tailwind 3). Pour revenir en arrière : ne pas fusionner, ou `git revert`.

### 11.12 Ce qui n'est PAS fait ou PAS vérifié

| Sujet | État |
|---|---|
| Double authentification (2FA) | **Non fait** (reporté à votre demande) |
| Test d'intrusion externe | **Non fait** : seul un test interne automatisé a été réalisé (11.10) |
| Envoi réel de courrier (SMTP d'un hébergeur) | **Non vérifié** : seul Mailpit local a reçu des messages |
| Synchronisation OneDrive vers le cloud | **Non vérifiable** depuis l'application |
| Intégration continue GitHub (`.github/workflows/ci.yml`) | **Jamais exécutée** |
| Mise en ligne (HTTPS, nginx, gunicorn, domaine) | **Non faite** : fichiers fournis dans `deploy/` |
| TypeScript | **Non fait** |
| Tailwind 4 (0 avis npm) | **Prêt sur la branche `tailwind4`, non fusionné** : à décider (11.11) |

### 11.13 Fichiers

- **Backend :** `core/cache.py`, `core/middleware.py`, `core/tests_cache.py`, `accounts/{reinitialisation,notifications}.py`, `accounts/{models,views,serializers,urls,audit}.py`, `finances/{clotures,paiements,tableau_de_bord,views,urls}.py`, `exploitation/views.py`, `achats/{views,serializers}.py`, `stock/{views,serializers}.py`, `core/views.py`, `core/management/commands/verifier_coherence.py`, migrations `accounts.0005`, `finances.0010`, `core.0008`, `PRoAll/settings.py`, tests `accounts/tests_fonctions.py` (15), `accounts/tests_pagination.py` (12).
- **Frontend :** `hooks/{useListeServeur,useErreurVisible}.js`, `components/ui/{DataTable,Input,Select,Autocomplete,MultiSelect}.jsx`, `components/layouts/NotificationsMenu.jsx`, `components/ClotureMois.jsx`, `pages/{MotDePasseOubliePage,ReinitialiserMotDePassePage}.jsx`, pages découpées (11.8), `services/index.js`, `api/auth.js`.
- **Déploiement et outils :** `deploy/{sauvegarde_postgres,dechiffrer_sauvegarde}.py`, `deploy/services_dev.ps1`, `deploy/DEPLOIEMENT.md`, `deploy/.env.production.exemple`, `outils_tests/{pentest.py,captures_comparaison.mjs,comparer_captures.py,lancer_serveurs_test.ps1,arreter_serveurs_test.ps1}`.

### 11.14 Vérifications

- **145 tests backend sur 145 réussis** (115 + 15 réinitialisation, notifications et clôture + 12 pagination + 2 cache + 1 filtre des entrées) ; `check` et `makemigrations --check` : rien à signaler ; ESLint : 0 problème.
- Test de bout en bout navigateur : **197 vérifications sur 197** avec la pagination serveur (après attente du délai de recherche dans le script).
- Migrations `accounts.0005`, `core.0008`, `finances.0010` appliquées sur `allakro_db` **après sauvegarde** (`alakro_sauvegardes/avant_migrations`) ; `verifier_coherence` : 93 contrôles, aucune incohérence.

---

## 12. Responsables de campements, mot de passe visible, droits du superviseur (13 octobre 2026)

### 12.1 Responsable d'un campement = un utilisateur
- Le formulaire de campement ne propose que les **utilisateurs superviseurs actifs** (comptes créés par le Big Boss ; seul lui peut créer un compte). Route `GET /campements/responsables/` (Big Boss). Le Big Boss lui-même et les personnes sans compte ne sont plus proposés.
- **L'API le refuse aussi** (400) : une personne sans compte, un compte désactivé ou le Big Boss ne peut pas être choisi comme responsable. La règle ne s'applique qu'au **changement** de responsable : un campement existant dont le responsable n'a pas de compte reste affiché (« sans compte utilisateur ») et modifiable sans perdre ce responsable.
- Les données de démonstration (`seed_allakro`) et `reinitialiser_base` écrivent leurs responsables directement en base (sans cette règle).

### 12.2 Un responsable gère plusieurs campements
- Le modèle le permettait déjà (un responsable peut figurer sur plusieurs campements) ; **le périmètre du superviseur le reflète maintenant** : son campement d'affectation **plus** tous les campements actifs dont il est responsable. Listes, détails, écritures, tableau de bord et rapports s'appliquent à l'ensemble ; il peut choisir l'un de **ses** campements dans les filtres (un autre campement : 403).
- **Réserve :** le tableau de bord et les rapports calculent pour **un seul campement à la fois** ; sans choix, c'est le premier (celui de son bloc). Un total « tous mes campements » n'existe pas (non fait).

### 12.3 Voir le mot de passe à la saisie
- Tous les champs « mot de passe » (création de compte, changement de mot de passe, réinitialisation) ont un bouton œil (afficher / masquer). Les indications disaient « 8 caractères » alors que la règle réelle est **10 caractères avec majuscule, minuscule et chiffre** : corrigé.

### 12.4 Droits du superviseur (vérification)
- Réservé au Big Boss, **testé** (le superviseur reçoit 403) : créer / modifier / supprimer plantations, campements et **blocs** ; activités et catégories de dépenses ; gérer les comptes, débloquer un compte ; journal ; clôturer / rouvrir un mois ; **toute suppression**.
- **Corrigé dans cette série :** les **blocs** pouvaient encore être créés et modifiés par un superviseur (API et bouton visibles) : désormais Big Boss seulement.
- **Reste permis au superviseur (choix à confirmer) :** saisir et modifier travaux, rémunérations manuelles, paiements, dépenses, personnes, produits et mouvements de stock, achats aux particuliers ; annuler / réactiver un paiement et annuler / rétablir un travail (décision du 11 octobre). Dites-moi si l'un de ces droits doit passer au Big Boss seul.

### 12.5 Vérifications
- Tests : **148 sur 148** (3 nouveaux : responsables proposés, responsable de plusieurs campements, liste exhaustive de 21 actions refusées au superviseur).
- Navigateur (`outils_tests/verif_roles.mjs`, 10 vérifications) : liste des responsables, bouton œil, absence des boutons de structure pour le superviseur.

---

## 13. Préparation du déploiement gratuit sur Render + Neon (14 octobre 2026)

> Décisions de l'utilisateur : hébergement **gratuit** pour un test client à distance ; **base vide** (aucune donnée actuelle envoyée) ; **mot de passe oublié contourné** (le Big Boss réinitialise à la main) ; **un compte Big Boss séparé pour le client**.

### 13.1 Ce qui a été ajouté
- **`render.yaml`** (racine) : API Django (gunicorn, un processus, région Frankfurt) et interface (site statique) avec redirection `/api/*` vers l'API (même adresse pour l'interface et l'API : les cookies de session et le CSRF fonctionnent sans réglage croisé), en-têtes de sécurité, clés secrètes générées par Render.
- **`DATABASE_URL`** : lue en priorité si elle existe (`apps/core/config_db.py`) ; sinon les variables `DB_*` comme avant (le développement ne change pas). Gère les caractères spéciaux du mot de passe, `sslmode`, et le répartiteur de connexions de Neon (`-pooler`).
- **`manage.py initialiser_production`** : à chaque démarrage, crée les rôles (Big Boss, Superviseur) et jusqu'à **deux comptes Big Boss** à partir de variables d'environnement (`BIG_BOSS_1_*`, `BIG_BOSS_2_*`) ; **ne modifie jamais un compte existant**, n'affiche jamais un mot de passe, refuse un mot de passe qui ne respecte pas la règle. Indispensable car l'offre gratuite de Render n'a pas de terminal.
- **Lien « Mot de passe oublié ? »** remplacé par « Contactez votre administrateur » quand l'interface est construite avec `VITE_MOT_DE_PASSE_OUBLIE=false` (c'est le cas dans `render.yaml`). Sans cette variable, le comportement est inchangé.
- `RENDER_EXTERNAL_HOSTNAME` (fourni par Render) est ajouté automatiquement aux hôtes autorisés.
- **Guide pas à pas :** `deploy/RENDER.md` (Neon, Render, comptes, réveil de l'API, dépannage, limites).
- **Outil de simulation :** `outils_tests/simuler_render.py` (base vide, `DATABASE_URL`, migrations, deux démarrages, `check --deploy`, connexion des deux comptes, sonde de santé).

### 13.2 Vérifié
- Tests : **155 sur 155** (7 nouveaux : lecture de `DATABASE_URL`, premier démarrage, idempotence, mot de passe refusé, rôles sans variables).
- Simulation locale du démarrage Render : **13 vérifications sur 13**, `check --deploy` sans alerte avec les réglages de production ; `allakro_db` non touchée (`verifier_coherence` : 93 contrôles, aucune incohérence).

### 13.2 bis Premier déploiement réel (14 octobre 2026) : ce qui s'est passé
- **`render.yaml` refusé une première fois** : un site statique n'accepte pas de ligne `region` (retirée).
- **API en ligne sur Render** : migrations appliquées sur Neon, deux comptes Big Boss créés, sonde de santé 200 (journaux fournis par l'utilisateur).
- **Défaut trouvé à l'usage et corrigé :** la page **Campements** ne s'affichait pas pour un **superviseur** : elle appelait la liste des responsables (réservée au Big Boss), reçait un 403 et tombait en erreur. Introduit par la série du 13 octobre ; mon test navigateur vérifiait l'absence du bouton « Nouveau campement » mais **pas que la liste s'affichait**. Corrigé (la liste n'est demandée qu'au Big Boss) et le test vérifie désormais l'affichage des listes ; **balayage de toutes les pages avec les deux rôles** (`balayage_pages.mjs`) : aucun refus inattendu.
- **Garde de route :** un superviseur qui tape l'adresse d'Utilisateurs ou du Journal est renvoyé au tableau de bord (au lieu d'une page d'erreur).

### 13.3 NON vérifié (à ne pas annoncer comme fait)
- **Aucun déploiement réel n'a été fait** : ni Render ni Neon n'ont été utilisés. Je n'ai pas accès à leurs tableaux de bord.
- La **version de Python (3.14.3) sur Render** n'est pas confirmée ; repli prévu en 3.13.
- La **redirection `/api/*` du site statique** (cookies, en-tête `Host`, `Origin`) n'est pas testée sur Render ; son comportement réel peut obliger à un ajustement.
- **L'adresse IP vue par l'API** derrière Render : `TRUSTED_PROXY_COUNT` reste à 0 ; les limites par adresse IP s'appliqueront peut-être à tous les visiteurs ensemble.
- L'envoi de courrier n'est pas configuré (choix). Aucune sauvegarde automatique ; test d'intrusion externe non fait.


---

## 14. Page « Exploitation », responsables de campements et ouvriers au niveau du campement (15 octobre 2026, branche `exploitation`)

> Série demandée après la mise en test chez le client : la création plantation → campement → bloc → utilisateur demandait cinq écrans dans un ordre à connaître. **Travail fait sur la branche `exploitation`, non fusionnée dans `main` au moment de cette rédaction** (voir 14.8).

### 14.1 Règles décidées par l'utilisateur
- **Un campement a toujours un responsable** (jamais sans). Le responsable est un utilisateur : **superviseur ou Big Boss** (le Big Boss peut désormais l'être).
- **Un responsable gère tous les blocs de ses campements et peut gérer plusieurs campements.** Il n'est plus rattaché à un bloc.
- **Les ouvriers sont enregistrés au niveau du campement** (ils travaillent sur tous les blocs de ce campement), par les responsables.
- **Un responsable crée et modifie les blocs de ses campements** ; la suppression d'un bloc, comme toute suppression, reste au Big Boss.
- **Vue globale « tous mes campements »** pour un responsable de plusieurs campements (par défaut), ou un campement choisi, ou une période.
- **Déconnexion avec confirmation.**

### 14.2 Backend
- `Campement.responsable` devient **obligatoire** (PROTECT). Migration `core.0009` : tout campement sans responsable valide (vide, ou personne sans compte actif de superviseur / Big Boss) **reçoit le premier Big Boss actif** ; l'ancien nom (sans compte) est conservé dans la description du campement. La migration échoue avec un message clair s'il n'existe aucun Big Boss actif.
- `Utilisateur.campements_autorises()` : pour un superviseur = **les campements dont il est responsable** (plus de périmètre par bloc d'affectation).
- Création / modification de campement : responsable obligatoire (400 sinon), compte actif de superviseur ou Big Boss exigé ; `GET /campements/responsables/` (Big Boss) liste les responsables possibles avec les campements qu'ils gèrent.
- **Désactivation protégée** : un compte ou une personne responsable d'un campement ne peut pas être désactivé tant qu'il gère un campement (« désignez d'abord un autre responsable »).
- **Personnes** : `campement_id` obligatoire à la saisie ; `bloc_id` reste accepté (anciennes données ; le campement est alors celui du bloc). La fiche d'un responsable sans campement est rattachée au premier campement qu'on lui confie.
- **Comptes** : la création d'un compte ne demande plus de bloc ; `campements_ids` (facultatif) confie des campements (ils changent de responsable) ; sur un compte existant, `campements_ids` **ajoute** des campements (on ne retire jamais : on désigne un autre responsable). La représentation d'un compte contient `campements` (ceux qu'il gère).
- **Blocs** : création et modification autorisées au responsable dans son périmètre (contrôle serveur) ; suppression Big Boss seulement.
- **Chiffres** : `forcer_perimetre` renvoie, sans choix, **tous les campements du responsable** (liste) ; tableau de bord, bilan, rapports Excel (`mes-campements` dans le nom du fichier) et totaux des listes les acceptent ; un campement choisi qui n'est pas le sien reste refusé (403).
- Jeux de données (`seed_allakro`, `reinitialiser_base`) adaptés : campements créés avec le Big Boss comme responsable, Jean Kouassi responsable de « Campement Nord » sans bloc.

### 14.3 Interface
- **Un seul menu « Exploitation »** → page à onglets : **Vue d'ensemble** (arbre plantation → campements → blocs, avec création sur place : « + Campement » sur une plantation, « + Bloc » sur un campement, « + Nouvelle plantation »), **Plantations**, **Campements**, **Blocs** (les listes habituelles). Les anciennes adresses (`/plantations`, `/campements`, `/blocs`) renvoient vers l'onglet correspondant.
- **Nouvelles fiches** : plantation (ses campements et responsables) et campement (responsable, blocs, personnes, informations) ; la fiche d'un bloc existait déjà. La recherche de l'en-tête et les listes y mènent.
- **Formulaire de campement** : responsable obligatoire, rôle affiché, et **« + Nouveau responsable »** (crée un compte superviseur sans quitter le formulaire).
- **Fenêtres de saisie réutilisables** (plantation, campement, bloc) partagées par les listes, l'arbre et les fiches.
- **Formulaire de personne** : campement (plus de bloc) ; **formulaire de compte** : campements à gérer (facultatif) ; colonne « Campements gérés » sur la page Utilisateurs ; messages de mot de passe alignés sur la vraie règle (10 caractères).
- **Travaux** : les personnes du campement du bloc choisi sont proposées en premier.
- **Déconnexion** : fenêtre « Se déconnecter ? » (Annuler / Se déconnecter).
- Un seul bouton « voir le mot de passe » dans Edge (le bouton natif du navigateur est masqué).
- Une action refusée depuis un menu (ex. désactivation) affiche **son motif** au lieu de « Vérifiez les champs signalés ».

### 14.4 Vérifications
- Tests backend : voir 14.7. Navigateur : `outils_tests/verif_exploitation.mjs` (**27 vérifications** : menu, arbre, création plantation → campement avec nouveau responsable → bloc, fiches, anciennes adresses, déconnexion avec confirmation, vue du responsable créé, vue de Jean) ; test de bout en bout **202 vérifications sur 202** (adapté : personnes au campement, superviseurs sans bloc, désactivation refusée puis permise) ; balayage de toutes les pages avec les deux rôles : aucun refus inattendu ; pas de débordement à 390 px sur les nouvelles pages.

### 14.5 À savoir (limites et choix)
- **Le champ `bloc` des personnes existe toujours** (anciennes données) : les personnes déjà rattachées à un bloc le gardent ; modifier une telle personne dans l'interface la rattache au campement seul.
- **Aucune restriction serveur** n'empêche un Big Boss d'affecter à un travail une personne d'un autre campement que celui du bloc ; l'interface propose seulement celles du campement en premier.
- Un compte superviseur **sans campement** est possible (écran vide, mention « Aucun pour le moment ») ; un campement confié à un autre responsable change de responsable immédiatement.
- **Non fait** : l'assistant de première installation (étape optionnelle, jugée inutile tant que la page Exploitation suffit) ; mots de passe oubliés par e-mail (contournés pour le test Render).

### 14.6 Effet sur la base du client (Render)
- La migration `core.0009` s'exécutera **au prochain démarrage de l'API après fusion** : si le client a créé des campements sans responsable valide, ils recevront le **premier compte Big Boss actif (le vôtre, `BIG_BOSS_1`)**, à réassigner depuis l'onglet Campements. Les superviseurs que le client a pu créer **avec un bloc** n'auront plus de campement tant qu'on ne leur en confie pas (ou qu'ils ne sont pas désignés responsables).

### 14.7 Tests
- **161 tests backend sur 161** (155 + 6 nouveaux : responsable obligatoire, désactivation protégée, blocs créés par le responsable, ouvriers au niveau du campement, compte sans campement puis campements confiés, vue globale d'un responsable de plusieurs campements ; plusieurs tests existants réécrits selon les nouvelles règles).

### 14.8 État de la branche
- Branche `exploitation` poussée sur GitHub ; **`main` et le site de test Render ne sont pas modifiés** tant qu'elle n'est pas fusionnée. Avant fusion : sauvegarder la base locale, puis `manage.py migrate` (reprise `core.0009`) et redémarrer les serveurs ; après fusion, Render migre seul au redémarrage (voir 14.6).

### 14.9 Animations de chargement et corrections (15 octobre 2026, suite)
- **Barre de progression** en haut de l'écran (`components/ChargementGlobal.jsx`, suivi `utils/chargement.js`) : elle apparaît quand une requête à l'API ou le chargement d'une page dépasse **250 ms**, défile en continu, se remplit puis s'efface à la fin ; une opération rapide n'affiche rien (pas de clignotement). Tous les appels de `api/client.js` sont suivis (y compris les téléchargements d'Excel / PDF).
- **Entrée animée des pages** : le contenu apparaît en fondu en glissant légèrement, bloc après bloc (`page-entree`), à chaque changement de page ; les animations sont réduites pour les personnes qui le demandent au système.
- **Bouton dont l'action est en cours** (`loading`) : fine barre qui défile en bas du bouton, en plus du cercle qui tourne.
- **Erreur de création d'un responsable** : un téléphone déjà attribué s'affiche maintenant **sous le champ Téléphone** (il s'affichait sous « Nom »). Le numéro refusé appartient réellement à une autre personne : pour faire d'une personne déjà enregistrée un responsable, créer son compte depuis Administration > Utilisateurs en la rattachant (« Rattacher à une personne déjà enregistrée »).
- Vérifié : `outils_tests/verif_chargement.mjs` (6 vérifications : repos, barre sur requête lente, fin, entrée animée, bouton, erreur sous le bon champ), test de bout en bout **202/202** sur le build de production, 161 tests backend + 1 nouveau test (erreur de fiche sous son champ).
- **Limite honnête** : la barre est « indéterminée » (elle indique qu'une opération est en cours, pas son pourcentage réel) : le serveur ne connaît pas l'avancement d'une requête. Les liens du réseau local (adresse IP) doivent être déclarés dans `CORS_ALLOWED_ORIGINS` du `.env` (fait pour 10.10.11.177).


### 14.10 « Super admin », superficie, localisation, responsable automatique (16 octobre 2026)
- **Renommage « Big Boss » → « Super admin »** dans tous les textes affichés (interface, messages d'erreur, libellé du rôle, tests, outils de test, guides). Les identifiants internes restent inchangés : code de rôle `big_boss`, permission `IsBigBoss`, variables d'environnement `BIG_BOSS_1_*` / `BIG_BOSS_2_*` (déjà configurées sur Render).
- `initialiser_production` utilise désormais `update_or_create` pour les rôles : au prochain démarrage, le libellé d'un rôle existant est repris (une base déjà initialisée affichera « Super admin » sans intervention). Prénom/nom par défaut du compte créé sans variables : « Super admin ».
- **Superficie** : facultative pour une plantation et un campement (comme avant) ; **obligatoire et supérieure à 0 pour un bloc** (serveur : « La superficie est obligatoire » ; formulaire : étoile + message).
- **Localisation** : nouveau champ sur le **bloc** (migration `core.0010_bloc_localisation`) ; le **campement** avait déjà le champ en base, il est maintenant dans son formulaire. Affichée dans les fiches (campement, bloc) et sous le nom dans les listes.
- **Responsable automatique** : à la création d'un campement, s'il n'existe qu'un seul responsable possible (ex. le Super admin seul), il est choisi d'office (`CampementModal.jsx`).
- **Vérifié** : 162 tests backend (1 test corrigé : il créait un bloc sans superficie) ; `verif_exploitation.mjs` 28/28 ; `verif_responsable_auto.mjs` (nouveau) 5/5 ; `verif_roles.mjs` 13/13 après mise à jour de 3 vérifications devenues fausses (le superviseur peut créer/modifier ses blocs ; le Super admin est proposé comme responsable) ; `balayage_pages.mjs` sans erreur.
- **Pour le client déjà en ligne** : vider la base (Neon) puis redéployer recrée le compte depuis les variables `BIG_BOSS_1_*` ; la migration 0010 s'applique au démarrage.


### 14.11 Superficies indépendantes (16 octobre 2026) — remplacé par 14.12
- Suppression des contrôles de cohérence entre superficies (campements ≤ plantation, blocs ≤ campement, et interdiction de réduire sous le total des éléments) : chaque superficie se saisit librement, pour pouvoir les calculer selon la définition propre à l'exploitation. Seules restent : valeur positive, et superficie obligatoire pour un bloc. Test `test_superficies_independantes` ; 162 tests backend.

### 14.12 Superficie calculée à partir des blocs (16 octobre 2026)
- **Plus de champ superficie** dans les formulaires de plantation et de campement ; les colonnes `superficie` (et leurs contraintes) sont **supprimées** de ces deux tables (migration `core.0011_superficie_calculee`). Les valeurs déjà saisies à ces niveaux sont perdues : elles sont remplacées par le calcul.
- **Calcul** : superficie d'un campement = somme des superficies de ses blocs ; superficie d'une plantation = somme des blocs de tous ses campements. L'API la renvoie toujours dans le champ `superficie` (lecture seule), calculée par sous-requête dans les listes (comptages `nb_blocs` / `nb_campements` non multipliés par les jointures) et par agrégat sur une fiche. Une superficie envoyée à ces deux niveaux est ignorée.
- Seule la superficie du **bloc** est saisie : obligatoire, supérieure à 0.
- Interface : listes, fiches et arbre affichent la valeur calculée ; la fiche d'un campement l'intitule « Superficie (somme des blocs) ».
- Tests : `test_superficie_calculee_a_partir_des_blocs` (sommes, comptages non multipliés, mise à jour quand un bloc change, valeur envoyée ignorée).


### 14.13 Liste des campements plus lisible (16 octobre 2026)
- Chaque ligne a une **vignette** (`components/VignetteCampement.jsx`) : tuile à bordure verte avec l'icône du campement et, en coin, le nombre de blocs ; grisée si le campement est inactif. Sous le nom : code, plantation et **localisation** (icône repère).
- Le **responsable** s'affiche avec ses initiales dans une pastille ; la superficie calculée est remplacée par « — » quand le campement n'a pas encore de bloc.
- **Bandeau de totaux** au-dessus de la liste : campements, blocs, superficie (somme des blocs), responsables.
- Vérifié dans le navigateur à 1 440 px (clair et sombre) et 390 px (aucun débordement horizontal). Ce ne sont pas des photos : l'application ne gère pas de téléversement d'images (l'hébergement gratuit n'a pas de disque durable).
- Tests : 164 backend ; E2E 202/202 sur base fraîche (il exige une base rechargée par `seed_allakro --reset` : sur une base déjà utilisée par d'autres scripts, 2 vérifications de la fiche rémunération peuvent échouer) ; `verif_exploitation` 28/28, `verif_responsable_auto` 5/5, `verif_roles` 13/13, balayage sans erreur.


### 14.14 Quantité à la création d'un produit ; rémunérations soldées (17 octobre 2026)
- **Produit** : le formulaire « Nouveau produit » propose **Quantité en stock**. Le stock n'est jamais saisi directement (il reste calculé à partir des mouvements) : la quantité devient une **entrée « Stock initial »** (date du jour, prix du produit, sans bloc). Ignorée à la modification ; négative = refusée ; vide ou 0 = aucun mouvement. API : champ `quantite_initiale` (écriture seule). Test `test_quantite_en_stock_a_la_creation_du_produit`.
- **Rémunérations** : une rémunération **entièrement payée** quitte l'onglet « Rémunérations » (elle n'est plus à régler) ; ses paiements restent dans « Paiements effectués ». Elle y **revient** si un paiement est annulé (l'état est recalculé à chaque affichage). Le filtre de statut « Payé » permet de la revoir. Paramètre `masquer_soldees` de `GET /salaires/` (liste seulement : les indicateurs du haut de page portent sur toutes les rémunérations). Test `test_remuneration_soldee_quitte_la_liste_et_revient_si_le_paiement_est_annule` ; `outils_tests/verif_soldees.mjs` (10 vérifications).
- Vérifié : tests du module salaires 14/14, stock 3/3, E2E 202/202 sur base fraîche ; suite backend complète non relancée après ces deux changements (hors modules touchés).
- Guides : chapitre Stock réécrit (explication des entrées, sorties et ajustements avec un exemple chiffré, capture du formulaire produit) ; chapitre Salaires complété.


## 15. Refonte client (branche `refonte-client`, spécification `SPEC_REFONTE.md`, suivi `SUIVI_CLIENT.md`)

### 15.1 Phase 1 — Nom du bloc seul, compte « Superviseur », page Utilisateurs masquée (8 novembre 2026)
- **B1 — Le code d'un bloc (BLC-…) n'est plus affiché** : listes (travaux, dépenses, stock, achats, rémunérations, personnes, blocs), fiches (bloc, campement, travail, rémunération, personne), sélecteur de bloc, recherche de l'en-tête, fenêtres de confirmation, **reçus PDF**, **Excel** (colonne « Bloc » = nom ; colonne « Code bloc » retirée de la feuille Exploitation ; libellé du périmètre et nom du fichier avec les noms), tableau de bord, journal, notifications, libellés de rémunération et noms d'équipe par défaut. Le code reste en base (identifiant interne). Quand le campement n'est pas déjà dans une colonne voisine, il est montré à côté du nom ; `Bloc.__str__` = « nom (campement) ». Les regroupements par bloc (bilan, tableau de bord) se font sur l'identifiant : deux « Bloc 2 » de campements différents ne sont jamais fusionnés. API : champ `bloc_nom` ajouté là où seul `bloc_code` existait (dépenses, mouvements de stock, achats, rémunérations, paiements, historique d'une personne) ; recherche serveur sur le nom du bloc ; tri des travaux et des personnes par `bloc_nom`.
- **Compte unique « Superviseur »** (mot du client) : le rôle `big_boss` s'affiche « Superviseur » ; l'ancien rôle `superviseur` s'affiche « Responsable de campement ». Codes internes, permission `IsBigBoss` et variables `BIG_BOSS_*` inchangés. Migration de données `accounts.0006_libelles_roles` (réversible) ; `initialiser_production` et `seed_allakro` reprennent les nouveaux libellés ; messages de l'API (« Action réservée au Superviseur. »…).
- **Page Utilisateurs masquée** : plus d'entrée de menu ; `/utilisateurs` renvoie au tableau de bord ; l'API et le code de la page sont conservés (nettoyage prévu en phase 5). Un responsable de campement se crée toujours depuis la fenêtre du campement (« + Nouveau responsable de campement »). Les périmètres par campement n'ont pas d'écran : rien d'autre à masquer.
- Test ajouté : `test_le_code_du_bloc_n_est_jamais_affiche` (Excel, nom du fichier, tableau de bord, API) ; il a révélé le libellé du journal d'un bloc (« BLC-001 — A1 »), corrigé (`BlocViewSet.describe`).
- **Vérifié** : suite backend complète 166 tests (1 échec attendu, corrigé) puis modules finances + core relancés 57/57 après les dernières corrections ; `check` et `makemigrations --check` propres ; lint et build ; E2E **211/211** sur base fraîche ; `verif_roles` 13/13 ; `verif_exploitation` 28/28 ; balayage des pages sans erreur (deux rôles) ; captures 1 440 px et 390 px (travaux, dépenses, blocs, fiche bloc, fiche campement, exploitation) sans débordement. **Non vérifié** : `allakro_db` de l'utilisateur non migrée (`accounts.0006` à appliquer) ; pas de déploiement.
- Tests adaptés : `e2e_complet.mjs` (bloc choisi par son nom ; nouvelle étape « aucun code de bloc affiché » sur 8 pages ; étape Utilisateurs réécrite : page masquée, en-tête « Superviseur », responsable créé par l'API), `verif_roles.mjs`, `verif_exploitation.mjs`.

### 15.2 Phase 2 — Saisie d'activité : unité hectare ou plants, prix saisi, plafonds (8 novembre 2026)
- **Écran** : « Nouvelle saisie » (page Travaux) ouvre `pages/travaux/SaisieActivite.jsx` : campement → ses blocs (superficie, plants, reste à traiter) → cases à cocher → activité, date (jamais dans le futur), **unité « Plants » ou « Superficie (hectare) »**, **prix unitaire libre** → quantité par bloc (proposée = reste du bloc ce mois-ci). Montant de chaque bloc = quantité × prix, **total du campement** en bas. Erreurs sous le bloc concerné ; « Enregistrer » inactif tant qu'une ligne est en erreur. « Modifier » sur une saisie (travail sans personne) rouvre cette fenêtre (un seul bloc) ; les anciens travaux avec équipe gardent l'ancien formulaire.
- **Règles (serveur, `exploitation/plafonds.py`)** : plafond cumulé par **bloc + activité (+ nom si « AUTRE ») + unité + mois civil**, travaux annulés exclus : hectares ≤ superficie du bloc, plants ≤ nombre de plants. Messages : « Superficie dépassée : 30 ha saisis sur Bloc 2, qui n'en compte que 25 ha (déjà traités ce mois : 10 ha ; reste 15 ha). » / « Plants dépassés : … ». **Même unité imposée** pour une activité sur un bloc dans le mois. Prix > 0. Vérification refaite **sous verrou des blocs** (`select_for_update`) : deux saisies simultanées ne dépassent pas le plafond. Une saisie se modifie sans se compter elle-même.
- **API** : `POST /travaux/saisie-groupee/` (`campement_id, type_travail_id, activite_autre, date_travail, unite, prix_unitaire, lignes:[{bloc_id, quantite}]` → `{travaux, total}` ; tout ou rien, erreurs `lignes[i]`) ; `GET /travaux/disponibilites/?campement_id&type_travail_id&unite&date[&activite_autre]` (capacité, déjà fait, reste, unité imposée de chaque bloc actif). `POST /travaux/` sans `personnes_ids` = saisie d'activité (plus d'obligation de choisir des personnes).
- **Transition** (jusqu'à la phase 4) : ces règles s'appliquent aux travaux **sans personne** ; les anciens travaux avec équipe ou responsable n'y sont pas soumis (ils comptent toutefois dans le cumul) et gardent leur rémunération. Une saisie n'a ni responsable ni rémunération : son paiement viendra en phase 3 (paiement par campement). Aucune migration.
- **Vérifié** : suite backend complète **177/177** ; `check` et `makemigrations --check` propres ; lint et build ; E2E **219/219** sur base fraîche (un défaut trouvé et corrigé : au changement d'unité, la quantité reprenait l'ancien reste ; les restes sont maintenant liés au choix campement + activité + unité + date) ; `verif_roles` 13/13 ; `verif_exploitation` 28/28 sur base neuve (sur une base seulement rechargée, il échoue car `seed_allakro --reset` garde le compte « marie » d'un passage précédent : limite du script, pas de l'application) ; balayage des pages sans erreur ; captures 1 440 px et 390 px de la fenêtre de saisie sans débordement. **Non fait** : `allakro_db` non migrée (rien à migrer en phase 2, mais `accounts.0006` de la phase 1 reste à appliquer) ; pas de déploiement.
- Tests : `apps/exploitation/tests_saisie.py` (10 tests écrits avant le code) ; `test_chef_obligatoire…` adapté (sans personne = saisie). E2E : nouvelle étape « Saisie d'activité » dans le navigateur (campement, cases, reste, plafonds plants et hectares, total, enregistrement, unité imposée, modification) ; les travaux avec équipe des étapes Salaires sont créés par l'API.

### 15.3 Phase 3 — Paiements par campement, état mensuel (écran + Excel), reçu (8 novembre 2026)
- **Règles (`finances/campements.py`, toutes ici)** : **dû d'un campement = ses saisies d'activité non annulées** (travaux sans personne ; les anciens travaux avec équipe restent payés par leurs rémunérations jusqu'à la phase 4). **Paiement** au responsable du campement, total ou partiel, plusieurs par mois, **jamais au-delà du reste à payer** (tous mois confondus), daté du jour par défaut, **dans le mois en cours, jamais dans le futur** ; verrou du campement (`select_for_update`) contre deux paiements simultanés ; mois clôturé respecté. Chaque paiement crée **sa dépense** (catégorie salaires, sans bloc, désignation « Paiement du campement … ») et a **son reçu PDF** au nom du responsable (nom et téléphone figés sur le paiement). **Annuler** : historique conservé, dépense supprimée, reste qui remonte ; **réactiver** : refusé si le reste ne suffit plus. **Reste reporté** sans limite : état d'un mois = dû du mois, payé dans le mois, reste des mois précédents, reste = précédent + dû − payé.
- **Modèle** `PaiementCampement` (numéros `PCP-00001`, migration `finances.0011_paiement_campement`).
- **API** : `/paiements-campement/` (liste, création ; actions `annuler`, `reactiver`, `recu` ; pas de modification ni de suppression) ; `GET /etat-campements/?periode=AAAA-MM[&campement_id=]` (par campement : chiffres, lignes bloc × activité avec quantité, unité, prix, montant ; montants par activité ; paiements du mois ; totaux).
- **Écran** : en tête du **Bilan mensuel** (`components/bilan/EtatCampements.jsx`) : quatre chiffres, **tableau** (bloc, campement, superficie, plants, activité, quantité, prix unitaire, total ; sous-totaux et total général pour « tous les campements »), **graphiques** (un campement : coût par bloc empilé par activité, coût par activité ; tous : coût par campement, payé et reste par campement), **paiements du mois** (reçu, annuler) et annulés du mois (réactiver) ; bouton « Payer {campement} » (`PaiementCampementModal.jsx`). Couleurs des activités : palette distincte vérifiée en clair et en sombre (la palette verte de l'application ne distingue pas assez les séries) ; `BarresHorizontales` sait empiler (`empile`) et sa légende est en gris d'encre.
- **Excel** : deux feuilles en tête du classeur : **« État par campement »** (le tableau du client, puis la situation de chaque campement) et **« Paiements campements »**. Bilan et tableau de bord : ces dépenses sont rangées sous « Paiements de campement ». `verifier_coherence` contrôle ces paiements (dépense, date, campement, payé ≤ dû).
- **Vérifié** : 7 tests écrits avant le code (`finances/tests_campements.py`) ; suite backend complète **184/184** ; lint et build ; E2E **232/232** sur base fraîche (nouvelle étape : état du campement, refus au-delà du reste, paiement partiel, dépense, reçu PDF, annulation) ; `verifier_coherence` 356 contrôles sans écart après l'E2E ; `verif_roles` 13/13 ; `verif_exploitation` 28/28 (base neuve ; son attente cherchait l'ancien libellé du bouton de la phase 1 : corrigée) ; balayage sans erreur ; captures 1 440 / 390 px, clair et sombre, sans débordement. **Non fait** : `allakro_db` non migrée (`accounts.0006` et `finances.0011` à appliquer) ; pas de déploiement ; les indicateurs « Salaires » du bas du bilan restent jusqu'à la phase 4.

### 15.4 Retours du client sur la phase 3 (8 novembre 2026)
- **Sous-totaux par campement retirés** du tableau de l'état (vue « tous les campements » : lignes puis total général).
- **Prix unitaire libre à chaque enregistrement** (rien n'est attaché à l'activité) : l'état affiche désormais **une ligne par bloc, activité, unité et prix** (deux prix pour la même activité sur le même bloc = deux lignes, chacune quantité × prix = total ; plus de « 20 F et 25 F »). Excel idem.
- **Avance à la saisie** : option « Payer une avance maintenant » dans la saisie d'activité (montant proposé = montant de la saisie, modifiable ; mode de paiement). À l'enregistrement, l'avance est **payée au responsable du campement** : paiement de campement marqué `est_avance` (migration `finances.0012`), daté du jour, avec dépense (« Avance du campement … ») et reçu (« Avance versée à la saisie ») ; elle compte comme payée (reste = saisie − avance ; avance = total → saisie entièrement payée). Refusée au-delà du montant de la saisie, et alors rien n'est enregistré. API : `avance: {montant, type_paiement}` dans `POST /travaux/saisie-groupee/`, réponse `avance: {id, numero, montant}`. Les paiements du mois signalent « Avance à la saisie ».
- Vérifié : 2 nouveaux tests (`test_avance_payee_a_la_saisie`, `test_le_prix_change_a_chaque_saisie_une_ligne_par_prix`) ; backend **186/186** ; E2E **238/238** (nouvelle étape : avance proposée, refus au-delà de la saisie, avance payée au responsable, reste, tableau sans sous-totaux) ; lint. Migration `finances.0012` à appliquer sur `allakro_db`.

### 15.5 Phase 4 — Suppression des personnes, équipes, participants et salaires (8 novembre 2026)
- **Supprimé (modèles et tables)** : `Equipe`, `MembreEquipe`, `AffectationEquipeBloc`, `Fonction`, `PersonneFonction`, `TravailParticipant`, `Salaire`, `LigneSalaire`, `PaiementSalaire`, `RegleRemuneration`. Champs retirés : travail `equipe`, `responsable`, `nombre_jours` ; personne `bloc`, `campement`, `date_embauche`. Fichiers supprimés : `generer_remunerations.py`, `finances/paiements.py`, `finances/historique.py` ; côté interface : pages Personnes et Salaires, `PersonneDetail`, `components/salaires/*`, `TravailFormulaire`. Migrations : `core.0012`, `exploitation.0007`, `finances.0013_refonte_suppression_personnel`, `finances.0014_libelle_categorie_paiements` (catégorie CAT-SAL renommée « Paiements des campements »).
- **Un travail = une saisie d'activité** : bloc, activité, date (jamais dans le futur, date de fin = date), unité ha ou plants, quantité × prix (> 0). Plus de personnes ni d'équipe. Un travail ne peut être modifié, annulé ou supprimé si le payé du campement dépasserait alors le dû (message explicite) ; rétablir une saisie annulée revérifie le plafond.
- **B4** : le responsable est celui du **campement** ; c'est une **personne** (prénom, nom, téléphone), **sans compte obligatoire** ; une personne peut gérer plusieurs campements. « + Nouveau responsable » crée la personne seule.
- **B2 (complément)** : la superficie et le nombre de plants d'un bloc ne peuvent plus descendre sous le plus fort cumul déjà saisi dans un même mois (par activité et unité) : « Déjà 18 150 plants saisis sur ce bloc dans un même mois : la valeur ne peut pas descendre en dessous (annulez ou corrigez d'abord ces saisies). » Trouvé par `verifier_coherence` après l'E2E (un bloc réduit à 7 001 plants sous 18 150 saisis).
- **Menus et adresses** : « Salaires » remplacé par « Bilan » (menu latéral et barre du bas) ; `/personnes` → `/exploitation` ; `/salaires`, `/remunerations`, `/paiements` → `/bilan`. Onglets « Personnes » retirés des fiches bloc et campement.
- **Tableau de bord, bilan, Excel** : « dû » = montant des travaux du mois, « payé » = paiements de campement du mois (clés des indicateurs inchangées pour comparer avec les mois déjà clôturés). Feuilles Excel « Rémunérations » et « Paiements » retirées ; groupe « Travaux et paiements ». Dépenses : origine « paiement de campement », gérée depuis le Bilan mensuel ; supprimer la dépense annule le paiement. Rappel de notification : campements avec des travaux impayés depuis plus de 7 jours. `verifier_coherence` : plafonds des saisies, paiements de campement, dépenses CAT-SAL orphelines. `seed_allakro` et `reinitialiser_base` réécrits (5 responsables, 15 saisies, paiements, avance, saisie annulée).
- **Vérifié** : backend **158/158** (core, exploitation, finances, stock, achats, accounts ; dont `test_la_capacite_d_un_bloc_ne_descend_pas_sous_les_saisies`) ; lint et build ; E2E **152/152** sur base fraîche (étapes personnes et salaires retirées ; nouvelles : fiche d'une saisie, annulation, rétablissement, suppression ; refus de réduire les plants d'un bloc) ; `verifier_coherence` 207 contrôles sans écart après l'E2E ; captures 1 440 / 390 px (tableau de bord, travaux, bilan, exploitation, dépenses, fenêtre du campement) sans débordement ni erreur JavaScript. `verif_exploitation` 22/22, `verif_roles` 11/11 et balayage des pages sans erreur : passés **avant** l'ajout de la règle de réduction du bloc, pas relancés après.
- **Non fait** : `allakro_db` non migrée (`accounts.0006`, `finances.0011`, `0012`, puis `core.0012`, `exploitation.0007`, `finances.0013`, `0014`) ; **les migrations de la phase 4 effacent les personnes, équipes et salaires** : sauvegarde obligatoire avant. Pas de commit, pas de déploiement. Page Utilisateurs et rôle « responsable de campement » : nettoyage en phase 5.

### 15.6 Phase 5 — Compte unique : rôle « responsable de campement », page Utilisateurs et droits par campement retirés (10 novembre 2026)
- **Un seul rôle, le Superviseur** (code `big_boss`, un ou deux identifiants en production : `BIG_BOSS_1_*`, `BIG_BOSS_2_*`). Les anciens comptes de responsable de campement sont **désactivés** par la migration `accounts.0007_compte_unique` (sessions fermées ; non supprimés : le journal garde leurs actions et la personne reste responsable de ses campements). La connexion et tout jeton sont refusés pour un compte qui n'est pas Superviseur, même actif.
- **Supprimé côté serveur** : droits par campement (`campements_autorises`, `perimetre_lookup`, `forcer_perimetre`, `verifier_perimetre`), actions réservées (`big_boss_actions`, `IsBigBoss` ; fichier `accounts/permissions.py`), API `utilisateurs/` (création, modification, suivi d'activité, déblocage) et `roles/`. Le filtre campement / bloc du tableau de bord, du bilan et du rapport reste (c'est un choix d'affichage, plus un droit). Imports inutilisés retirés (y compris ceux laissés par la phase 4).
- **Supprimé côté interface** : `UtilisateursPage`, `SuiviUtilisateur`, `ReserveBigBoss`, services `utilisateursService` / `rolesService`, constantes `ROLE` et `ROLE_TRAVAIL_LABELS`, tous les affichages conditionnés au rôle (boutons de structure, suppression, clôture…) : tout est visible pour le Superviseur. `/utilisateurs` renvoie toujours au tableau de bord. Écran de connexion (développement) : un seul compte de démonstration.
- **Remplacements de ce que faisait la page Utilisateurs** : `manage.py debloquer_compte <e-mail>` (le blocage cesse aussi seul après 15 min) ; `manage.py definir_mot_de_passe <e-mail>` (mot de passe demandé, jamais affiché ; sessions fermées) ; sans terminal (Render) : `BIG_BOSS_n_REINITIALISER=oui` + nouveau `BIG_BOSS_n_MOT_DE_PASSE` au démarrage, **à retirer ensuite**. Détail : `deploy/DEPLOIEMENT.md` partie 4.
- **Notifications** : envoyées aux comptes Superviseur actifs (sans l'auteur) ; utiles quand il y a deux identifiants.
- `seed_allakro` : un seul compte (`admin@allakro.com`) ; `initialiser_production` ne crée que le rôle Superviseur.
- **Tests** : tests de rôle et de périmètre retirés ; ajoutés : ancien compte refusé (connexion et jeton), plus de gestion des comptes (404), le Superviseur a tous les droits, commandes `debloquer_compte` et `definir_mot_de_passe`, réinitialisation par variable, ancien responsable qui garde ses campements. Outils : `verif_roles.mjs` supprimé (sans objet) ; `e2e_complet.mjs`, `verif_exploitation.mjs`, `balayage_pages.mjs` et `pentest.py` adaptés (`pentest.py` n'avait pas été mis à jour en phase 4 : routes de salaires et d'équipes ; son contrôle « jeton falsifié » visait `user_id = 1`, qui est désormais le compte lui-même : il vise maintenant un autre identifiant).
- **Vérifié** : suite backend **142/142**, puis les 9 tests de démarrage (avec la réinitialisation par variable, ajoutée ensuite) : 9/9, soit **143** tests ; `check`, `makemigrations --check` et pyflakes propres ; lint et build ; E2E **140/140** sur base fraîche ; `verifier_coherence` 207 contrôles sans écart après l'E2E ; balayage des pages sans erreur ; `verif_exploitation` **21/21** sur base neuve ; test d'intrusion interne **67/67** (instance en mode production, port 8002). L'E2E et les scripts navigateur ont tourné avant deux retouches mineures (texte d'aide du choix du responsable, réinitialisation par variable) ; lint et build refaits après.
- **Non fait** : guides utilisateur (PDF / Word, hors dépôt) **pas encore régénérés** : ils décrivent encore personnes, équipes, salaires et responsables avec compte ; `allakro_db` non migrée (`accounts.0007` en plus des migrations des phases 1 à 4) ; pas de commit, pas de déploiement.

### 15.7 Raccordement aux besoins du client (13 novembre 2026)
Revue de cohérence demandée (« les fonctionnalités sont-elles bien liées, la logique est-elle bonne ? »), puis tous les ajustements faits.
- **Statut d'une saisie : « Valide » ou « Annulé »** (au lieu de À venir / En cours / Terminé, sans objet pour un travail déjà fait : une saisie du jour restait « En cours » jusqu'au lendemain). Champ `date_fin` et recalcul des statuts supprimés ; migration `exploitation.0008_statut_valide` (anciens statuts → VALIDE). Filtre « Statut » de la page Travaux : Valide / Annulé ; colonne « Statut » retirée de la feuille Excel « Travaux » (elle n'y montrait que des valides).
- **Un seul calcul du reste à payer** : `finances/campements.situation_groupe` (reste des mois précédents + dû de la période − payé). Le tableau de bord calculait « dû du mois − payé du mois », sans les mois précédents : un paiement qui réglait un ancien reste faisait paraître le mois payé, et le taux de paiement était faux. Tableau de bord, Bilan, Excel (synthèse et bilan financier) et clôture donnent maintenant le même reste ; le taux = payé / (reste précédent + dû). Filtré sur un bloc, la situation affichée est celle de son campement (les paiements se font par campement), et l'écran le dit. `verifier_coherence` contrôle que le reste du tableau de bord est égal à celui du Bilan.
- **Libellés** : « Avances à solder » (qui comptait les achats aux particuliers pas encore soldés) devient « Achats particuliers à solder » (Bilan, Excel), pour ne plus se confondre avec l'avance versée à la saisie. Tableau de bord : « Reste à payer aux campements » (dont le reste des mois précédents).
- **Unité proposée par l'activité** : l'« unité par défaut » d'une activité était affichée mais ignorée. Elle ne prend plus que Plants ou Superficie (hectare) et présélectionne l'unité de la saisie ; migration `exploitation.0009_unite_proposee` (toutes les activités à « plants », comportement inchangé).
- **Compte du campement** (fiche `/campements/:id`, onglet « Compte », ouvert par défaut) : dû depuis le début, payé, reste ; situation mois par mois depuis le premier mois d'activité ; tous les paiements (annulés compris) avec reçu, annulation, réactivation ; bouton « Payer ». API `GET compte-campement/<id>/`. Le Bilan renvoie vers ce compte quand un campement est choisi.
- **Relevé de situation PDF** pour le responsable (`GET compte-campement/<id>/releve/?debut=AAAA-MM&fin=AAAA-MM`, bornes facultatives) : reste à payer, situation de la période et mois par mois, travaux, paiements, signatures.
- **Dernier prix proposé à la saisie** : prix de la dernière saisie valide de la même activité dans la même unité (ce campement d'abord, sinon un autre), toujours modifiable, remplacé si l'activité ou l'unité change tant qu'il n'a pas été tapé (`dernier_prix` dans `travaux/disponibilites/`).
- **Feuille Excel « Tableau par bloc »**, au format de la feuille du client : par campement, une ligne par bloc, une colonne par activité (montant du mois), prix rappelé dans l'en-tête quand il est unique (ex. « RABATAGE (20 F/plant) »), total du campement.
- **Fiche d'un bloc** : « Montant des travaux » au lieu du nombre de travaux ; « Autres dépenses du bloc », avec un lien vers le compte du campement (les paiements des travaux n'ont pas de bloc).
- **Nettoyage** : table `bilan_mensuel` supprimée (migration `finances.0015`) ; table `prevision` **conservée pour plus tard** (décision du 13 nov.) ; code du campement retiré du titre de sa fiche ; textes d'aide du formulaire de saisie retirés (demande du 13 nov.).
- **Base `allakro_db`** : sauvegardée (`alakro_sauvegardes/allakro_db_avant_raccordement_2026-11-13.dump`), migrée (`accounts.0007`, `exploitation.0008` et `0009`, `finances.0015`), puis remise à zéro (`reinitialiser_base --confirmer` : jeu propre de 3 lignes par élément, comptes conservés ; seul le compte Superviseur reste actif). Contrôle de cohérence : 81 contrôles, aucune incohérence.
- **Vérifié** : suite backend **148/148** (dont 5 nouveaux tests : même reste au tableau de bord, au Bilan et dans l'Excel ; compte du campement et relevé PDF ; dernier prix ; unité proposée ; tableau par bloc), puis les tests finances et exploitation relancés après la correction d'une assertion (54/54) ; `check`, `makemigrations --check` et pyflakes propres ; lint et build ; E2E **148/148** sur base fraîche (nouvelle étape « Compte du campement ») ; `verifier_coherence` 212 contrôles sans écart après l'E2E ; relevé PDF et classeur Excel regardés sur la base remise à zéro (trois défauts du relevé corrigés : pied de page, tirets dans les totaux, « Campement » répété).
- **Non fait** : balayage des pages, `verif_exploitation.mjs` et test d'intrusion non relancés ; guides utilisateur pas régénérés ; pas de commit ni de déploiement.

### 15.8 Avancement des travaux par bloc et activité (13 novembre 2026)
- **Demande** : suivre l'évolution des travaux par activité sur chaque bloc des campements, d'après les saisies.
- **Calcul** (`exploitation/avancement.py`, mêmes règles que le plafond) : par mois civil, par bloc et activité (et unité), cumul fait ÷ superficie (ha) ou plants du bloc, reste, nombre de saisies, montant, progression cumulée jour par jour (plusieurs saisies le même jour = un point) ; saisies annulées exclues ; blocs sans saisie listés. Historique d'un bloc sur 6 mois (1 à 24).
- **API** : `GET avancement-travaux/?periode=&campement_id=` (avec la liste des mois ayant des saisies) et `GET avancement-travaux/bloc/<id>/?periode=&mois=`.
- **Écran** : menu Travaux > **Avancement** (`/avancement`) et onglet **Avancement** de la fiche campement : un tableau par campement (une ligne par bloc, une colonne par activité : %, barre, fait / capacité) ; un clic sur un bloc montre la courbe du mois, ses saisies et les 6 derniers mois.
- **Vérifié** : 6 tests backend (`tests_avancement.py`) ; lint et build ; `outils_tests/verif_avancement.mjs` 10/10 sur base de démonstration (page, menu, chiffres = API, détail, onglet de la fiche, mobile 390 px sans débordement, thème sombre, aucune erreur API ni JavaScript) ; `balayage_pages.mjs` inclut désormais `/avancement`.
- **Non fait** : suite backend complète non relancée après cet ajout (seuls les tests de l'avancement) ; E2E non relancé.

### 15.9 Saisie simple, unités libres, rapport du mois (16 novembre 2026)
- **Demande** : formulaire simple ; unités plants, kg, ha, jours, m², litre ; activité, désignation et catégorie de dépense tapées ou choisies sans les créer avant ; en fin de mois, un rapport comme la feuille « Rapport du mois de … » (rubriques, désignations, coût unitaire, nombre, coût total, coût par rubrique, cumul), lisible par un non-technicien. Plus les remarques de la recette : 2.3 (message bref), 3.1 (code caché, libellé + unité), 4.1 (tout visible, erreurs tout de suite).
- **Unités** (`core/unites.py`) : plants, kg, ha, jours, m², litre pour les travaux, les dépenses et les achats. Seules plants et hectare ont un plafond (le bloc) ; les autres ne sont pas limitées et n'imposent pas d'unité pour le mois. L'avancement montre la quantité faite (sans %) pour une unité sans plafond.
- **Activité tapée** (`exploitation/activites.py` : `activite_saisie`, `enregistrer_activite`) : saisie groupée et modification acceptent `activite` (nom) ; une activité existante est reprise (casse et accents ignorés, réactivée si besoin), un nom nouveau crée l'activité (en majuscules, avec l'unité de la saisie) seulement si la saisie est enregistrée. « AUTRE » refusé (écrire le vrai nom). `disponibilites` accepte `activite` ou aucune activité (les blocs s'affichent dès le choix du campement).
- **Catégorie tapée** (`finances/serializers.py` : `categorie_saisie`) : `categorie_libelle` sur une dépense ; reprise ou création. `GET depenses/designations/` : désignations déjà saisies (catégorie, unité, dernier prix) proposées pendant la frappe. Formulaire de dépense : désignation, catégorie, quantité, unité, prix → montant.
- **Formulaire de saisie d'activité** : tous les champs visibles dès l'ouverture ; ligne « À compléter : … » en permanence ; erreurs de prix et de quantité dès la frappe.
- **Activités et catégories** : code masqué ; une activité = libellé + unité.
- **Bloc** (2.3) : « Minimum 1 000 plants : déjà saisis sur ce bloc en un mois. »
- **Rapport du mois** (`finances/rapport_mois.py`) : rubriques « Travaux des campements » (par activité et unité), « Achats aux particuliers », puis une par catégorie de dépense saisie ; coût unitaire (moyenne si les prix varient), nombre, coût total, coût de la rubrique, total du mois, cumul depuis janvier ; situation des campements (travaux, payé, reste). Les paiements de campement et règlements d'achats ne sont pas comptés une seconde fois. Écran **Rapports > Rapport du mois** (`/rapport-mois`), PDF (`GET rapport-mois/pdf/`), et première feuille du classeur Excel.
- **Vérifié** : suite backend 162 tests (8 nouveaux dans `finances/tests_rapport_mois.py` ; anciens tests adaptés : kg désormais accepté, nouveau message du bloc, feuille « Rapport du mois » en tête du classeur) ; lint et build ; E2E 148/148 (adapté au nouveau formulaire) ; `outils_tests/verif_saisie_simple.mjs` 17/17 (tout visible, « À compléter », activité nouvelle créée, kg sans plafond, code masqué, dépense 40 × 650 avec catégorie nouvelle, rapport = API, PDF, mobile 390 px, thème sombre, aucune erreur).
- **Non fait** : guides PDF/Word non régénérés ; plan de recette non mis à jour pour ces changements.

### 15.10 Une unité par activité, travaux dans les dépenses, rapports centralisés, refonte visuelle (17 novembre 2026)
- **Une activité = une seule unité** (`activites.verifier_unite`) : une activité existante impose son unité (saisie groupée et modification ; message « RABATAGE se mesure en plants. ») ; une activité tapée pour la première fois prend l'unité de cette saisie ; l'unité d'une activité ne change plus si des saisies valides existent dans une autre. Interface : le choix de l'unité est verrouillé pour une activité connue. Migration `exploitation.0010` : chaque activité prend l'unité de sa dernière saisie valide.
- **Travaux comptés dans les dépenses** (`finances/depenses_travaux.py`, signaux dans `finances/apps.py`) : chaque saisie valide = une dépense « Travaux des campements » (CAT-TRV) au même montant, date, bloc, quantité, unité et prix ; annulée ou supprimée, sa dépense disparaît. Statut : « À payer » / « Avance » (payé en partie) / « Payée », les paiements valides du campement étant imputés aux travaux les plus anciens d'abord. Les paiements de campement ne créent plus de dépense (CAT-SAL supprimée). Migration `finances.0016` (dépenses des travaux existants, statuts, suppression des dépenses de paiement). Tableau de bord, Bilan, Excel : nature « Travaux des campements » / « Hors travaux » ; « Récapitulatif des charges » sans double compte ; nouveaux indicateurs `depensesAPayer`, « Pas encore payées ».
- **Rubriques** : champ `rubrique` des catégories (Dépenses plantation / Prévisions), modifiable dans Catégories et proposé pour une catégorie nouvelle tapée dans une dépense.
- **Rapport du mois refait** (`finances/rapport_mois.py`) : colonnes de la feuille du client (Rubriques, Désignations, Coûts unitaires, Nombres, Coûts totaux, Coût / rubrique, Cumul) ; rubrique → groupes par catégorie (bandes de couleur) ; achats par vendeur et produit (« acompte » si payé en partie) ; total = dépenses du mois ; cumul depuis janvier ; « Fait à …, le … » et signataire (paramètres `lieu`, `signataire`, `date_signature`). PDF A4 paysage épuré.
- **Documents à imprimer centralisés** : une seule entrée « Rapports à imprimer » (`/rapport-mois`, onglets Rapport du mois / Relevé d'un campement / Classeur Excel) ; `/rapports` y renvoie ; la fiche campement envoie vers l'onglet Relevé. `RapportsPage.jsx` supprimée.
- **Refonte visuelle** (styles partagés) : fond neutre (gris chaud) au lieu du beige, en-tête blanc (le vert reste sur la barre latérale), cartes à filet net, en-têtes de page et indicateurs plus lisibles ; mode sombre adapté.
- **Vérifié** : backend 162/162 ; lint, build ; E2E 148/148 (adapté) ; `verif_saisie_simple.mjs` 17/17 ; nouveau `verif_rapports_design.mjs` 19/19 (dépenses des travaux, unité verrouillée, menu et onglets, colonnes, total = tableau de bord, « Fait à », PDF, relevé depuis la fiche campement, 390 px, sombre) ; migration essayée sur une copie de `allakro_db` puis appliquée à `allakro_db` (sauvegarde `alakro_sauvegardes/allakro_db_avant_travaux_depenses_2026-11-17.dump`), `verifier_coherence` : aucune incohérence.

### 15.15 Gestion du quotidien, liste et fiche des campements, personnel (21 novembre 2026)
- **« Exploitation » devient « Gestion du quotidien »** (menu latéral) : la « Vue d'ensemble » (arbre) est supprimée (page `ExploitationPage` et `ArbreExploitation`). Une **barre de navigation commune** (`NavGestion.jsx`, `GestionLayout`) réunit, du plus utilisé au moins utilisé : **Campements, Travaux, Dépenses, Blocs, Personnel, Plantations** ; la liste déroulante **Rapports** (Bilan mensuel, Rapports à imprimer) reste à droite. Chaque onglet est une vraie page (adresse propre) ; Travaux et Dépenses restent aussi dans le menu latéral ; la section « Rapports » du menu latéral est supprimée. `/exploitation` et `/personnes` renvoient vers `/campements` et `/personnel`. Sur téléphone, la barre défile et « Rapports » se réduit à son icône.
- **Personnel** (nouvelle page `/personnel`) : les personnes de l'exploitation (responsables de campement, compte de connexion) ; ajout, modification (nom, téléphone, actif) et suppression ; chaque responsable renvoie vers son campement.
- **Campements** : la liste donne, par campement, le responsable (et son téléphone), le terrain (blocs, superficie, plants) et la situation du mois (travaux, dépenses, reste à payer) ; 5 indicateurs en tête. API `campements-apercu/` (`finances/apercu_campements.py`).
- **Fiche d'un campement** : statistiques, **liste des travaux** (mois en cours par défaut, mois au choix) et, à côté, le **résumé des mois passés** (dépenses de chaque mois : travaux et autres, reste ; un clic affiche les travaux de ce mois) ; onglets Blocs, Paiements (relevé PDF) et Informations. API `campements-apercu/<id>/` : seuls les mois où il s'est passé quelque chose figurent.
- **Stock** : un produit se crée **sans campement** (plus de quantité de départ : le stock entre par un mouvement « Entrée » dans un campement) ; `verifier_coherence` contrôle aussi qu'aucun stock n'est négatif **dans un campement**.
- **Nettoyage de la base réelle** (`allakro_db`, sauvegarde `allakro_db_avant_nettoyage_donnees_2026-11-21.dump`) : le travail resté « À payer » (OUVERTURES, Bloc B1, 160 000 F) a été payé (paiement daté du jour des travaux) ; deux stocks négatifs par campement (Herbicide : −80 L à Campement Centre, −12 L à Campement Sud, hérités de l'ancien stock global) ont été régularisés par des transferts depuis Campement Nord (ajustements explicites au journal, total inchangé). Le contrôle de cohérence ne trouve plus d'incohérence (163 contrôles). Aucune donnée n'a été supprimée.
- Mots corrigés : « Mes dépenses » (accent) dans le menu.

### 15.16 Documents à imprimer mieux rangés (27 novembre 2026)
- **Par destinataire et par moment** (page `/rapport-mois`, « Documents à imprimer »), au lieu de 4 onglets : **Fin de mois · pour le patron** (Rapport du mois PDF, Classeur Excel) et **Pour les responsables de campement** (Fiche des travaux au début du mois, Relevé de situation en fin de mois). Une **carte par document** (`components/rapports/`) : titre, à qui, quand, réglages, résumé de ce qui sera imprimé, un bouton. Les liens directs `?onglet=fiche|releve|rapport|excel&campement=ID` amènent à la bonne carte, campement choisi.
- **Aperçu du rapport replié** par défaut (bouton « Afficher l'aperçu ») ; la page sert d'abord à imprimer. Aperçu extrait dans `ApercuRapportMois.jsx`.
- **Tous les campements d'un coup** : choix « Tous les campements (un seul PDF) » pour la fiche (`GET fiche-travaux/?tous=1`, une page par campement actif) et pour le relevé (`GET releves-campements/?debut=&fin=`, mois en cours par défaut). Mise en page PDF commune `recus._assembler` : plusieurs documents dans un PDF, chacun avec son en-tête et sa numérotation (« Page 1 » recommence) ; pas de nouvelle dépendance. Campements inactifs exclus ; aucun campement actif → refus clair.
- **« Fait à » et signataire enregistrés sur le serveur** : nouveau modèle `core.Parametre` (clé / valeur, migration `core.0013`), `GET/PATCH reglages-rapports/`, section « Rapports imprimés » dans Paramètres. Le rapport (écran, PDF) les reprend ; à défaut de signataire, le nom du compte signe ; un paramètre d'adresse (`lieu`, `signataire`) prime pour un tirage particulier. Plus de mémoire dans le navigateur.
### 15.17 Rapport du mois remis à la feuille du client (27 novembre 2026)
- **Mise en page de la photo du client** (PDF, aperçu, première feuille Excel) : colonnes Rubriques | Désignations | Coûts unitaires | Nombres | unité | Coûts totaux | Coût / rubrique | Cumul. Le tableau ne montre que les lignes du mois, rangées par catégorie : **Dépenses plantation** commence par **Salaires**, puis les autres catégories, puis les travaux des campements (une ligne par activité) et les achats aux particuliers ; **Prévisions** : Carburant, Loyer, Communication, Entretien, puis les autres.
- **Coût / rubrique** : un seul total pour toute la rubrique Dépenses plantation, un total par catégorie dans Prévisions (comme la feuille). **Cumul** : un seul total pour tout le tableau. **Une couleur par rubrique** : vert pour Dépenses plantation (travaux, salaires…), ambre pour Prévisions, avec deux teintes qui alternent d'une catégorie à l'autre.
- **Pied** « Fait à …, le … » et signataire juste sous le tableau (lignes plus serrées quand le tableau est long, pour que tout tienne sur la même feuille), puis la **situation des campements** (page suivante s'il n'y a plus de place). **Supprimés** (demandes du 27 nov.) : les cartes de chiffres en tête, la colonne de cumul par ligne, les tableaux « Cumul par catégorie de dépense » et « Cumul par activité (travaux des campements) » ; il n'y a plus de cumul depuis janvier dans le rapport (`cumul`, `cumul_depuis`, `cumuls_activites` retirés de l'API).
- **Catégories de Prévisions** proposées d'office : Loyer, Carburant, Communication, Entretien (puis Transport, Nourriture) ; migration `finances.0019` (ne crée que les catégories absentes). Dans `allakro_db`, « Loyer » a été créée et la catégorie existante « Entretien » (1 dépense) passée de Dépenses plantation à Prévisions ; modifiable dans « Catégories dépenses ».
- Cellules « fusionnées » faites sans fusion réelle (valeur sur la ligne du milieu du bloc, sans trait intérieur) : le tableau peut se couper d'une page à l'autre.
### 15.18 Une dépense pour tous les campements, unité « par personne » (27 novembre 2026)
- **Une seule dépense pour tous les campements** : « Tous les campements (une seule dépense) » est proposé dans le campement de toute dépense, plus seulement des prévisions (le serveur n'exige plus de campement). Elle compte dans le total de l'exploitation et dans la ligne « Tous les campements » du tableau de bord, jamais dans le total d'un campement ; le rapport du mois la reprend comme les autres lignes.
- **Unité « personnes » (par personne)** ajoutée à tous les champs unité : travaux, dépenses, activités (unité par défaut), achats aux particuliers (liste du serveur `core/unites.py`, `utils/unites.js`) et produits du stock. Le prix s'affiche « FCFA / personne ». Aucune migration (l'unité est un texte libre côté base).
### 15.19 Un seul bouton dans Dépenses (27 novembre 2026)
- **« Nouvelle dépense » fait tout** : le bouton « Ajouter une prévision » est supprimé, et il n'y a aucun bouton « Prévision » dans le formulaire (`DepenseFormulaire.jsx`) : toutes les dépenses se gèrent ensemble. Trois étapes dans l'ordre : **1 · Quoi** (catégorie, désignation), **2 · Combien** (quantité, unité, prix ; montant en bas), **3 · Où et quand** (campement ou « Tous les campements (une seule dépense) », date), puis « Plus d'options ».
- La rubrique du rapport vient de la catégorie (rappelée sous le champ : « Rubrique du rapport : Prévisions » pour Carburant) ; seule une catégorie **nouvelle** demande dans quelle rubrique la ranger (Dépenses plantation par défaut). Salaire, loyer, carburant, matériel… passent tous par ce même formulaire.
- **Vérifié** : voir le journal de suivi. `allakro_db` sauvegardée (`allakro_db_avant_reglages_rapports_2026-11-27.dump`), migration additive appliquée ; `verifier_coherence` : aucune incohérence (171 contrôles).

- **Non fait** : guides non régénérés ; plan de recette non mis à jour ; rien de commité.

### 15.11 Saisie sans avance = payée ; unité d'une activité modifiable (18 novembre 2026)
- **Sans avance, une saisie est payée en totalité** à l'enregistrement : la saisie groupée crée un paiement de campement (référence « Payé à la saisie », mode choisi dans le formulaire, champ `type_paiement`) égal au total ; avec une avance, seul le montant de l'avance est payé et le reste reste dû. Ce paiement est rattaché à ses travaux (`Travail.paiement_saisie`, migration `exploitation.0011`) et les règle en premier ; les autres paiements du campement règlent ensuite les travaux restants, les plus anciens d'abord (`depenses_travaux.actualiser_statuts`). Le paiement « en totalité » suit sa saisie (`ajuster_paiement_saisie`) : modifiée, son montant suit ; annulée ou supprimée, il baisse ou est annulé (motif « Saisie annulée ou supprimée ») ; rétablie, il revient. La création par l'API `POST travaux/` (une seule saisie) ne crée pas de paiement.
- **Statut de paiement visible** : la liste des travaux affiche « Payée », « Avance » ou « À payer » (champs `paiement_statut`, `paiement_statut_libelle`) ; « Annulé » pour une saisie annulée. Formulaire : bloc « Paiement au responsable du campement » (mode de paiement, case « Payer seulement une avance », statut prévu).
- **Unité d'une activité modifiable** : l'activité garde une seule unité, mais elle peut changer (liste des activités, ou saisie dans une autre unité : « L'activité passera en … » ; `activites.appliquer_unite` remplace `verifier_unite`). Les saisies déjà faites gardent leur unité. Le plafond mensuel garde sa règle : sur un même bloc, une activité reste dans la même unité (plants ou ha) pour le mois.
- **Données de démonstration** (`seed_allakro`, `reinitialiser_base`) adaptées : avances sur certaines saisies pour garder des restes à payer. `verifier_coherence` contrôle qu'un paiement « en totalité » vaut ses travaux valides, et que ceux-ci sont « Payée ».
- Les saisies déjà enregistrées avant ce changement ne sont pas modifiées (aucun paiement créé après coup).

### 15.12 Tout par campement, prévisions, fiche des travaux, chiffres uniformes (19 novembre 2026)
- **Plus aucun enregistrement par bloc hors travaux** : achat aux particuliers (champ `bloc` supprimé, migration `achats.0005`), mouvement de stock (`bloc` remplacé par `campement`, repris du bloc, migration `stock.0004`), dépense saisie (le bloc ne reste que sur la dépense d'un travail ; migration `finances.0017` vide le bloc des autres dépenses). API : `campement_id` en écriture à la place de `bloc_id` ; filtres `bloc_id` retirés (dépenses, achats, stock, tableau de bord, rapports). Les travaux gardent leur bloc (plafonds, fiche).
- **Prévisions** : bouton « Ajouter une prévision » dans Dépenses ; une prévision est une dépense d'une catégorie de la rubrique « Prévisions » ; son campement peut être « Tous les campements » (`Depense.campement` facultatif, seulement pour une prévision). Filtre « Rubrique » ; champ `rubrique` dans l'API ; tableau de bord : ligne « Tous les campements » dans les dépenses par campement, nouveau `depensesParRubrique` (le Bilan le propose à la place de « par bloc »).
- **Catégories proposées d'office** (`finances/categories.py`, installées par la migration) : Salaires, Produits phytosanitaires, Engrais, Matériel et outillage, Entretien et réparations (Dépenses plantation) ; Carburant, Transport, Communication, Nourriture (Prévisions). Une catégorie déjà présente n'est ni recréée ni modifiée.
- **Fiche des travaux** (`finances/fiche_travaux.py`, `GET fiche-travaux/[?campement_id=]`) : fiche VIERGE (une feuille A4) remise au responsable au début du mois : campement imprimé s'il est choisi ; nom et contact du responsable, mois et lignes (date, bloc, activité, quantité, unité, total en FCFA, observations) et ligne « Total » de la fiche à remplir à la main ; signatures. Rien de prérempli (ni responsable, ni travaux, ni montants). Onglet « Fiche des travaux » dans Rapports à imprimer (campement facultatif : sinon fiche entièrement vierge) ; boutons depuis Travaux et la fiche du campement.
- **Chiffres uniformes** : `core/formats.py` (serveur) et `utils/format.js` (interface) appliquent le même format partout : séparateur de milliers (espace fine), virgule, montants au franc, prix unitaires et quantités à 2 décimales au plus (« 12,5 FCFA / plant », « 1 000 plants »), dates jj/mm/aaaa, pourcentages « 50 % ». Reçus, relevé, fiche, rapport du mois, Excel, messages d'erreur et journal l'utilisent (les PDF remplacent l'espace fine par une espace insécable, que leur police sait afficher).
- **Rapport du mois PDF** : le tableau se coupe proprement d'une page à l'autre (plus de fusion sur toute la hauteur) ; le cumul est sur la ligne « Total du mois ». Reçus : « Arrêté à la somme de » sur le reçu d'achat, cases de signature plus hautes ; pied de page commun « édité le … ».
- **Textes d'aide retirés** des formulaires et écrans (indices sous les champs, phrases d'explication) ; seuls restent les indications calculées (densité de plants, écart d'inventaire, changement d'unité d'une activité). Menu : « Tableau de bord ».
- **Vérifié** : backend 165/165 ; lint, build ; E2E 163/163 ; `verif_saisie_simple` 17/17 ; `verif_rapports_design` 19/19 ; PDF rendus et relus ; captures 1440 et 390 px sans débordement ; `allakro_db` sauvegardée (`alakro_sauvegardes/allakro_db_avant_campements_2026-11-19.dump`), migration essayée sur une copie puis appliquée, `verifier_coherence` sans incohérence. Puis, à la demande : catégorie « Carburant » passée en rubrique Prévisions dans `allakro_db` (sauvegarde `allakro_db_avant_carburant_previsions_2026-11-19.dump`).

### 15.13 Un nouveau mois n'affiche que ses données (19 novembre 2026)
- **Listes** (Dépenses, Travaux, Achats particuliers, Mouvements de stock) : filtre de période « Mois en cours » par défaut (`PERIODE_DU_MOIS` dans `FiltrePeriode.jsx`) ; « Réinitialiser » y revient ; « Mois précédent », période personnalisée et « Toutes les périodes » restent proposés. Indicateurs de ces pages calculés sur la même période.
- **Tableau de bord et Bilan mensuel** : sans période choisie, le mois en cours (même vide) au lieu du dernier mois disposant de données ; le mois en cours figure toujours dans la liste des mois (`periodes_disponibles`). Rapport du mois et Avancement partaient déjà du mois en cours.
- **Fiche d'un bloc** : travaux, indicateurs et statistiques du mois choisi (mois en cours par défaut).
- Inchangés, par nature : le compte d'un campement (situation mois par mois, tous ses paiements) et le reste à payer, qui reporte les mois précédents.
- **Vérifié** : backend 166/166 (nouveau test : tableau de bord sur le mois en cours, même vide) ; lint, build ; E2E 164/164 ; `verif_saisie_simple` 17/17 ; `verif_rapports_design` 19/19 ; captures sans débordement. Aucune migration.

### 15.14 Nettoyage : plus d'avance ni d'Avancement, codes masqués, mois passés, stock par campement, cumuls, « Autre » (21 novembre 2026)
- **Plus d'avance à la saisie** : toute saisie est payée en totalité au responsable à l'enregistrement (mode de paiement seul), par un paiement **daté du jour des travaux** (une saisie d'un mois passé est payée dans ce mois-là). Supprimés : `AvanceSaisieSerializer`, le champ `avance` de la saisie groupée, `PaiementCampement.est_avance` (migration `finances.0018` : les anciennes avances restent des paiements du campement, détachés de leur saisie), les mentions « Avance à la saisie » (Bilan, compte du campement, dépenses, reçus). Le statut `AVANCE` d'une dépense s'affiche « Payée en partie » (achats réglés en plusieurs fois, anciens travaux). Bouton « Payer » retiré du Bilan et de la fiche du campement (fenêtre `PaiementCampementModal` supprimée) ; l'API des paiements reste pour d'anciens restes dus (reçu, annulation, réactivation toujours visibles).
- **Section Avancement supprimée** : page, onglet de la fiche du campement, menu, service, API `avancement-travaux/` et ses tests.
- **Codes masqués partout** : plus de champ « Code » ni « Référence » auto dans les formulaires (plantation, campement, produit, achat, activités, catégories), ni de code dans les listes, fiches, titres et messages ; colonnes « Code » (stock), « Référence » (achats) et « N° reçu » retirées du classeur Excel. Les codes restent attribués en base ; le reçu PDF garde son numéro. API `prochain-code/` et `AutoCodeInput` supprimés.
- **Mois passés** : travaux et dépenses s'enregistrent à toute date non future d'un mois non clôturé ; le mois est rappelé sous la date ; après l'enregistrement, la liste passe à ce mois (`periodePourDate`).
- **Stock par campement** : chaque mouvement a un campement (`stock.0005`, campement obligatoire) ; une sortie est bornée par le stock du campement ; quantité de départ d'un produit = entrée dans un campement choisi ; liste des produits avec le détail par campement, filtre campement (stock, valeur, état de ce campement) ; alertes par campement (page Stock, tableau de bord, notification) ; feuille Excel « Stock » par campement et produit. Correctif : la fenêtre « Mouvement » envoyait des types invalides (« ENTREE EN STOCK »).
- **Rapport du mois** : colonne « Cumul depuis janvier » par activité (travaux, y compris les activités sans saisie ce mois-ci) et par catégorie de dépense ; tableau « Cumul par catégorie de dépense » ; la somme des cumuls = cumul général (PDF, aperçu, Excel).
- **Activité « Autre »** : proposée en fin de liste ; un champ « Préciser l'activité » apparaît ; le nom précisé devient l'activité affichée.
- **Vérifié** : backend 164/164 ; lint, build ; E2E 175/175 ; `verif_saisie_simple` 17/17 ; `verif_rapports_design` 22/22 ; PDF du rapport rendu et relu ; captures 1440/390 px sans débordement. `allakro_db` sauvegardée (`allakro_db_avant_nettoyage_avances_2026-11-21.dump`), migration essayée sur une copie puis appliquée ; `verifier_coherence` : aucune incohérence.


Guide PDF + Word (51 pages, parties Super admin / responsable) et guide « Super admin seul » (47 pages) créé dans `Desktop\Guide ALLAKRO\` (volontairement hors GitHub, dépôt public). Captures automatiques sur base de démo (`source\captures.mjs`). Correctif lié trouvé pendant les captures : animation d entrée de page en fill-mode `backwards` (les fenêtres plein écran étaient cassées avec `both`).

### 15.20 Situation des blocs, design de Gestion du quotidien, aperçus, classeur Excel réorganisé (30 novembre 2026)
- **Situation de chaque bloc sur sa ligne** : `GET blocs-apercu/[?campement_id=]` (`apercu_campements.apercu_blocs`, une requête sur les travaux du mois et une sur l'historique, pas de requête par bloc) donne pour chaque bloc le terrain, les travaux du mois (nombre, montant, trois activités au plus + « +n »), la dernière saisie et le total des saisies. La liste **Blocs** affiche Terrain, Travaux du mois, Activités du mois, Dernière saisie, Statut ; l'onglet **Blocs** de la fiche d'un campement affiche les mêmes colonnes (`components/exploitation/SituationBloc.jsx`). Un bloc sans saisie ce mois-ci : « Aucun travail ce mois-ci ».
- **Gestion du quotidien, plus soigné** : la barre devient une barre flottante à pastilles (onglet ouvert plein vert foncé, survol clair, « Rapports » à droite, libellé de section sur grand écran). **Campements** : une carte par campement par défaut (nom, plantation, responsable et téléphone, Blocs / Superficie / Plants, travaux et dépenses du mois, barre payé / à payer avec « Soldé » ou « Reste … », actions « ⋯ ») ; bouton **Cartes / Liste** (la liste reste le tableau triable ; le choix est mémorisé dans le navigateur, `allakro.vue-campements`) ; recherche sur les cartes.
- **Aperçu de chaque fiche** : **Fiche des travaux**, **Relevé de situation** (un campement ou tous) et **reçu d'un paiement** s'ouvrent dans une fenêtre avant l'impression (`ApercuPdf.jsx`, `useApercuPdf` : le PDF est demandé une fois, « Télécharger le PDF » enregistre ce même fichier ; `api.blob` renvoie le fichier sans l'enregistrer). **Rapport du mois** : aperçu à l'écran déjà existant. **Classeur Excel** : bouton « Aperçu » (`GET rapport/apercu/`, `rapports/apercu.py`) : une pastille par feuille, les 8 premières lignes de chaque tableau déjà mises en forme (espaces fines, dates jj/mm/aaaa, totaux), le reste est dans le fichier.
- **Classeur Excel réorganisé, sans surcharge** : **9 feuilles** (+ Journal pour le super admin) au lieu de 12 : Synthèse · Rapport du mois · Bilan financier · **Campements** (situation + paiements versés ; remplace « État par campement » et « Paiements campements ») · **Blocs** (même présentation que la feuille du client, une ligne par bloc même sans travaux, colonne par activité ; remplace « Tableau par bloc » et « Exploitation ») · Travaux · Dépenses · Achats particuliers · **Stock** (état par campement + mouvements de la période ; remplace « Mouvements de stock »). Synthèse : 3 chiffres par thème. Bilan : 4 tableaux (rubrique et catégorie, campement, règlement, total des charges). Feuilles de détail : le campement seul (le responsable est dans « Campements »), colonnes « Période », « Activité », « Téléphone » retirées. **Retiré** : le tableau croisé « Tableau par bloc » du classeur n'existe plus (la feuille « Blocs » le remplace).
- **Vérifié** : backend 170/170 (tests du classeur adaptés + `blocs-apercu` + aperçu du classeur) ; lint ; build ; `verif_gestion_apercus.mjs` (nouveau, 30 contrôles : barre, cartes, liste mémorisée, blocs, trois aperçus PDF, aperçu du classeur, mobile 390 px sans débordement). Aucune migration ; `allakro_db` non touchée.

- **Fiche d'une saisie : plus de bouton « Paiement du campement »** (30 nov. 2026, suite) : une saisie faite par le formulaire est payée en totalité à l'enregistrement, il n'y a donc rien à payer depuis la fiche. Le bouton qui renvoyait vers le Bilan mensuel est remplacé par « Fermer », et le texte de la fiche dit « Saisie payée à l'enregistrement » (ou renvoie au compte du campement si la saisie n'est pas payée : ancienne saisie, ou créée par l'API simple `POST /travaux/`, qui ne crée pas le paiement automatique). Commentaires de `TravauxPage` et des colonnes alignés. Aucun formulaire de paiement manuel n'existait déjà plus dans l'interface (Bilan, fiche campement) ; le Bilan garde les reçus, l'annulation et la réactivation. `e2e_complet.mjs` : 202/202 (contrôle de la fiche adapté + une fiche de saisie payée ; le choix Cartes/Liste mémorisé est remis à zéro avant le contrôle des cartes).

### 15.21 Rapport du mois : rubriques Travaux et Salaires, message de connexion lente, aperçu du reçu d'achat (1er décembre 2026)
- **Rapport du mois** : une première version avait fait de Travaux et de Salaires des rubriques ; corrigé le jour même (§15.22) : il n'y a que **deux rubriques**, Dépenses plantation et Prévisions.
- **Message de connexion lente** : si une attente (requête ou chargement de page) dure plus de 5 s sans interruption, un bandeau « Connexion au serveur, quelques secondes… » s'affiche en haut de l'écran (`ChargementGlobal.jsx`) ; il disparaît dès que tout est terminé. Pensé pour le réveil du serveur gratuit. Une longue génération de fichier peut aussi l'afficher.
- **Aperçu du reçu d'un achat particulier** : bouton œil « Aperçu du reçu » sur chaque ligne et bouton « Aperçu » dans la fenêtre « Achat enregistré » (`GET achats-particuliers/<id>/recu/` affiché dans la fenêtre d'aperçu PDF, avec « Télécharger »).
- **Vérifié** : backend `apps.finances` 56/56 (tests du rapport adaptés) ; lint ; `verif_rubriques_lenteur.mjs` (nouveau : Salaires juste après Travaux, aperçu à l'écran, PDF, aperçu du classeur, message à 5 s puis disparition) ; `e2e_complet.mjs` (contrôle de l'aperçu du reçu d'achat ajouté) ; `verif_rapports_design.mjs` adapté aux nouvelles rubriques.

### 15.22 Rapport du mois à deux rubriques, classeur Excel en grandes bases (1er décembre 2026)
- **Rubriques du rapport du mois (aperçu, PDF, Excel)** : deux rubriques seulement. **Dépenses plantation** = les catégories liées aux dépenses de la plantation, dans cet ordre : **Travaux des campements** (une ligne par activité), **Salaires**, **Achats aux particuliers** (une seule ligne : le cumul de tous les achats, sans détail par vendeur), puis les autres catégories (engrais, entretien et réparations…). **Prévisions** = Carburant, Loyer, Communication, Équipement, puis les autres catégories. Un salaire enregistré a donc sa propre catégorie, juste après les travaux, au lieu de se mélanger à eux. Totaux inchangés (un « Coût / rubrique » pour Dépenses plantation, un par catégorie pour Prévisions).
- **Catégories proposées d'office** : « Entretien » (Prévisions) est remplacée par « Équipement » (Prévisions) ; l'entretien est une dépense de plantation (« Entretien et réparations »). Seules les nouvelles installations sont touchées : **une catégorie « Entretien » déjà présente dans une base garde sa rubrique** (on la change depuis « Catégories dépenses »). Aucune migration de données.
- **Classeur Excel** : **bordures sur toutes les cellules** de tous les tableaux (couleur gris-vert) ; **feuille « Journal » supprimée** (la page Journal de l'administration reste) ; **chaque feuille est une grande base à plat avec filtres** : Blocs = tous les blocs de tous les campements dans un seul tableau (colonne Campement, une colonne par activité ; le prix de l'activité est dans « Travaux »). **Le Bilan financier reste en quatre tableaux séparés, comme avant** (rubrique et catégorie, campement, règlement, total des charges : demande du jour). Autres feuilles à plusieurs tableaux, parce que leurs colonnes n'ont rien en commun : **Campements** (situation, puis paiements) et **Stock** (état, puis mouvements) ; chaque tableau a ses propres filtres (tableaux Excel). La feuille « Rapport du mois » n'a plus de second tableau (la situation des campements est dans « Campements ») et n'a pas de filtre.
- **Feuille « Rapport du mois »** : cellules fusionnées en hauteur et colorées comme le PDF : rubrique (teinte forte vert / ambre), catégorie et coût par catégorie (deux teintes douces qui alternent), « Coût / rubrique » (une fusion par rubrique ou par catégorie dans Prévisions) et un grand « Cumul » fusionné sur tout le tableau.
- **Test corrigé** : `test_validations_depense` interrogeait le mois en cours alors que sa dépense est datée d'« hier » : il échouait le 1er de chaque mois.
- **Vérifié** : voir le détail dans le compte rendu de la session ; le rendu visuel dans Excel n'a pas été vérifié (pas d'Excel ni de LibreOffice sur le poste) : seule la structure du fichier l'a été.
