"use client";

import { useTranslations } from "next-intl";
import { useContext, useEffect, useId, useState } from "react";
import { GRADES, getReview, REVIEW_QUESTIONS, saveReview, type Grade, type ReviewQuestion, type ReviewState } from "@/lib/api";
import { ConversationIdContext } from "./ReceiptPanel";

type Draft = Record<ReviewQuestion, Grade | null>;
const EMPTY: Draft = { faithful: null, applicable: null, complete: null };

/** Brand.md 12.8 (ADR-094): a lawyer grades a stored answer with three closed questions and a note. Quiet by
 *  default; the answers of the random sample say "we ask you to grade this one". Nothing is scored by the
 *  model: these grades are the lawyer's, and they become the evidence the metrics lack. */
export function ReviewPanel({ requestId }: { requestId: string }) {
  const convId = useContext(ConversationIdContext);
  const t = useTranslations("review");
  const panelId = useId();
  const [state, setState] = useState<ReviewState | null>(null);
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState<Draft>(EMPTY);
  const [note, setNote] = useState("");
  const [status, setStatus] = useState<"idle" | "saving" | "saved" | "failed">("idle");
  useEffect(() => {
    if (!convId) return;
    let live = true;
    getReview(convId, requestId)
      .then((s) => {
        if (!live) return;
        setState(s);
        if (s.review) {
          setDraft({ faithful: s.review.faithful, applicable: s.review.applicable, complete: s.review.complete });
          setNote(s.review.note);
        }
      })
      .catch(() => live && setState(null));
    return () => {
      live = false;
    };
  }, [convId, requestId]);
  if (!convId || !state) return null;
  const ready = REVIEW_QUESTIONS.every((q) => draft[q] !== null);
  const save = async () => {
    if (!ready) return;
    setStatus("saving");
    try {
      const s = await saveReview(convId, requestId, { faithful: draft.faithful!, applicable: draft.applicable!, complete: draft.complete!, note });
      setState(s);
      setStatus("saved");
      setOpen(false);
    } catch {
      setStatus("failed");
    }
  };
  const done = state.review !== null;
  return (
    <div className="review no-print">
      {state.invited && !done && !open && (
        <p className="review-invite small">
          <span aria-hidden="true">◆ </span>
          {t("invite")}
        </p>
      )}
      <button type="button" className={state.invited && !done ? "button button-quiet review-toggle review-toggle-invited" : "button button-quiet review-toggle"} aria-expanded={open} aria-controls={panelId} onClick={() => setOpen((v) => !v)}>
        {done ? t("edit") : t("open")}
      </button>
      {done && !open && <span className="small muted"> {t("done")}</span>}
      <span className="small" role="status">
        {status === "saved" && !open ? ` ${t("saved")}` : status === "failed" ? ` ${t("failed")}` : ""}
      </span>
      {open && (
        <form
          id={panelId}
          className="review-form"
          onSubmit={(e) => {
            e.preventDefault();
            void save();
          }}
        >
          <p className="small muted">{t("intro")}</p>
          {REVIEW_QUESTIONS.map((q) => (
            <fieldset key={q} className="review-question">
              <legend>{t(`q.${q}`)}</legend>
              <div className="review-grades">
                {GRADES.map((g) => (
                  <label key={g} className={draft[q] === g ? "review-grade review-grade-on" : "review-grade"}>
                    <input type="radio" name={`${panelId}-${q}`} value={g} checked={draft[q] === g} onChange={() => setDraft((d) => ({ ...d, [q]: g }))} />
                    {t(`grade.${g}`)}
                  </label>
                ))}
              </div>
            </fieldset>
          ))}
          <div className="field">
            <label htmlFor={`${panelId}-note`}>{t("note")}</label>
            <textarea id={`${panelId}-note`} rows={2} maxLength={2000} value={note} onChange={(e) => setNote(e.target.value)} />
          </div>
          <p className="small muted">{t("privacy")}</p>
          <div className="review-actions">
            <button type="submit" className="button" disabled={!ready || status === "saving"}>
              {t("save")}
            </button>
            <button type="button" className="button button-quiet" onClick={() => setOpen(false)}>
              {t("cancel")}
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
