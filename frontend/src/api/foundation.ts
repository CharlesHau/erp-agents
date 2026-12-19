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

export const foundationApi = {
  health: () => http.get<{ status: string; database: string }>("/health"),

  listLegalEntities: (isActive?: boolean) => http.get<LegalEntity[]>("/legal-entities", { is_active: isActive }),
  getLegalEntity: (code: string) => http.get<LegalEntity>(`/legal-entities/${seg(code)}`),

  listCurrencies: () => http.get<Currency[]>("/currencies"),
  getCurrency: (code: string) => http.get<Currency>(`/currencies/${seg(code)}`),
  createCurrency: (body: CurrencyCreate) => http.post<Currency>("/currencies", body),
  patchCurrency: (code: string, body: CurrencyPatch) => http.patch<Currency>(`/currencies/${seg(code)}`, body),

  listExchangeRates: (from: string, to: string) =>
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
