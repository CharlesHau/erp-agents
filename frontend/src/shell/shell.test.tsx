import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { baseRoutes, ENTITIES, installMockApi } from "../test/mockApi";
import { renderApp } from "../test/render";

const SOCLE = ["Entités juridiques", "Devises", "Taux de change", "Calendriers fiscaux", "Statuts des périodes"];
const PARAM = [
  "Plans de comptes",
  "Comptes principaux",
  "Natures de reporting",
  "Dimensions financières",
  "Règles d'axes",
  "Ledger",
  "Séquences de numérotation",
  "Noms de journaux",
];
const SAISIE = ["Journaux généraux", "Pièces validées", "Écritures", "Extournes planifiées"];

async function expandAll(user: ReturnType<typeof userEvent.setup>) {
  const nav = screen.getByRole("navigation", { name: "Navigation" });
  for (const label of ["Socle", "Grand livre — Paramétrage", "Grand livre — Saisie"]) {
    const category = within(nav).getByText(label);
    const button = category.closest("button");
    if (button && button.getAttribute("aria-expanded") !== "true") await user.click(button);
  }
  return nav;
}

describe("cadre de l'application (critère 2)", () => {
  it("le volet de navigation contient tous les modules et entrées", async () => {
    installMockApi(baseRoutes());
    const user = userEvent.setup();
    renderApp("/");
    const nav = await expandAll(user);
    expect(within(nav).getByText("Accueil")).toBeInTheDocument();
    for (const label of [...SOCLE, ...PARAM, ...SAISIE]) {
      expect(within(nav).getByText(label)).toBeInTheDocument();
    }
  });

  it("une entrée non livrée mène à la page « À venir »", async () => {
    installMockApi(baseRoutes());
    const user = userEvent.setup();
    renderApp("/");
    const nav = await expandAll(user);
    await user.click(within(nav).getByText("Journaux généraux")); // livrée par T-017 : écran réel
    expect(await screen.findByRole("heading", { name: "Journaux généraux" })).toBeInTheDocument();
    expect(screen.queryByText("À venir (T-017)")).toBeNull();
    await user.click(within(nav).getByText("Plans de comptes"));
    expect(await screen.findByText("À venir (T-016)")).toBeInTheDocument();
  });

  it("les sous-routes de détail non livrées mènent aussi à « À venir »", async () => {
    installMockApi(baseRoutes());
    renderApp("/gl/plans-de-comptes/PCG-CABINET");
    expect(await screen.findByText("À venir (T-016)")).toBeInTheDocument();
  });

  it("la recherche filtre les entrées du menu par libellé", async () => {
    installMockApi(baseRoutes());
    const user = userEvent.setup();
    renderApp("/");
    await user.type(screen.getByLabelText("Rechercher dans le menu"), "journ");
    const nav = screen.getByRole("navigation", { name: "Navigation" });
    expect(await within(nav).findByText("Journaux généraux")).toBeInTheDocument();
    expect(within(nav).getByText("Noms de journaux")).toBeInTheDocument();
    expect(within(nav).queryByText("Devises")).toBeNull();
  });

  it("affiche une page 404 pour une adresse inconnue", async () => {
    installMockApi(baseRoutes());
    renderApp("/n-importe-quoi");
    expect(await screen.findByText("L'adresse demandée n'existe pas.")).toBeInTheDocument();
  });
});

describe("sélecteur d'entité (critère 3)", () => {
  it("liste les entités actives, transmet l'entité courante aux écrans et la mémorise", async () => {
    const api = installMockApi(baseRoutes());
    const user = userEvent.setup();
    const first = renderApp("/");

    // Entités actives uniquement, FR01 par défaut.
    const combo = await screen.findByRole("combobox", { name: "Entité juridique courante" });
    await screen.findByText(/Pays FR/);
    expect(api.callsTo("GET", "/legal-entities")[0]?.query.get("is_active")).toBe("true");
    expect(api.callsTo("GET", "/legal-entities/FR01").length).toBeGreaterThan(0);
    expect(combo).toHaveTextContent("FR01 — Cabinet France");

    await user.click(combo);
    for (const e of ENTITIES) expect(await screen.findByRole("option", { name: `${e.code} — ${e.name}` })).toBeInTheDocument();
    await user.click(screen.getByRole("option", { name: "BE01 — Cabinet Belgique" }));

    // L'écran par entité réinterroge l'API avec la nouvelle entité.
    await screen.findByText(/Cabinet Belgique/, { selector: "[data-testid=home-entity] *" });
    expect(api.callsTo("GET", "/legal-entities/BE01").length).toBeGreaterThan(0);
    expect(window.localStorage.getItem("erp.entite-courante")).toBe("BE01");

    // Après rechargement, le choix est conservé.
    first.unmount();
    renderApp("/");
    await waitFor(() => expect(screen.getByRole("combobox", { name: "Entité juridique courante" })).toHaveTextContent("BE01 — Cabinet Belgique"));
    await screen.findByText(/Pays BE/);
  });

  it("ignore une entité mémorisée devenue inactive", async () => {
    window.localStorage.setItem("erp.entite-courante", "XX99");
    installMockApi(baseRoutes());
    renderApp("/");
    await waitFor(() => expect(screen.getByRole("combobox", { name: "Entité juridique courante" })).toHaveTextContent("FR01 — Cabinet France"));
  });
});
