"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";
import { ApiError, getLanDevices, pairLanDevice, revokeLanDevice, type LanState } from "@/lib/api";
import { useDateTime } from "@/lib/format";

/** ADR-088 (Brand.md 9.15): LAN mode's devices, for the firm administrator at this PC. Pairing shows
 *  a one-time QR; removing a device ends its access at once. A phone that opens this page is told
 *  that it only works on the PC (the API refuses it, whatever the page shows). */
export function DispositivosView() {
  const t = useTranslations("devices");
  const when = useDateTime();
  const [state, setState] = useState<LanState | null>(null);
  const [blocked, setBlocked] = useState<"pc" | "admin" | null>(null);
  const [failed, setFailed] = useState(false);
  const [pairing, setPairing] = useState<{ link: string; expires: string; qr_svg: string } | null>(null);
  const [pairError, setPairError] = useState<string | null>(null);
  const [confirm, setConfirm] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setState(await getLanDevices());
    } catch (e) {
      if (e instanceof ApiError && e.status === 403) setBlocked(e.code === "lan_pc_only" ? "pc" : "admin");
      else setFailed(true);
    }
  }, []);
  useEffect(() => {
    void load();
  }, [load]);

  const pair = async () => {
    setPairError(null);
    try {
      setPairing(await pairLanDevice());
    } catch (e) {
      setPairError(e instanceof ApiError && e.code === "lan_off" ? t("off") : t("pairFailed"));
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
          {t(blocked === "pc" ? "pcOnly" : "adminOnly")}
        </p>
      )}
      {failed && (
        <p className="form-status" role="alert">
          {t("loadError")}
        </p>
      )}
      {state && (
        <>
          <section aria-labelledby="lan-status">
            <h2 id="lan-status">{t("status")}</h2>
            {state.enabled ? (
              <p>
                {t("on")} <code>{state.url}</code>
              </p>
            ) : (
              <p className="small muted">{t("off")}</p>
            )}
            <p>
              <button type="button" className="button" disabled={!state.enabled} onClick={() => void pair()}>
                {t("pair")}
              </button>
            </p>
            {pairError && (
              <p className="form-status" role="alert">
                {pairError}
              </p>
            )}
            {pairing && (
              <div className="pairing" role="status">
                <img className="pairing-qr" src={`data:image/svg+xml;charset=utf-8,${encodeURIComponent(pairing.qr_svg)}`} alt={t("qrAlt")} width={220} height={220} />
                <p className="small">
                  {t("scan")} <code className="pairing-link">{pairing.link}</code>
                </p>
                <p className="small muted">{t("once", { when: when(pairing.expires) })}</p>
              </div>
            )}
          </section>
          <section aria-labelledby="lan-devices">
            <h2 id="lan-devices">{t("devices")}</h2>
            {state.devices.length === 0 ? (
              <p className="small muted">{t("none")}</p>
            ) : (
              <ul className="matter-items">
                {state.devices.map((d) => (
                  <li key={d.id}>
                    <p>
                      <strong>{d.name}</strong>{" "}
                      <span className="small muted">
                        · {t("seen", { when: when(d.last_seen) })} · {t("expires", { when: when(d.expires) })}
                      </span>
                    </p>
                    {confirm === d.id ? (
                      <p className="small" role="alert">
                        {t("confirm")}{" "}
                        <button
                          type="button"
                          className="button button-quiet"
                          onClick={() => void revokeLanDevice(d.id).then(load, load).finally(() => setConfirm(null))}
                        >
                          {t("remove")}
                        </button>{" "}
                        <button type="button" className="button button-quiet" onClick={() => setConfirm(null)}>
                          {t("keep")}
                        </button>
                      </p>
                    ) : (
                      <button type="button" className="button button-quiet" onClick={() => setConfirm(d.id)}>
                        {t("remove")}
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            )}
            <p className="small muted">{t("help")}</p>
          </section>
        </>
      )}
    </div>
  );
}
