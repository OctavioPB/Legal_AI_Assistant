import { describe, expect, it } from "vitest";
import type { Receipt, ReceiptUnit } from "../src/lib/api";
import { receiptText, unitStatus } from "../src/lib/receipt";
import es from "../src/i18n/messages/es-MX.json";

const U = (over: Partial<ReceiptUnit>): ReceiptUnit => ({
  cite_id: "MX-FED-LFT-ART47-v2026.11", citation_string: "Ley Federal del Trabajo, art. 47", version_label: "2026.11",
  valid_from: null, valid_to: null, current: true, change: null, successor: null, successor_citation: null, changed_on: null, ...over,
});

// the catalog's own strings, with {placeholders} filled (plural forms are not needed here)
const t = (key: string, values: Record<string, string | number> = {}) =>
  (key.split(".").reduce<unknown>((o, p) => (o as Record<string, unknown>)?.[p], es.receipt) as string ?? key).replace(/\{(\w+)\}/g, (_, k) => String(values[k] ?? ""));

describe("verification receipt (ADR-081)", () => {
  it("says what happened to each cited unit, in the strongest form", () => {
    expect(unitStatus(U({})).key).toBe("current");
    expect(unitStatus(U({ valid_from: "2026-11-13" }))).toEqual({ key: "currentSince", values: { version: "2026.11", date: "2026-11-13" } });
    expect(unitStatus(U({ current: false, change: "amended", successor_citation: "LFT, art. 47 (2027)" }))).toEqual({ key: "amended", values: { to: "LFT, art. 47 (2027)" } });
    expect(unitStatus(U({ current: false, change: "derogated" })).key).toBe("derogated");
    expect(unitStatus(U({ current: false, citation_string: null })).key).toBe("removed");
    expect(unitStatus(U({ current: false })).key).toBe("notCurrent");
  });

  it("copies as text with what code does NOT verify, every time", () => {
    const r: Receipt = {
      request_id: "r", status: "answered", answered_at: "a", checked_at: "b", model_id: "gemma4", attempts: 1, regenerations: 0,
      retrieved: 5, grounded: true, refusal_reason: null, citations: 2, citations_resolved: 2, sentences: 4,
      quotes: [{ text: "son causas de rescisión", cite_ids: ["x"], verified: true }], quotes_verified: 1,
      units: [U({}), U({ cite_id: "y", current: false, change: "derogated" })], not_verified: ["faithfulness", "applicability", "completeness"],
    };
    const out = receiptText(r, t, (iso) => iso);
    expect(out).toContain("2 de 2 citas existen en el corpus");
    expect(out).toContain("1 de 1 citas textuales");
    expect(out).toContain("Ley Federal del Trabajo, art. 47: derogado después de la respuesta");
    expect(out).toContain("Que cada paráfrasis diga lo mismo que su fuente.");
    expect(out.split("\n").at(-1)).toBe(es.receipt.review);
  });
});
