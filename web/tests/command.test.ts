import { describe, expect, it } from "vitest";
import { fold, lawMatches, parseArticleRef } from "../src/lib/command";

const LFT = { official_id: "LFT", title: "Ley Federal del Trabajo" };
const CFF = { official_id: "CFF", title: "Código Fiscal de la Federación" };
const CA = { official_id: "CA_LABOR_CODE", title: "California Labor Code" };

describe("command bar (Brand.md 12.2)", () => {
  it("folds accents, case and spaces", () => {
    expect(fold("  Código   FISCAL ")).toBe("codigo fiscal");
  });
  it("reads an article and the law named after it", () => {
    expect(parseArticleRef("art 47 LFT")).toEqual({ article: "47", law: "lft" });
    expect(parseArticleRef("artículo 47 de la Ley Federal del Trabajo")).toEqual({ article: "47", law: "ley federal del trabajo" });
    expect(parseArticleRef("art. 2o.-A LIVA")).toEqual({ article: "2A", law: "liva" });
    expect(parseArticleRef("art 50 bis LFT")).toEqual({ article: "50 BIS", law: "lft" });
  });
  it("ignores text that is not an article reference", () => {
    expect(parseArticleRef("despido injustificado")).toBeNull();
    expect(parseArticleRef("art 47")).toBeNull();
  });
  it("matches a law by its code or by part of its title", () => {
    expect(lawMatches(LFT, "lft")).toBe(true);
    expect(lawMatches(LFT, "trabajo")).toBe(true);
    expect(lawMatches(CFF, "codigo fiscal")).toBe(true);
    expect(lawMatches(CA, "ca labor code")).toBe(true);
    expect(lawMatches(LFT, "fiscal")).toBe(false);
    expect(lawMatches(LFT, "a")).toBe(false);
  });
});
