import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { baseRoutes, installMockApi } from "../../test/mockApi";
import { renderApp } from "../../test/render";

const CHARTS = [{ code: "PCG", name: "Plan comptable général", account_count: 3 }];
const ACCOUNT = {
  chart_of_accounts: "PCG",
  account_number: "706100",
  account_class: "7",
  name: "Honoraires",
  account_type: "REVENUE",
  origin: "PCG",
  reporting_nature: "PR01",
  allow_manual_entry: true,
  is_control_account: false,
  party_group_code: null,
  is_bank: false,
  is_fixed_asset: false,
  requires_reversal_date: false,
  must_be_zero_at_closing: false,
  is_statistical: false,
  posting_event: null,
  is_active: true,
};
const ACCOUNTS = [
  ACCOUNT,
  { ...ACCOUNT, account_number: "601000", account_class: "6", name: "Achats", account_type: "EXPENSE", reporting_nature: "CH01" },
  { ...ACCOUNT, account_number: "512000", account_class: "5", name: "Banque", account_type: "ASSET", reporting_nature: null, is_bank: true },
];
const RULES = [
  { chart_of_accounts: "PCG", account_number: "706100", dimension: "Agence", rule: "REQUIRED", value: null, default_value: null, is_editable: true },
  { chart_of_accounts: "PCG", account_number: "706100", dimension: "LigneService", rule: "FIXED", value: "CO", default_value: null, is_editable: false },
];
const AGENCE_VALUES = [
  { dimension: "Agence", value: "PAR", name: "Paris", is_active: true, is_header: false, is_default: false, derived_value: null, attributes: {}, legal_entities: ["FR01"] },
  { dimension: "Agence", value: "LYO", name: "Lyon", is_active: true, is_header: false, is_default: false, derived_value: null, attributes: {}, legal_entities: ["FR01"] },
];

const routes = () => ({
  ...baseRoutes(),
  "GET /charts-of-accounts": { body: CHARTS },
  "GET /legal-entities/FR01/ledger": { body: { legal_entity: "FR01", chart_of_accounts: "PCG", fiscal_calendar: "CAL", journal_sequence: null } },
  "GET /charts-of-accounts/PCG/main-accounts": { body: ACCOUNTS },
  "GET /charts-of-accounts/PCG/main-accounts/706100": { body: ACCOUNT },
  "GET /charts-of-accounts/PCG/main-accounts/706100/dimension-rules": { body: RULES },
  "GET /financial-dimensions/Agence/values": { body: AGENCE_VALUES },
  "GET /financial-dimensions/LigneService/values": { body: [] },
});

describe("comptes principaux (critère 2)", () => {
  it("liste les comptes du plan de l'entité courante et filtre par classe et par indicateur", async () => {
    const api = installMockApi(routes());
    const user = userEvent.setup();
    renderApp("/gl/comptes-principaux");
    expect(await screen.findByText("Honoraires")).toBeInTheDocument();
    expect(screen.getByText("3 lignes")).toBeInTheDocument();
    expect(api.callsTo("GET", "/charts-of-accounts/PCG/main-accounts")).toHaveLength(1);

    await user.selectOptions(screen.getByLabelText("Classe"), "6");
    await waitFor(() => expect(screen.queryByText("Honoraires")).toBeNull());
    expect(screen.getByText("Achats")).toBeInTheDocument();
    expect(screen.getByText("1 ligne")).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText("Classe"), "");
    await user.selectOptions(screen.getByLabelText("Indicateur"), "bank");
    await waitFor(() => expect(screen.queryByText("Achats")).toBeNull());
    expect(screen.getByRole("gridcell", { name: "Banque" })).toBeInTheDocument();
  });

  it("détail en sections, avec la structure de compte", async () => {
    installMockApi(routes());
    renderApp("/gl/comptes-principaux/PCG/706100");
    expect(await screen.findByRole("heading", { name: "706100 — Honoraires" })).toBeInTheDocument();
    for (const title of ["Général", "Contrôles", "Reporting", "Structure de compte"]) {
      expect(screen.getByRole("button", { name: title })).toBeInTheDocument();
    }
    const grid = await screen.findByRole("grid", { name: "Structure de compte" });
    expect(within(grid).getByText("Agence")).toBeInTheDocument();
    expect(within(grid).getByText("Obligatoire")).toBeInTheDocument();
    expect(within(grid).getByRole("gridcell", { name: "Valeur imposée" })).toBeInTheDocument();
  });

  it("modifie la saisie manuelle et une règle d'axe (valeur par défaut, modifiable)", async () => {
    const api = installMockApi({
      ...routes(),
      "PATCH /charts-of-accounts/PCG/main-accounts/706100": ({ body }) => ({ body: { ...ACCOUNT, ...(body as object) } }),
      "PATCH /charts-of-accounts/PCG/main-accounts/706100/dimension-rules/Agence": ({ body }) => ({
        body: { ...RULES[0], ...(body as object) },
      }),
    });
    const user = userEvent.setup();
    renderApp("/gl/comptes-principaux/PCG/706100");
    await user.click(await screen.findByRole("button", { name: "Modifier" }));
    await user.click(screen.getByRole("checkbox", { name: "Saisie manuelle autorisée" }));
    await waitFor(() => expect(screen.getByRole("option", { name: "PAR — Paris" })).toBeInTheDocument());
    await user.selectOptions(screen.getByLabelText("Valeur par défaut Agence"), "PAR");
    await user.click(screen.getByRole("checkbox", { name: "Modifiable Agence" }));
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    await waitFor(() => expect(api.callsTo("PATCH", "/charts-of-accounts/PCG/main-accounts/706100")).toHaveLength(1));
    expect(api.callsTo("PATCH", "/charts-of-accounts/PCG/main-accounts/706100")[0]?.body).toEqual({
      name: "Honoraires",
      is_active: true,
      allow_manual_entry: false,
    });
    await waitFor(() => expect(api.callsTo("PATCH", "/charts-of-accounts/PCG/main-accounts/706100/dimension-rules/Agence")).toHaveLength(1));
    expect(api.callsTo("PATCH", "/charts-of-accounts/PCG/main-accounts/706100/dimension-rules/Agence")[0]?.body).toEqual({
      default_value: "PAR",
      is_editable: false,
    });
    expect(api.callsTo("PATCH", "/charts-of-accounts/PCG/main-accounts/706100/dimension-rules/LigneService")).toHaveLength(0);
    expect(await screen.findByRole("button", { name: "Modifier" })).toBeInTheDocument();
  });

  it("affiche dans la barre d'erreurs l'erreur renvoyée par l'API", async () => {
    installMockApi({
      ...routes(),
      "PATCH /charts-of-accounts/PCG/main-accounts/706100/dimension-rules/Agence": {
        status: 422,
        body: { errors: [{ code: "RG-13", message: "La valeur par défaut doit appartenir à la dimension.", field: "default_value" }] },
      },
    });
    const user = userEvent.setup();
    renderApp("/gl/comptes-principaux/PCG/706100");
    await user.click(await screen.findByRole("button", { name: "Modifier" }));
    await waitFor(() => expect(screen.getByRole("option", { name: "LYO — Lyon" })).toBeInTheDocument());
    await user.selectOptions(screen.getByLabelText("Valeur par défaut Agence"), "LYO");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));
    const bar = await screen.findByTestId("api-error-bar");
    expect(within(bar).getByText("RG-13")).toBeInTheDocument();
    expect(bar).toHaveTextContent("La valeur par défaut doit appartenir à la dimension.");
    // L'édition reste ouverte : l'utilisateur peut corriger.
    expect(screen.getByRole("button", { name: "Enregistrer" })).toBeInTheDocument();
  });
});
