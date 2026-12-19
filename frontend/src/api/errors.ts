// Format d'erreur de l'API (ADR-001) : {"errors": [{"code", "message", "field", "line_number"?, "voucher_group"?}]}.
// Les erreurs de schéma natives de FastAPI ({"detail": [...]}) et les erreurs réseau sont ramenées
// au même format pour un affichage unique.

export interface ApiErrorItem {
  code: string;
  message: string;
  field?: string | null;
  /** Ligne du brouillon concernée (facultatif, erreurs de validation et de modification de ligne). */
  line_number?: number | null;
  /** Groupe de pièce concerné (facultatif). */
  voucher_group?: string | null;
}

export class ApiError extends Error {
  readonly status: number;
  readonly errors: ApiErrorItem[];

  constructor(status: number, errors: ApiErrorItem[]) {
    super(errors.map((e) => `${e.code} : ${e.message}`).join(" ; ") || `Erreur ${status}`);
    this.name = "ApiError";
    this.status = status;
    this.errors = errors;
  }
}

function isRecord(v: unknown): v is Record<string, unknown> {
  return typeof v === "object" && v !== null;
}

export function networkError(): ApiError {
  return new ApiError(0, [
    {
      code: "NETWORK",
      message: "Impossible de joindre l'API. Vérifiez qu'elle est démarrée, puis actualisez.",
    },
  ]);
}

/** Construit une ApiError à partir d'une réponse HTTP en échec et de son corps (éventuellement absent). */
export function parseErrorBody(status: number, body: unknown): ApiError {
  if (isRecord(body) && Array.isArray(body.errors)) {
    const items = body.errors.filter(isRecord).map((e) => ({
      code: typeof e.code === "string" ? e.code : `HTTP-${status}`,
      message: typeof e.message === "string" ? e.message : "Erreur sans message.",
      field: typeof e.field === "string" ? e.field : null,
      ...(typeof e.line_number === "number" ? { line_number: e.line_number } : {}),
      ...(typeof e.voucher_group === "string" ? { voucher_group: e.voucher_group } : {}),
    }));
    if (items.length > 0) return new ApiError(status, items);
  }
  if (isRecord(body) && Array.isArray(body.detail)) {
    const items = body.detail.filter(isRecord).map((d) => {
      const loc = Array.isArray(d.loc) ? d.loc.filter((p) => p !== "body" && p !== "query") : [];
      const last = loc[loc.length - 1];
      return {
        code: "VALIDATION",
        message: typeof d.msg === "string" ? d.msg : "Valeur invalide.",
        field: typeof last === "string" ? last : null,
      };
    });
    if (items.length > 0) return new ApiError(status, items);
  }
  if (isRecord(body) && typeof body.detail === "string") {
    return new ApiError(status, [{ code: `HTTP-${status}`, message: body.detail }]);
  }
  return new ApiError(status, [
    { code: `HTTP-${status}`, message: `Réponse inattendue du serveur (HTTP ${status}).` },
  ]);
}

/** Convertit n'importe quelle erreur capturée en liste d'erreurs affichables. */
export function toApiErrors(error: unknown): ApiErrorItem[] {
  if (error instanceof ApiError) return error.errors;
  if (error instanceof Error) return [{ code: "ERREUR", message: error.message }];
  return [];
}

/** Message de l'erreur rattachée à un champ (pour surligner le champ concerné). */
export function fieldErrorMessage(error: unknown, field: string): string | undefined {
  const items = toApiErrors(error).filter((e) => e.field === field);
  return items.length > 0 ? items.map((e) => e.message).join(" ") : undefined;
}
