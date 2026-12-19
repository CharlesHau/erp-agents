import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { baseRoutes, CURRENCIES, installMockApi } from "../../test/mockApi";
import { renderApp } from "../../test/render";

describe("devises (critère 4)", () => {
  it("liste les devises et ouvre le détail au clic", async () => {
    const api = installMockApi({ ...baseRoutes(), "GET /currencies/USD": { body: CURRENCIES[1] } });
    const user = userEvent.setup();
    renderApp("/socle/devises");
    expect(await screen.findByText("Dollar américain")).toBeInTheDocument();
    expect(screen.getByText("3 lignes")).toBeInTheDocument();
    await user.click(screen.getByText("Dollar américain"));
    expect(await screen.findByRole("heading", { name: "USD — Dollar américain" })).toBeInTheDocument();
    expect(api.callsTo("GET", "/currencies/USD")).toHaveLength(1);
    // Mode lecture : pas de champ de saisie.
    expect(within(screen.getByRole("main")).queryByRole("textbox")).toBeNull();
  });

  it("filtre rapidement la liste", async () => {
    installMockApi(baseRoutes());
    const user = userEvent.setup();
    renderApp("/socle/devises");
    await screen.findByText("Yen");
    await user.type(screen.getByLabelText("Filtre rapide"), "yen");
    await waitFor(() => expect(screen.queryByText("Euro")).toBeNull());
    expect(screen.getByText("Yen")).toBeInTheDocument();
  });

  it("modifie le libellé (le reste est en lecture seule)", async () => {
    const api = installMockApi({
      ...baseRoutes(),
      "GET /currencies/EUR": { body: CURRENCIES[0] },
      "PATCH /currencies/EUR": ({ body }) => ({ body: { ...CURRENCIES[0], ...(body as object) } }),
    });
    const user = userEvent.setup();
    renderApp("/socle/devises/EUR");
    await user.click(await screen.findByRole("button", { name: "Modifier" }));
    // Seul le libellé est éditable.
    const boxes = within(screen.getByRole("main")).getAllByRole("textbox");
    expect(boxes).toHaveLength(1);
    await user.clear(boxes[0] as HTMLElement);
    await user.type(boxes[0] as HTMLElement, "Euro (zone euro)");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(api.callsTo("PATCH", "/currencies/EUR")).toHaveLength(1));
    expect(api.callsTo("PATCH", "/currencies/EUR")[0]?.body).toEqual({ name: "Euro (zone euro)" });
    expect(await screen.findByRole("heading", { name: "EUR — Euro (zone euro)" })).toBeInTheDocument();
    expect(await screen.findByText("Devise EUR enregistrée.")).toBeInTheDocument();
  });

  it("crée une devise puis ouvre son détail", async () => {
    const created = { code: "CHF", name: "Franc suisse", decimals: 2 };
    const api = installMockApi({ ...baseRoutes(), "POST /currencies": { status: 201, body: created } });
    const user = userEvent.setup();
    renderApp("/socle/devises/nouveau");
    await user.type(await screen.findByLabelText(/^Code/), "chf");
    await user.type(screen.getByLabelText(/^Libellé/), "Franc suisse");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(api.callsTo("POST", "/currencies")).toHaveLength(1));
    expect(api.callsTo("POST", "/currencies")[0]?.body).toEqual({ code: "chf", name: "Franc suisse", decimals: 2 });
    expect(await screen.findByText("Devise CHF créée.")).toBeInTheDocument();
  });

  it("affiche REF-DUPLICATE de l'API en cas de doublon, et surligne le champ", async () => {
    installMockApi({
      ...baseRoutes(),
      "POST /currencies": {
        status: 409,
        body: { errors: [{ code: "REF-DUPLICATE", message: "La devise EUR existe déjà.", field: "code" }] },
      },
    });
    const user = userEvent.setup();
    renderApp("/socle/devises/nouveau");
    await user.type(await screen.findByLabelText(/^Code/), "EUR");
    await user.type(screen.getByLabelText(/^Libellé/), "Euro bis");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));
    const bar = await screen.findByTestId("api-error-bar");
    expect(within(bar).getByText("REF-DUPLICATE")).toBeInTheDocument();
    expect(bar).toHaveTextContent("La devise EUR existe déjà.");
    // Champ concerné mis en évidence.
    expect(screen.getByLabelText(/^Code/)).toHaveAttribute("aria-invalid", "true");
  });
});
