"use client";

import Link from "next/link";
import { useTranslations } from "next-intl";
import { useCallback, useEffect, useId, useState } from "react";
import {
  addMember,
  addNote,
  ApiError,
  createMatter,
  deleteMatter,
  deleteNote,
  deleteSource,
  getMatter,
  listColleagues,
  listMatterConversations,
  listMatters,
  removeMember,
  updateMatter,
  listRegimes,
  type RegimeOption,
  type Colleague,
  type Conversation,
  type Matter,
  type MatterDetail,
} from "@/lib/api";
import { useDateTime } from "@/lib/format";
import { SourceViewer } from "../SourceViewer";
import { CheatsheetSection } from "./Cheatsheet";
import { ImpactSection } from "./ImpactNotes";
import { MatterLinks, MatterSearch } from "./MatterWork";

const PAGE_OF: Record<Conversation["kind"], string> = { chat: "conversar", research: "investigacion", case: "argumentar" };

function readMatter(): string | null {
  const m = new URLSearchParams(window.location.search).get("m");
  return m && /^[0-9a-f-]{36}$/.test(m) ? m : null;
}

function writeMatter(id: string | null) {
  const next = id ? `${window.location.pathname}?m=${id}` : window.location.pathname;
  if (next !== `${window.location.pathname}${window.location.search}`) window.history.replaceState(null, "", next);
}

/** Feature 5 (ADR-018, Brand.md 9.3): one folder per client matter, shared with chosen colleagues. */
export function AsuntosView() {
  const t = useTranslations("matters");
  const [matters, setMatters] = useState<Matter[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);

  const refresh = useCallback(() => {
    listMatters()
      .then(setMatters)
      .catch(() => setFailed(true));
  }, []);
  useEffect(() => {
    refresh();
    setOpen(readMatter());
  }, [refresh]);

  const show = (id: string | null) => {
    setOpen(id);
    writeMatter(id);
    if (id) requestAnimationFrame(() => document.getElementById("matter-title")?.focus());
  };

  return (
    <div className="tool-page">
      <header className="tool-head">
        <h1>{t("title")}</h1>
        <p className="muted">{t("intro")}</p>
      </header>
      {failed && (
        <p className="form-status" role="alert">
          {t("loadError")}
        </p>
      )}
      {open ? (
        <MatterPanel id={open} onBack={() => show(null)} onChanged={refresh} />
      ) : (
        <>
          {/* Brand.md 12.5: the user's matters first; "Nuevo asunto" opens the form in place */}
          <p className="matters-new">
            <button type="button" className="button" aria-expanded={creating} onClick={() => setCreating((v) => !v)}>
              {creating ? t("cancel") : t("newButton")}
            </button>
          </p>
          {creating && <NewMatter onCreated={(m) => { setCreating(false); refresh(); show(m.id); }} />}
          <section aria-labelledby="matters-list">
            <h2 id="matters-list">{t("list")}</h2>
            {matters && matters.length === 0 && <p className="small muted">{t("empty")}</p>}
            {matters && matters.length > 0 && (
              <ul className="matter-list">
                {matters.map((m) => (
                  <li key={m.id}>
                    <button type="button" className="matter-card folder" onClick={() => show(m.id)}>
                      <span className="matter-card-title folder-title">{m.title}</span>
                      <span className="small muted">
                        {[m.client_ref, t(`role.${m.role}`), t("itemsCount", { n: m.items }), t("membersCount", { n: m.members }), m.status === "closed" ? t("closed") : null]
                          .filter(Boolean)
                          .join(" · ")}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>
          {matters && matters.length > 0 && <MatterSearch matterId={null} conversations={[]} />}
        </>
      )}
    </div>
  );
}

/** ADR-031: the matter's labour regime, from the closed list the API serves (never free text). */
function useRegimes(): RegimeOption[] {
  const [list, setList] = useState<RegimeOption[]>([]);
  useEffect(() => {
    listRegimes().then(setList).catch(() => setList([]));
  }, []);
  return list;
}

function RegimeSelect({ id, value, onChange, regimes }: { id: string; value: string; onChange: (v: string) => void; regimes: RegimeOption[] }) {
  const t = useTranslations("matters.regime");
  return (
    <select id={id} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">{t("none")}</option>
      {regimes.map((r) => (
        <option key={r.code} value={r.code}>
          {r.code === "lft:ordinaria" ? t("ordinary") : r.code === "lft:colectivo" ? t("collective") : t("special", { name: r.label ?? r.code })}
        </option>
      ))}
    </select>
  );
}

export function regimeName(t: (k: string, v?: Record<string, string>) => string, code: string | null, regimes: RegimeOption[]): string | null {
  if (!code) return null;
  if (code === "lft:ordinaria") return t("ordinary");
  if (code === "lft:colectivo") return t("collective");
  return t("special", { name: regimes.find((r) => r.code === code)?.label ?? code });
}

function NewMatter({ onCreated }: { onCreated: (m: Matter) => void }) {
  const t = useTranslations("matters");
  const ids = { title: useId(), ref: useId(), desc: useId(), regime: useId() };
  const regimes = useRegimes();
  const [regime, setRegime] = useState("");
  const [title, setTitle] = useState("");
  const [ref, setRef] = useState("");
  const [desc, setDesc] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <form
      className="welcome"
      onSubmit={async (e) => {
        e.preventDefault();
        if (!title.trim() || busy) return;
        setBusy(true);
        try {
          const m = await createMatter({ title: title.trim(), client_ref: ref.trim(), description: desc.trim(), labor_regime: regime || null });
          setTitle("");
          setRegime("");
          setRef("");
          setDesc("");
          onCreated(m);
        } finally {
          setBusy(false);
        }
      }}
    >
      <h2>{t("new")}</h2>
      <div className="field">
        <label htmlFor={ids.title}>{t("matterTitle")}</label>
        <input id={ids.title} value={title} maxLength={200} required placeholder={t("matterTitlePlaceholder")} onChange={(e) => setTitle(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor={ids.ref}>{t("clientRef")}</label>
        <input id={ids.ref} value={ref} maxLength={200} placeholder={t("clientRefPlaceholder")} onChange={(e) => setRef(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor={ids.desc}>{t("description")}</label>
        <textarea id={ids.desc} value={desc} maxLength={4000} rows={3} onChange={(e) => setDesc(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor={ids.regime}>{t("regime.label")}</label>
        <RegimeSelect id={ids.regime} value={regime} onChange={setRegime} regimes={regimes} />
        <p className="small muted">{t("regime.help")}</p>
      </div>
      <p className="small muted">{t("privacy")}</p>
      <button type="submit" className="button" disabled={busy || !title.trim()}>
        {t("create")}
      </button>
    </form>
  );
}

type MatterTab = "work" | "sources" | "notes" | "sheet" | "people";
const TABS: MatterTab[] = ["work", "sources", "notes", "sheet", "people"];

/** Brand.md 12.5: the case file's divider tabs (a tablist: arrows move between tabs, the panel follows). */
function MatterTabs({ value, onChange, counts }: { value: MatterTab; onChange: (t: MatterTab) => void; counts: Partial<Record<MatterTab, number>> }) {
  const t = useTranslations("matters.tab");
  const move = (dir: number) => {
    const next = TABS[(TABS.indexOf(value) + dir + TABS.length) % TABS.length];
    onChange(next);
    requestAnimationFrame(() => document.getElementById(`matter-tabbtn-${next}`)?.focus());
  };
  return (
    <div className="dividers" role="tablist" aria-label={t("label")}>
      {TABS.map((k) => (
        <button
          key={k}
          type="button"
          role="tab"
          id={`matter-tabbtn-${k}`}
          aria-selected={value === k}
          aria-controls={`matter-tab-${k}`}
          tabIndex={value === k ? 0 : -1}
          onClick={() => onChange(k)}
          onKeyDown={(e) => {
            if (e.key === "ArrowRight") move(1);
            if (e.key === "ArrowLeft") move(-1);
          }}
        >
          {t(k)}
          {counts[k] ? <span className="divider-count"> · {counts[k]}</span> : null}
        </button>
      ))}
    </div>
  );
}

function MatterPanel({ id, onBack, onChanged }: { id: string; onBack: () => void; onChanged: () => void }) {
  const t = useTranslations("matters");
  const tr = useTranslations("reforms.change");
  const tk = useTranslations("nav");
  const when = useDateTime();
  const [d, setD] = useState<MatterDetail | null>(null);
  const [convs, setConvs] = useState<Conversation[]>([]);
  const [colleagues, setColleagues] = useState<Colleague[]>([]);
  const [missing, setMissing] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [note, setNote] = useState("");
  const [invite, setInvite] = useState("");
  const [viewing, setViewing] = useState<string | null>(null);
  const ids = { note: useId(), invite: useId(), regime: useId() };
  const regimes = useRegimes();
  const tg = useTranslations("matters.regime");
  const [tab, setTab] = useState<MatterTab>("work");

  const load = useCallback(async () => {
    try {
      const [detail, list] = await Promise.all([getMatter(id), listMatterConversations(id)]);
      setD(detail);
      setConvs(list);
      if (detail.matter.role === "owner") setColleagues(await listColleagues().catch(() => []));
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) setMissing(true);
    }
  }, [id]);
  useEffect(() => {
    void load();
  }, [load]);

  if (missing) {
    return (
      <section>
        <p>{t("notFound")}</p>
        <button type="button" className="button button-quiet" onClick={onBack}>
          {t("back")}
        </button>
      </section>
    );
  }
  if (!d) return <p className="muted">{t("loading")}</p>;
  const owner = d.matter.role === "owner";
  const memberIds = new Set(d.members.map((x) => x.user_id));
  const candidates = colleagues.filter((c) => !memberIds.has(c.user_id));
  const act = async (fn: () => Promise<unknown>) => {
    await fn().catch(() => undefined);
    await load();
    onChanged();
  };

  return (
    <article className="matter" aria-labelledby="matter-title">
      <p>
        <button type="button" className="button button-quiet" onClick={onBack}>
          {t("back")}
        </button>
      </p>
      <header className="matter-head matter-cover">
        <div className="matter-cover-text">
          <h2 id="matter-title" tabIndex={-1}>
            {d.matter.title}
          </h2>
          <p className="small muted">
            {[d.matter.client_ref, t(`role.${d.matter.role}`), regimeName(tg, d.matter.labor_regime, regimes), d.matter.status === "closed" ? t("closed") : null].filter(Boolean).join(" · ")}
          </p>
          <p className="matter-badges">
            <span className={d.sources.length + (d.links?.length ?? 0) > 0 ? "badge badge-ok" : "badge"}>
              <span aria-hidden="true">✓ </span>
              {t("coverSources", { n: d.sources.length + (d.links?.length ?? 0) })}
            </span>
            <span className="badge">{t("membersCount", { n: d.members.length })}</span>
            <span className="badge">{t("coverPrivate")}</span>
          </p>
          {d.matter.description && <p className="msg-text">{d.matter.description}</p>}
        </div>
        <div className="matter-cover-actions">
          <button type="button" className="button button-quiet" onClick={() => setTab("sheet")}>
            {t("coverSheet")}
          </button>
          {d.matter.status === "open" && (
            <Link className="button button-accent" href={`/conversar?matter=${id}`}>
              {t("coverAsk")}
            </Link>
          )}
        </div>
      </header>
      <MatterTabs value={tab} onChange={setTab} counts={{ work: convs.length + d.reports.length, sources: d.sources.length + (d.links?.length ?? 0), notes: d.notes.length }} />

      <div role="tabpanel" id="matter-tab-work" aria-labelledby="matter-tabbtn-work" className="matter-tabpanel" hidden={tab !== "work"}>
      <MatterSearch matterId={id} conversations={convs} onView={setViewing} />

      <section aria-labelledby="matter-work">
        <h3 id="matter-work">{t("work")}</h3>
        {d.matter.status === "open" && (
          <p className="matter-new">
            {(["conversar", "investigacion", "argumentar"] as const).map((p) => (
              <Link key={p} className="button button-quiet" href={`/${p}?matter=${id}`}>
                {t("newIn", { page: tk(p) })}
              </Link>
            ))}
            <Link className="button button-quiet" href={`/verificar?matter=${id}`}>
              {t("verifyIn")}
            </Link>
            <Link className="button button-quiet" href={`/documentos?matter=${id}`}>
              {t("filesIn")}
            </Link>
          </p>
        )}
        {convs.length === 0 ? (
          <p className="small muted">{t("noWork")}</p>
        ) : (
          <ul className="matter-items">
            {convs.map((c) => (
              <li key={c.id}>
                <Link href={`/${PAGE_OF[c.kind]}?c=${c.id}`}>{c.title}</Link>
                <span className="small muted">
                  {" "}
                  · {tk(PAGE_OF[c.kind])} · {when(c.updated_at)}
                  {!c.mine && <> · {t("byColleague")}</>}
                </span>
              </li>
            ))}
          </ul>
        )}
        {d.reports.length > 0 && (
          <>
            <h4>{t("reports")}</h4>
            <ul className="matter-items">
              {d.reports.map((r) => (
                <li key={r.id}>
                  {r.title}
                  <span className="small muted">
                    {" "}
                    · {when(r.created_at)} · {t("reportCounts", { total: r.summary.total ?? 0, ok: r.summary.vigente ?? 0 })}
                  </span>
                </li>
              ))}
            </ul>
          </>
        )}
      </section>
      </div>

      <div role="tabpanel" id="matter-tab-sheet" aria-labelledby="matter-tabbtn-sheet" className="matter-tabpanel" hidden={tab !== "sheet"}>
      <CheatsheetSection matterId={id} open={d.matter.status === "open"} />
      <ImpactSection matterId={id} />
      </div>

      <div role="tabpanel" id="matter-tab-sources" aria-labelledby="matter-tabbtn-sources" className="matter-tabpanel" hidden={tab !== "sources"}>
      <section aria-labelledby="matter-sources">
        <h3 id="matter-sources">{t("sources")}</h3>
        {d.sources.length === 0 ? (
          <p className="small muted">{t("noSources")}</p>
        ) : (
          <ul className="matter-items">
            {d.sources.map((s) => (
              <li key={s.id} className="citable">
                <p className="citable-head">
                  <button type="button" className="chip" title={s.cite_id} onClick={() => setViewing(s.cite_id)}>
                    <span aria-hidden="true">✓ </span>
                    {s.citation_string}
                  </button>
                  {s.change && (
                    <span className="badge badge-warn">
                      <span aria-hidden="true">◷ </span>
                      {tr(s.change)}
                    </span>
                  )}
                </p>
                {s.change && s.current_cite_id && (
                  <p className="small">
                    {t("reformedOpen")}{" "}
                    <button type="button" className="button button-quiet" onClick={() => setViewing(s.current_cite_id)}>
                      {t("openCurrent")}
                    </button>
                  </p>
                )}
                {s.note && <p className="small">{s.note}</p>}
                <p className="small muted">
                  {t("addedBy", { who: s.added_by })}{" "}
                  <button type="button" className="button button-quiet" onClick={() => act(() => deleteSource(id, s.id))}>
                    {t("remove")}
                  </button>
                </p>
              </li>
            ))}
          </ul>
        )}
        <p className="small muted">{t("sourcesHelp")}</p>
      </section>

      <MatterLinks matterId={id} links={d.links ?? []} open={d.matter.status === "open"} onChanged={() => void load()} onView={setViewing} />
      </div>

      <div role="tabpanel" id="matter-tab-notes" aria-labelledby="matter-tabbtn-notes" className="matter-tabpanel" hidden={tab !== "notes"}>
      <section aria-labelledby="matter-notes">
        <h3 id="matter-notes">{t("notes")}</h3>
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            if (!note.trim()) return;
            await act(() => addNote(id, note.trim()));
            setNote("");
          }}
        >
          <div className="field">
            <label htmlFor={ids.note}>{t("newNote")}</label>
            <textarea id={ids.note} rows={3} maxLength={8000} value={note} onChange={(e) => setNote(e.target.value)} />
          </div>
          <button type="submit" className="button" disabled={!note.trim()}>
            {t("addNote")}
          </button>
        </form>
        <ul className="matter-items">
          {d.notes.map((n) => (
            <li key={n.id}>
              <p className="msg-text">{n.body}</p>
              <p className="small muted">
                {n.author} · {when(n.created_at)}{" "}
                {n.mine && (
                  <button type="button" className="button button-quiet" onClick={() => act(() => deleteNote(id, n.id))}>
                    {t("remove")}
                  </button>
                )}
              </p>
            </li>
          ))}
        </ul>
      </section>
      </div>

      <div role="tabpanel" id="matter-tab-people" aria-labelledby="matter-tabbtn-people" className="matter-tabpanel" hidden={tab !== "people"}>
      <section aria-labelledby="matter-members">
        <h3 id="matter-members">{t("members")}</h3>
        <ul className="matter-items">
          {d.members.map((x) => (
            <li key={x.user_id}>
              {x.display_name} <span className="small muted">· {x.email} · {t(`role.${x.role}`)}</span>{" "}
              {owner && x.role === "member" && (
                <button type="button" className="button button-quiet" onClick={() => act(() => removeMember(id, x.user_id))}>
                  {t("remove")}
                </button>
              )}
            </li>
          ))}
        </ul>
        {owner ? (
          candidates.length > 0 ? (
            <form
              className="inline-form"
              onSubmit={async (e) => {
                e.preventDefault();
                if (!invite) return;
                await act(() => addMember(id, invite));
                setInvite("");
              }}
            >
              <div className="field">
                <label htmlFor={ids.invite}>{t("addMember")}</label>
                <select id={ids.invite} value={invite} onChange={(e) => setInvite(e.target.value)}>
                  <option value="">{t("choose")}</option>
                  {candidates.map((c) => (
                    <option key={c.user_id} value={c.user_id}>
                      {c.display_name} · {c.email}
                    </option>
                  ))}
                </select>
              </div>
              <button type="submit" className="button" disabled={!invite}>
                {t("add")}
              </button>
            </form>
          ) : (
            <p className="small muted">{t("noColleagues")}</p>
          )
        ) : null}
        <p className="small muted">{t("membersHelp")}</p>
      </section>
        {owner && (
          <section aria-labelledby="matter-settings" className="matter-settings">
            <h3 id="matter-settings">{t("settingsTitle")}</h3>
        {owner && (
              <div className="field">
                <label htmlFor={ids.regime}>{t("regime.label")}</label>
                <RegimeSelect id={ids.regime} value={d.matter.labor_regime ?? ""} onChange={(v) => act(() => updateMatter(id, { labor_regime: v }))} regimes={regimes} />
                <p className="small muted">{t("regime.help")}</p>
              </div>
            )}
        {owner && (
              <div className="bar-actions">
                <button type="button" className="button button-quiet" onClick={() => act(() => updateMatter(id, { status: d.matter.status === "open" ? "closed" : "open" }))}>
                  {d.matter.status === "open" ? t("close") : t("reopen")}
                </button>
                {confirm ? (
                  <span className="bar-confirm" role="group" aria-label={t("confirmDelete")}>
                    <span>{t("confirmDelete")}</span>
                    <button
                      type="button"
                      className="button"
                      onClick={async () => {
                        await deleteMatter(id).catch(() => undefined);
                        onChanged();
                        onBack();
                      }}
                    >
                      {t("delete")}
                    </button>
                    <button type="button" className="button button-quiet" onClick={() => setConfirm(false)}>
                      {t("cancel")}
                    </button>
                  </span>
                ) : (
                  <button type="button" className="button button-quiet" onClick={() => setConfirm(true)}>
                    {t("delete")}
                  </button>
                )}
              </div>
            )}
          </section>
        )}
      </div>
      <SourceViewer citeId={viewing} onClose={() => setViewing(null)} />
    </article>
  );
}
