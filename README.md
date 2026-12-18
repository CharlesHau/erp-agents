# ERP agents — ébauche d'ERP financier construite par une équipe d'agents Claude

Ébauche d'ERP financier inspirée fonctionnellement de Dynamics 365 Finance & Operations (multi-entités, grand livre, dimensions financières, journaux), développée par une équipe d'agents IA.

## Organisation des agents

- **Orchestrateur** : la session principale de Claude Code, sur Opus. Ses instructions sont dans `CLAUDE.md`.
- **Travailleurs** : sous-agents définis dans `.claude/agents/`

| Agent | Modèle | Rôle |
|---|---|---|
| modele-donnees | Sonnet | Modèles SQLAlchemy, migrations Alembic |
| dev-module | Sonnet | Services, schémas, routes API |
| testeur | Sonnet | Tests d'acceptation, exécution de la suite |
| controleur-comptable | Sonnet | Revue des règles de gestion comptables (lecture seule) |
| documentaliste | Haiku | Fiches de tâche, changelog, doc des modules |

## Documents de référence

- `docs/specs/00-cadrage.md` : stack, périmètre, modèle de données, règles de gestion, conventions, backlog
- `docs/specs/01-plan-de-comptes-et-dimensions.md` : référentiel comptable (plan de comptes, dimensions, règles d'axes, contrôles)
- `data/referentiel/` : CSV extraits de la spec 01 par `python scripts/extract_referentiel.py` (ne pas éditer à la main)
- `docs/tasks/_modele.md` : modèle de fiche de tâche

## Démarrer

1. Créer le dépôt GitHub et y pousser ce kit.
2. Ouvrir le dossier dans Claude Code, passer sur Opus (`/model opus`).
3. Demander à l'orchestrateur : « Rédige la fiche T-001 et lance la tâche. »
