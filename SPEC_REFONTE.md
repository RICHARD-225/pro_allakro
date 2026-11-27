# Refonte client ALLAKRO — spécification (version 3, 5 novembre 2026)

Statut : **cadrage, aucun code écrit**. La version 3 remplace le « tarif par activité » (décision 6) par la **saisie d'une activité avec unité, quantité et prix choisis à chaque fois** : voir la section 0, qui prévaut sur tout ce qui la contredit plus bas.

## 0. Saisie d'une activité (version 3, demande du client)

**Principe** : un bloc a une superficie (ha) et un nombre de plants. Une activité est mesurée **soit en hectares, soit en plants**, au choix à chaque saisie. Aucun prix n'est défini à l'avance.

**Déroulé de la saisie** (écran « Nouvelle saisie », vide au départ) :
1. Choisir le **campement** → la liste de ses **blocs** apparaît (nom + superficie + plants).
2. Cocher les **blocs** concernés par l'activité (un ou plusieurs).
3. Choisir l'**activité** (Rabattage, Ouverture…) et la **date** (jour par défaut, jamais dans le futur).
4. Choisir l'**unité** : *Superficie (hectare)* ou *Plants*.
5. Pour chaque bloc coché : renseigner la **quantité effectuée** (en ha ou en plants selon l'unité).
6. Renseigner le **prix unitaire** (F par ha ou par plant).
7. Le **montant** de chaque bloc = quantité × prix s'affiche tout de suite ; le **total du campement** s'additionne en bas.

**Plafond** (par bloc, activité, unité et mois, travaux annulés exclus) :
- unité hectare → le cumul ne dépasse pas la **superficie du bloc** ;
- unité plants → le cumul ne dépasse pas le **nombre de plants du bloc** ;
- dépassement → **message d'erreur explicite, propre à chaque cas** et enregistrement bloqué :
  - « Superficie dépassée : 30 ha saisis sur Bloc 2, qui n'en compte que 25 ha (déjà traités ce mois : 10 ha ; reste 15 ha). »
  - « Plants dépassés : 9 000 plants saisis sur Bloc 2, qui n'en compte que 8 050 (déjà traités ce mois : 0 ; reste 8 050). »

**Ce que cela change par rapport à la v2** :
- l'activité n'a **plus de tarif ni d'unité attachés** (c'est une simple liste de noms) ; le prix est saisi et **figé dans le travail** ;
- le travail n'enregistre **qu'une quantité dans une unité** (ha ou plants), et non plus les deux (décision 9 remplacée) ;
- les plants ne sont plus « pré-remplis avec le total du bloc » (R3) : la quantité est **proposée = le reste disponible** du bloc, modifiable ;
- le modèle existant convient déjà (le travail porte quantité, unité, prix unitaire, montant) : pas de nouvelle table pour cette partie.

**Confirmé le 5 nov. (Q1 à Q4 : oui)** (recommandation entre parenthèses) :
- **Q1** Seulement ha et plants ? Les litres et kilos de la décision 6 disparaissent, car on ne peut pas les plafonner. (Oui.)
- **Q2** Même activité, même bloc, même mois, mais une saisie en ha puis une autre en plants : deux plafonds séparés risquent de compter deux fois le même terrain. (Imposer la même unité pour une activité sur un bloc dans le mois.)
- **Q3** Dans une saisie groupée : une seule activité, une seule unité, un seul prix pour tous les blocs cochés, seule la quantité change par bloc. (Oui.)
- **Q4** Le plafond se calcule sur le mois de la **date saisie** (mois civil). (Oui.)
Suivi d'avancement : `SUIVI_CLIENT.md`.

## 1. Décisions validées

| # | Décision |
|---|---|
| 1-2 | Les données actuelles sont des essais : **repartir d'une base propre** (aucune reprise d'historique). Sauvegarde avant, par précaution. |
| 3 | **Période = mois civil.** |
| 4 | Le paiement d'un campement peut être **total ou partiel**. |
| 5 | **Plusieurs paiements possibles dans le mois** ; la date du jour est reprise ; le dû se **cumule** au fil des saisies jusqu'au changement de mois. |
| 6 | **Tarif par activité**, dans l'unité voulue : plant, hectare, litre, kg, etc. |
| 7 | **Un seul utilisateur** (le Super admin) ; l'application ne recueille que les informations des responsables de campement. |
| 8 | Le nom du bloc s'affiche **avec sa superficie** ; sans le code. |
| 9 | Un travail enregistre **les deux** : superficie et nombre de plants. |
| 10 | Le résultat attendu est l'**état par campement** de la section 2, **visualisé dans le bilan mensuel**, sous une forme plus claire et plus lisible qu'une matrice (section 6). |
| 11 | **La superficie reste obligatoire pour un bloc** : les « ? » de la feuille sont un oubli de saisie, pas un cas réel. La règle actuelle ne change pas. |
| 12 | **Saisie groupée** par campement : validée. |
| 13 | Un reste non payé **n'expire pas** : il se paie quand on veut, il est reporté de mois en mois. |
| 14 | **Retenues (ponctions) et avances : supprimées.** |
| 15 | Date d'un paiement : **le jour par défaut, modifiable dans le mois, jamais dans le futur.** |
| 16 | Le compte unique porte **le mot du client : « Superviseur »** (à la place de « Super admin »). |

## 2. Résultat attendu (feuille du 05/10/2026, campement 1)

| Bloc | Superficie | Plants | Rabattage (20 F/plant) | Ouverture (15 F/plant) |
|---|---|---|---|---|
| Bloc 1 | 2 ha | 1 000 | 20 000 | 15 000 |
| Bloc 2 | 25 ha | 8 050 | 161 000 | 120 750 |
| Bloc 3 | 33 ha | 9 131 | 182 620 | 136 965 |
| Bloc 4 | 46 ha | 4 810 | 96 200 | 72 150 |
| Nouveau Coin | ? | 762 | 15 240 | 11 430 |
| Amacad B | ? | 5 465 | 109 300 | 81 975 |
| **Total** | | | **584 360** | **438 270** |

Chiffres **recalculés et exacts** (plants × tarif ; totaux 584 360 et 438 270). Total général du campement : **1 022 630 F**.

À noter : c'est une **matrice** (une ligne par bloc, une colonne par activité), et deux blocs n'ont **pas de superficie connue** (« ? »).
Cet état doit exister dans l'application **et** dans l'Excel, pour une période choisie (jour, mois).

## 3. Modèle cible

- **Activité** : nom + **tarif** + **unité du tarif** (plant, ha, L, kg, autre). Modifiable par le Super admin.
- **Travail** : un bloc, une activité, une date, une **quantité** (dans l'unité de l'activité), un **tarif figé à la saisie**, un **montant = quantité × tarif**, plus superficie traitée et nombre de plants.
- **Paiement de campement** : un campement, une date, un montant, un mode ; **reçu PDF au nom du responsable** ; crée automatiquement une dépense.
- **Situation mensuelle d'un campement** (calculée, non saisie) : dû (somme des travaux du mois) − payé = reste, avec le reste des mois précédents.
- **Responsable de campement** : nom + téléphone, **sans compte**.
- **Un seul compte** pour se connecter.

## 4. Règles métier

- **R1** Le code d'un bloc n'est jamais affiché (application, Excel, reçus) ; il reste en base. Quand deux campements ont un « Bloc 2 », le campement est montré à côté.
- **R2** Montant d'un travail = quantité × tarif de l'activité **au jour de la saisie** (un changement de tarif ne modifie pas l'existant).
- **R3** Les plants sont **pré-remplis avec le total du bloc** et modifiables ; pour un travail partiel, ils sont proposés = hectares traités × densité du bloc.
- **R4** Plafonds, **cumulés par activité, bloc et mois**, travaux annulés exclus : superficie traitée ≤ superficie du bloc et plants ≤ plants du bloc. La superficie du bloc est toujours connue (obligatoire).
- **R5** Paiement d'un campement : plusieurs par mois, total ou partiel, jamais supérieur au reste, annulable ; chaque paiement a son reçu.
- **R6** Un reste non payé est **reporté sans limite de durée** et se paie quand on veut ; l'état du mois affiche « reste des mois précédents » à part.
- **R7** Un seul compte, nommé « Superviseur » ; plus de droits par campement. Le rôle « Superviseur » actuel (comptes par campement) devient inutile : à retirer en phase 5.

## 5. Ce qui disparaît / ce qui reste

| Disparaît | Reste (adapté) |
|---|---|
| Écran **Personnes**, fonctions, matricules | Responsable de campement (nom, téléphone) |
| **Équipes**, chef d'équipe, participants d'un travail | Travaux (par bloc) |
| **Rémunérations** (par personne), rémunération manuelle, avance d'un travail | **Paiements de campement** (section Salaires renommée et simplifiée) |
| Règles de rémunération, lignes de salaire, ponctions | Dépenses (une par paiement, automatique) |
| Page Utilisateurs, périmètres par campement (masqués d'abord) | Stock, achats aux particuliers, clôture mensuelle, bilan |
| Code de bloc à l'écran | Tableau de bord : indicateurs réécrits (dû / payé / reste du mois) |

## 6. Présentation de l'état dans le bilan mensuel (choisie le 7 nov. 2026 : tableau + graphiques)

Ordre de la page « Bilan mensuel » :

1. **Choix** : mois, puis campement (ou « Tous les campements »).
2. **Quatre chiffres** : *dû du mois* · *payé* · *reste à payer* · *reste des mois précédents*.
3. **Tableau (vue unique)**, une ligne par bloc et par activité du mois :
   `Bloc | Campement | Superficie | Plants | Activité | Quantité (+ unité) | Prix unitaire (/ plant ou / ha) | Total`.
   Total = quantité × prix unitaire. « Tous les campements » : sous-total par campement, puis total général.
4. **Graphiques** :
   - un campement : *coût par bloc* (barres réparties par activité), *coût par activité* (avec part du total), *payé / reste* ;
   - tous les campements : *coût par campement* (réparti par activité) et *payé / reste par campement*.
5. **Paiements du mois** avec le bouton « Payer » (un campement doit être choisi).

L'Excel reprend le même tableau : une feuille par campement et une feuille de synthèse.
Les vues « par activité » et « par bloc » en cartes sont abandonnées.

Correction de l'exemple du client (capture du 7 nov.) : *Bloc 1, 50 ha, 1 000 plants, rabattage, prix 100, total 1 100* — le total
n'est pas quantité × prix (1 100 = 1 000 + 100). Avec 1 000 plants × 100 F = **100 000 F** ; avec 50 ha × 100 F = **5 000 F**.
D'où les colonnes **Quantité** et **unité**, indispensables pour savoir sur quoi s'applique le prix.

## 7. Phases

| Phase | Contenu | Vérification |
|---|---|---|
| 0 | Cadrage, validation des points ci-dessus, sauvegarde, marque Git, branche `refonte-client` | Spécification validée |
| 1 | Nom du bloc seul (application + Excel) ; masquage Utilisateurs/périmètres ; compte unique renommé « Superviseur » | Tests + captures |
| 2 | Saisie d'activité (section 0) : unité ha/plants, quantité, prix saisi, montant calculé ; plafonds cumulés et messages d'erreur ; saisie par campement avec choix des blocs | Tests des règles écrits en premier (plafonds, messages, cumul, annulation) |
| 3 | Paiements de campement, situation mensuelle, **état par campement** (écran + Excel), reçu PDF, saisie groupée | Test de bout en bout + comparaison avec la feuille du client |
| 4 | Suppression des personnes, équipes, rémunérations (écrans, code, tables) | Base propre, tous tests |
| 5 | Nettoyage, documentation, guides régénérés | Revue complète |

Règle d'organisation : **`main` reste déployable** (le site du client s'en nourrit). Tout se fait sur `refonte-client`, fusionné phase par phase quand elle est vérifiée.
