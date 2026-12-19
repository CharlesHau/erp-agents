# Spec 00 — Cadrage du projet (phase 0)

> Statut : **v0.3 — validée par Charles le 18/12/2026**, intégrant la spec 01 (plan de comptes et dimensions financières) et les arbitrages D-06 à D-08.
> Ce document est la référence commune de tous les agents. Toute règle de gestion citée ailleurs (RG-xx) renvoie ici.
> Le **référentiel comptable** (comptes, natures, dimensions, valeurs, règles d'axes) est défini dans `docs/specs/01-plan-de-comptes-et-dimensions.md`, qui fait foi en cas de divergence sur le contenu du référentiel.

---

## 1. Objectif

Construire, à l'aide d'une équipe d'agents IA (Claude), une **ébauche d'ERP financier** inspirée fonctionnellement de Microsoft Dynamics 365 Finance & Operations, pour un groupe fictif de cabinets d'expertise comptable multi-pays :
multi-entités juridiques, grand livre avec structure de compte et dimensions financières contrôlées, journaux, validation d'écritures, puis tiers (fournisseurs / clients) et reporting.

**Inspiration, pas copie** : on reprend des concepts fonctionnels connus (entité juridique, compte principal, structure de compte, dimension financière, journal, pièce, statut de période…), jamais de code, de données ou de documentation Microsoft, ni de données client réelles. Toutes les données sont fictives.

## 2. Stack technique (validée)

| Couche | Choix |
|---|---|
| Back-end | Python 3.12+, FastAPI |
| Base de données | PostgreSQL 16 (SQLite toléré en local pour les tests unitaires) |
| Accès aux données | SQLAlchemy 2.x + Alembic (migrations) |
| Validation | Pydantic v2 |
| Tests | pytest (+ httpx pour les tests d'API) |
| Interface | React 19 + TypeScript + Vite + Fluent UI React v9, client typé généré depuis l'OpenAPI (ADR-006, T-015 à T-017) |
| Versionnage | Git, une branche par tâche |
| Agents | 100 % Claude : Claude Code + sous-agents (`.claude/agents/`), puis Claude Agent SDK |

## 3. Périmètre MVP — découpage en lots

| Lot | Contenu | Hors périmètre du lot |
|---|---|---|
| **L0 – Socle** | Entités juridiques, devises, taux de change, calendrier fiscal (exercice juillet → juin), périodes et statut de période par entité | Calendriers multiples par entité, taux moyens et de clôture (consolidation) |
| **L1 – Grand livre** | Plan de comptes partagé (168 comptes), natures de reporting, six dimensions financières, **règles d'axes par compte** (structure de compte), dimensions dérivées, journal général (saisie, contrôle, validation), écritures validées, contre-passation, extourne | Workflow d'approbation des journaux, réouverture de période par rôle, interco automatique, consolidation |
| **L2 – Tiers** | Groupes de tiers et comptes collectifs (spec 01 §5), fournisseurs, clients, factures, règlements, écritures GL automatiques, contrôle des doublons de factures | Rapprochement bancaire, relances, lettrage avancé |
| **L3 – Reporting** | Balance, grand livre détaillé, compte de résultat de gestion par nature de reporting, bilan, par entité et par dimension ; exclusion de la classe 8 | Reporting groupe consolidé |
| **Lots ultérieurs** | Suivi des temps (classe 8), clôture (comptes à solder, réévaluation des devises), workflow d'OD, plans de comptes légaux locaux par table de correspondance, reprise des données de la simulation | — |

La phase de réalisation commence par **L0 puis L1**. L2 et L3 feront l'objet de specs dédiées (`10-tiers.md`, `20-reporting.md`).

## 4. Modèle de données cible — L0 et L1

Conventions : noms de tables et colonnes **en anglais, snake_case** ; clé primaire `id` (UUID) en base, **codes métier exposés dans l'API** ; colonnes d'audit `created_at`, `updated_at` sur toutes les tables de référentiel.
**Tous les montants et quantités en `NUMERIC(20,6)`** — jamais de `float`.

### 4.1 Socle (L0)

**`currency`** — devise
| Colonne | Type | Règle |
|---|---|---|
| code | CHAR(3), unique | ISO 4217 (EUR, CHF, USD…) |
| name | TEXT | |
| decimals | SMALLINT | 2 par défaut ; sert à l'arrondi |

**`exchange_rate`** — taux de change
| Colonne | Type | Règle |
|---|---|---|
| from_currency, to_currency | CHAR(3) FK currency | différentes |
| rate_type | TEXT | `DEFAULT` en MVP |
| valid_from | DATE | unique avec (from, to, rate_type) |
| rate | NUMERIC(20,10) | > 0 ; 1 unité de `from` = `rate` unités de `to` |

**`legal_entity`** — entité juridique (valeurs : spec 01 §3.1)
| Colonne | Type | Règle |
|---|---|---|
| code | VARCHAR(4) unique | FR01, FR02, BE01, LU01, CH01 |
| name | TEXT | |
| country_code | CHAR(2) | ISO 3166 |
| accounting_currency | CHAR(3) FK currency | devise comptable |
| is_active | BOOLEAN | |

**`fiscal_calendar`**, **`fiscal_year`**, **`fiscal_period`** — calendrier partagé entre entités
| Table | Colonnes clés | Règle |
|---|---|---|
| fiscal_calendar | code, name | un calendrier `JUL-JUN` en MVP |
| fiscal_year | calendar_id, name, start_date, end_date | du 1er juillet au 30 juin ; pas de chevauchement dans un calendrier |
| fiscal_period | fiscal_year_id, number, name, start_date, end_date, period_type | `OPENING` / `OPERATING` / `CLOSING` ; les périodes OPERATING couvrent l'exercice sans trou ni chevauchement |

**`ledger_period_status`** — statut de période **par entité**
| Colonne | Type | Règle |
|---|---|---|
| legal_entity_id | FK | |
| fiscal_period_id | FK | unique avec legal_entity_id |
| status | TEXT | `OPEN` / `ON_HOLD` / `CLOSED` |

### 4.2 Grand livre (L1)

**`chart_of_accounts`** — plan de comptes **unique, partagé** par toutes les entités : code, name.

**`reporting_nature`** — hiérarchie de gestion à deux niveaux (spec 01 §4.6)
| Colonne | Type | Règle |
|---|---|---|
| code | VARCHAR(4) unique | ex. CA00 (en-tête), CA01 (détail) |
| name | TEXT | |
| is_header | BOOLEAN | un en-tête n'est jamais rattaché à un compte |
| parent_id | FK reporting_nature, nullable | en-tête de rattachement ; nul pour les en-têtes et pour les natures PR (point ouvert spec 01 §9.1) |
| excluded_from_financial_statements | BOOLEAN | vrai pour HE00 à HE04 (CTL-10) |

**`main_account`** — compte principal (valeurs : spec 01 §6)
| Colonne | Type | Règle |
|---|---|---|
| chart_of_accounts_id | FK | |
| account_number | CHAR(6) | unique dans le plan |
| name | TEXT | |
| account_type | TEXT | `ASSET` / `LIABILITY` / `ASSET_LIABILITY` / `EQUITY` / `EXPENSE` / `REVENUE` / `STATISTICAL` |
| origin | TEXT | PCG, sous-compte cabinet, extension cabinet, fictif classe 8 |
| reporting_nature_id | FK, nullable | **nature fixe** ; obligatoire pour les classes 6, 7 et 8 (sauf comptes de contrepartie 869xxx) |
| allow_manual_entry | BOOLEAN | **paramétrable** compte par compte dans l'application ; valeur initiale issue du référentiel (faux pour les collectifs, banques 512100/512200 et immobilisations) ; un rechargement du référentiel ne l'écrase pas |
| is_control_account | BOOLEAN | compte collectif de tiers |
| party_group_code | VARCHAR, nullable | groupe de tiers rattaché (CLI-FR, FRS-ETR…) — utilisé en L2 |
| is_bank | BOOLEAN | |
| is_fixed_asset | BOOLEAN | |
| requires_reversal_date | BOOLEAN | vrai pour 418200, 487000, 706300, 706400 (CTL-05) |
| must_be_zero_at_closing | BOOLEAN | vrai pour 471000, 580000 (CTL-06) — exploité au lot clôture |
| is_statistical | BOOLEAN | classe 8 |
| posting_event | VARCHAR, nullable | code d'événement métier (C05, P07, G04…) — informatif en MVP |
| is_active | BOOLEAN | |

**`ledger`** — paramètres comptables de l'entité (1 par entité) : legal_entity_id (unique), chart_of_accounts_id, fiscal_calendar_id.

**`financial_dimension`** — les six dimensions (spec 01 §4), dans l'ordre de la structure de compte
| Colonne | Type | Règle |
|---|---|---|
| code | VARCHAR unique | `Agence`, `NatureReporting`, `TypeMission`, `LigneService`, `NatureFlux`, `Interco` |
| name | TEXT | |
| display_order | SMALLINT | 1 à 6 ; ordre d'affichage de la combinaison |

**`dimension_value`** — valeurs des dimensions
| Colonne | Type | Règle |
|---|---|---|
| dimension_id | FK | |
| value | VARCHAR | unique par dimension |
| name | TEXT | |
| is_active | BOOLEAN | |
| is_header | BOOLEAN | NatureReporting seulement : en-tête non imputable |
| derived_value_id | FK dimension_value, nullable | **TypeMission** : ligne de service dérivée |
| is_default | BOOLEAN | **Interco** : vrai pour `999` |
| attributes | JSONB | attributs descriptifs (compte de produit, facturation, méthode d'encours, part de CA…) |

**`dimension_value_legal_entity`** — **entités juridiques autorisées** par valeur de dimension (valable pour toutes les dimensions)
| Colonne | Type | Règle |
|---|---|---|
| dimension_value_id | FK | unique avec legal_entity_id |
| legal_entity_id | FK | entité autorisée à utiliser la valeur |

Sémantique : une valeur **sans aucune ligne** dans cette table est autorisée dans **toutes** les entités ; dès qu'une ligne existe, seules les entités listées sont autorisées. Paramétrage initial (modifiable dans l'application) :
- **Agence** : autorisée uniquement dans son entité de rattachement (spec 01 §3.2) ;
- **Interco** : chaque entité partenaire est autorisée dans toutes les entités **sauf elle-même** ; `999` est autorisé partout. Autoriser un code Interco sur sa propre entité se fait en ajoutant la ligne correspondante.

> Les valeurs de NatureReporting sont tenues dans `reporting_nature` et **exposées** comme valeurs de la dimension `NatureReporting` (une ligne `dimension_value` par nature, synchronisée). L'agent `modele-donnees` peut proposer une autre implémentation dans un ADR, à condition de garder une seule source.

**`account_dimension_rule`** — **structure de compte** : règle d'axe par compte et par dimension (spec 01 §6.1)
| Colonne | Type | Règle |
|---|---|---|
| main_account_id | FK | unique avec dimension_id |
| dimension_id | FK | une ligne pour **chaque** compte × dimension (168 × 6) |
| rule | TEXT | `REQUIRED` (O) · `OPTIONAL` (F) · `FORBIDDEN` (–) · `FIXED` (AT) · `REQUIRED_EXCLUDING` (O≠AT) · `DERIVED` (nature fixe du compte) · `DERIVED_FROM_TYPE_MISSION` (ligne de service) |
| value_id | FK dimension_value, nullable | valeur fixée (FIXED, DERIVED) ou exclue (REQUIRED_EXCLUDING) |

**`dimension_combination`** — combinaison validée compte + valeurs (équivalent de la « dimension de comptabilité » D365), réutilisée par les lignes de journal et les écritures validées
| Colonne | Type | Règle |
|---|---|---|
| main_account_id | FK | |
| display_value | VARCHAR unique | `Compte-Agence-Nature-TypeMission-LigneService-Flux-Interco`, valeur vide pour un axe absent (ex. `706100-PAR-CA01-CO_TEN-CO--999`) |
| dimension_combination_value | table fille | (combination_id, dimension_id, dimension_value_id) |

Une combinaison n'est créée **qu'après** validation complète (RG-11 à RG-16). Elle est ensuite immuable.

**Attributs de ligne** (spec 01 §4, hors structure de compte) : `proj_id` (mission), `worker` (matricule), `quantity` (heures). Ils sont portés par les lignes, pas par les combinaisons.

**`number_sequence`** — séquence de numérotation par entité (T-008) : legal_entity_id, code, name, prefix, padding, next_number, last_allocated, is_active ; attribution sous verrou, sans trou à transaction validée (RG-08).

**`journal_name`** — nom de journal : legal_entity_id, code (ex. `GEN`), description, journal_type (`GENERAL`), voucher_sequence_id (séquence des numéros de pièce, **même entité** garantie par clé étrangère composite), is_active. Le `ledger` porte aussi `journal_sequence_id` (séquence des numéros de journal).

**`journal_header`** / **`journal_line`** — journal en saisie (non validé)
| Table | Colonnes clés |
|---|---|
| journal_header | legal_entity_id, journal_name_id, journal_number (unique par entité), description, status `DRAFT` / `POSTED` |
| journal_line | header_id, line_number, accounting_date, voucher_group (regroupement provisoire ; le numéro de pièce définitif est attribué à la validation, RG-08), main_account_id, dimension_combination_id (même compte, FK composite), description, transaction_currency_id, debit, credit, reversal_date (nullable), proj_id, worker, quantity — le taux de change est déterminé à la validation (RG-05) |

**`general_journal_entry`** / **`general_journal_account_entry`** — écritures **validées** (immuables)
| Table | Colonnes clés |
|---|---|
| general_journal_entry | legal_entity_id, voucher = numéro de document (unique par entité), accounting_date = date du document, fiscal_period_id, journal_header_id, journal_name_id, transaction_type, posted_at, reversed_entry_id (nullable, unique), reversal_date (nullable) |
| general_journal_account_entry | entry_id, dimension_combination_id, main_account_id (dénormalisé pour le reporting), text, transaction_currency, transaction_amount (signé), accounting_amount (signé, devise comptable), exchange_rate, proj_id, worker, quantity |

Convention de signe des écritures validées (spec 01 §2.6) : **débit positif, crédit négatif**. La somme des `accounting_amount` d'une pièce vaut donc 0.

## 5. Règles de gestion (invariants)

Ces règles sont **non négociables** : chacune doit être couverte par au moins un test, et l'agent `controleur-comptable` les vérifie à chaque revue. La colonne CTL renvoie aux exigences de contrôle de la spec 01 §8.

### 5.1 Écritures et périodes

| ID | Règle | CTL |
|---|---|---|
| RG-01 | Une pièce (voucher) est **équilibrée en devise comptable** : somme des débits = somme des crédits, tolérance 0. | |
| RG-02 | Une ligne porte **soit un débit, soit un crédit**, strictement positif — jamais les deux, jamais zéro. | |
| RG-03 | La date comptable appartient à une période **OPERATING** dont le statut est **OPEN** pour l'entité concernée. | CTL-03 |
| RG-04 | Le compte principal est **actif**. Un compte dont `allow_manual_entry` est faux **refuse toute écriture saisie directement** (journal général) : il ne peut être mouvementé que par un module auxiliaire (clients, fournisseurs, immobilisations, banque, missions…), afin que chaque écriture soit reliée à son objet de gestion. | CTL-07 |
| RG-05 | Montant comptable = montant transaction × taux, **arrondi** au nombre de décimales de la devise comptable (`ROUND_HALF_UP`, pas d'arrondi bancaire). Taux = 1 si devise transaction = devise comptable. Sinon, taux en vigueur à la date comptable ; absence de taux → rejet. | |
| RG-06 | Si l'arrondi déséquilibre la pièce en devise comptable, la validation est **rejetée** (pas d'écart d'arrondi automatique en MVP). | |
| RG-07 | Une écriture validée est **immuable** : aucune modification ni suppression. Correction uniquement par **contre-passation** (nouvelle pièce inverse, liée par `reversed_entry_id`). Une pièce ne peut être contre-passée qu'une fois. | |
| RG-08 | Les **numéros de document** (numéros de pièce) sont **uniques par entité** et attribués **automatiquement à la validation** par la séquence du nom de journal (format paramétrable, ex. `OD00001`, `MFA00001`). Séquence **continue** : aucun trou ; séquence **non continue** : trous admis (ADR-005). | |
| RG-09 | Un journal appartient à **une seule entité** ; toutes ses lignes portent sur cette entité. | |
| RG-10 | La validation d'un journal est **atomique** : soit toutes ses pièces sont validées, soit aucune (transaction base de données). Les erreurs sont toutes renvoyées, pas seulement la première. | |
| RG-12 | Statut de période : `ON_HOLD` et `CLOSED` bloquent la validation ; seul `OPEN` l'autorise. La réouverture par rôle de clôture est hors MVP. | CTL-03 |
| RG-18 | Dans une pièce, les lignes **statistiques** (classe 8) s'équilibrent entre elles, et les lignes financières entre elles : une écriture d'heures ne compense jamais un montant financier. | |
| RG-19 | La classe 8 et les natures HE sont **exclues de tout état financier** (balance, bilan, compte de résultat). Appliquée au lot L3. | CTL-10 |
| RG-20 | L'**entité juridique est active** : une entité désactivée ne peut plus rien valider. | |
| RG-21 | Toutes les lignes d'une **pièce** ont la **même date comptable**, qui est la date du document. | |
| RG-22 | Dans une pièce, soit **aucune** ligne n'a de date d'extourne, soit **toutes** ont la **même** date d'extourne : l'extourne automatique reste équilibrée. | CTL-05 |

### 5.2 Structure de compte et dimensions

| ID | Règle | CTL |
|---|---|---|
| RG-11 | Chaque ligne respecte les **règles d'axes de son compte** : `REQUIRED` → valeur présente ; `FORBIDDEN` → aucune valeur ; `OPTIONAL` → présente ou non ; `FIXED` → valeur imposée par le système ; `REQUIRED_EXCLUDING` → valeur présente et différente de la valeur exclue. Une seule valeur par dimension. | CTL-01 |
| RG-13 | **Restriction par entité** : une valeur de dimension n'est utilisable dans une entité que si elle y est autorisée (`dimension_value_legal_entity`, sans ligne = toutes les entités). Exemples avec le paramétrage initial : agence PAR interdite dans BE01 ; Interco FR01 interdit dans FR01 tant que le paramétrage ne l'autorise pas. | CTL-01 |
| RG-14 | **Dimensions dérivées** : la NatureReporting est **remplie automatiquement** avec celle du compte dès la saisie du compte ; la LigneService est celle du TypeMission dès qu'un type de mission est saisi. Une valeur saisie qui contredit la valeur dérivée est **rejetée** (pas d'écrasement silencieux), sauf si le paramétrage du compte rend la nature **modifiable** (ADR-004) — la nature saisie doit alors appartenir au **même regroupement** que celle du compte, et une nature HE n'est admise que sur un compte statistique (et inversement) ; la LigneService dérivée n'est jamais modifiable. | CTL-01, CTL-10 |
| RG-15 | **Interco** : quand l'axe est requis et non saisi, il prend la valeur par défaut `999` (hors groupe). | |
| RG-16 | Seules les valeurs **actives** et **non en-tête** sont imputables (une nature en-tête comme CA00 ne l'est jamais). | |
| RG-17 | Les lignes sur un compte `requires_reversal_date` portent une **date d'extourne** obligatoire, postérieure à la date comptable. | CTL-05 |

### 5.3 Exigences de contrôle de la spec 01 traitées plus tard

| CTL | Exigence | Lot |
|---|---|---|
| CTL-02 | Approbation des journaux d'OD, interdiction des comptes bancaires en OD, pièce justificative | Workflow d'OD |
| CTL-04 | Refus des factures fournisseurs en double | L2 |
| CTL-06 | Comptes 471000 et 580000 soldés à la clôture | Clôture |
| CTL-08 | Rejet de prélèvement : réouverture et relettrage de la facture | L2 |
| CTL-09 | Réévaluation mensuelle des banques en devise | Clôture |
| CTL-10 | Exclusion de la classe 8 des états financiers | L3 |

## 6. Référentiel et données de démonstration

### 6.1 Référentiel (données de paramétrage)

- **Source de vérité** : `docs/specs/01-plan-de-comptes-et-dimensions.md`.
- **Extraction** : `python scripts/extract_referentiel.py` génère les CSV de `data/referentiel/` et vérifie la cohérence (168 comptes, natures existantes et non en-tête, comptes collectifs et comptes de produit présents dans le plan, préfixe type de mission = ligne de service, agences rattachées à une entité connue). **Les CSV ne s'éditent pas à la main** : on modifie la spec, puis on relance le script.
- **Chargement** : `python scripts/bootstrap.py` (tâche T-012) charge ces CSV en base en une transaction, de façon idempotente ; `--demo` ajoute les données de démonstration. Les comptes absents du CSV sont désactivés, jamais supprimés (refus au-delà de 10 % sauf `--allow-mass-deactivation`).

| Fichier | Contenu |
|---|---|
| `legal_entities.csv` | 5 entités (FR02 : référentiel seulement) |
| `main_accounts.csv` | 168 comptes avec type, nature fixe et indicateurs de contrôle |
| `account_dimension_rules.csv` | 1 008 règles d'axes (168 comptes × 6 dimensions) |
| `dimensions.csv` | les 6 dimensions dans l'ordre de la structure |
| `dimension_value_entities.csv` | paramétrage initial des entités autorisées par valeur (agences, Interco) |
| `dim_agence.csv`, `dim_ligne_service.csv`, `dim_type_mission.csv`, `dim_nature_flux.csv`, `dim_interco.csv`, `dim_nature_reporting.csv` | valeurs des dimensions avec leurs attributs |
| `party_groups.csv` | 8 groupes de tiers et leurs comptes collectifs (L2) |
| `internal_time_codes.csv` | codes de temps internes (lot suivi des temps) |

### 6.2 Données de démonstration (fictives)

- Devises : EUR, CHF, USD ; taux EUR/CHF et EUR/USD mensuels fictifs.
- Calendrier `JUL-JUN` : exercices 2024-2025, 2025-2026 (ceux de la simulation) et 2026-2027 ; 12 périodes mensuelles + ouverture + clôture.
- Statut des périodes : exercices passés `CLOSED`, exercice en cours `OPEN`.
- Quelques journaux de démonstration par entité, couvrant chaque règle d'axe (un exemple valide par cas de la spec 01 §6.1).

La reprise des ~2,7 millions de lignes de la simulation est un **lot ultérieur** ; elle servira de test de charge et de recette du moteur de règles.

## 7. Conventions du dépôt

```
erp/
├── app/
│   ├── core/            # config, base de données, erreurs communes
│   ├── modules/
│   │   ├── foundation/  # L0
│   │   └── ledger/      # L1
│   │       ├── models.py
│   │       ├── schemas.py
│   │       ├── services.py   # règles de gestion ici, pas dans les routes
│   │       ├── dimensions.py # moteur de règles d'axes et de dérivation (RG-11 à RG-16)
│   │       └── api.py
│   └── main.py
├── data/referentiel/    # CSV générés depuis la spec 01 (ne pas éditer)
├── migrations/          # Alembic
├── tests/
│   ├── foundation/
│   └── ledger/
├── scripts/             # extraction et chargement du référentiel, données de démo
├── docs/
│   ├── specs/           # 00-cadrage.md, 01-plan-de-comptes-et-dimensions.md, …
│   ├── tasks/           # fiches de tâche rédigées par l'orchestrateur
│   ├── decisions/       # journal des décisions (ADR)
│   └── reviews/         # rapports du contrôleur comptable
└── .claude/agents/      # définitions des agents travailleurs
```

- **Langue** : code, noms techniques et messages de commit en anglais ; specs, fiches de tâche et documentation en français. Les **codes métier** du référentiel restent ceux de la spec 01 (`Agence`, `CO_TEN`, `ENC_CLI`…).
- **Branches** : `task/T-XXX-description-courte`.
- **Commits** : Conventional Commits (`feat(ledger): ...`, `test(ledger): ...`).
- **Règles de gestion** : implémentées dans `services.py` et `dimensions.py`, jamais dans les routes API ni dans les modèles.
- **Erreurs métier** : exceptions typées (`BusinessRuleViolation` avec code RG-xx), traduites en HTTP 422 par l'API.

## 8. Définition de « terminé » (DoD) d'une tâche

1. Le code respecte la fiche de tâche et ne sort pas de son périmètre.
2. Les tests de la tâche passent, et **toute la suite de tests** passe.
3. Chaque RG concernée par la tâche est couverte par au moins un test nommé `test_rgXX_...`.
4. La migration Alembic est réversible (`upgrade` puis `downgrade` sans erreur).
5. Le contrôleur comptable a rendu un avis **CONFORME**.
6. La documentation est à jour (fiche de tâche clôturée, changelog).
7. Charles a validé la fusion pour toute tâche marquée « décision structurante ».

## 9. Backlog initial

| ID | Lot | Tâche | Agents | Structurante |
|---|---|---|---|---|
| T-001 | — | Squelette du projet (FastAPI, config, base, Alembic, pytest) | dev-module | Oui |
| T-002 | L0 | Devises et taux de change | modele-donnees → dev-module → testeur | Non |
| T-003 | L0 | Entités juridiques | modele-donnees → dev-module → testeur | Non |
| T-004 | L0 | Calendrier fiscal juillet → juin, exercices, périodes, statut par entité | modele-donnees → dev-module → testeur → controleur | Oui |
| T-005 | L1 | Plan de comptes, natures de reporting, comptes principaux, ledger | modele-donnees → dev-module → testeur | Oui |
| T-006 | L1 | Dimensions, valeurs, entités autorisées par valeur, règles d'axes par compte | modele-donnees → dev-module → testeur → controleur | Oui |
| T-007 | L1 | **Moteur de combinaisons** : validation des règles d'axes, dérivations, valeurs par défaut, création des combinaisons (RG-11, RG-13 à RG-16) | dev-module → testeur → controleur | Oui |
| T-008 | L1 | Noms de journaux et séquences de pièces | dev-module → testeur | Non |
| T-009 | L1 | Saisie du journal général (brouillon), avec contrôle des combinaisons à la saisie | dev-module → testeur | Non |
| T-010 | L1 | **Validation du journal** (RG-01 à RG-18) | dev-module → testeur → controleur | Oui |
| T-011 | L1 | Contre-passation et extourne à la date d'extourne (RG-07, RG-17) | dev-module → testeur → controleur | Non |
| T-012 | L0/L1 | Chargement du référentiel (CSV → base) et données de démonstration | dev-module → testeur → controleur | Non |
| T-013 | L1 | **Valeurs par défaut et modifiabilité par compte** : pour chaque compte et chaque dimension, une valeur saisie automatiquement par défaut et un indicateur « modifiable » ou « imposée », en plus du caractère obligatoire / facultatif / interdit ; la nature de reporting reste remplie automatiquement dès la saisie du compte (demande de Charles, 18/12/2026) | modele-donnees → dev-module → testeur → controleur | Oui |
| T-014 | Outillage | Environnement GitHub Codespaces, provenance des dimensions, groupe de pièce par défaut | dev-module | Non |
| T-015 | UI | **Socle de l'interface** : projet `frontend/`, cadre de navigation, sélecteur d'entité, modèles de page liste / détail, client typé, CI, Codespaces ; premier écran (devises et taux) | dev-module → testeur | Oui |
| T-016 | UI | Écrans de paramétrage : socle (entités, devises, taux, calendrier, périodes) et grand livre (plan de comptes, comptes, natures, dimensions et valeurs, règles d'axes, séquences, noms de journaux, ledger) | dev-module → testeur | Non |
| T-017 | UI | Écrans de saisie comptable : journaux (liste, en-tête, grille de lignes, saisie des combinaisons), validation et simulation, pièces et écritures, contre-passation, extournes planifiées | dev-module → testeur → controleur | Non |

T-012 peut être menée en parallèle de T-008 une fois T-006 terminée ; elle sert de jeu de test aux tâches T-007 à T-011.

## 10. Décisions

### 10.1 Tranchées (18/12/2026)

| # | Décision |
|---|---|
| D-01 | UUID en base, codes métier dans l'API. |
| D-02 | Un seul plan de comptes partagé par toutes les entités (spec 01 §2.1) ; spécificités locales par paramètres et, plus tard, par tables de correspondance. |
| D-03 | Structure de compte unique avec règles d'axes par compte dès L1 (spec 01 §2.2-2.3), plutôt qu'une saisie libre des dimensions. |
| D-04 | Mission, collaborateur et quantité sont des **attributs de ligne**, pas des dimensions (spec 01 §4, point ouvert §9.7 tranché dans le sens de la simulation). |
| D-05 | Exercice fiscal du 1er juillet au 30 juin. |
| D-06 | Dépôt hébergé sur **GitHub**. |
| D-07 | Les entités autorisées se paramètrent **par valeur de dimension**, pour toutes les dimensions (RG-13). Un code Interco peut être utilisé sur sa propre entité si le paramétrage le permet. Paramétrage initial : agence limitée à son entité ; Interco autorisé partout sauf sur sa propre entité. |
| D-08 | RG-18 (équilibre séparé de la classe 8) et RG-19 (exclusion de la classe 8 et des natures HE des états financiers) validées. |
| D-09 | Ledger obligatoire pour comptabiliser ; plan de comptes et calendrier immuables (ADR-003). Saisie manuelle paramétrable compte par compte ; un compte bloqué n'est mouvementé que par un module auxiliaire (RG-04). |
| D-10 | « O≠AT » (spec 01 §6.1) = ligne de service dérivée du type de mission ; la ligne de service AT reste une valeur de secours, jamais dérivée d'un type de mission. Une entité créée après le chargement des dimensions n'a qu'Interco 999 tant qu'on ne lui crée pas ses valeurs. |
| D-11 | Le moteur de combinaisons ne corrige jamais une saisie en silence. Dès que le compte est saisi, la nature de reporting est remplie automatiquement ; la ligne de service découle du type de mission dès qu'il est saisi. Le paramétrage par compte d'une valeur par défaut modifiable ou imposée viendra avec T-013. |
| D-12 | Valeurs par défaut et caractère modifiable paramétrables par compte et par dimension (ADR-004, 19/12/2026). Une nature de reporting rendue modifiable n'accepte que les natures du même regroupement ; limite acceptée : CA00 regroupe produits et charges. |
| D-14 | Interface graphique complète dans l'esprit de D365 Finance : React + Fluent UI, navigation entre modules de paramétrage et de saisie, sélecteur d'entité ; aucune règle de gestion côté interface ; démarrage automatique dans Codespaces (ADR-006, 19/12/2026). |
| D-13 | Numéros de document attribués automatiquement à la validation par la séquence du journal, continue ou non ; date du document = date comptable ; type de transaction sur chaque pièce (ADR-005, 19/12/2026). Une pièce multi-devises est acceptée si elle s'équilibre en devise comptable ; une ligne dont le montant converti s'arrondit à zéro est refusée. |

### 10.2 Ouvertes

1. Points ouverts de la spec 01 §9. Aucun ne bloque L0-L1 : les natures PR restent sans regroupement (point 1) et la limitation de la participation aux entités françaises (point 6) est reportée au lot L3 ou à une règle compte × entité ultérieure.
