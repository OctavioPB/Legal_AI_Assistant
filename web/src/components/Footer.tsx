"use client";

import Link from "next/link";
import { useTranslations } from "next-intl";

export function Footer() {
  const t = useTranslations("footer");
  return (
    <footer className="app-footer">
      <p>
        {t("disclaimer")} <Link href="/privacidad">{t("privacy")}</Link>
      </p>
    </footer>
  );
}
