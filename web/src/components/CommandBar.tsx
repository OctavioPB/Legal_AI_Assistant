"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { listLaws, listMatters, type Law, type Matter } from "@/lib/api";
import { saveDraft } from "@/lib/draft";
import { fold, lawMatches, parseArticleRef } from "@/lib/command";

interface Option {
  id: string;
  group: "laws" | "matters" | "actions";
  label: string;
  href?: string;
  ask?: string;
}

/** Brand.md 12.2: one field on every signed-in page. Ctrl/⌘+K focuses it; typing lists laws ("art 47 LFT"
 *  opens Leyes at that article), the user's matters and the actions. Arrows move, Enter opens, Esc closes.
 *  Nothing is sent by typing: "Preguntar" puts the text in the start page's box for Conversar. */
export function CommandBar() {
  const t = useTranslations("command");
  const locale = useLocale();
  const path = usePathname() ?? "/";
  const router = useRouter();
  const signedIn = !path.startsWith("/login");
  const input = useRef<HTMLInputElement>(null);
  const listId = useId();
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [laws, setLaws] = useState<Law[]>([]);
  const [matters, setMatters] = useState<Matter[]>([]);
  const loaded = useRef(false);

  useEffect(() => {
    if (!signedIn) return;
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        input.current?.focus();
        setOpen(true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [signedIn]);

  useEffect(() => setOpen(false), [path]);

  const load = () => {
    if (loaded.current) return;
    loaded.current = true;
    listLaws().then(setLaws).catch(() => setLaws([]));
    listMatters().then(setMatters).catch(() => setMatters([]));
  };

  const options = useMemo<Option[]>(() => {
    const text = q.trim();
    if (!text) return [];
    const out: Option[] = [];
    const name = (l: Law) => l.title;
    const ref = parseArticleRef(text);
    if (ref) {
      for (const l of laws.filter((x) => lawMatches(x, ref.law)).slice(0, 3)) {
        out.push({ id: `a-${l.official_id}`, group: "laws", label: t("article", { law: name(l), ref: ref.article }), href: `/leyes?ley=${encodeURIComponent(l.official_id)}&art=${encodeURIComponent(ref.article)}` });
      }
    }
    for (const l of laws.filter((x) => lawMatches(x, text)).slice(0, 4)) {
      out.push({ id: `l-${l.official_id}`, group: "laws", label: t("openLaw", { law: `${name(l)} · ${locale === "en-US" ? l.jurisdiction_en : l.jurisdiction_es}` }), href: `/leyes?ley=${encodeURIComponent(l.official_id)}` });
    }
    const f = fold(text);
    for (const m of matters.filter((x) => fold(`${x.title} ${x.client_ref ?? ""}`).includes(f)).slice(0, 5)) {
      out.push({ id: `m-${m.id}`, group: "matters", label: m.title, href: `/asuntos?m=${encodeURIComponent(m.id)}` });
    }
    out.push({ id: "ask", group: "actions", label: t("ask", { text: text.length > 60 ? `${text.slice(0, 60)}…` : text }), ask: text });
    out.push({ id: "upload", group: "actions", label: t("upload"), href: "/documentos" });
    out.push({ id: "verify", group: "actions", label: t("verify"), href: "/verificar" });
    out.push({ id: "bulletin", group: "actions", label: t("bulletin"), href: "/boletin" });
    out.push({ id: "compare", group: "actions", label: t("compare"), href: "/comparar" });
    return out;
  }, [q, laws, matters, locale, t]);

  if (!signedIn) return null;

  const choose = (o: Option | undefined) => {
    if (!o) return;
    setOpen(false);
    setQ("");
    if (o.ask) {
      saveDraft({ kind: "chat", text: o.ask, matter: null, model: null, at: Date.now() });
      router.push("/conversar");
    } else if (o.href) router.push(o.href);
  };
  const groups: Option["group"][] = ["laws", "matters", "actions"];
  const label = { laws: t("groupLaws"), matters: t("groupMatters"), actions: t("groupActions") };
  const show = open && options.length > 0;

  return (
    <div className="command-bar no-print" role="search" aria-label={t("label")}>
      <div className="command">
        <svg className="nav-icon" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true" focusable="false">
          <path d="M11 4a7 7 0 1 1 0 14a7 7 0 0 1 0-14z M16 16l4 4" />
        </svg>
        <input
          ref={input}
          className="command-input"
          role="combobox"
          aria-label={t("label")}
          aria-expanded={show}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-activedescendant={show ? `${listId}-${options[active]?.id}` : undefined}
          placeholder={t("placeholder")}
          value={q}
          maxLength={300}
          onFocus={() => {
            load();
            setOpen(true);
          }}
          onBlur={() => window.setTimeout(() => setOpen(false), 150)}
          onChange={(e) => {
            setQ(e.target.value);
            setActive(0);
            setOpen(true);
          }}
          onKeyDown={(e) => {
            if (e.key === "ArrowDown") {
              e.preventDefault();
              setActive((a) => Math.min(a + 1, options.length - 1));
            } else if (e.key === "ArrowUp") {
              e.preventDefault();
              setActive((a) => Math.max(a - 1, 0));
            } else if (e.key === "Enter") {
              e.preventDefault();
              choose(options[active]);
            } else if (e.key === "Escape") {
              setOpen(false);
            }
          }}
        />
        <kbd className="command-kbd" aria-hidden="true">
          {t("shortcut")}
        </kbd>
        {show && (
          <ul id={listId} role="listbox" className="command-list" aria-label={t("label")}>
            {groups.map((g) =>
              options.some((o) => o.group === g) ? (
                <li key={g} role="presentation">
                  <p className="command-group" aria-hidden="true">
                    {label[g]}
                  </p>
                  <ul role="presentation">
                    {options.map((o, i) =>
                      o.group === g ? (
                        <li
                          key={o.id}
                          id={`${listId}-${o.id}`}
                          role="option"
                          aria-selected={i === active}
                          className={i === active ? "command-option command-option-on" : "command-option"}
                          onMouseDown={(e) => {
                            e.preventDefault();
                            choose(o);
                          }}
                          onMouseEnter={() => setActive(i)}
                        >
                          {o.label}
                        </li>
                      ) : null,
                    )}
                  </ul>
                </li>
              ) : null,
            )}
          </ul>
        )}
        <span className="sr-only" role="status">
          {open && q.trim() ? t("results", { n: options.length }) : ""}
        </span>
      </div>
      <Link className="button command-new" href="/">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true" focusable="false">
          <path d="M12 5v14M5 12h14" />
        </svg>
        {t("new")}
      </Link>
    </div>
  );
}
