import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { baseRoutes, installMockApi } from "../../test/mockApi";
import { renderApp } from "../../test/render";
import { NAV_MODULES } from "../../shell/navConfig";

const status = (legal_entity: string, number: number, st: string) => ({
  legal_entity,
  calendar: "CAL",
  year: "2026",
  period_number: number,
  period_name: `Période ${number}`,
  period_type: "OPERATIONS",
  start_date: "2026-01-01",
  end_date: "2026-01-31",
  status: st,
});

describe("statuts des périodes (critère 3)", () => {
  it("change le statut d'une période de l'entité courante, puis recharge les statuts d'une autre entité", async () => {
    const api = installMockApi({
      ...baseRoutes(),
      "GET /legal-entities/FR01/period-statuses": { body: [status("FR01", 1, "OPEN"), status("FR01", 2, "OPEN")] },
      "GET /legal-entities/BE01/period-statuses": { body: [status("BE01", 1, "CLOSED"), status("BE01", 2, "ON_HOLD")] },
      "PATCH /legal-entities/FR01/period-statuses/CAL/2026/2": ({ body }) => ({ body: status("FR01", 2, (body as { status: string }).status) }),
    });
    const user = userEvent.setup();
    renderApp("/socle/statuts-periodes");
    const cell = await screen.findByLabelText("Statut 2026 période 2");
    expect(cell).toHaveValue("OPEN");
    await user.selectOptions(cell, "CLOSED");
    await waitFor(() => expect(api.callsTo("PATCH", "/legal-entities/FR01/period-statuses/CAL/2026/2")).toHaveLength(1));
    expect(api.callsTo("PATCH", "/legal-entities/FR01/period-statuses/CAL/2026/2")[0]?.body).toEqual({ status: "CLOSED" });

    // Changement d'entité dans la barre supérieure : les statuts affichés sont ceux de BE01.
    await user.click(screen.getByRole("combobox", { name: /entité/i }));
    await user.click(await screen.findByRole("option", { name: /BE01/ }));
    await waitFor(() => expect(screen.getByLabelText("Statut 2026 période 1")).toHaveValue("CLOSED"));
    expect(screen.getByLabelText("Statut 2026 période 2")).toHaveValue("ON_HOLD");
    expect(api.callsTo("GET", "/legal-entities/BE01/period-statuses")).toHaveLength(1);
  });

  it("contrôle la comptabilisation à une date et affiche le refus de l'API", async () => {
    const api = installMockApi({
      ...baseRoutes(),
      "GET /legal-entities/FR01/period-statuses": { body: [status("FR01", 1, "OPEN")] },
      "GET /legal-entities/FR01/posting-check": ({ query }) =>
        query.get("on_date") === "2026-01-15"
          ? { body: { legal_entity: "FR01", on_date: "2026-01-15", calendar: "CAL", year: "2026", period_number: 1, period_name: "Période 1", status: "OPEN" } }
          : { status: 422, body: { errors: [{ code: "RG-03", message: "La période est clôturée.", field: null }] } },
    });
    const user = userEvent.setup();
    renderApp("/socle/statuts-periodes");
    await screen.findByLabelText("Statut 2026 période 1");
    await user.type(screen.getByLabelText("Contrôle : date"), "2026-01-15");
    await user.click(screen.getByRole("button", { name: "Contrôler" }));
    expect(await screen.findByTestId("posting-result")).toHaveTextContent("15/01/2026");
    await user.clear(screen.getByLabelText("Contrôle : date"));
    await user.type(screen.getByLabelText("Contrôle : date"), "2026-03-01");
    await user.click(screen.getByRole("button", { name: "Contrôler" }));
    expect(await screen.findByTestId("api-error-bar")).toHaveTextContent("La période est clôturée.");
    expect(api.callsTo("GET", "/legal-entities/FR01/posting-check")).toHaveLength(2);
  });
});

describe("navigation (critère 1)", () => {
  it("plus aucune entrée « À venir » dans Socle et Paramétrage", () => {
    const delivered = NAV_MODULES.filter((m) => m.key === "socle" || m.key === "gl-param");
    expect(delivered).toHaveLength(2);
    for (const m of delivered) for (const i of m.items) expect(i.todo, i.label).toBeUndefined();
  });
});
