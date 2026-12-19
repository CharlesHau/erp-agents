import { describe, expect, it } from "vitest";
import { compareCells, formatCell, formatDate, formatDecimal } from "./format";

const N = "\u202f";

describe("format", () => {
  it("montants : séparateur français, 2 décimales, arrondi half-up, sans flottant", () => {
    expect(formatDecimal("1234567.5", 2)).toBe(`1${N}234${N}567,50`);
    expect(formatDecimal("0.005", 2)).toBe("0,01");
    expect(formatDecimal("2.675", 2)).toBe("2,68");
    expect(formatDecimal("-1234.567", 2)).toBe(`-1${N}234,57`);
    expect(formatDecimal("12345678901234567890.12", 2)).toBe(`12${N}345${N}678${N}901${N}234${N}567${N}890,12`);
    expect(formatDecimal("1000", 0)).toBe(`1${N}000`);
  });
  it("dates JJ/MM/AAAA", () => {
    expect(formatDate("2026-08-15")).toBe("15/08/2026");
    expect(formatCell("2026-12-31", "date")).toBe("31/12/2026");
  });
  it("booléens et taux à 10 décimales", () => {
    expect(formatCell(true, "boolean")).toBe("Oui");
    expect(formatCell("0.9350000000", "rate")).toBe("0,9350000000");
  });
  it("tri de montants sans flottant", () => {
    expect(compareCells("9.5", "10.25", "amount")).toBeLessThan(0);
    expect(compareCells("-1", "-2", "amount")).toBeGreaterThan(0);
  });
});
