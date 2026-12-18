# ADR-003 — Paramètres comptables de l'entité (ledger) et rattachement au calendrier

Date : 18/12/2026 · Statut : **proposé** — à valider par Charles avec la PR de T-005 (tâche structurante)
Complète ADR-002 (calendrier fiscal et statut des périodes).

## Contexte

ADR-002 a matérialisé une ligne de statut pour **chaque entité × chaque période de tous les calendriers**, faute de table `ledger`. Le contrôleur comptable a relevé (revue T-004, réserve 1) qu'avec plusieurs calendriers une date pourrait être jugée comptabilisable via un calendrier qui n'est pas celui de l'entité. T-005 introduit `ledger` : il faut maintenant faire porter le calendrier par le ledger.

## Décisions

1. **Un ledger par entité**, créé explicitement (`PUT /legal-entities/{code}/ledger`), qui fixe le **plan de comptes** et le **calendrier fiscal** de l'entité. Les deux sont **immuables** une fois le ledger créé (les changer fausserait les écritures passées), comme la devise comptable (T-003).
2. **Lignes de statut limitées au calendrier du ledger** :
   - la création d'une entité ne crée **plus** de lignes de statut (elle n'a pas encore de calendrier) ;
   - la création du ledger crée les lignes de toutes les périodes du calendrier choisi, au statut **`ON_HOLD`** (même logique prudente qu'ADR-002 pour une nouvelle entité) ;
   - la création d'un exercice crée les lignes pour les seules entités **dont le ledger utilise ce calendrier**, avec le statut initial demandé.
3. **`get_open_period`** ne cherche que dans les périodes du calendrier du ledger de l'entité. Une entité **sans ledger** ne peut rien comptabiliser : `RG-03`, avec un message explicite (« aucun paramétrage comptable »).
4. **Reprise de l'existant** : la migration de T-005 **supprime** les lignes de statut des entités qui n'ont pas de ledger (aucune donnée réelle n'existe encore : seules les bases de développement et de test sont concernées).

## Alternatives écartées

- Garder les lignes pour tous les calendriers et filtrer à la lecture : laisse en base des statuts sans signification, source d'erreurs de paramétrage.
- Créer le ledger automatiquement avec l'entité : il faudrait choisir un plan de comptes et un calendrier par défaut, ce qui masque un paramétrage qui doit être conscient.

## Conséquences

- L'invariant d'ADR-002 devient : **une ligne de statut et une seule par entité × période du calendrier de son ledger**.
- Les tests de T-004 qui s'appuyaient sur la création automatique des lignes à la création d'entité sont adaptés : le chemin nominal devient « entité → ledger → exercice » (ou « exercice → entité → ledger »).
- Le chargement des données de démonstration (T-012) crée les ledgers des 5 entités sur le plan `PCG-CABINET` et le calendrier `JUL-JUN`.
