# ADR-006 — Interface graphique : React + Fluent UI

- Statut : **acceptée** (choix de Charles, 19/12/2026)
- Tâches : T-015 (socle de l'interface), T-016 (écrans de paramétrage), T-017 (écrans de saisie comptable)

## Contexte

La spec de cadrage prévoyait « API d'abord, interface simple ensuite ». Après le premier essai de l'API (T-014), Charles demande une **interface graphique complète dans l'esprit de Dynamics 365 Finance**, avec navigation entre les modules de paramétrage et de saisie comptable.

## Décision

1. **Application monopage** dans `frontend/` : React 19, TypeScript, Vite, **Fluent UI React v9** (`@fluentui/react-components`, bibliothèque open source MIT de Microsoft), React Router, TanStack Query pour les appels à l'API.
2. **Client d'API typé** généré depuis le schéma OpenAPI de FastAPI (`openapi-typescript`) : l'interface et l'API ne peuvent pas diverger silencieusement.
3. **Aucune règle de gestion dans l'interface** : elle affiche et transmet ; tous les contrôles (RG-xx) restent dans l'API, dont elle affiche les erreurs telles quelles (code, message, champ).
4. **Ergonomie inspirée de D365, sans copie** : volet de navigation par modules, sélecteur d'entité juridique dans la barre supérieure, pages liste (grille filtrable) et pages détail (onglets / sections repliables), volet d'actions en haut de page, saisie des combinaisons de dimensions segment par segment. Aucun logo, nom de produit, icône propriétaire ni capture Microsoft.
5. **Développement** : serveur Vite (port 5173) avec mandataire vers l'API (port 8000), donc même origine et pas de CORS. Codespaces démarre l'API et l'interface.
6. **Tests** : Vitest + Testing Library (API simulée) ; vérification de type et lint ; un job CI dédié (`npm ci`, `lint`, `typecheck`, `test`, `build`).

## Alternatives écartées

- **Jinja2 + HTMX (Python seul)** : plus simple, une seule pile, mais rendu et ergonomie éloignés de D365 (grilles éditables, volets, recherches).
- **Fluent UI v8** : plus proche visuellement de l'ancien D365, mais en maintenance ; v9 est la version active.
- **Bibliothèque de grille commerciale** : licences ; la `DataGrid` de Fluent UI suffit pour l'ébauche.

## Conséquences

- Node.js 22 et npm entrent dans la stack (Codespaces et CI).
- Les agents `dev-module` et `testeur` travaillent aussi sur `frontend/` ; ses conventions sont décrites dans `frontend/README.md`.
- Toute évolution de l'API impose de régénérer le client typé (`npm run gen:api`) ; le job CI échoue si le client n'est pas à jour.
