import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { baseRoutes, ENTITIES, installMockApi } from "../../test/mockApi";
import { renderApp } from "../../test/render";

const VALUE = (value: string, name: string, legal_entities: string[]) => ({
  dimension: "Agence",
  value,
  name,
  is_active: true,
  is_header: false,
  is_default: false,
  derived_value: null,
  attributes: {},
  legal_entities,
});
const DIMS = [{ code: "Agence", name: "Axe agence", display_order: 1, value_count: 2 }];

const routes = () => ({
  ...baseRoutes(),
  "GET /financial-dimensions": { body: DIMS },
  "GET /financial-dimensions/Agence/values": { body: [VALUE("PAR", "Paris", ["FR01"]), VALUE("BRU", "Bruxelles", [])] },
  "GET /financial-dimensions/Agence/values/PAR": { body: VALUE("PAR", "Paris", ["FR01"]) },
});

describe("dimensions financières (critère 4)", () => {
  it("liste les dimensions puis les valeurs de la dimension choisie", async () => {
    installMockApi(routes());
    const user = userEvent.setup();
    renderApp("/gl/dimensions");
    await user.click(await screen.findByText("Axe agence"));
    expect(await screen.findByText("Paris")).toBeInTheDocument();
    expect(screen.getByText("Bruxelles")).toBeInTheDocument();
    expect(screen.getByRole("gridcell", { name: "Toutes" })).toBeInTheDocument(); // aucune restriction d'entité
  });

  it("modifie les entités autorisées d'une valeur", async () => {
    const api = installMockApi({
      ...routes(),
      "PUT /financial-dimensions/Agence/values/PAR/legal-entities": ({ body }) => ({
        body: VALUE("PAR", "Paris", (body as { legal_entities: string[] }).legal_entities),
      }),
    });
    const user = userEvent.setup();
    renderApp("/gl/dimensions/Agence/valeurs/PAR");
    await user.click(await screen.findByRole("button", { name: "Modifier" }));
    const be = ENTITIES[1];
    await user.click(await screen.findByRole("checkbox", { name: `${be?.code} — ${be?.name}` }));
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(api.callsTo("PUT", "/financial-dimensions/Agence/values/PAR/legal-entities")).toHaveLength(1));
    expect(api.callsTo("PUT", "/financial-dimensions/Agence/values/PAR/legal-entities")[0]?.body).toEqual({
      legal_entities: ["FR01", "BE01"],
    });
    // Pas de PATCH : ni le nom, ni l'activation, ni les attributs n'ont changé.
    expect(api.callsTo("PATCH", "/financial-dimensions/Agence/values/PAR")).toHaveLength(0);
  });

  it("affiche l'erreur de l'API sur l'affectation des entités", async () => {
    installMockApi({
      ...routes(),
      "PUT /financial-dimensions/Agence/values/PAR/legal-entities": {
        status: 422,
        body: { errors: [{ code: "REF-INVALID", message: "Entité inconnue.", field: "legal_entities" }] },
      },
    });
    const user = userEvent.setup();
    renderApp("/gl/dimensions/Agence/valeurs/PAR");
    await user.click(await screen.findByRole("button", { name: "Modifier" }));
    await user.click(await screen.findByRole("checkbox", { name: /BE01/ }));
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));
    expect(await screen.findByTestId("api-error-bar")).toHaveTextContent("Entité inconnue.");
  });
});
