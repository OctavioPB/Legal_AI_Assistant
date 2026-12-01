"use client";

import { useFormatter, useTranslations } from "next-intl";
import { createContext, useContext, useId, useState } from "react";
import type React from "react";
import { getReceipt, type Receipt } from "@/lib/api";
import { receiptText, unitStatus } from "@/lib/receipt";

/** The conversation whose answers are on screen: a receipt is read under that conversation (ADR-081). */
export const ConversationIdContext = createContext<string | null>(null);

function localZone(): string | undefined {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone;
  } catch {
    return undefined;
  }
}

/** Brand.md 11.3: "Cómo se verificó esta respuesta", a disclosure under the answer. Loaded when
 *  opened; what was checked when it answered, what code re-checks now, the status today of every
 *  cited source, and what code does not verify. Never a score. */
export function ReceiptPanel({ requestId, label }: { requestId: string; label?: React.ReactNode }) {
  const convId = useContext(ConversationIdContext);
  const t = useTranslations("receipt");
  const format = useFormatter();
  const panelId = useId();
  const [open, setOpen] = useState(false);
  const [rec, setRec] = useState<Receipt | null>(null);
  const [failed, setFailed] = useState(false);
  const [copied, setCopied] = useState(false);
  if (!convId) return null;
  const when = (iso: string) =>
    format.dateTime(new Date(iso), { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: localZone() });
  const toggle = () => {
    const next = !open;
    setOpen(next);
    if (next && !rec) {
      setFailed(false);
      getReceipt(convId, requestId)
        .then(setRec)
        .catch(() => setFailed(true));
    }
  };
  const copy = async () => {
    if (!rec) return;
    try {
      await navigator.clipboard.writeText(receiptText(rec, (k, v) => t(k, v), when));
      setCopied(true);
      window.setTimeout(() => setCopied(false), 4000);
    } catch {
      setCopied(false);
    }
  };
  return (
    <div className="receipt no-print">
      {/* Brand.md 12.4: with a label, the toggle IS the verification strip ("✓ N de N citas comprobadas · ¿Por qué confiar?") */}
      <button type="button" className={label ? "trust-toggle" : "button button-quiet"} aria-expanded={open} aria-controls={panelId} onClick={toggle}>
        {label ?? (open ? t("close") : t("open"))}
      </button>
      {open && (
        <section id={panelId} className="receipt-panel" aria-label={t("title")}>
          {failed ? (
            <p role="alert">{t("error")}</p>
          ) : !rec ? (
            <p className="small muted" role="status">
              {t("loading")}
            </p>
          ) : (
            <>
              <h3>{t("atAnswer", { date: when(rec.answered_at) })}</h3>
              <ul>
                {rec.status === "refused" ? (
                  <li>{t("refused")}</li>
                ) : (
                  <>
                    {rec.model_id && <li>{t("model", { model: rec.model_id })}</li>}
                    <li>{t("attempts", { attempts: rec.attempts, retrieved: rec.retrieved })}</li>
                    {rec.grounded && <li>{t("validated")}</li>}
                  </>
                )}
              </ul>
              <h3>{t("now", { date: when(rec.checked_at) })}</h3>
              <ul>
                <li data-ok={rec.citations_resolved === rec.citations}>
                  <span aria-hidden="true">{rec.citations_resolved === rec.citations ? "✓ " : "⚠ "}</span>
                  {t("citations", { ok: rec.citations_resolved, total: rec.citations })}
                </li>
                <li data-ok={rec.quotes_verified === rec.quotes.length}>
                  {rec.quotes.length === 0 ? (
                    t("noQuotes")
                  ) : (
                    <>
                      <span aria-hidden="true">{rec.quotes_verified === rec.quotes.length ? "✓ " : "⚠ "}</span>
                      {t("quotes", { ok: rec.quotes_verified, total: rec.quotes.length })}
                    </>
                  )}
                </li>
              </ul>
              {rec.units.length > 0 && (
                <>
                  <h3>{t("today")}</h3>
                  <ul>
                    {rec.units.map((u) => {
                      const s = unitStatus(u);
                      return (
                        <li key={u.cite_id} className={u.current ? undefined : "reform-notice"}>
                          {!u.current && <span aria-hidden="true">⚠ </span>}
                          <strong>{u.citation_string ?? u.cite_id}</strong>: {t(`unit.${s.key}`, s.values)}
                        </li>
                      );
                    })}
                  </ul>
                </>
              )}
              <h3>{t("notVerified")}</h3>
              <ul>
                {rec.not_verified.map((k) => (
                  <li key={k}>{t(`check.${k}`)}</li>
                ))}
              </ul>
              <p className="small">{t("review")}</p>
              <p className="answer-actions">
                <button type="button" className="button button-quiet" onClick={() => void copy()}>
                  {t("copy")}
                </button>
                <span className="small muted" role="status">
                  {copied ? t("copied") : ""}
                </span>
              </p>
            </>
          )}
        </section>
      )}
    </div>
  );
}

/** Brand.md 8.5 / ADR-081: the receipt printed at the end of a dossier ("Exportar PDF"), the same
 *  text as "Copiar constancia". `rec === null`: it could not be loaded when printing, and says so. */
export function ReceiptPrint({ rec }: { rec: Receipt | null }) {
  const t = useTranslations("receipt");
  const format = useFormatter();
  if (rec === null) {
    return (
      <section className="print-only receipt-print">
        <p>{t("printMissing")}</p>
      </section>
    );
  }
  const when = (iso: string) =>
    format.dateTime(new Date(iso), { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: localZone() });
  const [title, ...rest] = receiptText(rec, (k, v) => t(k, v), when).split("\n");
  return (
    <section className="print-only receipt-print" aria-label={title}>
      <h3>{title}</h3>
      {rest.filter((l) => l.trim()).map((l, i) => (
        <p key={i}>{l}</p>
      ))}
    </section>
  );
}
