// Mise en forme d'affichage uniquement (aucune règle de gestion). Les montants restent des chaînes
// décimales : jamais de conversion en nombre flottant.

export type CellValue = string | number | boolean | null | undefined;
export type ColumnType = "text" | "code" | "amount" | "rate" | "integer" | "date" | "boolean";

const NARROW_NBSP = "\u202f"; // séparateur de milliers français
const DECIMAL_RE = /^([+-]?)(\d+)(?:\.(\d+))?$/;

/** Formate une chaîne décimale ("1234.5") en "1 234,50" (arrondi half-up, sans flottant). */
export function formatDecimal(value: string | number, decimals: number): string {
  const raw = typeof value === "number" ? (Number.isInteger(value) ? String(value) : value.toFixed(10)) : value.trim();
  const m = DECIMAL_RE.exec(raw);
  if (!m) return raw;
  const [, sign, intPart = "0", fracPart = ""] = m;
  const frac = fracPart.padEnd(decimals + 1, "0");
  let scaled = BigInt(intPart + frac.slice(0, decimals));
  if (frac.charAt(decimals) >= "5" && frac.length > decimals) scaled += 1n;
  const digits = scaled.toString().padStart(decimals + 1, "0");
  const intDigits = digits.slice(0, digits.length - decimals);
  const fracDigits = digits.slice(digits.length - decimals);
  const grouped = intDigits.replace(/\B(?=(\d{3})+(?!\d))/g, NARROW_NBSP);
  const negative = sign === "-" && scaled !== 0n;
  return `${negative ? "-" : ""}${grouped}${decimals > 0 ? "," + fracDigits : ""}`;
}

/** "2026-08-15" -> "15/08/2026" (manipulation de chaîne : pas de fuseau horaire). */
export function formatDate(value: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(value);
  return m ? `${m[3]}/${m[2]}/${m[1]}` : value;
}

/** "15/08/2026" -> "2026-08-15" ; chaîne vide si invalide. */
export function parseFrenchDate(value: string): string {
  const m = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(value.trim());
  return m ? `${m[3]}-${m[2]}-${m[1]}` : "";
}

export interface FormatOptions {
  decimals?: number;
}

export function formatCell(value: CellValue, type: ColumnType = "text", opts: FormatOptions = {}): string {
  if (value === null || value === undefined || value === "") return "";
  switch (type) {
    case "amount":
      return formatDecimal(typeof value === "boolean" ? String(value) : value, opts.decimals ?? 2);
    case "rate":
      return formatDecimal(typeof value === "boolean" ? String(value) : value, opts.decimals ?? 10);
    case "integer":
      return formatDecimal(typeof value === "boolean" ? String(value) : value, 0);
    case "date":
      return formatDate(String(value));
    case "boolean":
      return value ? "Oui" : "Non";
    default:
      return String(value);
  }
}

export function isRightAligned(type: ColumnType | undefined): boolean {
  return type === "amount" || type === "rate" || type === "integer";
}

/** Comparaison de deux valeurs d'une colonne typée (montants comparés sans flottant). */
export function compareCells(a: CellValue, b: CellValue, type: ColumnType = "text"): number {
  const aEmpty = a === null || a === undefined || a === "";
  const bEmpty = b === null || b === undefined || b === "";
  if (aEmpty || bEmpty) return aEmpty === bEmpty ? 0 : aEmpty ? -1 : 1;
  if (type === "amount" || type === "rate" || type === "integer") {
    const pa = scaled(String(a));
    const pb = scaled(String(b));
    if (pa && pb) {
      const scale = Math.max(pa.scale, pb.scale);
      const x = pa.value * 10n ** BigInt(scale - pa.scale);
      const y = pb.value * 10n ** BigInt(scale - pb.scale);
      return x < y ? -1 : x > y ? 1 : 0;
    }
  }
  if (type === "boolean") return Number(Boolean(a)) - Number(Boolean(b));
  return String(a).localeCompare(String(b), "fr", { numeric: true });
}

function scaled(s: string): { value: bigint; scale: number } | null {
  const m = DECIMAL_RE.exec(s.trim());
  if (!m) return null;
  const [, sign, intPart = "0", frac = ""] = m;
  const v = BigInt(intPart + frac);
  return { value: sign === "-" ? -v : v, scale: frac.length };
}
