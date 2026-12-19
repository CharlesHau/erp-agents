// API simulée : remplace `fetch` par une table de routes ; enregistre les appels reçus.
import { vi } from "vitest";

export interface MockRequest {
  method: string;
  path: string; // sans le préfixe /api ni la query
  query: URLSearchParams;
  body: unknown;
}
export interface MockResponse {
  status?: number;
  body?: unknown;
}
export type Handler = (req: MockRequest) => MockResponse | Promise<MockResponse>;

export interface MockApi {
  calls: MockRequest[];
  /** Appels correspondant à `METHODE /chemin`. */
  callsTo: (method: string, path: string) => MockRequest[];
  on: (method: string, path: string, handler: Handler | MockResponse) => void;
}

export function installMockApi(initial: Record<string, Handler | MockResponse> = {}): MockApi {
  const routes = new Map<string, Handler>();
  const calls: MockRequest[] = [];
  const on: MockApi["on"] = (method, path, handler) => {
    routes.set(`${method} ${path}`, typeof handler === "function" ? handler : () => handler);
  };
  for (const [key, h] of Object.entries(initial)) {
    const [method = "GET", path = ""] = key.split(" ");
    on(method, path, h);
  }
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(String(input), "http://localhost");
      const req: MockRequest = {
        method: (init?.method ?? "GET").toUpperCase(),
        path: url.pathname.replace(/^\/api/, ""),
        query: url.searchParams,
        body: typeof init?.body === "string" ? (JSON.parse(init.body) as unknown) : undefined,
      };
      calls.push(req);
      const handler = routes.get(`${req.method} ${req.path}`);
      const res = handler
        ? await handler(req)
        : { status: 404, body: { errors: [{ code: "REF-NOT-FOUND", message: `Route simulée absente : ${req.method} ${req.path}`, field: null }] } };
      const status = res.status ?? 200;
      return new Response(res.body === undefined ? null : JSON.stringify(res.body), {
        status,
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
  return {
    calls,
    callsTo: (method, path) => calls.filter((c) => c.method === method && c.path === path),
    on,
  };
}

export const ENTITIES = [
  { code: "FR01", name: "Cabinet France", country_code: "FR", accounting_currency: "EUR", is_active: true },
  { code: "BE01", name: "Cabinet Belgique", country_code: "BE", accounting_currency: "EUR", is_active: true },
];

export const CURRENCIES = [
  { code: "EUR", name: "Euro", decimals: 2 },
  { code: "USD", name: "Dollar américain", decimals: 2 },
  { code: "JPY", name: "Yen", decimals: 0 },
];

/** Routes communes : santé, entités actives (et lecture par code), devises. */
export function baseRoutes(): Record<string, Handler | MockResponse> {
  return {
    "GET /health": { body: { status: "ok", database: "ok" } },
    "GET /legal-entities": ({ query }) => ({
      body: query.get("is_active") === "true" ? ENTITIES.filter((e) => e.is_active) : ENTITIES,
    }),
    "GET /legal-entities/FR01": { body: ENTITIES[0] },
    "GET /legal-entities/BE01": { body: ENTITIES[1] },
    "GET /currencies": { body: CURRENCIES },
  };
}
