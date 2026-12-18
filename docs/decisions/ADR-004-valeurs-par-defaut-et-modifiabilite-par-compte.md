# ADR-004 — Valeurs par défaut et caractère modifiable, par compte et par dimension

Date : 18/12/2026 · Statut : **accepté** — validé par Charles le 19/12/2026 (PR #8)
Complète la structure de compte (T-006) et le moteur de combinaisons (T-007).

## Contexte

Charles (18/12/2026) : « dès qu'un compte est saisi en ligne, la nature de reporting doit être saisie automatiquement. Dans le paramétrage, on pourra indiquer par compte si une dimension financière est automatiquement saisie par défaut et si elle est obligatoire ou modifiable. »

Aujourd'hui, une règle d'axe (`account_dimension_rule.rule`) dit seulement si la dimension est obligatoire, facultative, interdite, fixée ou dérivée. Il manque : une **valeur proposée par défaut** pour un compte (ex. agence SIEGE sur les comptes de frais centraux) et le choix **imposée / modifiable** (la nature de reporting, imposée aujourd'hui, pourrait être rendue modifiable sur certains comptes).

## Décisions

1. **Deux nouvelles colonnes** sur `account_dimension_rule`, sans toucher à la colonne `rule` (toujours pilotée par la spec 01) :
   - `default_value_id` (nullable) : valeur **saisie automatiquement** quand l'utilisateur ne saisit rien ;
   - `is_editable` (booléen) : l'utilisateur peut-il saisir une autre valeur que la valeur automatique ?
2. **Ce qui est paramétrable** selon la règle :

| Règle (spec 01) | Valeur automatique | `default_value_id` | `is_editable` | Valeur initiale au chargement |
|---|---|---|---|---|
| `REQUIRED`, `OPTIONAL` | la valeur par défaut du compte, si elle est paramétrée | paramétrable | paramétrable | aucune valeur, modifiable |
| `REQUIRED_EXCLUDING` | idem (≠ valeur exclue) | paramétrable | paramétrable | aucune valeur, modifiable |
| `DERIVED` (nature de reporting) | la nature du compte | non (c'est la nature du compte) | **paramétrable** | **imposée** (comportement actuel) |
| `FIXED` | la valeur fixée | non | toujours imposée | imposée |
| `DERIVED_FROM_TYPE_MISSION` | la ligne de service du type de mission | non | toujours imposée (validé par Charles) | imposée |
| `FORBIDDEN` | aucune | interdit | sans objet | — |

3. **Moteur de combinaisons** — ordre de détermination d'une valeur :
   1. valeur **saisie** : acceptée si identique à la valeur automatique ; si différente, acceptée seulement si `is_editable`, sinon `RG-14` (dérivée) ou `RG-11` (fixée ou défaut imposé) ;
   2. sinon **valeur automatique du compte** (défaut paramétré, nature, valeur fixée, ligne de service dérivée) — provenance `DEFAULT`, `DERIVED` ou `FIXED` ;
   3. sinon **valeur par défaut de la dimension** si l'axe est obligatoire (Interco `999`, RG-15) ;
   4. sinon `RG-11` si l'axe est obligatoire.
   Une valeur par défaut **non autorisée pour l'entité** (RG-13, ex. agence SIEGE pour BE01) est **ignorée** pour cette entité : on passe à l'étape suivante (l'utilisateur devra saisir une agence de son entité). Elle ne provoque pas d'erreur à elle seule.
   Une valeur par défaut **inactive** est ignorée de la même façon.
   Conséquence voulue : un défaut **imposé** ne s'impose qu'aux entités pour lesquelles il est utilisable ; pour les autres, l'utilisateur saisit une valeur, contrôlée comme toute saisie (RG-11, RG-13, RG-16).
4. **Nature de reporting modifiable** : si `is_editable` est vrai sur un compte, l'utilisateur peut saisir une autre nature de **détail**, active, **du même regroupement** (même en-tête) que la nature du compte — par exemple FI10 à FI25 pour 606100 (FI11), jamais une nature de chiffre d'affaires ni de dotations. Une nature sans regroupement (PR08, PR09, PR16) n'admet qu'elle-même. Une nature **exclue des états financiers (HE)** n'est jamais acceptée sur un compte non statistique, et un compte statistique n'accepte qu'une nature HE (CTL-10, RG-18). La nature du compte reste proposée par défaut. Ainsi, rendre la nature modifiable ne change jamais la rubrique du compte de résultat de gestion (1 à 7) dans laquelle tombe le montant. RG-14 est reformulée en conséquence. *(Restriction ajoutée après la revue du contrôleur comptable, validée par Charles le 19/12/2026 ; limite connue : CA00 regroupe produits et charges.)*
5. **Paramétrage de l'application, pas du référentiel** (comme la saisie manuelle et les entités autorisées) : `default_value_id` et `is_editable` se modifient par l'API ; un rechargement du référentiel **ne les écrase pas**. Si un rechargement rend un paramétrage incohérent (ex. la règle devient `FORBIDDEN` alors qu'une valeur par défaut existe), le chargement échoue avec la liste des comptes concernés, et rien n'est écrit.
6. **API** : `PATCH /charts-of-accounts/{code}/main-accounts/{number}/dimension-rules/{dimension}` avec `default_value` (code, ou `null` pour retirer) et/ou `is_editable`. La règle elle-même reste en lecture seule.

## Alternatives écartées

- Remplacer `rule` par trois colonnes (présence, défaut, modifiable) : plus pur, mais casse la correspondance directe avec les codes de la spec 01 (O, F, –, AT, O≠AT) et tout le chargement de T-006.
- Défaut non autorisé pour l'entité = erreur : rendrait un compte inutilisable pour toutes les entités sauf une dès qu'on y paramètre une agence par défaut.

## Conséquences

- Les combinaisons déjà enregistrées restent valables : elles ne dépendent que des valeurs retenues.
- La provenance `DEFAULT` couvre désormais les défauts du compte et ceux de la dimension.
- Les lignes de journal (T-009) bénéficient directement de la saisie automatique.
