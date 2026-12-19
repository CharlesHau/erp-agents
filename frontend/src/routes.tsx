import { Navigate, Route, Routes } from "react-router-dom";
import { CurrencyDetailPage } from "./features/socle/CurrencyDetailPage";
import { CurrencyListPage } from "./features/socle/CurrencyListPage";
import { ExchangeRateCreatePage } from "./features/socle/ExchangeRateCreatePage";
import { ExchangeRateListPage } from "./features/socle/ExchangeRateListPage";
import { ComingSoon } from "./pages/ComingSoon";
import { Home } from "./pages/Home";
import { NotFound } from "./pages/NotFound";
import { ALL_ITEMS } from "./shell/navConfig";
import { AppShell } from "./shell/AppShell";

/**
 * Tableau des routes. Les entrées de navigation sans écran (`todo`) mènent à « À venir » ; pour livrer
 * un écran, retirer `todo` dans navConfig.ts et ajouter ses routes ci-dessous.
 */
export function AppRoutes() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<Home />} />
        <Route path="socle" element={<Navigate to="/socle/devises" replace />} />
        <Route path="socle/devises" element={<CurrencyListPage />} />
        <Route path="socle/devises/nouveau" element={<CurrencyDetailPage create />} />
        <Route path="socle/devises/:code" element={<CurrencyDetailPage />} />
        <Route path="socle/taux-de-change" element={<ExchangeRateListPage />} />
        <Route path="socle/taux-de-change/nouveau" element={<ExchangeRateCreatePage />} />
        {ALL_ITEMS.filter((i) => i.todo).flatMap((i) => [
          <Route key={i.key} path={i.path.slice(1)} element={<ComingSoon task={i.todo!} />} />,
          <Route key={`${i.key}/*`} path={`${i.path.slice(1)}/*`} element={<ComingSoon task={i.todo!} />} />,
        ])}
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
