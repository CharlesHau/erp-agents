import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { baseRoutes, installMockApi } from "../../test/mockApi";
import { renderApp } from "../../test/render";

const RATES = [
  { from_currency: "EUR", to_currency: "USD", rate_type: "DEFAULT", valid_from: "2026-07-01", rate: "1.0850000000" },
  { from_currency: "EUR", to_currency: "USD", rate_type: "AVERAGE", valid_from: "2026-08-01", rate: "1.0900000000" },
];

describe("taux de change (critère 5)", () => {
  it("liste filtrée par paire et par type, dates JJ/MM/AAAA et taux à 10 décimales", async () => {
    const api = installMockApi({ ...baseRoutes(), "GET /exchange-rates": { body: RATES } });
    const user = userEvent.setup();
    renderApp("/socle/taux-de-change?from=EUR&to=USD");
    expect(await screen.findByText("01/07/2026")).toBeInTheDocument();
    expect(screen.getByText("01/08/2026")).toBeInTheDocument();
    expect(screen.getByText("1,0850000000")).toBeInTheDocument();
    const call = api.callsTo("GET", "/exchange-rates")[0];
    expect(call?.query.get("from_currency")).toBe("EUR");
    expect(call?.query.get("to_currency")).toBe("USD");

    await user.selectOptions(screen.getByLabelText("Type de taux"), "AVERAGE");
    await waitFor(() => expect(screen.queryByText("01/07/2026")).toBeNull());
    expect(screen.getByText("01/08/2026")).toBeInTheDocument();
  });

  it("liste tous les taux sans filtre (critère 5)", async () => {
    const api = installMockApi({ ...baseRoutes(), "GET /exchange-rates": { body: RATES } });
    renderApp("/socle/taux-de-change");
    expect(await screen.findByText("01/07/2026")).toBeInTheDocument();
    expect(screen.getByText("01/08/2026")).toBeInTheDocument();
    const call = api.callsTo("GET", "/exchange-rates")[0];
    expect(call?.query.has("from_currency")).toBe(false);
    expect(call?.query.has("to_currency")).toBe(false);
  });

  it("crée un taux", async () => {
    const api = installMockApi({
      ...baseRoutes(),
      "GET /exchange-rates": { body: RATES },
      "POST /exchange-rates": { status: 201, body: RATES[0] },
    });
    const user = userEvent.setup();
    renderApp("/socle/taux-de-change/nouveau");
    await waitFor(() => expect(screen.getAllByRole("option", { name: "USD — Dollar américain" }).length).toBeGreaterThan(0));
    await user.selectOptions(screen.getByLabelText("Devise de"), "EUR");
    await user.selectOptions(screen.getByLabelText("Devise vers"), "USD");
    await user.type(screen.getByLabelText(/^Valide à partir du/), "2026-07-01");
    await user.type(screen.getByLabelText(/^Taux/), "1.0850");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(api.callsTo("POST", "/exchange-rates")).toHaveLength(1));
    expect(api.callsTo("POST", "/exchange-rates")[0]?.body).toEqual({
      from_currency: "EUR",
      to_currency: "USD",
      rate_type: "DEFAULT",
      valid_from: "2026-07-01",
      rate: "1.0850",
    });
    expect(await screen.findByText("01/07/2026")).toBeInTheDocument();
  });

  it("recherche le taux applicable à une date", async () => {
    const api = installMockApi({
      ...baseRoutes(),
      "GET /exchange-rates": { body: RATES },
      "GET /exchange-rates/lookup": {
        body: { from_currency: "EUR", to_currency: "USD", rate_type: "DEFAULT", on_date: "2026-08-15", rate: "1.0850000000" },
      },
    });
    const user = userEvent.setup();
    renderApp("/socle/taux-de-change?from=EUR&to=USD");
    await screen.findByText("01/07/2026");
    await user.type(screen.getByLabelText("Recherche : date"), "2026-08-15");
    await user.click(screen.getByRole("button", { name: "Rechercher le taux" }));
    const result = await screen.findByTestId("lookup-result");
    expect(result).toHaveTextContent("1 EUR = 1,0850000000 USD au 15/08/2026");
    const q = api.callsTo("GET", "/exchange-rates/lookup")[0]?.query;
    expect(q?.get("from_currency")).toBe("EUR");
    expect(q?.get("on_date")).toBe("2026-08-15");
    expect(q?.get("rate_type")).toBe("DEFAULT");
  });

  it("affiche l'erreur de l'API quand aucun taux n'existe à cette date", async () => {
    installMockApi({
      ...baseRoutes(),
      "GET /exchange-rates": { body: RATES },
      "GET /exchange-rates/lookup": {
        status: 404,
        body: { errors: [{ code: "REF-NOT-FOUND", message: "Aucun taux EUR/USD applicable au 2020-01-01.", field: null }] },
      },
    });
    const user = userEvent.setup();
    renderApp("/socle/taux-de-change?from=EUR&to=USD");
    await screen.findByText("01/07/2026");
    await user.type(screen.getByLabelText("Recherche : date"), "2020-01-01");
    await user.click(screen.getByRole("button", { name: "Rechercher le taux" }));
    const bar = await screen.findByTestId("api-error-bar");
    expect(within(bar).getByText("REF-NOT-FOUND")).toBeInTheDocument();
    expect(bar).toHaveTextContent("Aucun taux EUR/USD applicable au 2020-01-01.");
    expect(screen.queryByTestId("lookup-result")).toBeNull();
  });
});
