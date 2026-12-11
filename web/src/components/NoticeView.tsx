"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";
import { ApiError, acceptNotice, getNoticeAcceptance, type NoticeAcceptance } from "@/lib/api";
import { useDateTime } from "@/lib/format";

export interface NoticeInfo {
  version: string;
  operator: string | null;
  contact: string | null;
}

// The sections, in order; each has a title and a body in the catalogs (notice.<key>.title / .body).
const SECTIONS = ["what", "where", "who", "leaves", "use", "keep", "real", "rights", "formal"] as const;

/** ADR-119 (Brand.md 9.17): the privacy notice of the testing period. Readable without a session;
 *  a signed-in user who has not accepted the current version sees the acceptance at the end. A
 *  visitor from the internet is sent here by NoticeGate until it is accepted (the API refuses
 *  everything else meanwhile). */
export function NoticeView({ info }: { info: NoticeInfo | null }) {
  const t = useTranslations("notice");
  const when = useDateTime();
  const [mine, setMine] = useState<NoticeAcceptance | null>(null);
  const [checked, setChecked] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getNoticeAcceptance()
      .then(setMine)
      .catch(() => setMine(null)); // not signed in: the notice is only read
  }, []);

  const accept = async () => {
    if (!mine) return;
    setBusy(true);
    setError(null);
    try {
      const done = await acceptNotice(mine.version); // the version the API says is current
      setMine(done);
      if (done.required) window.location.assign("/");
    } catch (e) {
      setError(e instanceof ApiError && e.code === "notice_outdated" ? "outdated" : "failed");
    } finally {
      setBusy(false);
    }
  };

  const operator = info?.operator || t("operatorUnset");
  return (
    <div className="tool-page notice-page">
      <header className="tool-head">
        <h1>{t("title")}</h1>
        <p className="muted">{t("intro")}</p>
        {info && <p className="small muted">{t("version", { version: info.version })}</p>}
      </header>
      {mine?.required && !mine.accepted_at && (
        <p className="reform-notice" role="note">
          {t("required")}
        </p>
      )}
      <section aria-labelledby="notice-operator">
        <h2 id="notice-operator">{t("operator.title")}</h2>
        <p>{t("operator.body", { operator })}</p>
        {info?.contact && <p>{t("operator.contact", { contact: info.contact })}</p>}
      </section>
      {SECTIONS.map((key) => (
        <section key={key} aria-labelledby={`notice-${key}`}>
          <h2 id={`notice-${key}`}>{t(`${key}.title`)}</h2>
          <p>{t(`${key}.body`)}</p>
        </section>
      ))}
      {mine && (
        <section aria-labelledby="notice-accept">
          <h2 id="notice-accept">{t("accept.title")}</h2>
          {mine.accepted_at ? (
            <p role="status">{t("accept.done", { when: when(mine.accepted_at) })}</p>
          ) : (
            <>
              <label className="check">
                <input type="checkbox" checked={checked} onChange={(e) => setChecked(e.target.checked)} />
                <span>{t("accept.check")}</span>
              </label>
              <button type="button" className="button" disabled={!checked || busy} onClick={() => void accept()}>
                {t("accept.button")}
              </button>
              {error && (
                <p className="form-status" role="alert">
                  {t(`accept.${error}`)}
                </p>
              )}
            </>
          )}
        </section>
      )}
    </div>
  );
}
