# Module Socle (`foundation`)

Référentiels partagés par les autres modules. État au 18/12/2026, à l'issue de T-003.

Périmètre général des règles de gestion : voir `docs/specs/00-cadrage.md` (§5). Conventions d'erreurs et d'API des référentiels : `docs/decisions/ADR-001-codes-erreur-et-api-referentiels.md`.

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

## Règles appliquées

### RG-05 — Taux en vigueur à la date

`get_rate` (service réutilisable par la validation des écritures) applique, dans l'ordre :

1. Même devise source et cible : taux `1`.
2. Taux **direct** dont `valid_from` est la plus récente date inférieure ou égale à la date demandée.
3. À défaut, taux **inverse** (couple opposé, même règle de date), converti en `1 / taux` et arrondi à 10 décimales (demi supérieur).
4. À défaut, rejet `RG-05` (422).

Le taux direct est prioritaire sur l'inverse, même s'il est plus ancien. La date exacte de changement s'applique au nouveau taux.

### Contrôles de référentiels (REF-*)

| Code | HTTP | Déclencheur |
|---|---|---|
| `REF-INVALID` | 422 | Code devise autre que 3 lettres A-Z ; décimales hors 0–6 ; libellé vide ; modification des décimales en PATCH ; taux ≤ 0, non fini, à plus de 10 décimales ou ≥ 10^10 ; devise source = devise cible ; type de taux vide ou de plus de 20 caractères ; code entité hors 1–4 caractères A-Z/0-9 ; pays entité hors 2 lettres A-Z ; libellé d'entité vide ; devise comptable présente dans un PATCH d'entité (même identique) |
| `REF-DUPLICATE` | 409 | Code devise déjà existant ; taux déjà existant pour (devise source, devise cible, type, date de début) ; code entité déjà existant |
| `REF-UNKNOWN` | 422 | Devise citée dans un taux ou dans un paramètre de requête qui n'existe pas ; devise comptable inexistante à la création d'une entité ; entité inconnue pour une référence métier |
| `REF-NOT-FOUND` | 404 | Devise absente dans l'URL (`GET` ou `PATCH /currencies/{code}`) ; entité absente dans l'URL (`GET` ou `PATCH /legal-entities/{code}`) |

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

## Hors périmètre à ce stade

- Taux moyens, taux de clôture, triangulation via une devise tierce.
- Modification ou suppression de taux ; modification des décimales d'une devise.
- Chargement des devises de démonstration (T-012).
- Suppression d'une entité juridique ; changement de sa devise comptable.
- Effet de la désactivation d'une entité sur la saisie (T-010).
- Chargement des entités de démonstration (T-012).

## Historique

- T-002 (18/12/2026) : devises, taux de change, recherche du taux applicable, codes d'erreur des référentiels.
- T-003 (18/12/2026) : entités juridiques (code, pays, devise comptable immuable, activation).
