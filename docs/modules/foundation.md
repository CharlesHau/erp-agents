# Module Socle (`foundation`)

Référentiels partagés par les autres modules. État au 18/12/2026, à l'issue de T-004.

Périmètre général des règles de gestion : voir `docs/specs/00-cadrage.md` (§5). Conventions d'erreurs et d'API des référentiels : `docs/decisions/ADR-001-codes-erreur-et-api-referentiels.md`. Choix de conception du calendrier et des statuts de période : `docs/decisions/ADR-002-calendrier-fiscal-et-statut-des-periodes.md`, complété par `docs/decisions/ADR-003-ledger-et-rattachement-au-calendrier.md` (rattachement de l'entité à son calendrier par le ledger, module `ledger`).

## Objets gérés

### Devises

Une devise est identifiée par son **code ISO à 3 lettres** (ex. `EUR`), normalisé en majuscules à la saisie.

- Libellé (obligatoire).
- Nombre de décimales, de 0 à 6, fixé à la création (défaut 2). Il n'est **pas modifiable** après création.
- Le libellé est seul modifiable par la suite.

### Taux de change

Un taux relie une devise source à une devise cible, pour un type de taux donné, à partir d'une date de début de validité (`valid_from`).

- Type de taux : `DEFAULT` si non précisé (1 à 20 caractères, mis en majuscules).
- Taux strictement positif, avec au plus 10 décimales et moins de 10 chiffres entiers.
- Un taux n'a pas de date de fin : il reste en vigueur jusqu'au taux suivant du même couple.
- Pas de modification ni de suppression de taux à ce stade.

### Entités juridiques

Une entité juridique du groupe est identifiée par un **code** métier (ex. `FR01`), normalisé en majuscules à la saisie.

- Code : 1 à 4 caractères A-Z ou 0-9, unique. Il sert de clé dans l'URL et n'est pas modifiable.
- Libellé (obligatoire, non vide).
- Pays : code à 2 lettres A-Z (ex. `FR`), normalisé en majuscules.
- Devise comptable : une devise existante (voir ci-dessus). Elle est fixée à la création et **immuable** : la changer fausserait les écritures déjà passées. Une devise utilisée par une entité ne peut pas être supprimée en base (clé étrangère sans suppression en cascade).
- Activation (`is_active`, défaut `true`). Une entité désactivée reste consultable ; l'effet de la désactivation sur la saisie sera traité par la validation des écritures (T-010).

Service réutilisable par les tâches suivantes : `get_legal_entity(session, code)` (lève `REF-UNKNOWN` si l'entité est inconnue) et `get_accounting_currency(session, code)` (renvoie la devise comptable de l'entité).

### Calendrier fiscal et exercices

Un calendrier fiscal regroupe des exercices. Il est identifié par un **code** (1 à 20 caractères, normalisé en majuscules, unique, ex. `JUL-JUN`) et un libellé.

- Un exercice est créé à partir de sa **date de début** ; il dure exactement **12 mois** et commence obligatoirement le **1er d'un mois** (sinon `REF-INVALID`). Son nom est, par défaut, `AAAA-AAAA` (années de début et de fin), ou `AAAA` s'il tient dans une seule année civile. Le nom (20 caractères maximum) est unique dans le calendrier et sert d'identifiant dans l'URL.
- Les exercices d'un calendrier sont **contigus** : un nouvel exercice commence le lendemain de la fin du dernier, ou finit la veille du début du premier. Tout trou ou chevauchement est refusé (`REF-INVALID`).
- Chaque exercice génère **14 périodes** :
  - n° 0 `OPENING` : un seul jour, le premier jour de l'exercice ;
  - n° 1 à 12 `OPERATING` : mensuelles ;
  - n° 13 `CLOSING` : un seul jour, le dernier jour de l'exercice.
- Seules les périodes `OPERATING` servent à retrouver la période d'une date. Les périodes d'ouverture et de clôture chevauchent volontairement le premier et le dernier jour des périodes mensuelles.
- Pas de modification ni de suppression d'un exercice ou d'une période à ce stade.

Exemple : exercice `2026-2027` créé au 01/07/2026.

| N° | Nom | Type | Du | Au |
|---|---|---|---|---|
| 0 | Ouverture | `OPENING` | 01/07/2026 | 01/07/2026 |
| 1 | Juillet 2026 | `OPERATING` | 01/07/2026 | 31/07/2026 |
| 2 | Août 2026 | `OPERATING` | 01/08/2026 | 31/08/2026 |
| 3 | Septembre 2026 | `OPERATING` | 01/09/2026 | 30/09/2026 |
| 4 | Octobre 2026 | `OPERATING` | 01/10/2026 | 31/10/2026 |
| 5 | Novembre 2026 | `OPERATING` | 01/11/2026 | 30/11/2026 |
| 6 | Décembre 2026 | `OPERATING` | 01/12/2026 | 31/12/2026 |
| 7 | Janvier 2027 | `OPERATING` | 01/01/2027 | 31/01/2027 |
| 8 | Février 2027 | `OPERATING` | 01/02/2027 | 28/02/2027 |
| 9 | Mars 2027 | `OPERATING` | 01/03/2027 | 31/03/2027 |
| 10 | Avril 2027 | `OPERATING` | 01/04/2027 | 30/04/2027 |
| 11 | Mai 2027 | `OPERATING` | 01/05/2027 | 31/05/2027 |
| 12 | Juin 2027 | `OPERATING` | 01/06/2027 | 30/06/2027 |
| 13 | Clôture | `CLOSING` | 30/06/2027 | 30/06/2027 |

### Statut des périodes par entité

Chaque entité a **une ligne de statut par période** (une par entité × période). Le statut est l'un de :

| Statut | Signification |
|---|---|
| `OPEN` | Ouverte : la comptabilisation est possible. |
| `ON_HOLD` | En attente : la comptabilisation est refusée. |
| `CLOSED` | Fermée : la comptabilisation est refusée. |

- Une ligne de statut existe pour **chaque entité × chaque période du calendrier de son ledger**, et pour aucune autre. La règle est portée par le module `ledger` (voir `docs/modules/ledger.md`).
- À la **création d'un exercice**, les lignes sont créées pour les seules entités dont le ledger utilise ce calendrier, avec le statut initial demandé (`initial_status`, défaut `OPEN`). Exemple : un exercice créé avec `initial_status = CLOSED` pour deux entités rattachées à ce calendrier donne 28 lignes `CLOSED` (2 entités × 14 périodes).
- À la **création du ledger d'une entité**, toutes les périodes du calendrier choisi reçoivent le statut `ON_HOLD` : une entité ne peut rien comptabiliser tant que ses périodes ne sont pas ouvertes explicitement. La création de l'entité elle-même ne crée **aucune** ligne de statut.
- Le statut se change librement entre `OPEN`, `ON_HOLD` et `CLOSED`. Le statut d'une période est **indépendant d'une entité à l'autre** : fermer une période pour FR01 ne touche pas CH01.
- Choix de conception et alternatives écartées : ADR-002, puis ADR-003 pour le rattachement au calendrier par le ledger.

## Règles appliquées

### RG-05 — Taux en vigueur à la date

`get_rate` (service réutilisable par la validation des écritures) applique, dans l'ordre :

1. Même devise source et cible : taux `1`.
2. Taux **direct** dont `valid_from` est la plus récente date inférieure ou égale à la date demandée.
3. À défaut, taux **inverse** (couple opposé, même règle de date), converti en `1 / taux` et arrondi à 10 décimales (demi supérieur).
4. À défaut, rejet `RG-05` (422).

Le taux direct est prioritaire sur l'inverse, même s'il est plus ancien. La date exacte de changement s'applique au nouveau taux.

### RG-03 et RG-12 — Date comptabilisable pour une entité

`get_open_period(session, entity_code, accounting_date)` (service réutilisable par la validation des écritures, voir ADR-002 décision 5) applique, dans l'ordre :

1. **RG-03** : si l'entité n'a pas de ledger, rejet `RG-03` (422) avec le message « aucun paramétrage comptable ». Sinon, cherche parmi les lignes de statut de l'entité, pour le calendrier de son ledger, la période `OPERATING` qui contient la date. Aucune trouvée → rejet `RG-03` (422).
2. **RG-12** : si la période trouvée a un statut `ON_HOLD` ou `CLOSED` → rejet `RG-12` (422). Le message cite le numéro, le nom, l'exercice et le statut de la période. Seule une période `OPEN` autorise la comptabilisation.

Les périodes `OPENING` et `CLOSING` ne sont pas prises en compte pour cette recherche : le 01/07 et le 30/06 sont rattachés aux périodes mensuelles 1 et 12.

### Contrôles de référentiels (REF-*)

| Code | HTTP | Déclencheur |
|---|---|---|
| `REF-INVALID` | 422 | Code devise autre que 3 lettres A-Z ; décimales hors 0–6 ; libellé vide ; modification des décimales en PATCH ; taux ≤ 0, non fini, à plus de 10 décimales ou ≥ 10^10 ; devise source = devise cible ; type de taux vide ou de plus de 20 caractères ; code entité hors 1–4 caractères A-Z/0-9 ; pays entité hors 2 lettres A-Z ; libellé d'entité vide ; devise comptable présente dans un PATCH d'entité (même identique) ; code calendrier vide ou de plus de 20 caractères ; exercice non contigu (trou ou chevauchement) ; statut de période inconnu ; paramètre `year` sans `calendar` sur la liste des statuts |
| `REF-DUPLICATE` | 409 | Code devise déjà existant ; taux déjà existant pour (devise source, devise cible, type, date de début) ; code entité déjà existant ; code calendrier déjà existant ; nom d'exercice déjà existant dans le calendrier |
| `REF-UNKNOWN` | 422 | Devise citée dans un taux ou dans un paramètre de requête qui n'existe pas ; devise comptable inexistante à la création d'une entité ; entité inconnue pour une référence métier |
| `REF-NOT-FOUND` | 404 | Devise absente dans l'URL (`GET` ou `PATCH /currencies/{code}`) ; entité absente dans l'URL (`GET` ou `PATCH /legal-entities/{code}`) ; calendrier, exercice, période ou entité absent dans l'URL du calendrier fiscal et des statuts de période (une période n° 14 n'existe pas, donc PATCH renvoie 404) |

Le format de réponse et la logique de choix du statut HTTP sont décrits dans ADR-001.

## Routes API

Toutes les ressources sont identifiées par leur code métier ; aucun UUID n'est exposé.

| Méthode | Route | Description | Statut de succès |
|---|---|---|---|
| POST | `/currencies` | Crée une devise (`code`, `name`, `decimals` défaut 2) | 201 |
| GET | `/currencies` | Liste les devises, triées par code | 200 |
| GET | `/currencies/{code}` | Lit une devise | 200 |
| PATCH | `/currencies/{code}` | Modifie le libellé (`name`). Un `decimals` envoyé est refusé (`REF-INVALID`) | 200 |
| POST | `/exchange-rates` | Crée un taux (`from_currency`, `to_currency`, `rate_type` défaut `DEFAULT`, `valid_from`, `rate`) | 201 |
| GET | `/exchange-rates?from_currency=&to_currency=` | Liste les taux d'un couple, triés par date de début | 200 |
| GET | `/exchange-rates/lookup?from_currency=&to_currency=&on_date=&rate_type=` | Renvoie le taux applicable à une date (RG-05) | 200 |
| POST | `/legal-entities` | Crée une entité (`code`, `name`, `country_code`, `accounting_currency`, `is_active` défaut `true`) | 201 |
| GET | `/legal-entities` | Liste les entités, triées par code ; filtre optionnel `?is_active=true|false` | 200 |
| GET | `/legal-entities/{code}` | Lit une entité | 200 |
| PATCH | `/legal-entities/{code}` | Modifie `name`, `country_code`, `is_active`. Un `accounting_currency` envoyé est refusé (`REF-INVALID`) | 200 |
| POST | `/fiscal-calendars` | Crée un calendrier (`code`, `name`) | 201 |
| GET | `/fiscal-calendars` | Liste les calendriers, triés par code | 200 |
| GET | `/fiscal-calendars/{code}` | Lit un calendrier | 200 |
| POST | `/fiscal-calendars/{code}/years` | Crée un exercice (`start_date`, `name` optionnel, `initial_status` défaut `OPEN`) avec ses 14 périodes et ses lignes de statut ; renvoie l'exercice avec ses périodes | 201 |
| GET | `/fiscal-calendars/{code}/years` | Liste les exercices, triés par date de début | 200 |
| GET | `/fiscal-calendars/{code}/years/{name}` | Lit un exercice avec ses périodes | 200 |
| GET | `/legal-entities/{code}/period-statuses?calendar=&year=` | Liste les statuts des périodes de l'entité, triés par date puis numéro ; filtres optionnels (`year` exige `calendar`) | 200 |
| PATCH | `/legal-entities/{code}/period-statuses/{calendar}/{year}/{number}` | Change le statut (`status` : `OPEN`, `ON_HOLD` ou `CLOSED`) | 200 |
| GET | `/legal-entities/{code}/posting-check?on_date=` | Indique si la date est comptabilisable pour l'entité (RG-03, RG-12) : la période si oui, sinon une erreur | 200 / 422 |

Notes :

- `rate_type` est optionnel sur le lookup (défaut `DEFAULT`). La liste `GET /exchange-rates` renvoie tous les types de taux du couple ; elle ne filtre pas par type.
- `/health` (contrôle de santé de l'application) est défini hors de ce module, dans `app/main.py`.

### Exemple : lookup d'un taux

Requête :

```
GET /exchange-rates/lookup?from_currency=CHF&to_currency=EUR&on_date=2026-07-15
```

Réponse (200) : seul le taux direct EUR→CHF 0.9350 au 01/07/2026 existe, le taux inverse est donc calculé.

```json
{
  "from_currency": "CHF",
  "to_currency": "EUR",
  "rate_type": "DEFAULT",
  "on_date": "2026-07-15",
  "rate": "1.0695187166"
}
```

Les taux sont renvoyés **en chaîne de caractères à 10 décimales** (pas de nombre flottant JSON), y compris pour un taux saisi avec moins de décimales (ex. `0.9350` → `"0.9350000000"`).

Exemple d'erreur, lookup CHF→EUR au 30/06/2026 (taux le plus ancien au 01/07/2026) :

```json
{
  "errors": [
    {"code": "RG-05", "message": "Aucun taux DEFAULT CHF->EUR en vigueur au 2026-06-30.", "field": null}
  ]
}
```

Le statut est 422. Les erreurs sont toujours renvoyées sous la forme `{"errors": [...]}`.

### Exemple : création d'une entité juridique

Requête :

```
POST /legal-entities
```

```json
{
  "code": "fr01",
  "name": "Cabinet France",
  "country_code": "fr",
  "accounting_currency": "eur"
}
```

Réponse (201) : code, pays et devise sont normalisés en majuscules ; `is_active` vaut `true` par défaut.

```json
{
  "code": "FR01",
  "name": "Cabinet France",
  "country_code": "FR",
  "accounting_currency": "EUR",
  "is_active": true
}
```

### Exemples : contrôle de date comptabilisable

Requête réussie, FR01 avec la période 2026-2027 n° 1 ouverte :

```
GET /legal-entities/FR01/posting-check?on_date=2026-07-15
```

Réponse (200) :

```json
{
  "legal_entity": "FR01",
  "on_date": "2026-07-15",
  "calendar": "JUL-JUN",
  "year": "2026-2027",
  "period_number": 1,
  "period_name": "Juillet 2026",
  "status": "OPEN"
}
```

Requête refusée, même date après passage de la période en `ON_HOLD` (ou `CLOSED`) :

```json
{
  "errors": [
    {
      "code": "RG-12",
      "message": "La période 1 (Juillet 2026) de l'exercice 2026-2027 est au statut ON_HOLD pour l'entité FR01 : comptabilisation impossible.",
      "field": "accounting_date"
    }
  ]
}
```

Le statut est 422. Pour une date hors de tout exercice (ex. `on_date=2030-07-15`), la réponse est 422 avec le code `RG-03`.

## Hors périmètre à ce stade

- Taux moyens, taux de clôture, triangulation via une devise tierce.
- Modification ou suppression de taux ; modification des décimales d'une devise.
- Chargement des devises de démonstration (T-012).
- Suppression d'une entité juridique ; changement de sa devise comptable.
- Effet de la désactivation d'une entité sur la saisie (T-010).
- Chargement des entités de démonstration (T-012).
- Modification ou suppression d'un exercice ou d'une période ; exercices de plus ou moins de 12 mois ; découpage autre que mensuel.
- Restriction de la réouverture d'une période à un rôle de clôture (lot ultérieur).
- Contrôle d'une écriture (T-010).
- Chargement des calendriers de démonstration (T-012).

## Historique

- T-002 (18/12/2026) : devises, taux de change, recherche du taux applicable, codes d'erreur des référentiels.
- T-003 (18/12/2026) : entités juridiques (code, pays, devise comptable immuable, activation).
- T-004 (18/12/2026) : calendrier fiscal, exercices de 12 mois et périodes générés, statut des périodes par entité, contrôle de date comptabilisable (RG-03, RG-12). Structurante : en attente de validation.
- T-005 (18/12/2026) : statuts de période rattachés au calendrier du ledger de l'entité (ADR-003), entité sans ledger refusée par RG-03. Structurante : en attente de validation.
