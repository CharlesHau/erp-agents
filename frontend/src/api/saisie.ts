// Appels de la saisie comptable (journaux, pièces, écritures, extournes) et des référentiels de saisie
// (comptes, dimensions, règles d'axes). Types issus du client généré (schema.d.ts).
import type { components } from "./schema";
import { http, request, seg } from "./client";

type S = components["schemas"];
export type Journal = S["JournalOut"];
export type JournalDetail = S["JournalDetailOut"];
export type JournalLine = S["JournalLineOut"];
export type JournalLineIn = S["JournalLineIn"];
export type JournalLinePatch = S["JournalLinePatch"];
export type JournalSummary = S["JournalSummaryOut"];
export type JournalName = S["JournalNameOut"];
export type Posting = S["PostingOut"];
export type Voucher = S["VoucherOut"];
export type ReverseIn = S["ReverseIn"];
export type ScheduledReversal = S["ScheduledReversalOut"];
export type ScheduledRun = S["ScheduledRunOut"];
export type MainAccount = S["MainAccountOut"];
export type FinancialDimension = S["FinancialDimensionOut"];
export type DimensionValue = S["DimensionValueOut"];
export type DimensionRule = S["DimensionRuleOut"];
export type Ledger = S["LedgerOut"];
export type CombinationValue = S["CombinationValueOut"];

const ent = (entity: string) => `/legal-entities/${seg(entity)}`;

export interface EntryFilters {
  from_date?: string;
  to_date?: string;
  journal_name?: string;
  transaction_type?: string;
  account?: string;
}

export const saisieApi = {
  // Référentiels de saisie
  getLedger: (entity: string) => http.get<Ledger>(`${ent(entity)}/ledger`),
  listAccounts: (chart: string) => http.get<MainAccount[]>(`/charts-of-accounts/${seg(chart)}/main-accounts`, { is_active: true }),
  listAccountRules: (chart: string, account: string) =>
    http.get<DimensionRule[]>(`/charts-of-accounts/${seg(chart)}/main-accounts/${seg(account)}/dimension-rules`),
  listDimensions: () => http.get<FinancialDimension[]>("/financial-dimensions"),
  listDimensionValues: (dimension: string, entity: string) =>
    http.get<DimensionValue[]>(`/financial-dimensions/${seg(dimension)}/values`, { is_active: true, legal_entity: entity }),
  listJournalNames: (entity: string) => http.get<JournalName[]>(`${ent(entity)}/journal-names`, { is_active: true }),

  // Journaux
  listJournals: (entity: string, status?: string, journalName?: string) =>
    http.get<Journal[]>(`${ent(entity)}/journals`, { status, journal_name: journalName }),
  getJournal: (entity: string, number: string) => http.get<JournalDetail>(`${ent(entity)}/journals/${seg(number)}`),
  createJournal: (entity: string, body: { journal_name: string; description?: string | null }) =>
    http.post<Journal>(`${ent(entity)}/journals`, body),
  deleteJournal: (entity: string, number: string) => http.delete<void>(`${ent(entity)}/journals/${seg(number)}`),
  addLine: (entity: string, number: string, body: JournalLineIn) =>
    http.post<JournalLine>(`${ent(entity)}/journals/${seg(number)}/lines`, body),
  patchLine: (entity: string, number: string, line: number, body: JournalLinePatch) =>
    http.patch<JournalLine>(`${ent(entity)}/journals/${seg(number)}/lines/${line}`, body),
  deleteLine: (entity: string, number: string, line: number) =>
    http.delete<void>(`${ent(entity)}/journals/${seg(number)}/lines/${line}`),
  post: (entity: string, number: string, dryRun: boolean) =>
    request<Posting>("POST", `${ent(entity)}/journals/${seg(number)}/post`, { query: { dry_run: dryRun } }),

  // Pièces et écritures
  getVoucher: (entity: string, voucher: string) => http.get<Voucher>(`${ent(entity)}/vouchers/${seg(voucher)}`),
  reverse: (entity: string, voucher: string, body: ReverseIn) =>
    http.post<Voucher>(`${ent(entity)}/vouchers/${seg(voucher)}/reverse`, body),
  listEntries: (entity: string, f: EntryFilters) =>
    http.get<Voucher[]>(`${ent(entity)}/general-journal-entries`, { ...f }),

  // Extournes planifiées
  listScheduled: (entity: string, upTo: string) =>
    http.get<ScheduledReversal[]>(`${ent(entity)}/scheduled-reversals`, { up_to: upTo }),
  runScheduled: (entity: string, upTo: string, dryRun: boolean) =>
    request<ScheduledRun>("POST", `${ent(entity)}/scheduled-reversals/run`, { query: { dry_run: dryRun }, body: { up_to: upTo } }),
};
