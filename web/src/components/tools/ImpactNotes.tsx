"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";
import { deleteImpactNote, listImpactNotes, type ImpactNote } from "@/lib/api";
import { useDateTime } from "@/lib/format";
import { AnswerView } from "../AnswerView";
import { RefusalCard } from "../RefusalCard";
import { SourceViewer } from "../SourceViewer";

/** ADR-059 (Brand.md 9.13): the matter's reform-impact notes, asked for from a reform alert. Each is a
 *  draft the validator accepted (or a system refusal), never sent anywhere. */
export function ImpactSection({ matterId }: { matterId: string }) {
  const t = useTranslations("impact");
  const tc = useTranslations("reforms.change");
  const when = useDateTime();
  const [notes, setNotes] = useState<ImpactNote[] | null>(null);
  const [confirm, setConfirm] = useState<string | null>(null);
  const [viewing, setViewing] = useState<string | null>(null);
  const load = useCallback(() => {
    listImpactNotes(matterId)
      .then(setNotes)
      .catch(() => setNotes([]));
  }, [matterId]);
  useEffect(load, [load]);
  if (!notes || notes.length === 0) return null; // a matter without notes shows nothing new
  return (
    <section aria-labelledby="matter-impact" className="impact-section">
      <h3 id="matter-impact">{t("section")}</h3>
      <p className="small muted">{t("intro")}</p>
      <ul className="matter-items">
        {notes.map((n) => (
          <li key={n.id} className="impact-note">
            <p className="citable-head">
              <span className="badge badge-warn">
                <span aria-hidden="true">◷ </span>
                {tc(n.change)}
                {n.published_on ? ` · ${n.published_on}` : ""}
              </span>
              <span className="small muted">{t("meta", { who: n.created_by_name ?? "—", when: when(n.created_at) })}</span>
            </p>
            <p className="small reform-notice" role="note">
              <span aria-hidden="true">⚠ </span>
              {t("draft")}
            </p>
            {n.status === "answered" && n.content ? (
              <AnswerView text={n.content} citations={n.citations} onOpen={setViewing} />
            ) : (
              <RefusalCard reason={n.refusal_reason} />
            )}
            <p className="small">
              {confirm === n.id ? (
                <span className="bar-confirm" role="group" aria-label={t("confirmDelete")}>
                  <span>{t("confirmDelete")}</span>
                  <button
                    type="button"
                    className="button"
                    onClick={async () => {
                      setConfirm(null);
                      await deleteImpactNote(matterId, n.id).catch(() => undefined);
                      load();
                    }}
                  >
                    {t("delete")}
                  </button>
                  <button type="button" className="button button-quiet" onClick={() => setConfirm(null)}>
                    {t("keep")}
                  </button>
                </span>
              ) : (
                <button type="button" className="button button-quiet" onClick={() => setConfirm(n.id)}>
                  {t("delete")}
                </button>
              )}
            </p>
          </li>
        ))}
      </ul>
      <SourceViewer citeId={viewing} onClose={() => setViewing(null)} />
    </section>
  );
}
