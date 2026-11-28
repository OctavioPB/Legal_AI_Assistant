"use client";

import { useLocale, useTranslations } from "next-intl";
import { useEffect, useId, useRef, useState } from "react";
import { ApiError, compareJurisdictions, listLaws, type CompareCell, type CompareResult } from "@/lib/api";
import { label, type Jurisdiction } from "@/lib/jurisdiction";
import { useCatalogs } from "@/lib/useWorkbench";
import { AnswerView } from "../AnswerView";
import { RefusalCard } from "../RefusalCard";
import { SourceViewer } from "../SourceViewer";
import { ErrorNote } from "../workbench/Parts";

// The server's bound (settings.compare_max_jurisdictions, ADR-057); the server enforces it, this only
// keeps the form honest about it.
const MAX = 4;
const COUNTRIES = ["MX", "US"] as const;
type RowState = "waiting" | "retrieving" | "generating" | CompareCell["status"];
const ICON: Record<RowState, string> = {
  waiting: "…",
  retrieving: "…",
  generating: "…",
  answered: "✓",
  refused: "⌕",
  not_run: "○",
  error: "○",
};
const REASONS = ["budget_time", "budget_steps", "rate_limited", "llm_unavailable", "model_unavailable"] as const;

/** ADR-057, Brand.md 9.11: one question, one separately verified answer per chosen jurisdiction. */
export function CompararView() {
  const t = useTranslations("compare");
  const locale = useLocale();
  const { catalogs, failed } = useCatalogs();
  const [withLaws, setWithLaws] = useState<Set<number> | null>(null);
  const [query, setQuery] = useState("");
  const [persona, setPersona] = useState("general");
  const [chosen, setChosen] = useState<number[]>([]);
  const [rows, setRows] = useState<RowState[] | null>(null);
  const [startedAt, setStartedAt] = useState(0);
  const [result, setResult] = useState<CompareResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [viewing, setViewing] = useState<string | null>(null);
  const ids = { query: useId(), persona: useId(), count: useId() };
  const resultRef = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    listLaws()
      .then((laws) => setWithLaws(new Set(laws.map((l) => l.jurisdiction_id))))
      .catch(() => setWithLaws(new Set()));
  }, []);
  useEffect(() => {
    if (result) resultRef.current?.focus();
  }, [result]);

  if (failed) return <p className="form-status" role="alert">{t("loadError")}</p>;
  if (!catalogs || !withLaws) return <p className="muted">{t("loading")}</p>;

  const options = (country: string): Jurisdiction[] =>
    catalogs.rows.filter((j) => j.country === country && withLaws.has(j.id));
  const name = (id: number) => {
    const j = catalogs.rows.find((r) => r.id === id);
    return j ? label(j, locale) : String(id);
  };
  const n = chosen.length;
  const countOk = n >= 2 && n <= MAX;
  const busy = rows !== null && result === null && error === null;

  const toggle = (id: number) => setChosen((c) => (c.includes(id) ? c.filter((x) => x !== id) : [...c, id]));

  async function run() {
    const order = [...chosen];
    setResult(null);
    setError(null);
    setRows(order.map(() => "waiting"));
    setStartedAt(Date.now());
    try {
      const res = await compareJurisdictions(
        { query: query.trim(), jurisdiction_ids: order, persona, language: locale === "en-US" ? "en" : "es" },
        (p) =>
          setRows((r) => {
            if (!r) return r;
            const next = [...r];
            if (p.kind === "start") next[p.index] = "retrieving";
            else if (p.kind === "stage") next[p.index] = p.stage === "generating" ? "generating" : "retrieving";
            else next[p.index] = p.cell.status;
            return next;
          }),
      );
      setResult(res);
    } catch (e) {
      setError(e instanceof ApiError ? e.code : "generic");
    }
  }

  return (
    <div className="tool-page">
      <header className="tool-head">
        <h1>{t("title")}</h1>
        <p className="muted">{t("intro")}</p>
      </header>
      <form
        className="welcome compare-form"
        onSubmit={(e) => {
          e.preventDefault();
          if (countOk && query.trim() && !busy) void run();
        }}
      >
        <div className="field">
          <label htmlFor={ids.query}>{t("question")}</label>
          <textarea id={ids.query} value={query} maxLength={4000} rows={3} onChange={(e) => setQuery(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor={ids.persona}>{t("persona")}</label>
          <select id={ids.persona} value={persona} onChange={(e) => setPersona(e.target.value)}>
            {catalogs.personas.map((p) => (
              <option key={p.code} value={p.code}>
                {locale === "en-US" ? p.label_en : p.label_es}
              </option>
            ))}
          </select>
        </div>
        <p className="small muted">{t("onlyLoaded")}</p>
        {COUNTRIES.filter((c) => options(c).length > 0).map((c) => (
          <fieldset key={c} className="compare-group" aria-describedby={ids.count}>
            <legend>{t(`country.${c}`)}</legend>
            {options(c).map((j) => (
              <label key={j.id} className="check">
                <input type="checkbox" checked={chosen.includes(j.id)} onChange={() => toggle(j.id)} disabled={busy} />
                {label(j, locale)}
              </label>
            ))}
          </fieldset>
        ))}
        <p id={ids.count} className="small" role="status">
          {t("count", { n, max: MAX })}
          {n > 0 && n < 2 ? ` · ${t("tooFew")}` : ""}
          {n > MAX ? ` · ${t("tooMany", { max: MAX })}` : ""}
        </p>
        <p className="small muted">{t("notice")}</p>
        <button type="submit" className="button" disabled={!countOk || !query.trim() || busy}>
          {t("submit")}
        </button>
      </form>

      {rows && !result && (
        <Progress rows={rows} names={chosen.map(name)} startedAt={startedAt} running={busy} />
      )}
      {error && <ErrorNote code={error} />}

      {result && (
        <section aria-labelledby="compare-result">
          <h2 id="compare-result" ref={resultRef} tabIndex={-1}>
            {t("resultTitle")}
          </h2>
          <p className="compare-summary">{summary(result.cells, t)}</p>
          <div className="compare-columns">
            {result.cells.map((cell) => (
              <section key={cell.jurisdiction_id} className="compare-column" aria-labelledby={`cmp-${cell.jurisdiction_id}`}>
                <h3 id={`cmp-${cell.jurisdiction_id}`}>{cell.label}</h3>
                <Cell cell={cell} onOpen={setViewing} />
              </section>
            ))}
          </div>
          <p className="small muted">{t("footer")}</p>
        </section>
      )}
      <SourceViewer citeId={viewing} onClose={() => setViewing(null)} />
    </div>
  );
}

function summary(cells: CompareCell[], t: (k: string, v?: Record<string, string>) => string): string {
  const of = (s: CompareCell["status"][]) => cells.filter((c) => s.includes(c.status)).map((c) => c.label);
  const parts: string[] = [];
  const fedOnly = cells.filter((c) => c.status === "answered" && c.only_federal_scope).map((c) => c.label);
  const yes = cells.filter((c) => c.status === "answered" && !c.only_federal_scope).map((c) => c.label);
  const no = of(["refused"]);
  const skipped = of(["not_run", "error"]);
  if (yes.length) parts.push(t("supported", { list: yes.join(", ") }));
  if (fedOnly.length) parts.push(t("federalOnly", { list: fedOnly.join(", ") }));
  if (no.length) parts.push(t("unsupported", { list: no.join(", ") }));
  if (skipped.length) parts.push(t("notRun", { list: skipped.join(", ") }));
  return parts.join(" · ");
}

function Cell({ cell, onOpen }: { cell: CompareCell; onOpen: (id: string) => void }) {
  const t = useTranslations("compare");
  if (cell.status === "answered" && cell.result?.answer) {
    return (
      <>
        {cell.only_federal_scope && (
          <p className="reform-notice small" role="note">
            <span aria-hidden="true">⚠ </span>
            {t("federalOnlyNote")}
          </p>
        )}
        <AnswerView text={cell.result.answer} citations={cell.result.citations} onOpen={onOpen} />
      </>
    );
  }
  if (cell.status === "refused") return <RefusalCard reason={cell.result?.refusal_reason ?? null} />;
  const known = (REASONS as readonly string[]).includes(cell.reason ?? "") ? cell.reason : "other";
  return (
    <p className="reform-notice small" role="note">
      <span aria-hidden="true">○ </span>
      {t(`reason.${known}`)}
    </p>
  );
}

function Progress({ rows, names, startedAt, running }: { rows: RowState[]; names: string[]; startedAt: number; running: boolean }) {
  const t = useTranslations("compare");
  const tw = useTranslations("workbench");
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    if (!running) return;
    const id = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, [running]);
  const secs = Math.max(0, Math.floor((now - startedAt) / 1000));
  const clock = `${Math.floor(secs / 60)}:${String(secs % 60).padStart(2, "0")}`;
  const current = rows.findIndex((r) => r === "retrieving" || r === "generating");
  return (
    <section className="running" aria-label={t("progress")}>
      <p role="status">{current >= 0 ? t("working", { name: names[current], stage: t(`status.${rows[current]}`) }) : ""}</p>
      <ol className="compare-progress">
        {rows.map((r, i) => (
          <li key={i}>
            <span aria-hidden="true">{ICON[r]} </span>
            {names[i]}: {t(`status.${r}`)}
          </li>
        ))}
      </ol>
      <p className="small muted" aria-hidden="true">
        {tw("elapsed", { clock })}
      </p>
    </section>
  );
}
