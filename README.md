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

Le dépôt est hébergé sur GitHub (https://github.com/CharlesHau/erp-agents) ; l'orchestration se lance depuis Claude, l'orchestrateur suivant `CLAUDE.md`.

## Développement local

Prérequis : Python 3.12+, PostgreSQL 16.

```bash
# Bases (une fois)
createuser -P erp            # mot de passe : erp
createdb -O erp erp
createdb -O erp erp_test

# Installation
pip install -e ".[dev]"

# Migrations
alembic upgrade head

# Tests (utilisent ERP_TEST_DATABASE_URL, défaut : base erp_test)
pytest -q

# API
uvicorn app.main:app --reload   # GET http://localhost:8000/health
```

Variables d'environnement : `ERP_DATABASE_URL`, `ERP_TEST_DATABASE_URL`.
