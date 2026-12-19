import { Navigate, Route, Routes } from "react-router-dom";
import { CurrencyDetailPage } from "./features/socle/CurrencyDetailPage";
import { CurrencyListPage } from "./features/socle/CurrencyListPage";
import { ExchangeRateCreatePage } from "./features/socle/ExchangeRateCreatePage";
import { ExchangeRateListPage } from "./features/socle/ExchangeRateListPage";
import { EntriesPage } from "./features/saisie/EntriesPage";
import { JournalListPage } from "./features/saisie/JournalListPage";
import { JournalPage } from "./features/saisie/JournalPage";
import { ScheduledReversalsPage } from "./features/saisie/ScheduledReversalsPage";
import { VoucherPage, VoucherSearchPage } from "./features/saisie/VoucherPages";
import { CalendarDetailPage } from "./features/socle/CalendarDetailPage";
import { CalendarListPage } from "./features/socle/CalendarListPage";
import { EntityDetailPage } from "./features/socle/EntityDetailPage";
import { EntityListPage } from "./features/socle/EntityListPage";
import { FiscalYearCreatePage, FiscalYearDetailPage } from "./features/socle/FiscalYearPages";
import { PeriodStatusPage } from "./features/socle/PeriodStatusPage";
import { AccountDetailPage } from "./features/parametrage/AccountDetailPage";
import { AccountListPage } from "./features/parametrage/AccountListPage";
import { ChartDetailPage, ChartListPage } from "./features/parametrage/ChartPages";
import { DimensionDetailPage, DimensionListPage, DimensionValuePage } from "./features/parametrage/DimensionPages";
import { JournalNameDetailPage, JournalNameListPage } from "./features/parametrage/JournalNamePages";
import { LedgerPage } from "./features/parametrage/LedgerPage";
import { NatureDetailPage, NatureListPage } from "./features/parametrage/NaturePages";
import { RuleMatrixPage } from "./features/parametrage/RuleMatrixPage";
import { SequenceDetailPage, SequenceListPage } from "./features/parametrage/SequencePages";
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
        <Route path="gl/journaux" element={<JournalListPage />} />
        <Route path="gl/journaux/:number" element={<JournalPage />} />
        <Route path="gl/pieces" element={<VoucherSearchPage />} />
        <Route path="gl/pieces/:voucher" element={<VoucherPage />} />
        <Route path="gl/ecritures" element={<EntriesPage />} />
        <Route path="gl/extournes" element={<ScheduledReversalsPage />} />
        <Route path="socle/entites" element={<EntityListPage />} />
        <Route path="socle/entites/nouveau" element={<EntityDetailPage create />} />
        <Route path="socle/entites/:code" element={<EntityDetailPage />} />
        <Route path="socle/calendriers" element={<CalendarListPage />} />
        <Route path="socle/calendriers/nouveau" element={<CalendarDetailPage create />} />
        <Route path="socle/calendriers/:code" element={<CalendarDetailPage />} />
        <Route path="socle/calendriers/:code/exercices/nouveau" element={<FiscalYearCreatePage />} />
        <Route path="socle/calendriers/:code/exercices/:name" element={<FiscalYearDetailPage />} />
        <Route path="socle/statuts-periodes" element={<PeriodStatusPage />} />
        <Route path="gl/plans-de-comptes" element={<ChartListPage />} />
        <Route path="gl/plans-de-comptes/nouveau" element={<ChartDetailPage create />} />
        <Route path="gl/plans-de-comptes/:code" element={<ChartDetailPage />} />
        <Route path="gl/comptes-principaux" element={<AccountListPage />} />
        <Route path="gl/comptes-principaux/:chart/nouveau" element={<AccountDetailPage create />} />
        <Route path="gl/comptes-principaux/:chart/:number" element={<AccountDetailPage />} />
        <Route path="gl/natures" element={<NatureListPage />} />
        <Route path="gl/natures/:code" element={<NatureDetailPage />} />
        <Route path="gl/dimensions" element={<DimensionListPage />} />
        <Route path="gl/dimensions/:dimension" element={<DimensionDetailPage />} />
        <Route path="gl/dimensions/:dimension/valeurs/nouveau" element={<DimensionValuePage create />} />
        <Route path="gl/dimensions/:dimension/valeurs/:value" element={<DimensionValuePage />} />
        <Route path="gl/regles-axes" element={<RuleMatrixPage />} />
        <Route path="gl/ledger" element={<LedgerPage />} />
        <Route path="gl/sequences" element={<SequenceListPage />} />
        <Route path="gl/sequences/nouveau" element={<SequenceDetailPage create />} />
        <Route path="gl/sequences/:code" element={<SequenceDetailPage />} />
        <Route path="gl/noms-journaux" element={<JournalNameListPage />} />
        <Route path="gl/noms-journaux/nouveau" element={<JournalNameDetailPage create />} />
        <Route path="gl/noms-journaux/:code" element={<JournalNameDetailPage />} />
        {ALL_ITEMS.filter((i) => i.todo).flatMap((i) => [
          <Route key={i.key} path={i.path.slice(1)} element={<ComingSoon task={i.todo!} />} />,
          <Route key={`${i.key}/*`} path={`${i.path.slice(1)}/*`} element={<ComingSoon task={i.todo!} />} />,
        ])}
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
