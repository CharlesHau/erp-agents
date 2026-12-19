// Arborescence de navigation : modules et sous-sections. `todo` indique la tâche qui livrera l'écran ;
// une entrée sans `todo` a son écran dans routes.tsx.
export type TodoTask = "T-016" | "T-017";

export interface NavItemDef {
  key: string;
  label: string;
  path: string;
  todo?: TodoTask;
}

export interface NavModuleDef {
  key: string;
  label: string;
  items: NavItemDef[];
}

export const HOME_PATH = "/";

export const NAV_MODULES: NavModuleDef[] = [
  {
    key: "socle",
    label: "Socle",
    items: [
      { key: "entites", label: "Entités juridiques", path: "/socle/entites", todo: "T-016" },
      { key: "devises", label: "Devises", path: "/socle/devises" },
      { key: "taux", label: "Taux de change", path: "/socle/taux-de-change" },
      { key: "calendriers", label: "Calendriers fiscaux", path: "/socle/calendriers", todo: "T-016" },
      { key: "statuts", label: "Statuts des périodes", path: "/socle/statuts-periodes", todo: "T-016" },
    ],
  },
  {
    key: "gl-param",
    label: "Grand livre — Paramétrage",
    items: [
      { key: "plans", label: "Plans de comptes", path: "/gl/plans-de-comptes", todo: "T-016" },
      { key: "comptes", label: "Comptes principaux", path: "/gl/comptes-principaux", todo: "T-016" },
      { key: "natures", label: "Natures de reporting", path: "/gl/natures", todo: "T-016" },
      { key: "dimensions", label: "Dimensions financières", path: "/gl/dimensions", todo: "T-016" },
      { key: "regles", label: "Règles d'axes", path: "/gl/regles-axes", todo: "T-016" },
      { key: "ledger", label: "Ledger", path: "/gl/ledger", todo: "T-016" },
      { key: "sequences", label: "Séquences de numérotation", path: "/gl/sequences", todo: "T-016" },
      { key: "noms-journaux", label: "Noms de journaux", path: "/gl/noms-journaux", todo: "T-016" },
    ],
  },
  {
    key: "gl-saisie",
    label: "Grand livre — Saisie",
    items: [
      { key: "journaux", label: "Journaux généraux", path: "/gl/journaux", todo: "T-017" },
      { key: "pieces", label: "Pièces validées", path: "/gl/pieces", todo: "T-017" },
      { key: "ecritures", label: "Écritures", path: "/gl/ecritures", todo: "T-017" },
      { key: "extournes", label: "Extournes planifiées", path: "/gl/extournes", todo: "T-017" },
    ],
  },
];

export const ALL_ITEMS: NavItemDef[] = NAV_MODULES.flatMap((m) => m.items);

/** Filtre les modules sur le libellé de leurs entrées (insensible à la casse et aux accents). */
export function filterNav(modules: NavModuleDef[], query: string): NavModuleDef[] {
  const q = normalize(query);
  if (!q) return modules;
  return modules
    .map((m) => ({ ...m, items: m.items.filter((i) => normalize(i.label).includes(q)) }))
    .filter((m) => m.items.length > 0);
}

export function normalize(s: string): string {
  return s
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase()
    .trim();
}

/** Entrée de navigation (et module) qui contient le chemin courant. */
export function findNav(pathname: string): { module: NavModuleDef; item: NavItemDef } | null {
  let best: { module: NavModuleDef; item: NavItemDef } | null = null;
  for (const module of NAV_MODULES) {
    for (const item of module.items) {
      if (pathname === item.path || pathname.startsWith(`${item.path}/`)) {
        if (!best || item.path.length > best.item.path.length) best = { module, item };
      }
    }
  }
  return best;
}
