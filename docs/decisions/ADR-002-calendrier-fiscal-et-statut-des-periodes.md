# ADR-002 — Calendrier fiscal et statut des périodes par entité

Date : 18/12/2026 · Statut : **accepté** — validé par Charles le 18/12/2026 (PR #4)

## Contexte

La spec de cadrage (§4.1) prévoit un calendrier fiscal partagé (exercices, périodes) et un statut de période **par entité** (`ledger_period_status`). Le rattachement d'une entité à un calendrier passe par la table `ledger`, qui n'arrive qu'en T-005. Il faut décider en T-004 : comment les périodes sont générées, quand les lignes de statut sont créées, et comment la validation des écritures (T-010) trouvera la période d'une date.

## Décisions

1. **Génération automatique des périodes.** Créer un exercice génère 14 périodes :
   - n° 0 `OPENING` : un seul jour, le premier jour de l'exercice ;
   - n° 1 à 12 `OPERATING` : mensuelles, la période *k* va du jour de début + (k−1) mois au jour de début + k mois − 1 jour ;
   - n° 13 `CLOSING` : un seul jour, le dernier jour de l'exercice.
   Un exercice dure exactement 12 mois et **commence obligatoirement le 1er d'un mois** (sinon `REF-INVALID`), pour que les périodes mensuelles soient calées sur les mois civils. Les périodes d'ouverture et de clôture chevauchent volontairement le premier et le dernier jour des périodes mensuelles (comme dans D365) : seules les périodes `OPERATING` sont utilisées pour retrouver la période d'une date.
2. **Exercices contigus.** Dans un calendrier, les exercices se suivent sans trou ni chevauchement : un nouvel exercice commence le lendemain de la fin du dernier, ou finit la veille du début du premier.
3. **Nom par défaut** `AAAA-AAAA` (année de début - année de fin), ou `AAAA` si l'exercice tient dans une seule année civile ; unique par calendrier.
4. **Lignes de statut matérialisées.** Il existe une ligne `ledger_period_status` pour **chaque entité × chaque période**. Elles sont créées :
   - à la création d'un exercice, pour toutes les entités existantes, avec un statut initial passé en paramètre (défaut `OPEN`, comme D365) ;
   - à la création d'une entité, pour toutes les périodes existantes, avec le statut **`ON_HOLD`** : une entité nouvelle ne peut rien comptabiliser tant qu'on n'a pas ouvert explicitement ses périodes (choix prudent).
5. **Recherche de la période d'une date** : `get_open_period(session, entity_code, accounting_date)` cherche, **parmi les lignes de statut de l'entité**, la période `OPERATING` qui contient la date. Aucune → `RG-03`. Statut différent de `OPEN` → `RG-12`. Le calendrier de l'entité est donc défini implicitement par ses lignes de statut, ce qui fonctionne sans la table `ledger`.
6. **Changement de statut libre** entre `OPEN`, `ON_HOLD` et `CLOSED` en MVP (la réouverture réservée à un rôle de clôture est hors MVP, spec 00 §5 RG-12).

## Alternatives écartées

- **Statut implicite** (pas de ligne = `OPEN`) : une entité ou un exercice oublié serait ouvert par défaut ; contraire à l'esprit de CTL-03.
- **Rattacher dès maintenant l'entité à un calendrier** (colonne `fiscal_calendar_id` sur `legal_entity`) : anticipe T-005 et dupliquerait la table `ledger` prévue par la spec.

## Conséquences

- MVP mono-calendrier : avec plusieurs calendriers, toutes les entités recevraient des lignes pour tous les calendriers. **T-005** devra restreindre la création des lignes aux entités dont le `ledger` utilise le calendrier ; à noter dans sa fiche.
- La création d'une entité (T-003) crée désormais aussi ses lignes de statut.
- Volume : 5 entités × 14 périodes = 70 lignes par exercice, négligeable.
