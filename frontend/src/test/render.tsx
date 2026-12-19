import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { AppProviders, createQueryClient } from "../App";
import { AppRoutes } from "../routes";

/** Rend toute l'application (cadre + routes) à l'adresse donnée, avec un cache de requêtes neuf. */
export function renderApp(path = "/") {
  return render(
    <AppAt path={path} />,
  );
}

function AppAt({ path }: { path: string }) {
  return (
    <AppProviders client={createQueryClient()}>
      <MemoryRouter initialEntries={[path]}>
        <AppRoutes />
      </MemoryRouter>
    </AppProviders>
  );
}
