"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useTranslations } from "next-intl";

/** Brand.md 12.2: Boletín and Biblioteca group pages that already exist; a row of links on top of each,
 *  the current one marked with aria-current. The pages and their addresses stay as they were. */
const GROUPS = {
  boletin: { label: "tabsBoletin", tabs: [{ key: "tabReformas", href: "/boletin", also: ["/reformas"] }, { key: "tabNoticias", href: "/noticias", also: [] }] },
  biblioteca: {
    label: "tabsBiblioteca",
    tabs: [
      { key: "tabLeyes", href: "/leyes", also: [] },
      { key: "tabDocumentos", href: "/documentos", also: [] },
      { key: "tabComparar", href: "/comparar", also: [] },
    ],
  },
} as const;

export function SectionTabs({ group }: { group: keyof typeof GROUPS }) {
  const t = useTranslations("nav");
  const path = usePathname() ?? "";
  const g = GROUPS[group];
  return (
    <nav className="section-tabs no-print" aria-label={t(g.label)}>
      {g.tabs.map((tab) => {
        const on = path === tab.href || (tab.also as readonly string[]).includes(path);
        return (
          <Link key={tab.key} href={tab.href} className="section-tab" aria-current={on ? "page" : undefined}>
            {t(tab.key)}
          </Link>
        );
      })}
    </nav>
  );
}
