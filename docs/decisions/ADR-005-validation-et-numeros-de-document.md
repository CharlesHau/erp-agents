# ADR-005 — Validation des journaux et numéros de document

Date : 19/12/2026 · Statut : **proposé** — à valider par Charles avec la PR de T-010 (tâche structurante)

## Contexte

T-009 permet de saisir un journal général en brouillon, contrôlé ligne à ligne. T-010 le **valide** : il devient un ensemble d'écritures comptables définitives. Charles a précisé le 19/12/2026 ce qu'il attend des **numéros de document** :

> « Le numéro de document est un identifiant unique de l'écriture. Par exemple, une facture est passée via le numéro de document MFA00001, une écriture de journal d'OD via OD00001. Les numéros sont paramétrés dans l'ERP et on peut indiquer si le numéro est continu ou pas, quel est son format… Les numéros de document permettent aussi de différencier les transactions passées (écritures de banque, facture, opérations diverses, clôture, écritures automatiques…). Le numéro de document et sa date sont automatiques ; le numéro est incrémental ou autre selon paramétrage ; la date est la date comptable spécifiée par l'utilisateur. »

## Décisions

### Numéros de document

1. **Numéro de document = numéro de pièce** (`voucher`, comme dans D365). Il est attribué **automatiquement à la validation** par la séquence du **nom de journal** (T-008) : préfixe et nombre de chiffres paramétrables (`OD` + 5 chiffres → `OD00001`, `MFA` + 5 → `MFA00001`). Il est **unique par entité** (RG-08).
2. **Date du document = date comptable** saisie sur les lignes de la pièce. Toutes les lignes d'une pièce ont la même date comptable (**RG-21**).
3. **Séquence continue ou non** : nouvel indicateur `is_continuous` sur `number_sequence` (défaut vrai).
   - **Continue** : numéro attribué dans la transaction de validation, sous verrou ; si la validation échoue, le numéro n'est pas consommé : **aucun trou** (comportement de T-008).
   - **Non continue** : numéro attribué dans une **transaction séparée** et validée immédiatement, sans verrou prolongé. Comme tous les contrôles comptables sont faits **avant** l'attribution, un refus ne consomme aucun numéro ; seul un incident technique survenant après l'attribution laisse un **trou**, ce qui est admis pour ce type de séquence. C'est plus fluide en cas de forte concurrence (écritures automatiques en masse).
   L'indicateur est modifiable tant qu'aucun numéro n'a été attribué, comme le préfixe.
4. **Type de transaction** : chaque écriture validée porte `transaction_type`, repris du type du nom de journal (`GENERAL` aujourd'hui ; `VENDOR_INVOICE`, `BANK`, `CLOSING`, `AUTOMATIC`… arriveront avec les modules correspondants). Avec le nom de journal, il permet de distinguer les transactions passées.

### Validation

5. **Une pièce = un `voucher_group` du brouillon.** À la validation, toute ligne doit avoir un `voucher_group` (sinon `REF-INVALID`). Chaque groupe devient une pièce avec son propre numéro de document.
6. **Contrôles** (RG-10 : tous collectés avant toute écriture, aucune pièce validée s'il y en a un seul) :
   - entité active (**RG-20**, nouvelle règle — réserve T-004 et T-007) ;
   - chaque ligne **recontrôlée** comme à la saisie (combinaison, saisie manuelle, débit/crédit, date d'extourne) : le paramétrage a pu changer depuis ;
   - période : **RG-03**, **RG-12** (`get_open_period`) ;
   - une date par pièce : **RG-21** ;
   - conversion : **RG-05** (`get_rate` vers la devise comptable de l'entité, arrondi au demi supérieur) ; une ligne dont le montant converti s'arrondit à **zéro** est refusée (une écriture validée n'a jamais de montant nul) ;
   - équilibre en devise comptable : **RG-01**, **RG-06** pour les lignes financières ; **RG-18** pour les lignes statistiques, séparément.
7. **Écriture** : une ligne `general_journal_entry` par pièce, une ligne `general_journal_account_entry` par ligne du brouillon (montants **signés** : débit positif, crédit négatif), le journal passe à `POSTED` avec `posted_at`.
8. **Immuabilité (RG-07)** : triggers interdisant UPDATE, DELETE et TRUNCATE sur `general_journal_entry` et `general_journal_account_entry` (fonction `forbid_update_delete()` de la migration 0007). La contre-passation (T-011) crée une **nouvelle** pièce liée par `reversed_entry_id` ; elle ne modifie jamais l'originale. Un journal `POSTED` et ses lignes deviennent également non modifiables en base (trigger qui refuse toute modification d'une ligne ou d'un en-tête `POSTED`, hors le passage `DRAFT` → `POSTED` lui-même).
9. **Validation à blanc** : `dry_run=true` exécute tous les contrôles et renvoie les pièces qui seraient créées (montants convertis, période, numéro **prévisionnel**), sans rien écrire ni consommer de numéro.

### Référentiel

10. **Compte mouvementé** (réserve T-005) : un rechargement du référentiel ne peut plus changer le **type** ni la **nature** d'un compte qui a des écritures validées (`REF-INVALID`, rien n'est écrit).

## Alternatives écartées

- Numéro attribué à la saisie du brouillon : un brouillon supprimé laisserait un trou dans une séquence continue.
- Une pièce par journal entier : un journal regroupe souvent plusieurs opérations indépendantes.
- Tolérance d'arrondi automatique : exclue en MVP (RG-06).

## Conséquences

- La spec de cadrage gagne RG-20 (entité active) et RG-21 (une date par pièce).
- Les modules auxiliaires (L2) créeront leurs propres noms de journaux et types de transaction, et passeront par le même service de validation.
