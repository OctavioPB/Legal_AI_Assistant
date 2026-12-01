"use client";

import Link from "next/link";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";
import { getMe } from "@/lib/api";

/** ADR-089: the firm administrator's pages, offered in "Ajustes" to the administrator only (the API
 *  enforces the same rule; this only hides links a member could not use). */
export function AdminLinks() {
  const t = useTranslations("settings.admin");
  const [admin, setAdmin] = useState(false);
  useEffect(() => {
    getMe()
      .then((u) => setAdmin(u.role === "admin" || u.role === "owner"))
      .catch(() => setAdmin(false));
  }, []);
  if (!admin) return null;
  return (
    <section className="settings-group" aria-labelledby="settings-admin">
      <h3 id="settings-admin">{t("title")}</h3>
      <ul className="settings-links">
        <li>
          <Link href="/usuarios">{t("users")}</Link>
        </li>
        <li>
          <Link href="/dispositivos">{t("devices")}</Link>
        </li>
      </ul>
    </section>
  );
}
