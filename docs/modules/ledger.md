# Module Grand livre (`ledger`)

État au 18/12/2026, à l'issue de T-005 (en attente de validation).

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

## Règles appliquées

- **RG-16** : une nature en-tête n'est jamais imputable.
- **RG-19 / CTL-10** : classe 8 et natures HE exclues des états financiers. La contrainte est portée par les contrôles de compte décrits ci-dessus ; l'exclusion effective dans les états est traitée au lot L3.
- **RG-04 / CTL-07** : un compte à saisie manuelle bloquée ne pourra être mouvementé que par un module auxiliaire (clients, fournisseurs, immobilisations, banque, missions…), jamais par une écriture directe, afin que chaque écriture soit reliée à son objet de gestion. Le paramétrage existe ; le contrôle à la saisie relève de la validation des écritures (T-010).
- **RG-03** : sans ledger, l'entité ne peut rien comptabiliser (voir `docs/modules/foundation.md`).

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

Notes :

- Un compte mouvementé ne peut pas encore être protégé contre un rechargement qui changerait son type ou sa nature : traité avec T-010.
- Erreurs de référence : dans le corps, un plan ou un calendrier inconnu renvoie `REF-UNKNOWN` (422) ; l'entité absente de l'URL renvoie `REF-NOT-FOUND` (404).

## Hors périmètre à ce stade

- Dimensions financières et règles d'axes (T-006) ; combinaisons (T-007).
- Suppression de comptes ou de natures ; modification de la nature, du type ou des indicateurs de contrôle par l'API.
- Ledgers et calendriers de démonstration (T-012).
- Contrôle des écritures et immuabilité des comptes mouvementés (T-010).

## Historique

- T-005 (18/12/2026) : plan de comptes, natures de reporting, comptes principaux, ledger (paramètres comptables de l'entité), chargement du référentiel. Structurante : en attente de validation. Décision : ADR-003.
