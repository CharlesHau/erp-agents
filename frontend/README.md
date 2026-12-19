# Interface graphique ERP Agents

React 19 + TypeScript strict + Fluent UI v9 (`@fluentui/react-components`) + React Router + TanStack Query, sur Vite.
Décision : `docs/decisions/ADR-006-interface-graphique.md`. **Aucune règle de gestion ici** : l'interface affiche et transmet ; toute erreur vient de l'API (format ADR-001) et s'affiche telle quelle.

## Commandes

| Commande | Rôle |
|---|---|
| `npm run dev` | Serveur Vite (5173). `/api/*` est relayé vers `http://localhost:8000/*` (`VITE_API_TARGET` pour changer la cible). |
| `npm run lint` / `typecheck` / `test` / `build` | Contrôles (ESLint, `tsc -b`, Vitest, build de production). |
| `npm run gen:api` | Régénère `src/api/schema.d.ts` depuis `http://localhost:8000/openapi.json` (ou `OPENAPI_SRC=<fichier ou URL>`). À versionner. |
| `npm run check:api` | Exporte l'OpenAPI sans serveur (`python scripts/export_openapi.py`), régénère dans `.tmp/` et échoue si `src/api/schema.d.ts` diffère. Variable `PYTHON` pour choisir l'interpréteur. |

Toute modification de l'API (route, schéma) impose `npm run gen:api` et le versionnement du fichier généré, sinon la CI échoue.

## Structure

```
src/
  api/          client.ts (fetch typé, lève ApiError), errors.ts (format ADR-001), foundation.ts (appels), schema.d.ts (GÉNÉRÉ, ne pas éditer)
  components/   modèles d'écran réutilisables : ListPage, DetailPage, ApiErrorBar, DataTable, ActionBar, FormField, PageHeader, Breadcrumbs, notifications
  features/     un dossier par domaine (socle/, puis gl-param/, gl-saisie/) : pages + tests
  lib/          format.ts (montants, dates, tri : sans flottant)
  pages/        Home, ComingSoon, NotFound
  shell/        AppShell, TopBar, NavPane, EntityContext, navConfig.ts
  test/         setup, mockApi (fetch simulé), render (application complète sous MemoryRouter)
  routes.tsx    table des routes
```

## Ajouter un écran

1. `src/shell/navConfig.ts` : retirer `todo` de l'entrée (le chemin y est déjà).
2. `src/routes.tsx` : ajouter les routes de l'écran (liste `…/devises`, détail `…/devises/:code`, création `…/devises/nouveau`). Les routes « À venir » sont générées pour les entrées qui ont encore `todo`, y compris leurs sous-chemins.
3. Les appels d'API vont dans `src/api/<domaine>.ts`, typés par `components["schemas"]` du client généré. Les identifiants dans les URL sont les **codes métier**, passés par `seg()` (encodage).
4. Les données se lisent avec `useQuery` (clé de cache : inclure l'entité courante pour un écran par entité), s'écrivent avec `useMutation` puis `invalidateQueries`.

## Entité juridique courante

`useEntity()` (`shell/EntityContext.tsx`) fournit `entity` (code), `entities`, `current`, `setEntity`. Le choix est mémorisé dans `localStorage` (`erp.entite-courante`, défaut FR01, ignoré s'il n'est plus actif). **Un écran par entité construit ses URL avec ce code** (`/legal-entities/${seg(entity)}/journals`) et l'inclut dans la clé de `useQuery` pour se recharger au changement.

## Modèle `ListPage`

```tsx
<ListPage
  title="Devises" columns={columns} rows={query.data} loading={query.isLoading} error={query.error}
  getRowId={(r) => r.code} onRowClick={(r) => navigate(...)}   // clic ou Entrée -> détail
  onNew={...} onRefresh={...}                                  // volet d'actions : Nouveau, Actualiser
  actions={[{ key, label, icon, onClick, disabled, hidden, primary, separatorBefore }]}  // actions propres
  filters={<>…listes déroulantes propres à l'écran…</>}        // à gauche du filtre rapide
  footer={…} notice={…}                                         // outil sous la grille ; remplace la grille (filtre obligatoire)
/>
```

Le filtre rapide recherche dans le texte **formaté** des colonnes. La grille (`DataTable`, utilisable seule) est triable et redimensionnable.

### Colonnes typées (`ColumnDef<T>`)

```ts
{ id: "debit", header: "Débit", type: "amount", accessor: (r) => r.debit, decimals: 2, width: 140,
  renderCell?: (row, formatted) => ReactNode }   // remplace le rendu (éditeur de ligne, badge…)
```

| `type` | Affichage | Alignement |
|---|---|---|
| `amount` | `1 234 567,50` (séparateur de milliers U+202F, virgule, `decimals` défaut 2, arrondi half-up) | droite |
| `rate` | idem, 10 décimales par défaut | droite |
| `integer` | `1 000` | droite |
| `date` | `JJ/MM/AAAA` (chaîne ISO reçue de l'API, sans fuseau) | gauche |
| `code` | police à chasse fixe | gauche |
| `boolean` | Oui / Non | gauche |
| `text` (défaut) | tel quel | gauche |

Les montants restent des **chaînes décimales** de bout en bout (`lib/format.ts`, calcul en `BigInt`), y compris pour le tri. Ne jamais les convertir en `number`. Pour une grille de saisie (lignes de journal), utiliser `DataTable` avec `renderCell` qui rend un `<Input>` sur la ligne en édition ; `formatCell`, `formatDecimal`, `parseFrenchDate` sont exportés pour formater et relire les saisies.

## Modèle `DetailPage` + `FormField`

```tsx
<DetailPage
  title crumb mode={"view" | "edit" | "create"} loading error onDismissError saving
  canEdit onEdit onSave onCancel onRefresh actions fieldLabels
  sections={[{ key, title, collapsed?, content: <FieldGrid><FormField …/></FieldGrid> }]}
/>
```

- Volet d'actions : **Modifier** (si `canEdit` et mode lecture), **Enregistrer** / **Annuler** (édition et création), **Actualiser**. Pas de `canEdit` : enregistrement en lecture seule.
- Sections repliables (`Accordion`, dépliées par défaut).
- `FormField label name error readOnly value type …>{éditeur}</FormField>` : en lecture il affiche `value` formatée selon `type` ; sinon l'éditeur passé en enfant. `name` est la **clé du champ côté API** : quand l'API renvoie une erreur avec `field === name`, le champ passe en erreur (`aria-invalid`) et affiche le message. Un champ que l'API ne permet pas de modifier est rendu avec `readOnly` même en édition.
- Schéma d'une page : `useQuery` (lecture) + `useMutation` (`save`) ; passer `save.error` à `error` et à chaque `FormField`, `save.reset()` à l'annulation. Exemple complet : `features/socle/CurrencyDetailPage.tsx`.

## `ApiErrorBar`

`<ApiErrorBar error={erreur} fieldLabels={{ code: "Code" }} onDismiss? />` affiche **toutes** les erreurs : `code — message (champ : …)`. Il accepte une `ApiError` (levée par `request`), une `Error` ou `null` (rien affiché). Normalisation (`api/errors.ts`) :

- `{"errors":[{code,message,field}]}` (ADR-001, statuts 404/409/422…) : tel quel ; `line_number` (entier) et `voucher_group` (texte) sont facultatifs (erreurs de ligne / de pièce) : la grille de journal rattache l'erreur à la ligne par `line_number`, avec repli sur le préfixe texte `[pièce G, ligne N]` ;
- `{"detail":[…]}` natif FastAPI : code `VALIDATION`, champ = dernier élément de `loc` ;
- réponse sans JSON (ex. 502 du mandataire) : code `HTTP-<statut>` ;
- API injoignable : code `NETWORK`.

`ListPage` et `DetailPage` l'incluent déjà (`error`). Hors de ces modèles, l'utiliser directement.

## Notifications

`const notify = useNotify(); notify.success("Devise EUR enregistrée.")` (toast Fluent ; `AppToaster` est monté dans `AppShell`).

## Tests (Vitest + Testing Library)

- `test/mockApi.ts` : `installMockApi({ "GET /currencies": { body: [...] }, "POST /currencies": ({ body }) => ({ status: 201, body }) })` remplace `fetch`, répond 404 (format ADR-001) aux routes non déclarées, expose `api.calls` / `api.callsTo(méthode, chemin)` (chemin sans `/api`) pour vérifier ce qui a été envoyé. `baseRoutes()` fournit santé, entités et devises.
- `test/render.tsx` : `renderApp("/socle/devises")` rend l'application complète (cadre, routes, fournisseurs).
- Cibler les éléments par rôle et libellé accessibles (`getByRole`, `getByLabelText`). Le séparateur de milliers est U+202F : utiliser `{ normalizer: (s) => s }` pour comparer un montant exact.
- Les messages d'erreur testés doivent venir du **simulateur d'API**, jamais d'une règle codée dans l'interface.

## Conventions

- Interface entièrement en français ; aucun logo ni nom de produit tiers.
- TypeScript strict, pas de `any` (ESLint l'interdit). Les types de l'API viennent de `src/api/schema.d.ts`.
- Pas de dépendance ajoutée sans accord de l'orchestrateur.
