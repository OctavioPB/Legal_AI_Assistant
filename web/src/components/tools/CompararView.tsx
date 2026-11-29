"use client";

import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useId, useRef, useState } from "react";
import {
  ApiError,
  cancelCompareRun,
  deleteCompareRun,
  getCompareRun,
  isActive,
  listCompareRuns,
  listLaws,
  startCompare,
  type CompareCell,
  type CompareRun,
  type PendingCell,
} from "@/lib/api";
import { label, type Jurisdiction } from "@/lib/jurisdiction";
import { useCatalogs } from "@/lib/useWorkbench";
import { AnswerView } from "../AnswerView";
import { RefusalCard } from "../RefusalCard";
import { SourceViewer } from "../SourceViewer";
import { ErrorNote } from "../workbench/Parts";

// The server's bound (settings.compare_max_jurisdictions, ADR-057); the server enforces it, this only
// keeps the form honest about it.
const MAX = 4;
const POLL_MS = 2000;
const COUNTRIES = ["MX", "US"] as const;
type RowState = "queued" | "waiting" | "retrieving" | "generating" | CompareCell["status"];
const ICON: Record<RowState, string> = {
  queued: "…",
  waiting: "…",
  retrieving: "…",
  generating: "…",
  answered: "✓",
  refused: "⌕",
  not_run: "○",
  error: "○",
};
const REASONS = [
  "budget_time",
  "budget_steps",
  "rate_limited",
  "llm_unavailable",
  "model_unavailable",
  "cancelled",
  "interrupted",
] as const;

const isDone = (c: CompareCell | PendingCell): c is CompareCell => c.status !== "pending";

function readRun(): string | null {
  const r = new URLSearchParams(window.location.search).get("run");
  return r && /^[0-9a-f-]{36}$/.test(r) ? r : null;
}

function writeRun(id: string | null) {
  const next = id ? `${window.location.pathname}?run=${id}` : window.location.pathname;
  if (next !== `${window.location.pathname}${window.location.search}`) window.history.replaceState(null, "", next);
}

/** ADR-057 + ADR-061, Brand.md 9.11: one question, one separately verified answer per chosen
 * jurisdiction, run in the background. The page polls the run, so a reload or a closed tab loses
 * nothing; a cell appears only once the validator accepted or refused it. */
export function CompararView() {
  const t = useTranslations("compare");
  const locale = useLocale();
  const { catalogs, failed } = useCatalogs();
  const [withLaws, setWithLaws] = useState<Set<number> | null>(null);
  const [query, setQuery] = useState("");
  const [persona, setPersona] = useState("general");
  const [chosen, setChosen] = useState<number[]>([]);
  const [run, setRun] = useState<CompareRun | null>(null);
  const [runs, setRuns] = useState<CompareRun[]>([]);
  const [cancelling, setCancelling] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [viewing, setViewing] = useState<string | null>(null);
  const ids = { query: useId(), persona: useId(), count: useId() };
  const resultRef = useRef<HTMLHeadingElement>(null);
  const wasActive = useRef(false);

  const refreshList = useCallback(() => {
    listCompareRuns()
      .then(setRuns)
      .catch(() => undefined);
  }, []);

  const open = useCallback((id: string) => {
    setError(null);
    setCancelling(false);
    getCompareRun(id)
      .then((r) => {
        setRun(r);
        writeRun(r.id);
      })
      .catch(() => {
        setRun(null);
        writeRun(null);
      });
  }, []);

  useEffect(() => {
    listLaws()
      .then((laws) => setWithLaws(new Set(laws.map((l) => l.jurisdiction_id))))
      .catch(() => setWithLaws(new Set()));
    refreshList();
    const id = readRun();
    if (id) open(id);
  }, [open, refreshList]);

  // Poll the run while it is queued or running; when it ends, refresh the list and move focus to it.
  const active = run !== null && isActive(run);
  const runId = run?.id;
  useEffect(() => {
    if (!active || !runId) return;
    wasActive.current = true;
    const timer = window.setInterval(() => {
      getCompareRun(runId)
        .then(setRun)
        .catch(() => undefined);
    }, POLL_MS);
    return () => window.clearInterval(timer);
  }, [active, runId]);
  useEffect(() => {
    if (run && !active && wasActive.current) {
      wasActive.current = false;
      setCancelling(false);
      refreshList();
      resultRef.current?.focus();
    }
  }, [run, active, refreshList]);

  if (failed) return <p className="form-status" role="alert">{t("loadError")}</p>;
  if (!catalogs || !withLaws) return <p className="muted">{t("loading")}</p>;

  const options = (country: string): Jurisdiction[] =>
    catalogs.rows.filter((j) => j.country === country && withLaws.has(j.id));
  const n = chosen.length;
  const countOk = n >= 2 && n <= MAX;

  const toggle = (id: number) => setChosen((c) => (c.includes(id) ? c.filter((x) => x !== id) : [...c, id]));

  async function submit() {
    setError(null);
    setCancelling(false);
    try {
      const r = await startCompare({
        query: query.trim(),
        jurisdiction_ids: [...chosen],
        persona,
        language: locale === "en-US" ? "en" : "es",
      });
      setRun(r);
      writeRun(r.id);
      refreshList();
    } catch (e) {
      setError(e instanceof ApiError ? e.code : "generic");
    }
  }

  async function cancel() {
    if (!run) return;
    setCancelling(true);
    await cancelCompareRun(run.id).catch(() => setCancelling(false));
  }

  async function remove(id: string) {
    await deleteCompareRun(id).catch(() => undefined);
    if (run?.id === id) {
      setRun(null);
      writeRun(null);
    }
    refreshList();
  }

  const finished = run ? run.cells.filter(isDone) : [];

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
          if (countOk && query.trim() && !active) void submit();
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
                <input type="checkbox" checked={chosen.includes(j.id)} onChange={() => toggle(j.id)} disabled={active} />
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
        <button type="submit" className="button" disabled={!countOk || !query.trim() || active}>
          {t("submit")}
        </button>
      </form>

      {error && <ErrorNote code={error} />}

      {run && active && (
        <section className="running" aria-label={t("progress")}>
          <p className="small">{t("asked", { q: run.query })}</p>
          <Progress run={run} />
          <p className="small muted">{cancelling ? t("cancelling") : t("background")}</p>
          <button type="button" className="button button-quiet" onClick={() => void cancel()} disabled={cancelling}>
            {t("cancel")}
          </button>
        </section>
      )}

      {run && !active && (
        <section aria-labelledby="compare-result">
          <h2 id="compare-result" ref={resultRef} tabIndex={-1}>
            {t("resultTitle")}
          </h2>
          <p className="small">{t("asked", { q: run.query })}</p>
          {run.status !== "done" && (
            <p className="reform-notice small" role="note">
              <span aria-hidden="true">○ </span>
              {t(`end.${run.status === "cancelled" || run.status === "interrupted" ? run.status : "failed"}`)}
            </p>
          )}
          <p className="compare-summary">{summary(run, t)}</p>
          <div className="compare-columns">
            {run.cells.map((cell) => (
              <section key={cell.jurisdiction_id} className="compare-column" aria-labelledby={`cmp-${cell.jurisdiction_id}`}>
                <h3 id={`cmp-${cell.jurisdiction_id}`}>{cell.label}</h3>
                <Cell cell={isDone(cell) ? cell : unfinished(cell)} onOpen={setViewing} />
              </section>
            ))}
          </div>
          <p className="small muted">{t("footer")}</p>
        </section>
      )}

      {run && active && finished.length > 0 && (
        <div className="compare-columns">
          {finished.map((cell) => (
            <section key={cell.jurisdiction_id} className="compare-column" aria-labelledby={`cmp-${cell.jurisdiction_id}`}>
              <h3 id={`cmp-${cell.jurisdiction_id}`}>{cell.label}</h3>
              <Cell cell={cell} onOpen={setViewing} />
            </section>
          ))}
        </div>
      )}

      <Recent runs={runs} current={run?.id ?? null} onOpen={open} onDelete={(id) => void remove(id)} />
      <SourceViewer citeId={viewing} onClose={() => setViewing(null)} />
    </div>
  );
}

/** A cell still pending in a run that ended (cancelled before it, or lost in a restart). */
function unfinished(cell: PendingCell): CompareCell {
  return { ...cell, status: "not_run", result: null, reason: "interrupted", only_federal_scope: false };
}

function summary(run: CompareRun, t: (k: string, v?: Record<string, string>) => string): string {
  const cells = run.cells.map((c) => (isDone(c) ? c : unfinished(c)));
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

function rowsOf(run: CompareRun): RowState[] {
  return run.cells.map((c, i) => {
    if (isDone(c)) return c.status;
    if (run.status === "queued") return "queued";
    if (run.progress.index === i) return run.progress.stage === "generating" ? "generating" : "retrieving";
    return "waiting";
  });
}

function Progress({ run }: { run: CompareRun }) {
  const t = useTranslations("compare");
  const tw = useTranslations("workbench");
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, []);
  const rows = rowsOf(run);
  const names = run.cells.map((c) => c.label);
  const secs = Math.max(0, Math.floor((now - Date.parse(run.created_at)) / 1000));
  const clock = `${Math.floor(secs / 60)}:${String(secs % 60).padStart(2, "0")}`;
  const current = rows.findIndex((r) => r === "retrieving" || r === "generating");
  return (
    <>
      <p role="status">
        {run.status === "queued"
          ? t("queuedNote")
          : current >= 0
            ? t("working", { name: names[current], stage: t(`status.${rows[current]}`) })
            : ""}
      </p>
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
    </>
  );
}

function Recent({
  runs,
  current,
  onOpen,
  onDelete,
}: {
  runs: CompareRun[];
  current: string | null;
  onOpen: (id: string) => void;
  onDelete: (id: string) => void;
}) {
  const t = useTranslations("compare");
  const locale = useLocale();
  const [confirm, setConfirm] = useState<string | null>(null);
  const when = (iso: string) =>
    new Date(iso).toLocaleString(locale, { dateStyle: "short", timeStyle: "short" });
  return (
    <section aria-labelledby="compare-recent" className="compare-recent">
      <h2 id="compare-recent">{t("recent")}</h2>
      {runs.length === 0 ? (
        <p className="small muted">{t("recentEmpty")}</p>
      ) : (
        <ul>
          {runs.map((r) => (
            <li key={r.id} aria-current={r.id === current ? "true" : undefined}>
              <span className="compare-recent-query">{r.query}</span>
              <span className="small muted">
                {when(r.created_at)} · {r.cells.map((c) => c.label).join(" | ")} · {t(`runStatus.${r.status}`)}
              </span>
              <span className="compare-recent-actions">
                <button type="button" className="button button-quiet" onClick={() => onOpen(r.id)}>
                  {t("open")}
                </button>
                {confirm === r.id ? (
                  <span className="bar-confirm" role="group" aria-label={t("confirmDelete")}>
                    <span>{t("confirmDelete")}</span>
                    <button
                      type="button"
                      className="button"
                      onClick={() => {
                        setConfirm(null);
                        onDelete(r.id);
                      }}
                    >
                      {t("delete")}
                    </button>
                    <button type="button" className="button button-quiet" onClick={() => setConfirm(null)}>
                      {t("keep")}
                    </button>
                  </span>
                ) : (
                  <button type="button" className="button button-quiet" onClick={() => setConfirm(r.id)}>
                    {t("delete")}
                  </button>
                )}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
