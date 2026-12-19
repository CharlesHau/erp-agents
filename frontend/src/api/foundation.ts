// Appels du socle (devises, taux, entités). Types issus du client généré (schema.d.ts).
import type { components } from "./schema";
import { http, seg } from "./client";

type S = components["schemas"];
export type Currency = S["CurrencyOut"];
export type CurrencyCreate = S["CurrencyCreate"];
export type CurrencyPatch = S["CurrencyPatch"];
export type ExchangeRate = S["ExchangeRateOut"];
export type ExchangeRateCreate = S["ExchangeRateCreate"];
export type RateLookup = S["RateLookupOut"];
export type LegalEntity = S["LegalEntityOut"];
export type LegalEntityCreate = S["LegalEntityCreate"];
export type LegalEntityPatch = S["LegalEntityPatch"];
export type FiscalCalendar = S["FiscalCalendarOut"];
export type FiscalYear = S["FiscalYearOut"];
export type FiscalYearDetail = S["FiscalYearDetailOut"];
export type FiscalYearCreate = S["FiscalYearCreate"];
export type PeriodStatus = S["PeriodStatusOut"];
export type PostingCheck = S["PostingCheckOut"];

export const foundationApi = {
  health: () => http.get<{ status: string; database: string }>("/health"),

  listLegalEntities: (isActive?: boolean) => http.get<LegalEntity[]>("/legal-entities", { is_active: isActive }),
  getLegalEntity: (code: string) => http.get<LegalEntity>(`/legal-entities/${seg(code)}`),
  createLegalEntity: (body: LegalEntityCreate) => http.post<LegalEntity>("/legal-entities", body),
  patchLegalEntity: (code: string, body: LegalEntityPatch) =>
    http.patch<LegalEntity>(`/legal-entities/${seg(code)}`, body),

  listFiscalCalendars: () => http.get<FiscalCalendar[]>("/fiscal-calendars"),
  getFiscalCalendar: (code: string) => http.get<FiscalCalendar>(`/fiscal-calendars/${seg(code)}`),
  createFiscalCalendar: (body: S["FiscalCalendarCreate"]) => http.post<FiscalCalendar>("/fiscal-calendars", body),
  listFiscalYears: (code: string) => http.get<FiscalYear[]>(`/fiscal-calendars/${seg(code)}/years`),
  getFiscalYear: (code: string, name: string) =>
    http.get<FiscalYearDetail>(`/fiscal-calendars/${seg(code)}/years/${seg(name)}`),
  createFiscalYear: (code: string, body: FiscalYearCreate) =>
    http.post<FiscalYearDetail>(`/fiscal-calendars/${seg(code)}/years`, body),

  listPeriodStatuses: (entity: string) => http.get<PeriodStatus[]>(`/legal-entities/${seg(entity)}/period-statuses`),
  setPeriodStatus: (entity: string, calendar: string, year: string, number: number, status: string) =>
    http.patch<PeriodStatus>(
      `/legal-entities/${seg(entity)}/period-statuses/${seg(calendar)}/${seg(year)}/${number}`,
      { status },
    ),
  postingCheck: (entity: string, onDate: string) =>
    http.get<PostingCheck>(`/legal-entities/${seg(entity)}/posting-check`, { on_date: onDate }),

  listCurrencies: () => http.get<Currency[]>("/currencies"),
  getCurrency: (code: string) => http.get<Currency>(`/currencies/${seg(code)}`),
  createCurrency: (body: CurrencyCreate) => http.post<Currency>("/currencies", body),
  patchCurrency: (code: string, body: CurrencyPatch) => http.patch<Currency>(`/currencies/${seg(code)}`, body),

  listExchangeRates: (from?: string, to?: string) =>
    http.get<ExchangeRate[]>("/exchange-rates", { from_currency: from, to_currency: to }),
  createExchangeRate: (body: ExchangeRateCreate) => http.post<ExchangeRate>("/exchange-rates", body),
  lookupExchangeRate: (from: string, to: string, onDate: string, rateType: string) =>
    http.get<RateLookup>("/exchange-rates/lookup", {
      from_currency: from,
      to_currency: to,
      on_date: onDate,
      rate_type: rateType,
    }),
};
