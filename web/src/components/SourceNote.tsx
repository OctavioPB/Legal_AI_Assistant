"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";
import { getSource, type Citation } from "@/lib/api";

// The excerpt of each source, fetched once per page view (the text of a cite_id never changes, inv. 3).
const excerpts = new Map<string, Promise<string>>();
function excerptOf(citeId: string): Promise<string> {
  let p = excerpts.get(citeId);
  if (!p) {
    p = getSource(citeId).then((s) => s.text);
    p.catch(() => excerpts.delete(citeId));
    excerpts.set(citeId, p);
  }
  return p;
}

/** One cited source as a numbered note (Brand.md 11.3 panel card, 12.4 margin note): number, citation,
 *  the notices of §9.8, an excerpt in the legal serif and "Abrir texto completo". `active`: its number is
 *  hovered or focused in the answer. */
export function SourceNote({
  source,
  n,
  onOpen,
  active = false,
  idPrefix = "source",
}: {
  source: Citation;
  n: number;
  onOpen: (id: string) => void;
  active?: boolean;
  idPrefix?: string;
}) {
  const t = useTranslations("workbench.sources");
  const [text, setText] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    excerptOf(source.cite_id)
      .then((x) => live && setText(x))
      .catch(() => live && setText(""));
    return () => {
      live = false;
    };
  }, [source.cite_id]);
  return (
    <li className={active ? "source-card source-card-on" : "source-card"} id={`${idPrefix}-${n}`}>
      <p className="source-card-head">
        <span className="source-num" aria-hidden="true">
          {n}
        </span>
        <span className="source-card-title">{source.citation_string}</span>
      </p>
      {source.regime_label && !source.applicability && <p className="small muted">{t("regime", { name: source.regime_label })}</p>}
      {source.applicability && (
        <p className="reform-notice small" role="note">
          <span aria-hidden="true">⚠ </span>
          {t(`applicability.${source.applicability}`, { name: source.regime_label ?? "" })}
        </p>
      )}
      {text === null ? (
        <p className="small muted">{t("loading")}</p>
      ) : (
        text && (
          <p className="source-excerpt legal-text" lang={source.cite_id.startsWith("US-") ? "en" : "es"}>
            {text}
          </p>
        )
      )}
      <button type="button" className="source-open" onClick={() => onOpen(source.cite_id)} title={source.cite_id}>
        {t("open")}
        <span className="sr-only">: {source.citation_string}</span>
      </button>
    </li>
  );
}
