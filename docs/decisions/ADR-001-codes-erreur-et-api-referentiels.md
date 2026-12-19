# ADR-001 — Codes d'erreur et conventions d'API des référentiels

Date : 18/12/2026 · Statut : accepté (orchestrateur)

## Contexte

T-001 a posé un format unique d'erreur métier (`{"errors": [{"code", "message", "field"}]}`, HTTP 422). Les référentiels (devises, entités, comptes…) ont aussi des erreurs qui ne sont pas des règles de gestion RG-xx : doublons, référence inconnue, ressource absente. Il faut une convention commune avant T-002.

## Décision

| Situation | HTTP | Code |
|---|---|---|
| Violation d'une règle de gestion | 422 | `RG-xx` |
| Doublon sur une clé métier (code devise déjà existant…) | 409 | `REF-DUPLICATE` |
| Référence inconnue **dans le corps** de la requête (devise inexistante citée dans un taux…) | 422 | `REF-UNKNOWN` |
| Ressource absente **dans l'URL** (`GET /currencies/XXX`) | 404 | `REF-NOT-FOUND` |
| Contrôle de format ou de valeur hors RG (code devise mal formé, décimales hors bornes…) | 422 | `REF-INVALID` |

- Toutes ces erreurs utilisent le même corps `{"errors": [...]}`. Les exceptions `BusinessRuleViolation(s)` portent un statut HTTP optionnel (422 par défaut).
- Les erreurs de schéma détectées par Pydantic gardent le format natif de FastAPI (422 `detail`).
- **API** : routes au pluriel en kebab-case (`/currencies`, `/exchange-rates`, `/legal-entities`) ; les ressources sont identifiées par leur **code métier** dans l'URL et les corps (D-01) ; les UUID ne sont pas exposés.
- **Clés métier** normalisées en majuscules à l'entrée (`eur` → `EUR`).

## Alternatives écartées

- Tout en 422 : moins expressif pour un client d'API (doublon et absence ne se traitent pas pareil).
- Exceptions HTTP de FastAPI (`HTTPException`) : format de réponse différent, double convention.

## Conséquences

- T-002 étend `BusinessRuleViolation` avec un paramètre `status_code` (défaut 422) et le gestionnaire d'erreurs l'utilise. Pour une exception groupée, le statut est celui de la première violation.

## Complément (T-018, 19/12/2026)

Une erreur peut porter deux champs **facultatifs** supplémentaires, omis quand ils sont nuls : `line_number` (numéro de la ligne de journal concernée) et `voucher_group` (groupe de pièce concerné). Ils sont renseignés par la saisie (`PATCH` d'une ligne) et la validation d'un journal ; l'interface s'en sert pour rattacher l'erreur à la ligne. Les erreurs existantes gardent exactement `{code, message, field}`.
