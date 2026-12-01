"use client";

import { useTranslations } from "next-intl";

const PROOFS = [
  { key: "proofCite", d: "M12 3l7 3v6c0 4-3 7-7 9-4-2-7-5-7-9V6z M9 12l2 2 4-4", tone: "verified" },
  { key: "proofCurrent", d: "M12 3a9 9 0 1 1 0 18a9 9 0 0 1 0-18z M12 7v5l3 2", tone: "gold" },
  { key: "proofPrivate", d: "M5 10h14v10H5z M8 10V7a4 4 0 0 1 8 0v3", tone: "sky" },
] as const;

/** Brand.md 12.1: the value proposition beside the sign-in form (the first screen of every demo). */
export function LoginPitch() {
  const t = useTranslations("login");
  const tb = useTranslations("brand");
  return (
    <section className="login-pitch" aria-labelledby="login-pitch-title">
      <p className="login-pitch-mark" aria-hidden="true">
        {tb.rich("wordmark", { em: (c) => <em>{c}</em> })}
      </p>
      <h2 id="login-pitch-title">{t.rich("pitchTitle", { em: (c) => <em>{c}</em> })}</h2>
      <ul className="login-proofs">
        {PROOFS.map((p) => (
          <li key={p.key} data-tone={p.tone}>
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
              <path d={p.d} />
            </svg>
            <span>{t.rich(p.key, { b: (c) => <strong>{c}</strong> })}</span>
          </li>
        ))}
      </ul>
      <p className="login-coverage">{t("coverage")}</p>
    </section>
  );
}
