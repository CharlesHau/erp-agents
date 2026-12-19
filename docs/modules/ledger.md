# Module Grand livre (`ledger`)

État au 19/12/2026 : T-008 terminée (journaux et numérotation, voir « Journaux et numérotation ») ; T-009 terminée (saisie du journal en brouillon, voir « Saisie du journal général (brouillon) ») ; T-010 en revue (structurante, en attente de validation, voir « Validation des journaux ») ; T-011 en revue (voir « Contre-passation et extourne ») ; T-013 en revue (structurante, en attente de validation). Dimensions financières : fiche `docs/tasks/T-006.md`. Combinaisons de dimensions : fiche `docs/tasks/T-007.md`. Valeurs par défaut et caractère modifiable : fiche `docs/tasks/T-013.md`, décision `docs/decisions/ADR-004-valeurs-par-defaut-et-modifiabilite-par-compte.md`.

Périmètre général des règles de gestion : `docs/specs/00-cadrage.md` (§5). Contenu du référentiel (plan de comptes, natures, indicateurs de contrôle) : `docs/specs/01-plan-de-comptes-et-dimensions.md`. Conventions d'erreurs : ADR-001. Rattachement de l'entité au plan de comptes et au calendrier : ADR-003. Statut des périodes : `docs/modules/foundation.md`.

## Objets gérés

### Plan de comptes

Un plan de comptes est identifié par un **code** (1 à 20 caractères, normalisé en majuscules, unique) et un libellé. Le groupe utilise le plan `PCG-CABINET` (« Plan de comptes cabinet »), chargé depuis le référentiel (voir plus bas).

- Un plan se crée par l'API ; il ne peut pas être supprimé.
- Il regroupe des comptes principaux. Un même numéro de compte peut exister dans deux plans différents.

### Natures de reporting

Une nature de reporting est un regroupement de comptes pour l'état de reporting. Elle est identifiée par un **code** de 1 à 4 caractères (A-Z, 0-9), unique. Elle n'est pas rattachée à un plan : elle est globale.

- Le référentiel compte **40 natures**, dont **7 en-têtes**.
- Une nature est soit un **en-tête** (regroupement, non imputable), soit une nature de **détail**.
- Hiérarchie à un seul niveau : un en-tête n'a pas de parent ; un parent est toujours un en-tête.
- Les en-têtes ne sont jamais imputables sur un compte (RG-16).
- Les natures **PR08, PR09 et PR16** n'ont pas d'en-tête : ce sont des nœuds de premier niveau (point ouvert de la spec 01 §9.1).
- Les natures **HE01 à HE04** (heures) sont **exclues des états financiers** (RG-19, CTL-10) : elles ne peuvent être portées que par des comptes statistiques.
- Les natures ne sont ni créées ni modifiées par l'API : elles viennent du référentiel.

### Comptes principaux

Un compte principal appartient à un plan et porte un **numéro** de 6 chiffres, unique dans ce plan.

| Champ | Règle |
|---|---|
| `account_number` | Exactement 6 chiffres. |
| `account_class` | Premier chiffre du numéro. Calculée, jamais saisie. |
| `account_type` | Une des 7 valeurs : `ASSET`, `LIABILITY`, `ASSET_LIABILITY`, `EQUITY`, `EXPENSE`, `REVENUE`, `STATISTICAL`. |
| `is_statistical` | Vrai si le type est `STATISTICAL`. Calculé, jamais saisi. |
| `reporting_nature` | Voir contrôles ci-dessous. |
| `name`, `origin`, `posting_event` | Libellé obligatoire ; origine et événement de comptabilisation facultatifs (10 caractères au plus pour l'événement). |
| `allow_manual_entry` | Saisie manuelle autorisée. Défaut : vrai. **Paramétrable** par l'API ; le référentiel fournit la valeur initiale, un rechargement ne l'écrase pas (CTL-07). |
| `is_control_account`, `party_group_code` | Compte collectif ; groupe de tiers (20 caractères au plus), seulement sur un collectif. |
| `is_bank`, `is_fixed_asset`, `requires_reversal_date`, `must_be_zero_at_closing` | Indicateurs booléens, défaut faux. |
| `is_active` | Compte actif. Défaut : vrai. |

#### Contrôles à la création

Une violation renvoie `REF-INVALID` (422), sauf mention contraire. Toutes les violations sont renvoyées ensemble.

- Numéro non conforme (pas 6 chiffres) ; numéro déjà présent dans le plan : `REF-DUPLICATE` (409).
- Classe 8 si et seulement si le type est `STATISTICAL`.
- **Nature obligatoire** pour `EXPENSE` et `REVENUE`.
- **Nature interdite** pour `ASSET`, `LIABILITY`, `ASSET_LIABILITY` et `EQUITY`.
- Nature facultative pour `STATISTICAL`.
- Nature inconnue : `REF-UNKNOWN` (422). Nature en-tête : refusée.
- **CTL-10** : un compte `STATISTICAL` ne peut porter qu'une nature exclue des états financiers (HE) ; un compte non statistique ne peut jamais en porter une.
- `party_group_code` refusé si le compte n'est pas collectif.

#### Modification

- **Par l'API** (PATCH) : seuls `name`, `is_active` et `allow_manual_entry` sont modifiables. Tout autre champ (nature, type, indicateurs de contrôle…) est refusé en `REF-INVALID` (422) et rien n'est modifié.
- **Rechargement du référentiel** : réaligne le libellé, la nature, le type et les indicateurs sur la spec 01, mais **conserve** la saisie manuelle paramétrée dans l'application ; les comptes où elle diffère du référentiel sont listés dans `manual_entry_divergences`.
- **Par le référentiel** : nature, type, indicateurs de contrôle et libellé sont réalignés sur la spec 01 au rechargement. Un compte présent en base et absent du CSV est désactivé (jamais supprimé) ; un compte désactivé qui réapparaît dans le CSV reste inactif (voir « Chargement du référentiel et démonstration »).
- Pas de suppression de compte à ce stade.

### Ledger (paramètres comptables de l'entité)

Le ledger relie **une entité** à **un plan de comptes** et à **un calendrier fiscal** (ADR-003). Il est créé explicitement, une fois par entité.

- Plan et calendrier sont **immuables** une fois le ledger créé : les changer fausserait les écritures passées.
- Seul champ modifiable : `journal_sequence` (séquence des numéros de journal, voir « Journaux et numérotation »), par `PATCH`.
- Créer le ledger crée les lignes de statut `ON_HOLD` de toutes les périodes du calendrier choisi, dans la même opération. Une entité sans ledger n'a aucune ligne de statut.
- Une entité sans ledger ne peut rien comptabiliser : `RG-03` (« aucun paramétrage comptable »), voir `docs/modules/foundation.md`.

## Chargement du référentiel

Le plan `PCG-CABINET` et ses natures sont chargés depuis `data/referentiel/` (fichiers `dim_nature_reporting.csv` et `main_accounts.csv`), générés par `scripts/extract_referentiel.py`. Ces CSV ne se modifient pas à la main : on modifie la spec 01 puis on relance le script.

- Commande : `python scripts/bootstrap.py` (charge aussi le reste du référentiel, voir « Chargement du référentiel et démonstration »).
- Le service `load_chart_of_accounts` crée ou met à jour, par code de nature et par numéro de compte, les natures (en-têtes d'abord) puis les comptes. Il applique les **mêmes contrôles** que l'API. Si une seule ligne est en erreur, **rien n'est écrit**.
- Le chargement est **idempotent** : relancé sans changement du référentiel, il ne crée ni ne modifie rien.
- Il renvoie, par type d'objet, le nombre de lignes `created`, `updated` et `unchanged`.
- Un compte qui a des **écritures validées** ne peut pas changer de type ni de nature de reporting au rechargement : `REF-INVALID` préfixé `[compte XXXXXX]`, et rien n'est écrit (ADR-005 décision 10, RG-07).
- Un compte présent en base et absent du CSV est **désactivé** (`is_active = false`) et listé dans la clé `deactivated` du résultat ; il n'est jamais supprimé et reste lisible avec ses écritures. Un compte désactivé qui réapparaît dans le CSV n'est pas réactivé : il est listé dans `reappeared_inactive`.
- Garde-fou : un chargement qui désactiverait plus de 10 % des comptes actifs est refusé (`REF-INVALID`), sauf option `allow_mass_deactivation` (`--allow-mass-deactivation` en ligne de commande).

## Chargement du référentiel et démonstration

Une commande charge tout le paramétrage : `python scripts/bootstrap.py`, ou `python scripts/bootstrap.py --demo` pour ajouter les données de démonstration. Options : `--referentiel-dir` (défaut `data/referentiel`) et `--allow-mass-deactivation`. Le fonctionnement est dans `app/bootstrap.py` (`load_referential`, `load_demo`) ; le README décrit le démarrage rapide.

- **Ordre** : devises ; entités ; plan `PCG-CABINET` ; calendrier `JUL-JUN` ; ledgers ; exercices (2024-2025 et 2025-2026 `CLOSED`, 2026-2027 `OPEN`) ; dimensions, valeurs, entités autorisées et règles d'axes ; par entité, séquences (`JRN`, `GEN`, `OD`) et noms de journaux `GEN` et `OD`. Les ledgers sont créés avant les exercices pour que le statut initial s'applique aux périodes.
- **Idempotence** : chaque objet déjà présent est compté `unchanged`. Une seconde exécution ne crée rien.
- **Transaction unique** : la commande fait un seul `commit` à la fin. Une erreur (CSV invalide, refus) annule tout ce qui a été écrit ; le code de sortie est 1.
- **Ledger sur un plan vide** : refusé (`REF-INVALID`).
- **Démonstration** (`--demo`) :
  - taux mensuels fictifs EUR vers CHF et EUR vers USD, de juillet 2024 à juin 2027 ;
  - pour FR01, BE01, LU01 et CH01 (jamais FR02), des journaux validés de juillet et août 2026, créés par les services de saisie et de validation, avec une description préfixée `[DEMO]` : honoraires contre caisse, frais généraux, salaires, écriture d'encours FAE extournée au 1er août 2026 (extourne à date) ; pour CH01, une pièce en EUR convertie en CHF ; pour FR01, la contre-passation des salaires de juillet ;
  - agence principale : PAR (FR01), BRU (BE01), LUX (LU01), GEN (CH01) ; frais généraux : SIEGE (FR01), agence principale pour les autres ;
  - rejouable : une entité qui a déjà des journaux `[DEMO]` est laissée telle quelle ;
  - refus (`REF-INVALID`) si une de ces entités contient un journal sans préfixe `[DEMO]` : la démonstration est réservée à une base de démonstration.

## Dimensions financières

Les écritures sont analysées selon six dimensions. Le paramétrage (dimensions, valeurs, entités autorisées, règles d'axes) vient du référentiel et est chargé par `scripts/bootstrap.py` (voir « Chargement du référentiel et démonstration »). Ordre de la structure : contenu de `data/referentiel/dimensions.csv` et spec 01 §3.2.

| Ordre | Dimension | Contenu |
|---|---|---|
| 1 | `Agence` | 13 agences, chacune rattachée à une entité. |
| 2 | `NatureReporting` | Les 40 natures de reporting, dont 7 en-têtes. |
| 3 | `TypeMission` | 19 types de mission ; chacun a une ligne de service dérivée. |
| 4 | `LigneService` | 7 lignes de service. |
| 5 | `NatureFlux` | 10 natures de flux. |
| 6 | `Interco` | 6 valeurs : `999` (hors groupe) et 5 codes d'entité du groupe. |

### Valeurs et attributs

- Une valeur a un **code** (A-Z, 0-9, `_`, 20 caractères au plus, normalisé en majuscules), un **libellé**, un indicateur **actif** (défaut vrai), un indicateur **en-tête** (défaut faux), un indicateur **valeur par défaut** (au plus une par dimension) et une **valeur dérivée** (uniquement pour `TypeMission` : la ligne de service).
- Les colonnes descriptives (rôle, part de CA, compte de produit, facturation, méthode d'encours, usage…) sont conservées comme **attributs** de la valeur.
- Un code de type de mission a pour ligne de service dérivée la valeur dont il commence le code (`CO_TEN` → `CO`). Une dérivation inexistante ou incohérente est refusée.
- **NatureReporting** : les valeurs sont synchronisées depuis les natures de reporting (même code, même libellé). Elles ne se créent ni ne se modifient par l'API.
- **Interco** : toute valeur autre que `999` doit correspondre à une entité juridique existante.
- Par l'API, on peut modifier le libellé, l'activation et les attributs. Le code ne se modifie pas.
- **Désactivation refusée** (`REF-INVALID`) si la valeur est indispensable au paramétrage : valeur par défaut de sa dimension, cible ou valeur par défaut d'une règle d'axe d'un compte actif, ou valeur dérivée d'une valeur active. Le message indique la raison. Une fois le défaut retiré, la valeur peut être désactivée.

### Entités autorisées

Une valeur peut être restreinte à une liste d'entités (`dimension_value_legal_entity`). **Sans ligne, la valeur est utilisable dans toutes les entités.** Référence : RG-13.

- **Agence et Interco** : la restriction est **obligatoire** à la création par l'API (au moins une entité, sinon `REF-INVALID`). Une entité inconnue renvoie `REF-UNKNOWN`.
- Au chargement : chaque agence est autorisée dans son entité de rattachement ; chaque code Interco (sauf `999`) est autorisé dans quatre entités partenaires. `999` n'est pas restreint. Soit 33 autorisations au total.
- **Une entité créée après le chargement n'a aucune agence et seulement Interco `999`** tant qu'on ne lui crée pas ses valeurs. Comportement voulu : fermé par défaut.
- `PUT .../legal-entities` remplace la liste ; une liste vide rend la valeur utilisable partout. Ce choix n'est pas tracé à ce stade.
- Le filtre `legal_entity` de la liste des valeurs renvoie les valeurs sans restriction ou autorisées pour cette entité.

### Règles d'axes

Chaque compte principal porte **une règle par dimension** : 168 comptes × 6 dimensions = **1 008 règles**. Elles traduisent les codes de la spec 01 §6.1 :

| Code spec | Règle | Valeur portée |
|---|---|---|
| O | `REQUIRED` | — |
| F | `OPTIONAL` | — |
| – | `FORBIDDEN` | — |
| AT | `FIXED` | la valeur imposée (ex. `AT` sur `LigneService` des comptes 708800) |
| Nature du compte | `DERIVED` (NatureReporting uniquement) | la nature du compte, obligatoirement |
| O≠AT (colonne ligne de service) | `DERIVED_FROM_TYPE_MISSION` | ligne de service du type de mission ; exige `TypeMission` `REQUIRED` sur le même compte |
| — | `REQUIRED_EXCLUDING` | valeur exclue ; prévu par le moteur, aucune règle du référentiel actuel ne l'utilise |

Contrôles appliqués au chargement (rien n'est écrit en cas d'erreur) : règle manquante, règle en double, valeur absente de sa dimension, nature du compte différente de la valeur `DERIVED`, compte sans nature dont la règle NatureReporting n'est pas `FORBIDDEN`, `DERIVED_FROM_TYPE_MISSION` mal placé ou sans TypeMission `REQUIRED`.

La règle elle-même (`rule`) est **en lecture seule** par l'API : elle est pilotée par la spec 01, comme la nature d'un compte. Seuls la valeur par défaut et le caractère modifiable se paramétrent (voir « Valeurs par défaut et caractère modifiable »).

### Chargement et rechargement

- Commande : `python scripts/bootstrap.py`. Le chargement intervient **après** le plan et les entités juridiques, dans l'ordre décrit dans « Chargement du référentiel et démonstration ». Plan `PCG-CABINET`. La commande affiche le résumé JSON.
- Idempotent : relancé sans changement, tout est `unchanged`.
- **Réaligné à chaque chargement** : dimensions, valeurs, attributs, natures, règles d'axes.
- **Conservé** : les autorisations d'entité, car c'est un paramétrage de l'application. Quand une valeur a des autorisations différentes du CSV, elle est listée dans `entity_authorization_divergences` (format `Dimension/valeur`).
- Refusé en `REF-UNKNOWN` : plan non chargé, entité citée absente (rien n'est écrit).

### Services de consultation

Le module expose deux services de lecture : les règles d'un compte, et la vérification qu'une valeur est utilisable par une entité. La validation des combinaisons, qui s'appuie sur ces services, est décrite plus bas.

## Combinaisons de dimensions

Une **combinaison** est la ventilation validée d'un compte : compte principal et valeur retenue pour chaque dimension. Elle **ne dépend pas de l'entité** : la même combinaison peut être utilisée par plusieurs entités, à condition que chacune de ses valeurs soit autorisée pour celle-ci (RG-13, voir ci-dessous).

Point d'entrée unique : le service `resolve_combination` (`app/modules/ledger/dimensions.py`). Fiche : `docs/tasks/T-007.md`.

### Objets gérés

- `dimension_combination` : compte principal et `display_value`. Unique par couple (compte, `display_value`), donc deux plans ayant le même numéro de compte ne se confondent pas.
- `dimension_combination_value` : une ligne par dimension retenue (combinaison, dimension, valeur). Unique par couple (combinaison, dimension).
- **Immuables** : une combinaison enregistrée ne peut être ni modifiée, ni supprimée, ni vidée. Des triggers bloquent `UPDATE`, `DELETE` et `TRUNCATE` sur les deux tables. Ils reposent sur une fonction générique, réutilisable pour d'autres tables immuables.

### Format de `display_value`

Segments dans l'ordre de la structure : `Compte-Agence-NatureReporting-TypeMission-LigneService-NatureFlux-Interco`. Un axe absent donne un segment vide.

- `706100-PAR-CA01-CO_TEN-CO--999` : compte de produit, agence PAR, type de mission CO_TEN, ligne de service CO dérivée, Interco `999` par défaut.
- `512100-PAR----ENC_CLI-` : compte de banque, agence PAR, nature de flux ENC_CLI ; aucun autre axe.
- `641100-LYO-FP04----999` : compte de salaires, agence LYO, nature de reporting FP04 ; Interco `999` par défaut.

### Règles appliquées

Algorithme appliqué pour chaque dimension dans l'ordre de la structure, selon la règle d'axe du compte :

| Règle | Saisie absente | Saisie présente |
|---|---|---|
| `REQUIRED` | valeur par défaut de la dimension si elle existe (Interco → `999`, **RG-15**) ; sinon `RG-11` | acceptée |
| `OPTIONAL` | rien | acceptée |
| `FORBIDDEN` | rien | `RG-11` |
| `FIXED` | valeur fixée par le système | identique à la valeur fixée : acceptée ; différente : `RG-11` |
| `REQUIRED_EXCLUDING` | `RG-11` | égale à la valeur exclue : `RG-11` ; sinon acceptée |
| `DERIVED` (NatureReporting) | nature du compte | identique : acceptée ; différente : **`RG-14`**, sauf si la nature est rendue modifiable (voir ci-dessous) |
| `DERIVED_FROM_TYPE_MISSION` (LigneService) | ligne de service du type de mission | identique : acceptée ; différente : **`RG-14`** |

- **Dérivation de la ligne de service étendue** : dès qu'un type de mission est retenu, la ligne de service est celle du type de mission, **quelle que soit la règle LigneService du compte** (facultative, obligatoire…). Absente, elle est remplie par le système ; saisie différente, c'est `RG-14`. La ligne de service n'est donc jamais contrôlée avant le type de mission.
- **RG-16** : toute valeur retenue (saisie, dérivée, fixée ou par défaut) est active et non en-tête.
- **RG-13** : toute valeur retenue est autorisée pour l'entité (voir « Entités autorisées »).
- **RG-04** (compte actif) : un compte inactif est refusé. La saisie manuelle n'est pas contrôlée ici : elle dépend de l'origine de l'écriture (T-009 / T-010).
- **Codes d'erreur** : une dimension ou une valeur inconnue renvoie `REF-UNKNOWN` ; un compte absent du plan de l'entité aussi. Une entité sans ledger renvoie `RG-03`. Le compte inconnu et l'entité sans ledger arrêtent la résolution immédiatement. Toutes les autres violations, y compris les valeurs inconnues, sont **collectées** et renvoyées ensemble (422), chacune avec son code, un message qui cite le compte, la dimension et la valeur, et le code de la dimension comme champ (`account` pour le compte). Une dimension saisie deux fois avec des valeurs différentes est aussi collectée (`REF-INVALID`).

### Provenance des valeurs

Chaque valeur retenue indique son origine :

| Provenance | Sens |
|---|---|
| `ENTERED` | saisie par l'appelant |
| `DEFAULT` | valeur par défaut du compte (paramétrée), ou valeur par défaut de la dimension (Interco `999`) |
| `FIXED` | valeur imposée par la règle d'axe |
| `DERIVED` | déduite du compte (nature) ou du type de mission (ligne de service) |

### Revalidation à chaque usage

- Une combinaison enregistrée **n'est pas une autorisation** : la résolution contrôle à chaque appel toutes les règles ci-dessus, y compris RG-13 pour l'entité demandée.
- Exemple : une combinaison créée pour FR01 avec l'agence PAR, résolue ensuite pour BE01, est refusée en `RG-13`.
- À la résolution valide, la combinaison est **enregistrée une seule fois** (get-or-create). Deux appels identiques renvoient la même combinaison, et une création concurrente est absorbée sans doublon.
- Une **validation à blanc** (`dry_run`) contrôle sans rien enregistrer.
- Une modification du paramétrage n'entraîne pas de revalidation des combinaisons existantes : leur validité est recontrôlée au prochain usage.

Routes : voir « Routes API ». Le contrat détaillé (entrée, réponse, erreurs) est dans la fiche T-007.

### Valeurs par défaut et caractère modifiable

Chaque règle d'axe porte, en plus de sa règle (spec 01), une **valeur par défaut du compte** (`default_value`, saisie automatiquement) et un indicateur **modifiable** (`is_editable`). Ce paramétrage appartient à l'application, comme la saisie manuelle : il ne vient pas du référentiel (décision 5 d'ADR-004). Au chargement initial, aucune valeur par défaut n'est paramétrée (`null`).

Ce qui est paramétrable selon la règle (ADR-004, décision 2) :

| Règle (spec 01) | Valeur automatique | `default_value_id` | `is_editable` | Valeur initiale au chargement |
|---|---|---|---|---|
| `REQUIRED`, `OPTIONAL` | la valeur par défaut du compte, si elle est paramétrée | paramétrable | paramétrable | aucune valeur, modifiable |
| `REQUIRED_EXCLUDING` | idem (≠ valeur exclue) | paramétrable | paramétrable | aucune valeur, modifiable |
| `DERIVED` (nature de reporting) | la nature du compte | non (c'est la nature du compte) | **paramétrable** | **imposée** (comportement actuel) |
| `FIXED` | la valeur fixée | non | toujours imposée | imposée |
| `DERIVED_FROM_TYPE_MISSION` | la ligne de service du type de mission | non | toujours imposée | imposée |
| `FORBIDDEN` | aucune | interdit | sans objet | — |

Contraintes en base (migration `0008_rule_defaults`) : pas de valeur par défaut pour `FORBIDDEN`, `FIXED`, `DERIVED` et `DERIVED_FROM_TYPE_MISSION` ; `is_editable` faux pour `FIXED` et `DERIVED_FROM_TYPE_MISSION`.

#### Ordre de détermination d'une valeur

Pour chaque dimension, dans l'ordre de la structure (ADR-004, décision 3) :

1. **Valeur saisie** : acceptée si elle est identique à la valeur automatique. Si elle est différente, elle n'est acceptée que si l'axe est modifiable ; sinon `RG-14` (dérivée) ou `RG-11` (fixée ou défaut imposé).
2. Sinon **valeur automatique du compte** (défaut paramétré, nature, valeur fixée, ligne de service dérivée). Provenance `DEFAULT`, `DERIVED` ou `FIXED`.
3. Sinon **valeur par défaut de la dimension**, si l'axe est obligatoire (Interco `999`, RG-15).
4. Sinon `RG-11`, si l'axe est obligatoire.

Une valeur par défaut **non autorisée pour l'entité** (RG-13, par exemple l'agence `SIEGE` pour BE01) ou **inactive** est **ignorée** pour cette entité : on passe à l'étape suivante, sans erreur à elle seule. L'utilisateur saisit alors une valeur de son entité, contrôlée comme toute saisie. Un défaut imposé ne s'impose donc qu'aux entités pour lesquelles il est utilisable.

#### Nature de reporting modifiable

Si `is_editable` est vrai sur la nature de reporting d'un compte, la nature du compte reste proposée par défaut, et l'utilisateur peut saisir une autre nature **de détail, active, du même regroupement** (même en-tête) : par exemple FI10 à FI25 pour 606100 (FI11), jamais une nature de chiffre d'affaires ni de dotations. Règles complémentaires :

- une nature sans en-tête (PR08, PR09, PR16) n'admet qu'elle-même ;
- une nature exclue des états financiers (HE) n'est jamais acceptée sur un compte non statistique, et un compte statistique n'accepte qu'une nature HE (CTL-10, RG-18) ;
- une nature hors regroupement saisie sans être modifiable reste refusée (`RG-14`).

Ainsi, rendre la nature modifiable ne change jamais la rubrique du compte de résultat de gestion (1 à 7) dans laquelle tombe le montant.

#### Chargement et rechargement

- À la création d'une règle, les valeurs initiales du tableau ci-dessus s'appliquent.
- Au **rechargement**, `default_value_id` et `is_editable` sont **conservés**.
- Si le rechargement rend le paramétrage incohérent (contrainte ci-dessus violée, ou défaut égal à la nouvelle valeur exclue), le chargement échoue en `REF-INVALID`, avec le préfixe `[compte XXXXXX / Dimension]` pour chaque cas, et **rien n'est écrit**.
- Un changement de règle compatible (par exemple `OPTIONAL` vers `REQUIRED`) garde le paramétrage. Un passage à `FIXED`, `DERIVED` ou `DERIVED_FROM_TYPE_MISSION` sans défaut paramétré remet `is_editable` à faux.

#### Route de paramétrage

Route vérifiée dans `app/modules/ledger/api.py` :

`PATCH /charts-of-accounts/{code}/main-accounts/{number}/dimension-rules/{dimension}`

Corps (tous les champs sont facultatifs, mais au moins un est requis) :

- `default_value` : code de valeur, ou `null` pour retirer le défaut ;
- `is_editable` : booléen.

Tout autre champ, dont `rule`, est refusé en 422. Réponse : la règle complète (200).

Contrôles (`REF-INVALID` 422 sauf mention) :

- `default_value` : de la dimension de la règle (sinon `REF-UNKNOWN`), active, non en-tête ; interdit pour `FORBIDDEN`, `FIXED`, `DERIVED`, `DERIVED_FROM_TYPE_MISSION` ; différent de la valeur exclue pour `REQUIRED_EXCLUDING` ;
- `is_editable` : refusé pour `FIXED` et `DERIVED_FROM_TYPE_MISSION` (toujours imposés) ;
- PATCH sans champ : refusé.
- Compte, plan ou dimension inconnus dans l'URL : 404 (`REF-NOT-FOUND`).

Exemple : défaut agence `SIEGE` sur le compte 616000 (règle `REQUIRED`, donc modifiable par défaut) :

```
PATCH /charts-of-accounts/PCG-CABINET/main-accounts/616000/dimension-rules/Agence
{"default_value": "SIEGE"}
```

Réponse (200) :

```json
{"chart_of_accounts": "PCG-CABINET", "account_number": "616000", "dimension": "Agence",
 "rule": "REQUIRED", "value": null, "default_value": "SIEGE", "is_editable": true}
```

Effet : sur FR01, l'agence est `SIEGE` (provenance `DEFAULT`) si l'utilisateur n'en saisit pas. Sur BE01, `SIEGE` n'est pas autorisée : le défaut est ignoré et une agence de BE01 doit être saisie.

La lecture est disponible par `GET .../dimension-rules` (liste des règles du compte) et `GET .../dimension-rules/{dimension}` (une règle). Les deux renvoient `default_value` et `is_editable`.

## Journaux et numérotation

Fiche : `docs/tasks/T-008.md`. Garde-fous de numérotation : RG-08 (numéros uniques, sans trou) et RG-09 (même entité), définis dans `docs/specs/00-cadrage.md` §5.1.

Ce lot paramètre les **séquences** qui attribueront les numéros, et les **noms de journaux** (`GEN`, `OD`…). Le numéro de journal est attribué à la création d'un brouillon (T-009). Aucun numéro de pièce n'est attribué à ce stade : l'attribution effective se fait à la validation (**T-010 pour les pièces**).

### Séquences de numérotation

Une séquence appartient à **une entité** et s'identifie par un **code** (1 à 20 caractères, unique pour l'entité).

| Champ | Règle |
|---|---|
| `prefix` | Facultatif, `[A-Z0-9_-]` jusqu'à 10 caractères (ex. `GEN-`). |
| `padding` | Nombre de chiffres, de 1 à 12, défaut 6. |
| `next_number` | Prochain numéro, au moins 1, défaut 1. |
| `last_allocated` | Dernier numéro attribué, vide tant qu'aucun numéro n'a été attribué. |
| `is_active` | Défaut vrai. Une séquence inactive n'attribue plus rien. |
| `is_continuous` | Défaut vrai. Séquence continue ou non (voir « Validation des journaux », ADR-005 décision 3). |

- **Format** : `prefix` suivi de `next_number` complété de zéros à gauche sur `padding` chiffres. Exemple : séquence `VCH-GEN` avec préfixe `GEN-` et 6 chiffres, donne `GEN-000001`, puis `GEN-000002`.
- **Attribution** : le service interne `allocate_number` verrouille la ligne de la séquence (`SELECT ... FOR UPDATE`), renvoie le numéro, puis avance `next_number`. Il ne valide rien : le numéro n'est **consommé que si la transaction de l'appelant est validée** (RG-08). Une attribution annulée (savepoint ou transaction annulée) laisse la séquence inchangée, donc sans trou. Deux attributions concurrentes sont sérialisées par le verrou : elles obtiennent deux numéros consécutifs et distincts.
- **Aperçu** : `preview` (dans la lecture de la séquence) donne le prochain numéro sans le consommer. Il vaut `null` si la séquence est épuisée.
- **Épuisement** : un numéro qui dépasse `padding` chiffres n'est jamais produit. Avec `padding` 2 et `next_number` 99, on obtient `99`, puis `REF-INVALID` « séquence épuisée » (le compteur reste à 99, rien n'est attribué).
- **Ce qui est modifiable** :

| Champ | Quand |
|---|---|
| `name`, `is_active` | À tout moment. |
| `next_number` | Seulement à la hausse (un recul est refusé en `REF-INVALID`, RG-08). |
| `prefix`, `padding`, `is_continuous` | Seulement tant qu'aucun numéro n'a été attribué (`last_allocated` vide). |
| `code` | Jamais. |

### Noms de journaux

Un nom de journal appartient à une entité et s'identifie par un **code** (1 à 10 caractères, unique pour l'entité). Il porte une `description`, un `journal_type`, une `voucher_sequence` (séquence des pièces) et `is_active` (défaut vrai).

- **Type** : seul `GENERAL` (journal général) est accepté. Les autres types (auxiliaires, workflow d'OD) viendront avec leurs lots ; tout autre type est refusé en `REF-INVALID`.
- **Séquence de pièces** : la `voucher_sequence` doit appartenir à **la même entité** ; sinon `REF-INVALID` (RG-09). Une séquence inconnue donne `REF-UNKNOWN`.
- **Modifiable** : `description`, `is_active`, `voucher_sequence`. Le code ne se modifie pas.

### Séquence de journal du ledger

Le ledger porte une `journal_sequence` facultative : la séquence des **numéros de journal** de l'entité, utilisée par T-009. Elle se fixe ou se retire (`null`) par `PATCH`. Elle doit appartenir à la même entité (RG-09).

### Garantie « même entité » en base

Deux clés étrangères **composites** imposent la cohérence au niveau de la base, en plus des contrôles du service :

- `journal_name` vers `number_sequence` sur le couple (séquence, entité) ;
- `ledger` vers `number_sequence` sur le couple (séquence de journal, entité).

Pour supporter ces clés, `number_sequence` porte une contrainte d'unicité sur `(id, legal_entity_id)`. Limite : la vérification du ledger ne porte que si `journal_sequence_id` est renseigné (comportement des clés composites lorsqu'une colonne est vide).

### Contrôles et codes d'erreur

- `REF-INVALID` : code vide ou trop long ; préfixe hors `[A-Z0-9_-]{0,10}` ; `padding` hors 1 à 12 ; changement de `prefix` ou `padding` après une attribution ; recul de `next_number` ; séquence inactive à l'attribution ; type de journal inconnu ; séquence d'une autre entité (RG-09) ; champ non modifiable.
- `REF-DUPLICATE` (409) : code de séquence ou de journal déjà existant pour l'entité.
- `REF-UNKNOWN` (422) : séquence citée dans le corps inconnue pour l'entité.
- `REF-NOT-FOUND` (404) : entité, séquence ou journal absent de l'URL.

## Saisie du journal général (brouillon)

Fiche : `docs/tasks/T-009.md`. Code : `app/modules/ledger/journals.py`. Seul le journal général (`GENERAL`) est saisi. Aucune écriture n'est validée à ce stade : la validation (équilibre, période, numéros de pièce, immuabilité) relève de T-010.

### Objets gérés

- **Journal** (`journal_header`) : entité, nom de journal (`GEN`…), numéro de journal (unique par entité), description, statut, date de validation (vide tant que le journal est un brouillon).
- **Ligne** (`journal_line`) : numéro de ligne (unique dans le journal), date comptable, regroupement de pièce provisoire, compte, combinaison de dimensions retenue, description, devise de transaction, débit ou crédit, date d'extourne, projet, intervenant, quantité.

Contraintes en base (migration `0010_journal_entry_drafts`) : un débit **ou** un crédit, strictement positif (RG-02) ; date d'extourne postérieure à la date comptable ; quantité positive ou nulle ; la ligne ne peut référencer qu'un en-tête de même entité et une combinaison du même compte.

### Statuts et numéro de journal

- Statuts : `DRAFT` (brouillon, seul créé et modifiable par l'API) et `POSTED` (validé par T-010, voir « Validation des journaux »).
- Le numéro de journal (`J-000001`, `J-000002`…) est attribué à la création du brouillon par la séquence de journal du ledger (voir « Séquence de journal du ledger »). Un brouillon supprimé laisse un trou dans la numérotation des **journaux**, ce qui est admis ; RG-08 vise les numéros de pièce.
- Création refusée si le ledger n'a pas de séquence de journal (`REF-INVALID`), si le journal demandé est inconnu (`REF-UNKNOWN`) ou inactif (`REF-INVALID`).

### Regroupement provisoire des pièces

Le champ `voucher_group` (20 caractères au plus) regroupe les lignes d'une même pièce dans le brouillon. Ce regroupement est **provisoire** : il ne produit aucun numéro de pièce. Le numéro de pièce définitif est attribué à la validation (T-010), pour respecter RG-08.

### Contrôles à la saisie d'une ligne

Les contrôles s'appliquent à la ligne à la création comme à la modification (sur la ligne résultante). Toutes les violations sont renvoyées ensemble, chacune avec son code, son message et le champ concerné.

| Contrôle | Code | Règle appliquée |
|---|---|---|
| Combinaison de dimensions : règles d'axes, dérivations, valeurs par défaut, entités autorisées, compte actif | RG-11, RG-13 à RG-16, RG-04 (compte actif) | `resolve_combination` ; voir « Combinaisons de dimensions » |
| Saisie manuelle : compte dont la saisie manuelle est bloquée | RG-04 | refusé sur le journal général ; le message renvoie vers un module auxiliaire |
| Débit ou crédit, strictement positif | RG-02 | ni les deux, ni aucun, ni un montant nul ou négatif |
| Décimales du montant | REF-INVALID | au plus le nombre de décimales de la devise ; aucun arrondi automatique |
| Devise inconnue | REF-UNKNOWN | |
| Date d'extourne sur un compte à date d'extourne obligatoire | RG-17 | obligatoire, et postérieure à la date comptable |
| Date d'extourne sur un autre compte | REF-INVALID | interdite |
| Quantité | REF-INVALID | positive ou nulle si renseignée |
| Longueur des champs `voucher_group`, `proj_id`, `worker` | REF-INVALID | 20 caractères au plus |

Si la ligne est refusée, aucune combinaison de dimensions n'est enregistrée.

**Non contrôlés à la saisie** (T-010) : la date comptable par rapport aux périodes (une période peut être ouverte après la saisie), l'équilibre du journal (RG-01, RG-06, RG-18), la conversion de devise (RG-05), l'attribution des numéros de pièce et l'immuabilité.

### Modification et suppression

- Ajout, modification et suppression de lignes, et suppression du journal : seulement si le journal est `DRAFT`. Sur un journal `POSTED` : `REF-INVALID`.
- PATCH de ligne : seuls les champs envoyés changent ; `null` efface un champ facultatif (`accounting_date`, `account` et `currency` sont obligatoires). Si le compte change sans `dimensions`, les dimensions saisies sont vidées ; si le compte est inchangé, elles sont conservées. `dimensions`, envoyé, remplace l'ensemble.
- Numérotation : les numéros de ligne existants ne changent jamais ; une nouvelle ligne prend le numéro suivant le plus élevé du journal.

### Récapitulatif

La lecture d'un journal renvoie `summary` : total débit, total crédit et écart, par regroupement de pièce et par devise (montants arrondis à la devise). Les lignes sans regroupement forment un groupe à part (`voucher_group` nul). Le récapitulatif est **informatif** : il ne bloque rien.

### Routes API

Routes vérifiées dans `app/modules/ledger/api.py`. Erreurs au format `{"errors": [{"code", "message", "field"}]}`. Entité, journal ou ligne absent de l'URL : `REF-NOT-FOUND` (404).

| Méthode | Route | Description | Statut de succès |
|---|---|---|---|
| POST | `/legal-entities/{code}/journals` | Crée un brouillon (`journal_name`, `description`) ; numéro attribué | 201 |
| GET | `/legal-entities/{code}/journals` | Liste les journaux ; filtres `status`, `journal_name` | 200 |
| GET | `/legal-entities/{code}/journals/{number}` | Lit le journal, ses lignes (`lines`) et le récapitulatif (`summary`) | 200 |
| DELETE | `/legal-entities/{code}/journals/{number}` | Supprime un brouillon et ses lignes | 204 |
| POST | `/legal-entities/{code}/journals/{number}/lines` | Ajoute une ligne ; `line_number` attribué | 201 |
| PATCH | `/legal-entities/{code}/journals/{number}/lines/{line}` | Modifie une ligne (mêmes contrôles sur la ligne résultante) | 200 |
| DELETE | `/legal-entities/{code}/journals/{number}/lines/{line}` | Supprime une ligne | 204 |

Corps de création de ligne : `accounting_date`, `account`, `currency`, `dimensions` (dimension → code), `voucher_group`, `description`, `debit` ou `credit`, `reversal_date`, `proj_id`, `worker`, `quantity`.

Les lignes renvoient le compte, son libellé, la `display_value` et les dimensions retenues. La provenance (`source`) n'est pas conservée et vaut `null` à la relecture.

#### Exemple : ligne de crédit sur 706100

Journal `J-000001` (FR01, journal `GEN`) créé au préalable. Requête :

```
POST /legal-entities/FR01/journals/J-000001/lines
{"accounting_date": "2026-12-19", "voucher_group": "P1", "account": "706100",
 "dimensions": {"Agence": "PAR", "TypeMission": "CO_TEN"},
 "currency": "EUR", "credit": "1000.00"}
```

Réponse (201) :

```json
{"line_number": 1, "accounting_date": "2026-12-19", "voucher_group": "P1",
 "account": "706100", "account_name": "Honoraires récurrents",
 "display_value": "706100-PAR-CA01-CO_TEN-CO--999",
 "dimensions": [
   {"dimension": "Agence", "value": "PAR", "source": null},
   {"dimension": "NatureReporting", "value": "CA01", "source": null},
   {"dimension": "TypeMission", "value": "CO_TEN", "source": null},
   {"dimension": "LigneService", "value": "CO", "source": null},
   {"dimension": "NatureFlux", "value": null, "source": null},
   {"dimension": "Interco", "value": "999", "source": null}],
 "description": null, "currency": "EUR", "debit": null, "credit": "1000.00",
 "reversal_date": null, "proj_id": null, "worker": null, "quantity": null}
```

La nature de reporting `CA01` est dérivée du compte, la ligne de service `CO` du type de mission, et l'Interco `999` est la valeur par défaut.

## Validation des journaux

Fiche : `docs/tasks/T-010.md`. Décision : `docs/decisions/ADR-005-validation-et-numeros-de-document.md`. Code : `app/modules/ledger/posting.py` (service `post_journal`). La validation transforme un brouillon (T-009) en **écritures comptables définitives**, qui ne peuvent plus être modifiées ni supprimées.

### Numéros de document

- Le **numéro de document** (`voucher`) est l'identifiant unique de la pièce dans l'entité. Il est attribué **automatiquement à la validation** par la séquence de pièces du nom de journal (ADR-005 décision 1, RG-08).
- Exemples : une écriture de journal d'OD reçoit `OD00001`, une facture `MFA00001`. Le préfixe et le nombre de chiffres sont paramétrés sur la séquence (`GEN-` + 6 chiffres → `GEN-000001`).
- Le numéro sert aussi à distinguer les transactions passées. Le type de transaction (`transaction_type`, repris du type du nom de journal : `GENERAL` aujourd'hui) indique l'origine ; banque, factures, opérations diverses, clôture et écritures automatiques s'ajouteront avec leurs modules (ADR-005 décision 4).
- **Séquence continue** (défaut) : le numéro est attribué dans la transaction de validation. Si la validation échoue, il n'est pas consommé : aucun trou.
- **Séquence non continue** : le numéro est attribué dans une transaction séparée, validée aussitôt. Tous les contrôles précèdent l'attribution : un refus ne consomme aucun numéro. Seul un incident technique survenant après l'attribution peut laisser un trou, admis pour ce type de séquence. Plus fluide en cas de forte concurrence.
- `is_continuous` (défaut vrai) se modifie tant qu'aucun numéro n'a été attribué, comme le préfixe.
- La **date du document** est la date comptable saisie sur les lignes, identique pour toute la pièce (RG-21).
- Les numéros sont attribués dans l'ordre des pièces (date comptable, puis regroupement).

### Pièces

- Une **pièce = un regroupement `voucher_group`** du brouillon (ADR-005 décision 5). Un journal peut donc donner plusieurs pièces, chacune avec son numéro. Toute ligne doit porter un regroupement, sinon `REF-INVALID`.
- Pour chaque pièce : une ligne d'en-tête (`general_journal_entry`, avec numéro, date comptable, période, journal, type de transaction, date de validation) et une ligne par ligne du brouillon (`general_journal_account_entry`, numérotée à partir de 1 dans la pièce : compte, combinaison de dimensions, devise, montant de transaction, taux, montant comptable).
- Le journal passe à `POSTED` avec sa date de validation.

### Contrôles et ordre d'application

Tous les contrôles sont exécutés et **toutes** les violations sont collectées avant toute écriture (RG-10). Une seule violation refuse la validation de tout le journal, qui reste `DRAFT`. Ordre (ADR-005 décision 6) :

1. **RG-20** : entité active.
2. Journal déjà validé ou sans ligne (`REF-INVALID`).
3. Relecture de chaque ligne comme à la saisie, le paramétrage ayant pu changer : combinaison de dimensions (RG-04, RG-11, RG-13 à RG-16), saisie manuelle (RG-04), débit ou crédit (RG-02), date d'extourne (RG-17), décimales et longueurs (`REF-INVALID`).
4. Regroupement `voucher_group` obligatoire (`REF-INVALID`).
5. **RG-21** : une seule date comptable par pièce.
6. **RG-03 / RG-12** : date dans une période ouverte de l'entité (`get_open_period`).
7. **RG-05** : conversion vers la devise comptable au taux de la date (`get_rate`). Un montant converti arrondi à zéro est refusé (RG-05).
8. **RG-01 / RG-06** : équilibre de la pièce en devise comptable. **RG-18** : lignes statistiques équilibrées entre elles, séparément.
9. Séquence de pièces : séquence inactive (`REF-INVALID`), numéro épuisé, numéro déjà pris (**RG-08**, 422, journal inchangé).

Une fois tout contrôlé, les numéros sont attribués dans l'ordre des pièces (voir « Numéros de document »).

### Conversion et arrondi

- Le taux vient de `get_rate` vers la devise comptable de l'entité, à la date comptable. Sans taux, refus (RG-05).
- Montant comptable = montant de transaction × taux, **arrondi au demi supérieur** à la décimale de la devise comptable.
- **Convention de signe** : débit positif, crédit négatif, pour les montants de transaction comme pour les montants comptables. Le signe est le même sur les deux.
- **Équilibre** : la pièce doit s'équilibrer **en devise comptable** (RG-01). Une pièce multi-devises est donc acceptée si elle s'équilibre en devise comptable. Si elle s'équilibre en devise de transaction mais pas après conversion et arrondi, c'est **RG-06** : aucune tolérance d'arrondi automatique (ADR-005).

### Exemple de pièce validée

Brouillon `J-000001` de FR01 (journal `GEN`), pièce `P1` du 15/07/2026 : 706100 crédit 1 000,00 EUR, 530000 débit 1 000,00 EUR. Après validation, la pièce `GEN-000001` (période 1 de l'exercice, type `GENERAL`) contient :

| Ligne | Compte | Montant transaction | Montant comptable | Taux |
|---|---|---|---|---|
| 1 | 706100 | -1000.00 | -1000.00 | 1 |
| 2 | 530000 | +1000.00 | +1000.00 | 1 |

### Validation à blanc

`?dry_run=true` exécute tous les contrôles et renvoie les pièces qui seraient créées : numéro **prévisionnel**, période, montants convertis. Rien n'est écrit, le statut ne change pas, aucun numéro n'est consommé. Deux `dry_run` successifs donnent le même résultat.

### Immuabilité (RG-07)

- Triggers de la migration `0011` : `UPDATE`, `DELETE` et `TRUNCATE` refusés sur `general_journal_entry` et `general_journal_account_entry` (fonction `forbid_update_delete()`, migration `0007`). Une correction passe par une **contre-passation** (T-011) : une nouvelle pièce liée par `reversed_entry_id`, l'originale n'est jamais modifiée.
- Journal `POSTED` : toute modification ou suppression de son en-tête, et toute insertion, modification ou suppression d'une de ses lignes, sont refusées en base. Le passage `DRAFT` → `POSTED` reste autorisé (fonction `forbid_posted_journal_change()`).
- Un journal déjà `POSTED` ne peut pas être validé une seconde fois (`REF-INVALID`).

### Référentiel

Un compte qui a des écritures validées ne peut plus changer de type ni de nature de reporting au rechargement (voir « Chargement du référentiel », RG-07).

### Routes API

Routes vérifiées dans `app/modules/ledger/api.py`. Erreurs au format habituel (`{"errors": [...]}`).

| Méthode | Route | Description | Statut de succès |
|---|---|---|---|
| POST | `/legal-entities/{code}/journals/{number}/post` | Valide le journal ; `?dry_run=true` pour une validation à blanc. Renvoie les pièces créées ou prévues. Refus : 422 avec toutes les violations | 200 |
| GET | `/legal-entities/{code}/vouchers/{voucher}` | Lit une pièce et ses lignes (montants transaction et comptables, taux, combinaison). Absente : `REF-NOT-FOUND` (404) | 200 |
| GET | `/legal-entities/{code}/general-journal-entries` | Liste les pièces ; filtres `from_date`, `to_date`, `journal_name`, `transaction_type`, `account` | 200 |

### Règles appliquées

RG-01, RG-02, RG-03, RG-04, RG-05, RG-06, RG-07, RG-08, RG-10, RG-12, RG-17, RG-18, RG-20, RG-21 (cadrage §5). Limites connues et points reportés (verrouillage des périodes et des taux, garde-fou en base contre le passage `DRAFT` → `POSTED` en SQL brut) : voir la fiche T-010, section « Suites issues de la revue ». La contre-passation et l'extourne sont traitées en T-011 (voir « Contre-passation et extourne »).

## Contre-passation et extourne

Fiche : `docs/tasks/T-011.md`. Code : `app/modules/ledger/reversals.py`.

Une pièce validée n'est **jamais modifiée** (RG-07). Une erreur se corrige par une **contre-passation** (une pièce inverse). Les écritures d'encours se réinversent automatiquement à leur **date d'extourne** (RG-17, CTL-05).

### Contre-passation

- **Lien** : la pièce d'origine reste inchangée. La pièce inverse la référence par `reversed_entry_id`. Une pièce n'est contre-passée qu'**une seule fois**.
- **Journal miroir** : un journal de contre-passation est créé, numéroté par la séquence de journal du ledger, avec la description « Contre-passation de GEN-000001 ». Ses lignes reprennent compte, combinaison de dimensions, devise, projet, intervenant et quantité de l'origine, avec débit et crédit inversés. Le journal passe à `POSTED`.
- **Pièce `REVERSAL`** : elle porte `transaction_type` `REVERSAL`. Son numéro de document vient de la séquence du nom de journal de l'origine (ou du nom indiqué), continue ou non comme en validation. Le journal miroir et la pièce sont créés dans une seule transaction : en cas de refus, rien n'est écrit ni numéroté.
- **Montants** : chaque montant comptable est l'**exact opposé** de celui de l'origine, au **même taux de change**. Il n'y a pas de reconversion : un changement de taux depuis la validation ne modifie rien.
- **Date** : celle de l'origine par défaut, ou la date fournie. Une date antérieure à celle de l'origine est refusée (`REF-INVALID`).
- **Contrôles** (toutes les violations sont renvoyées ensemble) : entité active (RG-20) ; journal actif ; période ouverte à la date de contre-passation (RG-03, RG-12) ; séquence active ; pièce d'origine non encore contre-passée (RG-07) ; pièce d'origine qui est elle-même une contre-passation (RG-07, pour revenir à l'état initial, on ressaisit la pièce).
- **Pas de recontrôle des dimensions ni de la saisie manuelle** : choix délibéré. La contre-passation reproduit à l'identique une écriture déjà validée. Si le paramétrage a changé depuis (par exemple une agence restreinte à BE01 après la validation, ou un compte devenu à saisie bloquée), recontrôler rendrait une écriture devenue « invalide » impossible à corriger. La contre-passation reste donc possible. Seuls ces deux contrôles sont levés : l'entité active, la période ouverte, le journal actif et la séquence restent toujours contrôlés.
- Les lignes miroirs ne portent pas de date d'extourne : une contre-passation n'est jamais extournée.
- **Validation à blanc** (`?dry_run=true`) : contrôles et pièce prévue (numéro prévisionnel), rien d'écrit, aucun numéro consommé.
- **Hors périmètre** : contre-passation partielle d'une pièce, contre-passation d'un journal entier en une fois, planification automatique des extournes (le service et la route suffisent).

### Extourne à date

- **Sélection** : pièces validées de l'entité dont une ligne porte une date d'extourne, non encore contre-passées, et qui ne sont pas elles-mêmes des contre-passations.
- **Action** : chaque pièce due est contre-passée à sa date d'extourne (la pièce miroir est datée de cette date).
- **Idempotence** : une pièce extournée ne l'est plus. Une seconde exécution ne crée rien ; la relance est sans doublon.
- **Indépendance** : chaque extourne a son propre savepoint. Une période fermée (par exemple août en `ON_HOLD`) ne bloque que l'extourne concernée, qui est signalée en refus. Les autres passent. Une fois la période ouverte, une nouvelle exécution la traite.
- **Résultat** de l'exécution pour une date limite `up_to` :
  - `created` : pièces extournées (ou prévues, en `dry_run`) ;
  - `pending` : extournes dues après `up_to`, non traitées ;
  - `refused` : pièces refusées, avec leurs violations (code, message, champ).
- **Lecture** : `GET .../scheduled-reversals?up_to=` liste les extournes dues à cette date et non encore passées.
- **Validation à blanc** (`?dry_run=true`) : rien n'est écrit et aucun numéro n'est consommé.

### RG-22 : une date d'extourne par pièce

Dans une même pièce, soit **aucune** ligne n'a de date d'extourne, soit **toutes** ont **la même**. Contrôlé à la validation (`post_journal`, après RG-21) : une pièce mêlant deux dates serait extournée de façon déséquilibrée. En pratique, une pièce d'encours ne contient que des comptes d'encours (418200 / 706300, 706400 / 487000).

### Exemple

Pièce `GEN-000001` validée (706100 : −1 000,00 ; 530000 : +1 000,00), contre-passée le même jour :

| Pièce | Ligne | Compte | Montant transaction | Montant comptable | Type |
|---|---|---|---|---|---|
| `GEN-000001` (origine) | 1 | 706100 | −1000.00 | −1000.00 | `GENERAL` |
| `GEN-000001` (origine) | 2 | 530000 | +1000.00 | +1000.00 | `GENERAL` |
| `GEN-000002` (contre-passation) | 1 | 706100 | +1000.00 | +1000.00 | `REVERSAL` |
| `GEN-000002` (contre-passation) | 2 | 530000 | −1000.00 | −1000.00 | `REVERSAL` |

La somme par compte des deux pièces est nulle. `GET .../vouchers/GEN-000001` indique `reversed_by: GEN-000002` ; `GET .../vouchers/GEN-000002` indique `reverses: GEN-000001`. Les deux pièces restent immuables.

### Routes API

Routes vérifiées dans `app/modules/ledger/api.py`.

| Méthode | Route | Description | Statut de succès |
|---|---|---|---|
| POST | `/legal-entities/{code}/vouchers/{voucher}/reverse` | Contre-passe une pièce (`accounting_date`, `journal_name`, `text` facultatifs ; `?dry_run=true`). Renvoie la pièce créée ou prévue | 200 |
| GET | `/legal-entities/{code}/scheduled-reversals?up_to=` | Extournes dues à la date et non encore passées | 200 |
| POST | `/legal-entities/{code}/scheduled-reversals/run` | Extourne les pièces dues ; corps `{"up_to": "2026-08-01"}` ; `?dry_run=true`. Renvoie `created`, `pending`, `refused` | 200 |

## Règles appliquées

- **RG-16** : une nature en-tête n'est jamais imputable.
- **RG-19 / CTL-10** : classe 8 et natures HE exclues des états financiers. La contrainte est portée par les contrôles de compte décrits ci-dessus ; l'exclusion effective dans les états est traitée au lot L3.
- **RG-04 / CTL-07** : un compte à saisie manuelle bloquée ne pourra être mouvementé que par un module auxiliaire (clients, fournisseurs, immobilisations, banque, missions…), jamais par une écriture directe, afin que chaque écriture soit reliée à son objet de gestion. Le paramétrage existe ; le contrôle à la saisie du journal général est fait par T-009 (voir « Saisie du journal général (brouillon) »), la validation des écritures par T-010.
- **RG-03** : sans ledger, l'entité ne peut rien comptabiliser (voir `docs/modules/foundation.md`).
- **RG-11** (règles d'axes) et **RG-14** (dimensions dérivées) : paramétrage en place (1 008 règles, dérivations de nature et de ligne de service) ; contrôle des combinaisons fait par `resolve_combination` (T-007, voir « Combinaisons de dimensions »).
- **RG-13** (restriction par entité) : autorisations en place, création obligatoire pour Agence et Interco ; contrôlée à chaque résolution de combinaison (T-007).
- **RG-15** (Interco `999` par défaut) : appliquée à la résolution de combinaison (T-007).
- **RG-16** : contrôlée sur chaque valeur retenue à la résolution de combinaison (T-007).

## Routes API

Les comptes et plans sont identifiés par leur code métier ; les natures par leur code.

| Méthode | Route | Description | Statut de succès |
|---|---|---|---|
| POST | `/charts-of-accounts` | Crée un plan (`code`, `name`) | 201 |
| GET | `/charts-of-accounts` | Liste les plans | 200 |
| GET | `/charts-of-accounts/{code}` | Lit un plan, avec son nombre de comptes | 200 |
| GET | `/charts-of-accounts/{code}/main-accounts` | Liste les comptes, triés par numéro. Filtres optionnels : `account_class`, `account_type`, `reporting_nature`, `is_active` | 200 |
| GET | `/charts-of-accounts/{code}/main-accounts/{number}` | Lit un compte | 200 |
| POST | `/charts-of-accounts/{code}/main-accounts` | Crée un compte | 201 |
| PATCH | `/charts-of-accounts/{code}/main-accounts/{number}` | Modifie `name` et `is_active` ; tout autre champ est refusé (`REF-INVALID`) | 200 |
| GET | `/reporting-natures` | Liste les natures de premier niveau : les en-têtes avec leurs détails, et les natures sans en-tête | 200 |
| GET | `/reporting-natures/{code}` | Lit une nature. Avec `?chart=CODE`, renvoie aussi les comptes du plan rattachés à cette nature | 200 |
| PUT | `/legal-entities/{code}/ledger` | Crée le ledger de l'entité (`chart_of_accounts`, `fiscal_calendar`). Même valeurs déjà présentes : 200 sans effet. Autres valeurs : `REF-INVALID` | 201 (200 si déjà existant) |
| GET | `/legal-entities/{code}/ledger` | Lit le ledger de l'entité | 200 |
| GET | `/financial-dimensions` | Les 6 dimensions dans l'ordre de la structure, avec leur nombre de valeurs | 200 |
| GET | `/financial-dimensions/{code}/values` | Valeurs triées par code. Filtres optionnels : `is_active`, `legal_entity` (valeurs utilisables par cette entité) | 200 |
| GET | `/financial-dimensions/{code}/values/{value}` | Une valeur : attributs, valeur dérivée, entités autorisées (liste vide = toutes) | 200 |
| POST | `/financial-dimensions/{code}/values` | Crée une valeur (`value`, `name`, `attributes`, `derived_value` pour TypeMission, `legal_entities`). Refusé pour NatureReporting. Doublon : `REF-DUPLICATE` | 201 |
| PATCH | `/financial-dimensions/{code}/values/{value}` | Modifie `name`, `is_active`, `attributes` ; tout autre champ est refusé (`REF-INVALID`) | 200 |
| PUT | `/financial-dimensions/{code}/values/{value}/legal-entities` | Remplace la liste des entités autorisées (`[]` = toutes) | 200 |
| GET | `/charts-of-accounts/{code}/main-accounts/{number}/dimension-rules` | Les 6 règles du compte, dans l'ordre de la structure | 200 |
| GET | `/charts-of-accounts/{code}/main-accounts/{number}/dimension-rules/{dimension}` | Une règle du compte, avec `default_value` et `is_editable` | 200 |
| PATCH | `/charts-of-accounts/{code}/main-accounts/{number}/dimension-rules/{dimension}` | Modifie `default_value` (code ou `null`) et/ou `is_editable` ; tout autre champ refusé. Détail et contrôles : « Valeurs par défaut et caractère modifiable » | 200 |
| GET | `/charts-of-accounts/{code}/dimension-rules?dimension=&rule=` | Règles du plan filtrées (ex. `dimension=NatureFlux&rule=REQUIRED`) | 200 |
| POST | `/legal-entities/{code}/dimension-combinations` | Corps `{"account": "706100", "dimensions": {"Agence": "PAR", ...}}` : valide la combinaison pour l'entité et l'enregistre. `?dry_run=true` valide sans enregistrer. Réponse : `display_value`, `account`, `dimensions` (dimension, valeur, provenance). Erreurs : 422 avec toutes les violations. Entité de l'URL absente : `REF-NOT-FOUND` (404) | 201 si créée, 200 si existante ou `dry_run` |
| GET | `/charts-of-accounts/{code}/dimension-combinations/{display_value}` | Lit une combinaison enregistrée du plan (valeurs par dimension, sans provenance). Absente : `REF-NOT-FOUND` (404) | 200 |
| POST | `/legal-entities/{code}/number-sequences` | Crée une séquence (`code`, `name`, `prefix`, `padding`, `next_number`, `is_active`). Détail : « Journaux et numérotation » | 201 |
| GET | `/legal-entities/{code}/number-sequences` | Liste les séquences de l'entité, triées par code | 200 |
| GET | `/legal-entities/{code}/number-sequences/{seq}` | Lit une séquence, avec `preview` (prochain numéro, sans le consommer ; `null` si épuisée) | 200 |
| PATCH | `/legal-entities/{code}/number-sequences/{seq}` | Modifie `name`, `is_active`, `next_number` (hausse seulement), `prefix` et `padding` (tant qu'aucun numéro n'est attribué) ; tout autre champ refusé (`REF-INVALID`) | 200 |
| POST | `/legal-entities/{code}/journal-names` | Crée un nom de journal (`code`, `description`, `journal_type`, `voucher_sequence`) | 201 |
| GET | `/legal-entities/{code}/journal-names` | Liste les journaux de l'entité ; filtre optionnel `is_active` | 200 |
| GET | `/legal-entities/{code}/journal-names/{journal}` | Lit un journal | 200 |
| PATCH | `/legal-entities/{code}/journal-names/{journal}` | Modifie `description`, `is_active`, `voucher_sequence` ; tout autre champ refusé (`REF-INVALID`) | 200 |
| PATCH | `/legal-entities/{code}/ledger` | Fixe `journal_sequence` (code de séquence, ou `null` pour retirer). Seul champ modifiable du ledger ; `chart_of_accounts` et `fiscal_calendar` refusés (`REF-INVALID`) | 200 |
| POST | `/legal-entities/{code}/journals` | Crée un brouillon de journal général ; numéro attribué. Détail : « Saisie du journal général (brouillon) » | 201 |
| GET | `/legal-entities/{code}/journals` | Liste les journaux de l'entité (filtres `status`, `journal_name`) | 200 |
| GET | `/legal-entities/{code}/journals/{number}` | Lit un journal avec ses lignes et son récapitulatif | 200 |
| DELETE | `/legal-entities/{code}/journals/{number}` | Supprime un brouillon | 204 |
| POST | `/legal-entities/{code}/journals/{number}/lines` | Ajoute une ligne contrôlée à la saisie | 201 |
| PATCH | `/legal-entities/{code}/journals/{number}/lines/{line}` | Modifie une ligne (contrôles rejoués) | 200 |
| DELETE | `/legal-entities/{code}/journals/{number}/lines/{line}` | Supprime une ligne d'un brouillon | 204 |
| POST | `/legal-entities/{code}/journals/{number}/post` | Valide le journal (`?dry_run=true` : validation à blanc). Détail : « Validation des journaux » | 200 |
| GET | `/legal-entities/{code}/vouchers/{voucher}` | Lit une pièce validée et ses lignes | 200 |
| GET | `/legal-entities/{code}/general-journal-entries` | Liste les pièces (filtres `from_date`, `to_date`, `journal_name`, `transaction_type`, `account`) | 200 |
| POST | `/legal-entities/{code}/vouchers/{voucher}/reverse` | Contre-passe une pièce (`accounting_date`, `journal_name`, `text` facultatifs ; `?dry_run=true`). Détail : « Contre-passation et extourne » | 200 |
| GET | `/legal-entities/{code}/scheduled-reversals?up_to=` | Extournes dues à la date et non encore passées | 200 |
| POST | `/legal-entities/{code}/scheduled-reversals/run` | Extourne les pièces dues ; corps `{"up_to": "2026-08-01"}` ; `?dry_run=true` | 200 |

Notes :

- Un compte mouvementé est protégé contre un rechargement qui changerait son type ou sa nature (T-010, voir « Validation des journaux »).
- Erreurs de référence : dans le corps, un plan ou un calendrier inconnu renvoie `REF-UNKNOWN` (422) ; l'entité absente de l'URL renvoie `REF-NOT-FOUND` (404).

## Hors périmètre à ce stade

- Origine des écritures autres que la saisie manuelle du journal général (auxiliaires) : contrôle RG-04 selon l'origine. L'entité active est contrôlée à la validation (T-010).
- Désactivation ou suppression de combinaisons : non prévues, les combinaisons sont immuables.
- Modification de la règle d'axe elle-même (`rule`) par l'API ; création de dimension. Valeurs par défaut et caractère modifiable : voir ci-dessus.
- Valeurs par défaut par entité ou par utilisateur, et valeurs issues des auxiliaires (client, mission) : lots ultérieurs (ADR-004).
- Traçabilité des changements de paramétrage (défauts, modifiabilité).
- Suppression de comptes ou de natures ; modification de la nature, du type ou des indicateurs de contrôle par l'API.
- Reprise des écritures de la simulation (lot ultérieur) ; TVA dans les données de démonstration (lot ultérieur).
- Contrôle des écritures et immuabilité des comptes mouvementés : fait en T-010 (voir « Validation des journaux »).

## Historique

- T-012 (19/12/2026) : chargement complet du référentiel en une commande (`app/bootstrap.py`, `scripts/bootstrap.py`), désactivation des comptes retirés avec garde-fou des 10 %, refus d'un ledger sur un plan vide, données de démonstration `[DEMO]` (`--demo`). Terminée (revue du contrôleur comptable : conforme avec réserves, réserves traitées).
- T-011 (19/12/2026) : contre-passation d'une pièce validée (journal miroir et pièce `REVERSAL`, `reversals.py`), extourne à date idempotente, RG-22 à la validation, 3 routes. 45 tests d'acceptation, suite complète verte. En revue (revue du contrôleur comptable en cours).
- T-010 (19/12/2026) : validation des journaux en écritures définitives (`general_journal_entry`, `general_journal_account_entry`, migration 0011), numéros de document par séquence continue ou non (`is_continuous`), contrôles collectés avant écriture, validation à blanc, immuabilité en base, garde du référentiel sur les comptes mouvementés, 3 routes. Structurante : en revue, en attente de validation (ADR-005 à valider).
- T-009 (19/12/2026) : saisie du journal général en brouillon (`journal_header`, `journal_line`, migration 0010), numéro de journal à la création, contrôles de ligne groupés à la saisie, récapitulatif par pièce, 7 routes. Terminée.
- T-008 (19/12/2026) : séquences de numérotation par entité (`number_sequence`), noms de journaux (`journal_name`, type `GENERAL`), séquence de journal du ledger, clés composites « même entité » (RG-09), attribution sous verrou sans trou (RG-08), migration 0009, 9 routes. Terminée.
- T-013 (18/12/2026) : valeur par défaut et caractère modifiable par règle d'axe (`default_value_id`, `is_editable`, migration 0008), route PATCH des règles, ordre de détermination revu, nature de reporting modifiable dans son regroupement, blocage de désactivation d'un défaut. Structurante : en revue, en attente de validation (ADR-004 à valider).
- T-007 (18/12/2026) : combinaisons de dimensions (`dimension_combination`, migration 0007), résolution avec règles d'axes, dérivations, valeur par défaut, entités autorisées et erreurs groupées ; routes des combinaisons ; triggers d'immuabilité. Structurante : en revue, en attente de validation.
- T-006 (18/12/2026) : dimensions financières, valeurs, entités autorisées, règles d'axes (1 008), chargement `load_financial_dimensions`, routes dimensions. Structurante : en revue, en attente de validation.
- T-005 (18/12/2026) : plan de comptes, natures de reporting, comptes principaux, ledger (paramètres comptables de l'entité), chargement du référentiel. Structurante : en attente de validation. Décision : ADR-003.
