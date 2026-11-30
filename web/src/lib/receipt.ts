import type { Receipt, ReceiptUnit } from "./api";

/** The status line of one cited unit today (ADR-081), as a catalog key and its values. */
export function unitStatus(u: ReceiptUnit): { key: string; values: Record<string, string> } {
  if (u.change === "removed" || u.citation_string === null) return { key: "removed", values: {} };
  if (u.change === "derogated") return { key: "derogated", values: {} };
  if (u.change === "amended") return { key: "amended", values: { to: u.successor_citation ?? u.successor ?? "" } };
  if (!u.current) return { key: "notCurrent", values: {} };
  if (u.valid_from) return { key: "currentSince", values: { version: u.version_label ?? "", date: u.valid_from } };
  return { key: "current", values: { version: u.version_label ?? "" } };
}

/** "Copiar constancia": the receipt as plain text, every line already translated by `t`. */
export function receiptText(r: Receipt, t: (key: string, values?: Record<string, string | number>) => string, when: (iso: string) => string): string {
  const lines = [t("title"), "", t("atAnswer", { date: when(r.answered_at) })];
  if (r.status === "refused") {
    lines.push(`- ${t("refused")}`);
  } else {
    if (r.model_id) lines.push(`- ${t("model", { model: r.model_id })}`);
    lines.push(`- ${t("attempts", { attempts: r.attempts, retrieved: r.retrieved })}`);
    if (r.grounded) lines.push(`- ${t("validated")}`);
  }
  lines.push("", t("now", { date: when(r.checked_at) }));
  lines.push(`- ${t("citations", { ok: r.citations_resolved, total: r.citations })}`);
  lines.push(`- ${r.quotes.length ? t("quotes", { ok: r.quotes_verified, total: r.quotes.length }) : t("noQuotes")}`);
  if (r.units.length) {
    lines.push("", t("today"));
    for (const u of r.units) {
      const s = unitStatus(u);
      lines.push(`- ${u.citation_string ?? u.cite_id}: ${t(`unit.${s.key}`, s.values)}`);
    }
  }
  lines.push("", t("notVerified"));
  for (const k of r.not_verified) lines.push(`- ${t(`check.${k}`)}`);
  lines.push(t("review"));
  return lines.join("\n");
}
