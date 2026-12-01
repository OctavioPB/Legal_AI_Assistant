"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";
import { myReviews } from "@/lib/api";

/** Ajustes › "Sus calificaciones" (ADR-094): the lawyer downloads their own reviews and hands the file over;
 *  nobody reads them from the firm's database. Saved as JSON, the shape evals/reviews.py reads. */
export function ReviewsDownload() {
  const t = useTranslations("settings");
  const [status, setStatus] = useState<"idle" | "busy" | "empty" | "done" | "failed">("idle");
  const download = async () => {
    setStatus("busy");
    try {
      const rows = await myReviews();
      if (rows.length === 0) {
        setStatus("empty");
        return;
      }
      const blob = new Blob([JSON.stringify(rows, null, 1)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `calificaciones-${new Date().toISOString().slice(0, 10)}.json`;
      a.click();
      URL.revokeObjectURL(url);
      setStatus("done");
    } catch {
      setStatus("failed");
    }
  };
  return (
    <section className="settings-group" aria-labelledby="settings-reviews">
      <h3 id="settings-reviews">{t("reviewsTitle")}</h3>
      <p className="small muted">{t("reviewsHelp")}</p>
      <button type="button" className="button button-quiet" disabled={status === "busy"} onClick={() => void download()}>
        {t("reviewsDownload")}
      </button>
      <p className="small" role="status">
        {status === "empty" ? t("reviewsEmpty") : status === "done" ? t("reviewsDone") : status === "failed" ? t("reviewsFailed") : ""}
      </p>
    </section>
  );
}
