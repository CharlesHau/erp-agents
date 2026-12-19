import { render, screen } from "@testing-library/react";
import { FluentProvider, webLightTheme } from "@fluentui/react-components";
import { describe, expect, it } from "vitest";
import { ApiError, networkError, parseErrorBody } from "../api/errors";
import { ApiErrorBar } from "./ApiErrorBar";

const wrap = (ui: React.ReactNode) => render(<FluentProvider theme={webLightTheme}>{ui}</FluentProvider>);

describe("ApiErrorBar", () => {
  it("affiche plusieurs erreurs d'un coup, avec code, message et champ", () => {
    const error = new ApiError(422, [
      { code: "RG-03", message: "Pièce déséquilibrée.", field: null },
      { code: "RG-11", message: "Axe obligatoire manquant.", field: "dimensions" },
      { code: "REF-INVALID", message: "Devise mal formée.", field: "currency" },
    ]);
    wrap(<ApiErrorBar error={error} fieldLabels={{ currency: "Devise" }} />);
    const bar = screen.getByTestId("api-error-bar");
    expect(bar).toHaveTextContent("3 erreurs");
    expect(screen.getAllByRole("listitem")).toHaveLength(3);
    expect(bar).toHaveTextContent("RG-03");
    expect(bar).toHaveTextContent("Pièce déséquilibrée.");
    expect(bar).toHaveTextContent("RG-11");
    expect(bar).toHaveTextContent("(champ : dimensions)");
    expect(bar).toHaveTextContent("(champ : Devise)");
  });

  it("n'affiche rien sans erreur", () => {
    wrap(<ApiErrorBar error={null} />);
    expect(screen.queryByTestId("api-error-bar")).toBeNull();
  });

  it("affiche une erreur réseau", () => {
    wrap(<ApiErrorBar error={networkError()} />);
    expect(screen.getByTestId("api-error-bar")).toHaveTextContent("NETWORK");
  });
});

describe("parseErrorBody", () => {
  it("reprend le format ADR-001", () => {
    const e = parseErrorBody(409, { errors: [{ code: "REF-DUPLICATE", message: "Existe déjà.", field: "code" }] });
    expect(e.status).toBe(409);
    expect(e.errors).toEqual([{ code: "REF-DUPLICATE", message: "Existe déjà.", field: "code" }]);
  });
  it("ramène le format natif FastAPI au même format", () => {
    const e = parseErrorBody(422, { detail: [{ loc: ["body", "valid_from"], msg: "Field required", type: "missing" }] });
    expect(e.errors).toEqual([{ code: "VALIDATION", message: "Field required", field: "valid_from" }]);
  });
  it("gère une réponse sans corps JSON (mandataire en 502)", () => {
    expect(parseErrorBody(502, undefined).errors[0]?.code).toBe("HTTP-502");
  });
});
