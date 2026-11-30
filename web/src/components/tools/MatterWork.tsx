"use client";

import Link from "next/link";
import { useTranslations } from "next-intl";
import { Fragment, useEffect, useId, useState } from "react";
import {
  ApiError,
  createLink,
  deleteLink,
  findArticle,
  getFileText,
  getNode,
  listFiles,
  listLaws,
  searchMatter,
  type Citable,
  type ClientFile,
  type Conversation,
  type FileUnit,
  type Law,
  type MatterLink,
  type MatterSearchHit,
} from "@/lib/api";

const PAGE_OF = { chat: "conversar", research: "investigacion", case: "argumentar" } as const;

/** ADR-085 (Brand.md 9.14): the lawyer ties a unit of one of the matter's documents to a unit of the
 *  law, with a note. Any area of practice: a clause of a contract, a paragraph of a dismissal letter,
 *  of a divorce agreement or of a criminal complaint. Nothing is generated: the link is the lawyer's. */
export function MatterLinks({
  matterId,
  links,
  open,
  onChanged,
  onView,
}: {
  matterId: string;
  links: MatterLink[];
  open: boolean;
  onChanged: () => void;
  onView: (citeId: string) => void;
}) {
  const t = useTranslations("matters.links");
  const tr = useTranslations("reforms.change");
  const [adding, setAdding] = useState(false);
  return (
    <section aria-labelledby="matter-links">
      <h3 id="matter-links">{t("title")}</h3>
      <p className="small muted">{t("help")}</p>
      {links.length === 0 ? (
        <p className="small muted">{t("none")}</p>
      ) : (
        <ul className="matter-items">
          {links.map((l) => (
            <li key={l.id} className="citable link-item">
              <p className="citable-head link-pair">
                {l.document_citation ? (
                  <button type="button" className="chip" title={l.document_cite_id} onClick={() => onView(l.document_cite_id)}>
                    {l.document_citation}
                  </button>
                ) : (
                  <span className="small muted">{t("documentGone")}</span>
                )}
                <span aria-hidden="true"> ↔ </span>
                <span className="sr-only">{t("linkedTo")}</span>
                <button type="button" className="chip" title={l.law_cite_id} onClick={() => onView(l.law_cite_id)}>
                  <span aria-hidden="true">✓ </span>
                  {l.law_citation ?? l.law_cite_id}
                </button>
                {l.change && (
                  <span className="badge badge-warn">
                    <span aria-hidden="true">◷ </span>
                    {tr(l.change)}
                  </span>
                )}
              </p>
              {l.change && l.current_cite_id && (
                <p className="small">
                  {t("reformed")}{" "}
                  <button type="button" className="button button-quiet" onClick={() => onView(l.current_cite_id!)}>
                    {t("openCurrent")}
                  </button>
                </p>
              )}
              {l.note && <p className="small">{l.note}</p>}
              <p className="small muted">
                {t("by", { who: l.created_by })}{" "}
                <button
                  type="button"
                  className="button button-quiet"
                  onClick={() => void deleteLink(matterId, l.id).then(onChanged).catch(onChanged)}
                >
                  {t("remove")}
                </button>
              </p>
            </li>
          ))}
        </ul>
      )}
      {open &&
        (adding ? (
          <LinkForm
            matterId={matterId}
            onDone={() => {
              setAdding(false);
              onChanged();
            }}
            onCancel={() => setAdding(false)}
          />
        ) : (
          <p>
            <button type="button" className="button button-quiet" onClick={() => setAdding(true)}>
              {t("add")}
            </button>
          </p>
        ))}
    </section>
  );
}

function LinkForm({ matterId, onDone, onCancel }: { matterId: string; onDone: () => void; onCancel: () => void }) {
  const t = useTranslations("matters.links");
  const ids = { file: useId(), unit: useId(), law: useId(), ref: useId(), lawUnit: useId(), note: useId() };
  const [files, setFiles] = useState<ClientFile[] | null>(null);
  const [laws, setLaws] = useState<Law[]>([]);
  const [fileId, setFileId] = useState("");
  const [units, setUnits] = useState<FileUnit[]>([]);
  const [unit, setUnit] = useState("");
  const [law, setLaw] = useState("");
  const [ref, setRef] = useState("");
  const [citables, setCitables] = useState<Citable[]>([]);
  const [lawUnit, setLawUnit] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    listFiles()
      .then((all) => setFiles(all.filter((f) => f.matter_id === matterId && f.status === "ready")))
      .catch(() => setFiles([]));
    listLaws()
      .then(setLaws)
      .catch(() => setLaws([]));
  }, [matterId]);
  useEffect(() => {
    setUnits([]);
    setUnit("");
    if (fileId) getFileText(fileId).then(setUnits).catch(() => setUnits([]));
  }, [fileId]);

  const lookUp = async () => {
    setError(null);
    setCitables([]);
    setLawUnit("");
    try {
      const found = await findArticle(law, ref);
      const node = await getNode(law, found.path);
      setCitables(node.citables);
      setLawUnit(node.citables[0]?.cite_id ?? "");
    } catch {
      setError(t("articleNotFound"));
    }
  };
  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      await createLink(matterId, { document_cite_id: unit, law_cite_id: lawUnit, note: note.trim() });
      onDone();
    } catch (e) {
      setError(e instanceof ApiError && e.status === 404 ? t("notFound") : t("failed"));
    } finally {
      setBusy(false);
    }
  };

  if (files !== null && files.length === 0) {
    return (
      <div className="link-form">
        <p className="small">
          {t("noFiles")} <Link href={`/documentos?matter=${matterId}`}>{t("uploadFirst")}</Link>
        </p>
        <button type="button" className="button button-quiet" onClick={onCancel}>
          {t("cancel")}
        </button>
      </div>
    );
  }
  return (
    <form
      className="link-form"
      onSubmit={(e) => {
        e.preventDefault();
        void save();
      }}
    >
      <fieldset>
        <legend>{t("fromDocument")}</legend>
        <div className="field">
          <label htmlFor={ids.file}>{t("file")}</label>
          <select id={ids.file} value={fileId} onChange={(e) => setFileId(e.target.value)} required>
            <option value="">{t("choose")}</option>
            {(files ?? []).map((f) => (
              <option key={f.id} value={f.id}>
                {f.title}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor={ids.unit}>{t("unit")}</label>
          <select id={ids.unit} value={unit} onChange={(e) => setUnit(e.target.value)} required disabled={units.length === 0}>
            <option value="">{t("choose")}</option>
            {units.map((u) => (
              <option key={u.cite_id} value={u.cite_id}>
                {u.citation_string}
              </option>
            ))}
          </select>
        </div>
      </fieldset>
      <fieldset>
        <legend>{t("toLaw")}</legend>
        <div className="field">
          <label htmlFor={ids.law}>{t("law")}</label>
          <select id={ids.law} value={law} onChange={(e) => setLaw(e.target.value)} required>
            <option value="">{t("choose")}</option>
            {laws.map((l) => (
              <option key={l.official_id} value={l.official_id}>
                {l.title}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor={ids.ref}>{t("article")}</label>
          <span className="inline-field">
            <input id={ids.ref} value={ref} maxLength={40} onChange={(e) => setRef(e.target.value)} placeholder={t("articlePlaceholder")} />
            <button type="button" className="button button-quiet" disabled={!law || !ref.trim()} onClick={() => void lookUp()}>
              {t("find")}
            </button>
          </span>
        </div>
        {citables.length > 0 && (
          <div className="field">
            <label htmlFor={ids.lawUnit}>{t("lawUnit")}</label>
            <select id={ids.lawUnit} value={lawUnit} onChange={(e) => setLawUnit(e.target.value)} required>
              {citables.map((c) => (
                <option key={c.cite_id} value={c.cite_id}>
                  {c.citation_string}
                </option>
              ))}
            </select>
          </div>
        )}
      </fieldset>
      <div className="field">
        <label htmlFor={ids.note}>{t("note")}</label>
        <textarea id={ids.note} value={note} maxLength={2000} rows={2} onChange={(e) => setNote(e.target.value)} />
      </div>
      {error && (
        <p className="form-status" role="alert">
          {error}
        </p>
      )}
      <p className="link-actions">
        <button type="submit" className="button" disabled={busy || !unit || !lawUnit}>
          {t("save")}
        </button>
        <button type="button" className="button button-quiet" onClick={onCancel}>
          {t("cancel")}
        </button>
      </p>
    </form>
  );
}

/** A match is marked by the API with \u0001 ... \u0002; it is shown as <mark>, the rest as text. */
export function Marked({ text }: { text: string }) {
  const parts = text.split(/(\u0001[^\u0002]*\u0002)/);
  return (
    <>
      {parts.map((p, i) =>
        p.startsWith("\u0001") ? <mark key={i}>{p.slice(1, -1)}</mark> : <Fragment key={i}>{p}</Fragment>,
      )}
    </>
  );
}

/** ADR-086 (Brand.md 9.14): search everything the matter holds, by words, without the model. */
export function MatterSearch({
  matterId,
  conversations,
  onView,
}: {
  matterId: string | null; // ADR-090: null = every matter the user can see
  conversations: Conversation[];
  onView?: (citeId: string) => void;
}) {
  const t = useTranslations("matters.search");
  const all = matterId === null;
  const inputId = useId();
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<MatterSearchHit[] | null>(null);
  const [truncated, setTruncated] = useState(false);
  const [failed, setFailed] = useState(false);
  const kindOf = new Map<string, Conversation["kind"]>(conversations.map((c) => [c.id, c.kind]));
  const run = async () => {
    setFailed(false);
    try {
      const r = await searchMatter(matterId, q.trim());
      setHits(r.hits);
      setTruncated(r.truncated);
    } catch {
      setFailed(true);
    }
  };
  return (
    <section aria-labelledby="matter-search">
      {all ? <h2 id="matter-search">{t("allTitle")}</h2> : <h3 id="matter-search">{t("title")}</h3>}
      <form
        role="search"
        className="matter-search"
        onSubmit={(e) => {
          e.preventDefault();
          if (q.trim().length >= 2) void run();
        }}
      >
        <label htmlFor={inputId} className="sr-only">
          {t(all ? "allLabel" : "label")}
        </label>
        <input id={inputId} type="search" value={q} maxLength={200} onChange={(e) => setQ(e.target.value)} placeholder={t("placeholder")} />
        <button type="submit" className="button button-quiet" disabled={q.trim().length < 2}>
          {t("go")}
        </button>
      </form>
      <p className="small muted">{t(all ? "allHelp" : "help")}</p>
      {failed && (
        <p className="form-status" role="alert">
          {t("failed")}
        </p>
      )}
      {hits !== null && (
        <div role="status">
          {hits.length === 0 ? (
            <p className="small muted">{t("none")}</p>
          ) : (
            <>
              <p className="small muted">{t("count", { n: hits.length })}</p>
              <ol className="search-hits">
                {hits.map((h, i) => {
                  const conv = h.conversation_kind ?? (h.conversation_id ? kindOf.get(h.conversation_id) : undefined);
                  return (
                    <li key={`${h.kind}-${i}`} className="search-hit">
                      <p className="small">
                        <span className="badge">{t(`kind.${h.kind}`)}</span> {h.title}
                        {all && h.matter_title && <span className="muted"> · {t("inMatter", { matter: h.matter_title })}</span>}
                      </p>
                      <p className="search-snippet">
                        <Marked text={h.snippet} />
                      </p>
                      {h.cite_id && onView && (
                        <button type="button" className="button button-quiet" onClick={() => onView(h.cite_id!)}>
                          {t("open")}
                        </button>
                      )}
                      {all && h.matter_id && (
                        <Link className="button button-quiet" href={`/asuntos?m=${h.matter_id}`}>
                          {t("openMatter")}
                        </Link>
                      )}
                      {h.conversation_id && conv && (
                        <Link className="button button-quiet" href={`/${PAGE_OF[conv]}?c=${h.conversation_id}`}>
                          {t("openConversation")}
                        </Link>
                      )}
                    </li>
                  );
                })}
              </ol>
              {truncated && <p className="small muted">{t("truncated")}</p>}
            </>
          )}
        </div>
      )}
    </section>
  );
}

