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

## Tester dans GitHub Codespaces

Aucune installation locale : tout se passe dans le navigateur.

1. Sur la page GitHub du dépôt, cliquer sur **Code**, onglet **Codespaces**, puis **Create codespace on main** (ou sur la branche à tester).
2. Attendre la fin de l'installation (quelques minutes à la première création : base PostgreSQL, dépendances, migrations, données de démonstration). La progression s'affiche dans le terminal « Creating codespace ».
3. L'API démarre toute seule ; le port 8000 (« API ERP ») s'ouvre dans un nouvel onglet sur la page interactive `/docs`. Si l'onglet ne s'ouvre pas, aller dans l'onglet **Ports**, puis cliquer sur l'icône globe de la ligne « API ERP » (l'adresse racine redirige vers `/docs`). Une erreur **502 Bad Gateway** juste après le démarrage signifie que l'API n'a pas encore fini de démarrer : patienter quelques secondes et recharger l'onglet, ou ajouter `/docs` à la fin de l'adresse.
4. Les journaux de l'API sont dans `/tmp/api.log` ; pour la relancer à la main : `setsid nohup uvicorn app.main:app --host 0.0.0.0 --port 8000 > /tmp/api.log 2>&1 &`.

Quota et coût : GitHub offre un quota gratuit mensuel d'heures de Codespaces (selon l'offre du compte). **Arrêter le Codespace après usage** (menu Codespaces, **Stop current codespace**) : un Codespace actif consomme le quota, un Codespace arrêté seulement un peu de stockage. Le supprimer quand il ne sert plus.

### Scénario d'essai pas à pas (dans `/docs`)

Dans `/docs`, déplier une route, cliquer sur **Try it out**, remplir, puis **Execute**. Les numéros de journal et de pièce ci-dessous (`J-000007`, `OD00006`) sont ceux d'une base de démonstration neuve ; si les vôtres diffèrent, reprendre ceux renvoyés par la réponse précédente.

1. **Lister les entités** : `GET /legal-entities`. On voit FR01, BE01, LU01, CH01 et FR02.
2. **Créer un journal OD sur FR01** : `POST /legal-entities/{code}/journals`, `code` = `FR01`, corps :
   ```json
   {"journal_name": "OD", "description": "Essai Codespaces"}
   ```
   Noter le `journal_number` renvoyé (statut `DRAFT`).
3. **Ligne 1, débit caisse** : `POST /legal-entities/{code}/journals/{number}/lines`, `code` = `FR01`, `number` = `J-000007`, corps :
   ```json
   {"accounting_date": "2026-08-15", "account": "530000", "currency": "EUR", "debit": "1000.00",
    "dimensions": {"Agence": "PAR", "NatureFlux": "ENC_CLI"}}
   ```
4. **Ligne 2, crédit honoraires** : même route, corps :
   ```json
   {"accounting_date": "2026-08-15", "account": "706100", "currency": "EUR", "credit": "1000.00",
    "dimensions": {"Agence": "PAR", "TypeMission": "CO_TEN"}}
   ```
   Le groupe de pièce est attribué automatiquement (`P1` pour les deux lignes) ; les dimensions complétées par le système apparaissent avec leur provenance (`source`) : `ENTERED` (saisie), `DERIVED` (nature `CA01`, ligne de service `CO`), `DEFAULT` (Interco `999`).
5. **Valider le journal** : `POST /legal-entities/{code}/journals/{number}/post`, sans corps. Le journal passe à `POSTED` et la réponse donne le numéro de pièce (`OD00006`).
6. **Consulter la pièce** : `GET /legal-entities/{code}/vouchers/{voucher}` avec `FR01` et `OD00006`.
7. **Contre-passer** : `POST /legal-entities/{code}/vouchers/{voucher}/reverse`, mêmes paramètres, corps :
   ```json
   {"accounting_date": "2026-08-31", "text": "Contre-passation essai"}
   ```
   Une nouvelle pièce (type `REVERSAL`, montants inversés) est créée ; la pièce d'origine indique `reversed_by`. Essayer ensuite `GET /legal-entities/FR01/general-journal-entries` pour voir les deux pièces.

Les dates d'essai doivent tomber dans une période ouverte (l'exercice 2026-2027, de juillet 2026 à juin 2027, est ouvert ; les exercices précédents sont clos) ; sinon la validation répond 422 avec la règle violée.

## Démarrage rapide

Prérequis : Python 3.12+, PostgreSQL 16 démarré (voir « Développement local » pour créer les bases).

```bash
pip install -e ".[dev]"
alembic upgrade head                 # schéma
python scripts/bootstrap.py --demo   # référentiel complet + données de démonstration
uvicorn app.main:app --reload        # API sur http://localhost:8000 (docs : /docs)
```

`bootstrap.py` charge en une transaction : devises, 5 entités, plan de comptes PCG-CABINET, calendrier
`JUL-JUN`, ledgers, exercices, dimensions et règles d'axes, séquences et journaux. Avec `--demo`, il ajoute des taux de
change fictifs et des pièces validées de juillet-août 2026 (descriptions `[DEMO] …`) pour FR01, BE01, LU01 et CH01.
La commande est relançable : la seconde exécution ne crée rien. En cas d'erreur, rien n'est écrit et le code
de sortie est 1. Sans `--demo`, seul le référentiel est chargé. La démonstration est réservée à une base de démonstration : elle refuse de s'exécuter si FR01, BE01, LU01 ou CH01 contiennent déjà des journaux qui ne sont pas de démonstration.

Trois appels d'exemple :

```bash
curl http://localhost:8000/health
curl http://localhost:8000/legal-entities
curl "http://localhost:8000/legal-entities/FR01/general-journal-entries"
```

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
