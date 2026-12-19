// Appels du grand livre (paramétrage). Types issus du client généré (schema.d.ts).
import type { components } from "./schema";
import { http, seg } from "./client";

type S = components["schemas"];
export type Chart = S["ChartOfAccountsOut"];
export type MainAccount = S["MainAccountOut"];
export type MainAccountCreate = S["MainAccountCreate"];
export type MainAccountPatch = S["MainAccountPatch"];
export type NatureTree = S["ReportingNatureTreeOut"];
export type NatureDetail = S["ReportingNatureDetailOut"];
export type Ledger = S["LedgerOut"];
export type Dimension = S["FinancialDimensionOut"];
export type DimensionValue = S["DimensionValueOut"];
export type DimensionValueCreate = S["DimensionValueCreate"];
export type DimensionValuePatch = S["DimensionValuePatch"];
export type DimensionRule = S["DimensionRuleOut"];
export type DimensionRulePatch = S["DimensionRulePatch"];
export type NumberSequence = S["NumberSequenceOut"];
export type NumberSequenceCreate = S["NumberSequenceCreate"];
export type NumberSequencePatch = S["NumberSequencePatch"];
export type JournalName = S["JournalNameOut"];
export type JournalNameCreate = S["JournalNameCreate"];
export type JournalNamePatch = S["JournalNamePatch"];

export interface AccountFilters {
  account_class?: string;
  account_type?: string;
  reporting_nature?: string;
  is_active?: boolean;
}

const chartPath = (chart: string) => `/charts-of-accounts/${seg(chart)}`;
const entityPath = (entity: string) => `/legal-entities/${seg(entity)}`;

export const ledgerApi = {
  listCharts: () => http.get<Chart[]>("/charts-of-accounts"),
  getChart: (code: string) => http.get<Chart>(chartPath(code)),
  createChart: (body: S["ChartOfAccountsCreate"]) => http.post<Chart>("/charts-of-accounts", body),

  listAccounts: (chart: string, filters: AccountFilters = {}) =>
    http.get<MainAccount[]>(`${chartPath(chart)}/main-accounts`, { ...filters }),
  getAccount: (chart: string, number: string) => http.get<MainAccount>(`${chartPath(chart)}/main-accounts/${seg(number)}`),
  createAccount: (chart: string, body: MainAccountCreate) =>
    http.post<MainAccount>(`${chartPath(chart)}/main-accounts`, body),
  patchAccount: (chart: string, number: string, body: MainAccountPatch) =>
    http.patch<MainAccount>(`${chartPath(chart)}/main-accounts/${seg(number)}`, body),

  listNatures: () => http.get<NatureTree[]>("/reporting-natures"),
  getNature: (code: string, chart?: string) => http.get<NatureDetail>(`/reporting-natures/${seg(code)}`, { chart }),

  getLedger: (entity: string) => http.get<Ledger>(`${entityPath(entity)}/ledger`),
  putLedger: (entity: string, body: S["LedgerPut"]) => http.put<Ledger>(`${entityPath(entity)}/ledger`, body),
  patchLedger: (entity: string, journalSequence: string | null) =>
    http.patch<Ledger>(`${entityPath(entity)}/ledger`, { journal_sequence: journalSequence }),

  listDimensions: () => http.get<Dimension[]>("/financial-dimensions"),
  listValues: (dimension: string, isActive?: boolean) =>
    http.get<DimensionValue[]>(`/financial-dimensions/${seg(dimension)}/values`, { is_active: isActive }),
  getValue: (dimension: string, value: string) =>
    http.get<DimensionValue>(`/financial-dimensions/${seg(dimension)}/values/${seg(value)}`),
  createValue: (dimension: string, body: DimensionValueCreate) =>
    http.post<DimensionValue>(`/financial-dimensions/${seg(dimension)}/values`, body),
  patchValue: (dimension: string, value: string, body: DimensionValuePatch) =>
    http.patch<DimensionValue>(`/financial-dimensions/${seg(dimension)}/values/${seg(value)}`, body),
  putValueEntities: (dimension: string, value: string, legalEntities: string[]) =>
    http.put<DimensionValue>(`/financial-dimensions/${seg(dimension)}/values/${seg(value)}/legal-entities`, {
      legal_entities: legalEntities,
    }),

  listAccountRules: (chart: string, number: string) =>
    http.get<DimensionRule[]>(`${chartPath(chart)}/main-accounts/${seg(number)}/dimension-rules`),
  patchAccountRule: (chart: string, number: string, dimension: string, body: DimensionRulePatch) =>
    http.patch<DimensionRule>(
      `${chartPath(chart)}/main-accounts/${seg(number)}/dimension-rules/${seg(dimension)}`,
      body,
    ),
  listChartRules: (chart: string) => http.get<DimensionRule[]>(`${chartPath(chart)}/dimension-rules`),

  listSequences: (entity: string) => http.get<NumberSequence[]>(`${entityPath(entity)}/number-sequences`),
  getSequence: (entity: string, code: string) =>
    http.get<NumberSequence>(`${entityPath(entity)}/number-sequences/${seg(code)}`),
  createSequence: (entity: string, body: NumberSequenceCreate) =>
    http.post<NumberSequence>(`${entityPath(entity)}/number-sequences`, body),
  patchSequence: (entity: string, code: string, body: NumberSequencePatch) =>
    http.patch<NumberSequence>(`${entityPath(entity)}/number-sequences/${seg(code)}`, body),

  listJournalNames: (entity: string) => http.get<JournalName[]>(`${entityPath(entity)}/journal-names`),
  getJournalName: (entity: string, code: string) =>
    http.get<JournalName>(`${entityPath(entity)}/journal-names/${seg(code)}`),
  createJournalName: (entity: string, body: JournalNameCreate) =>
    http.post<JournalName>(`${entityPath(entity)}/journal-names`, body),
  patchJournalName: (entity: string, code: string, body: JournalNamePatch) =>
    http.patch<JournalName>(`${entityPath(entity)}/journal-names/${seg(code)}`, body),
};
