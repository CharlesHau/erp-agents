# Module Grand livre (`ledger`)

État au 18/12/2026, à l'issue de T-007 (en revue : structurante, en attente de validation). Dimensions financières : fiche `docs/tasks/T-006.md`. Combinaisons de dimensions : fiche `docs/tasks/T-007.md`.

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
- **Par le référentiel** : nature, type, indicateurs de contrôle et libellé sont réalignés sur la spec 01 au rechargement. `is_active` n'est jamais modifié par le rechargement.
- Pas de suppression de compte à ce stade.

### Ledger (paramètres comptables de l'entité)

Le ledger relie **une entité** à **un plan de comptes** et à **un calendrier fiscal** (ADR-003). Il est créé explicitement, une fois par entité.

- Plan et calendrier sont **immuables** une fois le ledger créé : les changer fausserait les écritures passées.
- Créer le ledger crée les lignes de statut `ON_HOLD` de toutes les périodes du calendrier choisi, dans la même opération. Une entité sans ledger n'a aucune ligne de statut.
- Une entité sans ledger ne peut rien comptabiliser : `RG-03` (« aucun paramétrage comptable »), voir `docs/modules/foundation.md`.

## Chargement du référentiel

Le plan `PCG-CABINET` et ses natures sont chargés depuis `data/referentiel/` (fichiers `dim_nature_reporting.csv` et `main_accounts.csv`), générés par `scripts/extract_referentiel.py`. Ces CSV ne se modifient pas à la main : on modifie la spec 01 puis on relance le script.

- Commande : `python scripts/load_chart_of_accounts.py`. Elle utilise la base définie dans `Settings`.
- Le service `load_chart_of_accounts` crée ou met à jour, par code de nature et par numéro de compte, les natures (en-têtes d'abord) puis les comptes. Il applique les **mêmes contrôles** que l'API. Si une seule ligne est en erreur, **rien n'est écrit**.
- Le chargement est **idempotent** : relancé sans changement du référentiel, il ne crée ni ne modifie rien.
- Il renvoie, par type d'objet, le nombre de lignes `created`, `updated` et `unchanged`.
- Limite : un compte retiré du CSV n'est pas désactivé à ce stade (T-012).

## Dimensions financières

Les écritures sont analysées selon six dimensions. Le paramétrage (dimensions, valeurs, entités autorisées, règles d'axes) vient du référentiel et est chargé par `scripts/load_financial_dimensions.py`. Ordre de la structure : contenu de `data/referentiel/dimensions.csv` et spec 01 §3.2.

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
- **Désactivation refusée** (`REF-INVALID`) si la valeur est indispensable au paramétrage : valeur par défaut de sa dimension, cible d'une règle d'axe d'un compte actif, ou valeur dérivée d'une valeur active. Le message indique la raison.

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

Les règles sont **en lecture seule** par l'API : elles sont pilotées par la spec 01, comme la nature d'un compte.

### Chargement et rechargement

- Commande : `python scripts/load_financial_dimensions.py`, à lancer **après** le chargement du plan (`load_chart_of_accounts.py`) et la création des entités juridiques. Plan `PCG-CABINET`. Le script affiche le résumé JSON.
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
| `DERIVED` (NatureReporting) | nature du compte | identique : acceptée ; différente : **`RG-14`** |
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
| `DEFAULT` | valeur par défaut de la dimension (Interco `999`) |
| `FIXED` | valeur imposée par la règle d'axe |
| `DERIVED` | déduite du compte (nature) ou du type de mission (ligne de service) |

### Revalidation à chaque usage

- Une combinaison enregistrée **n'est pas une autorisation** : la résolution contrôle à chaque appel toutes les règles ci-dessus, y compris RG-13 pour l'entité demandée.
- Exemple : une combinaison créée pour FR01 avec l'agence PAR, résolue ensuite pour BE01, est refusée en `RG-13`.
- À la résolution valide, la combinaison est **enregistrée une seule fois** (get-or-create). Deux appels identiques renvoient la même combinaison, et une création concurrente est absorbée sans doublon.
- Une **validation à blanc** (`dry_run`) contrôle sans rien enregistrer.
- Une modification du paramétrage n'entraîne pas de revalidation des combinaisons existantes : leur validité est recontrôlée au prochain usage.

Routes : voir « Routes API ». Le contrat détaillé (entrée, réponse, erreurs) est dans la fiche T-007.

## Règles appliquées

- **RG-16** : une nature en-tête n'est jamais imputable.
- **RG-19 / CTL-10** : classe 8 et natures HE exclues des états financiers. La contrainte est portée par les contrôles de compte décrits ci-dessus ; l'exclusion effective dans les états est traitée au lot L3.
- **RG-04 / CTL-07** : un compte à saisie manuelle bloquée ne pourra être mouvementé que par un module auxiliaire (clients, fournisseurs, immobilisations, banque, missions…), jamais par une écriture directe, afin que chaque écriture soit reliée à son objet de gestion. Le paramétrage existe ; le contrôle à la saisie relève de la validation des écritures (T-010).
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
| GET | `/charts-of-accounts/{code}/dimension-rules?dimension=&rule=` | Règles du plan filtrées (ex. `dimension=NatureFlux&rule=REQUIRED`) | 200 |
| POST | `/legal-entities/{code}/dimension-combinations` | Corps `{"account": "706100", "dimensions": {"Agence": "PAR", ...}}` : valide la combinaison pour l'entité et l'enregistre. `?dry_run=true` valide sans enregistrer. Réponse : `display_value`, `account`, `dimensions` (dimension, valeur, provenance). Erreurs : 422 avec toutes les violations. Entité de l'URL absente : `REF-NOT-FOUND` (404) | 201 si créée, 200 si existante ou `dry_run` |
| GET | `/charts-of-accounts/{code}/dimension-combinations/{display_value}` | Lit une combinaison enregistrée du plan (valeurs par dimension, sans provenance). Absente : `REF-NOT-FOUND` (404) | 200 |

Notes :

- Un compte mouvementé ne peut pas encore être protégé contre un rechargement qui changerait son type ou sa nature : traité avec T-010.
- Erreurs de référence : dans le corps, un plan ou un calendrier inconnu renvoie `REF-UNKNOWN` (422) ; l'entité absente de l'URL renvoie `REF-NOT-FOUND` (404).

## Hors périmètre à ce stade

- Lignes de journal et origine des écritures : saisie manuelle, contrôle RG-04 selon l'origine, entité active à la validation (T-009 / T-010).
- Désactivation ou suppression de combinaisons : non prévues, les combinaisons sont immuables.
- Modification des règles d'axes par l'API ; création de dimension.
- Suppression de comptes ou de natures ; modification de la nature, du type ou des indicateurs de contrôle par l'API.
- Ledgers et calendriers de démonstration (T-012).
- Contrôle des écritures et immuabilité des comptes mouvementés (T-010).

## Historique

- T-007 (18/12/2026) : combinaisons de dimensions (`dimension_combination`, migration 0007), résolution avec règles d'axes, dérivations, valeur par défaut, entités autorisées et erreurs groupées ; routes des combinaisons ; triggers d'immuabilité. Structurante : en revue, en attente de validation.
- T-006 (18/12/2026) : dimensions financières, valeurs, entités autorisées, règles d'axes (1 008), chargement `load_financial_dimensions`, routes dimensions. Structurante : en revue, en attente de validation.
- T-005 (18/12/2026) : plan de comptes, natures de reporting, comptes principaux, ledger (paramètres comptables de l'entité), chargement du référentiel. Structurante : en attente de validation. Décision : ADR-003.
