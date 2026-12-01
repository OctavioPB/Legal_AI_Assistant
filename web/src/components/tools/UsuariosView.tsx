"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useId, useState } from "react";
import { ApiError, addFirmUser, getFirmUsers, setFirmUser, type FirmUser, type FirmUsers } from "@/lib/api";

const ERRORS = ["seats_exhausted", "email_taken", "admin_cannot_be_disabled", "user_not_found"] as const;

/** ADR-089 (Brand.md 9.16): the firm administrator's users. One administrator per firm (ADR-072);
 *  the administrator adds members, disables and re-enables them and resets passwords. A new
 *  password is shown ONCE, to hand over in person; nothing is emailed (no mail provider). */
export function UsuariosView() {
  const t = useTranslations("firmUsers");
  const tl = useTranslations("lang");
  const ids = { name: useId(), email: useId(), lang: useId() };
  const [data, setData] = useState<FirmUsers | null>(null);
  const [blocked, setBlocked] = useState(false);
  const [failed, setFailed] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [shown, setShown] = useState<{ email: string; password: string } | null>(null);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [lang, setLang] = useState<"es-MX" | "en-US">("es-MX");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setData(await getFirmUsers());
    } catch (e) {
      if (e instanceof ApiError && e.status === 403) setBlocked(true);
      else setFailed(true);
    }
  }, []);
  useEffect(() => {
    void load();
  }, [load]);

  const refuse = (e: unknown) => {
    const code = e instanceof ApiError ? e.code : "";
    setError((ERRORS as readonly string[]).includes(code) ? t(`errors.${code}`) : t("errors.failed"));
  };
  const add = async () => {
    setBusy(true);
    setError(null);
    setShown(null);
    try {
      const r = await addFirmUser({ email: email.trim().toLowerCase(), display_name: name.trim(), preferred_language: lang });
      setShown({ email: r.user.email, password: r.password });
      setName("");
      setEmail("");
      await load();
    } catch (e) {
      refuse(e);
    } finally {
      setBusy(false);
    }
  };
  const act = async (u: FirmUser, action: "disable" | "enable" | "reset-password") => {
    setError(null);
    setShown(null);
    try {
      const r = await setFirmUser(u.email, action);
      if ("password" in r) setShown({ email: r.user.email, password: r.password });
      await load();
    } catch (e) {
      refuse(e);
    }
  };

  return (
    <div className="tool-page">
      <header className="tool-head">
        <h1>{t("title")}</h1>
        <p className="muted">{t("intro")}</p>
      </header>
      {blocked && (
        <p className="reform-notice" role="note">
          {t("adminOnly")}
        </p>
      )}
      {failed && (
        <p className="form-status" role="alert">
          {t("loadError")}
        </p>
      )}
      {error && (
        <p className="form-status" role="alert">
          {error}
        </p>
      )}
      {shown && (
        <div className="password-once" role="status">
          <p>
            {t("passwordFor", { email: shown.email })} <code>{shown.password}</code>
          </p>
          <p className="small">{t("passwordOnce")}</p>
        </div>
      )}
      {data && (
        <>
          <p className="small">
            {data.seats === null
              ? t("unlimited", { active: data.active })
              : t("seats", { plan: data.plan ?? "", active: data.active, seats: data.seats, available: data.available ?? 0 })}
          </p>
          <section aria-labelledby="firm-users-list">
            <h2 id="firm-users-list">{t("list")}</h2>
            <ul className="matter-items">
              {data.users.map((u) => (
                <li key={u.id}>
                  <p>
                    <strong>{u.display_name}</strong> <span className="small muted">· {u.email}</span>{" "}
                    <span className="badge">{t(`role.${u.role}`)}</span>{" "}
                    {u.status === "disabled" && <span className="badge badge-warn">{t("disabled")}</span>}
                  </p>
                  {u.role === "member" && (
                    <p className="small">
                      {u.status === "active" ? (
                        <button type="button" className="button button-quiet" onClick={() => void act(u, "disable")}>
                          {t("disable")}
                        </button>
                      ) : (
                        <button type="button" className="button button-quiet" onClick={() => void act(u, "enable")}>
                          {t("enable")}
                        </button>
                      )}{" "}
                      <button type="button" className="button button-quiet" onClick={() => void act(u, "reset-password")}>
                        {t("reset")}
                      </button>
                    </p>
                  )}
                </li>
              ))}
            </ul>
            <p className="small muted">{t("adminHelp")}</p>
          </section>
          <section aria-labelledby="firm-users-add">
            <h2 id="firm-users-add">{t("add")}</h2>
            <form
              className="link-form"
              onSubmit={(e) => {
                e.preventDefault();
                void add();
              }}
            >
              <div className="field">
                <label htmlFor={ids.name}>{t("name")}</label>
                <input id={ids.name} value={name} maxLength={120} required onChange={(e) => setName(e.target.value)} />
              </div>
              <div className="field">
                <label htmlFor={ids.email}>{t("email")}</label>
                <input id={ids.email} type="email" value={email} maxLength={254} required onChange={(e) => setEmail(e.target.value)} />
              </div>
              <div className="field">
                <label htmlFor={ids.lang}>{t("language")}</label>
                <select id={ids.lang} value={lang} onChange={(e) => setLang(e.target.value as "es-MX" | "en-US")}>
                  <option value="es-MX">{tl("es-MX")}</option>
                  <option value="en-US">{tl("en-US")}</option>
                </select>
              </div>
              <p>
                <button type="submit" className="button" disabled={busy || !name.trim() || !email.trim() || data.available === 0}>
                  {t("create")}
                </button>
              </p>
              {data.available === 0 && <p className="small muted">{t("errors.seats_exhausted")}</p>}
            </form>
          </section>
        </>
      )}
    </div>
  );
}
