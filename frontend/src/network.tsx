import { shareLink } from "./Saves";
import { txt as saveText } from "./save.ru";
import { Share2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Check, Copy, Maximize2, Minimize2, Wifi } from "lucide-react";
import { QRCodeSVG } from "qrcode.react";
import { Modal } from "./widgets";
import { networkText as t } from "./network.ru";
import "./network.css";

type Network = {
  interfaces: { ip: string; name: string; virtual: boolean }[];
  port: number;
  primary: string | null;
  domain: string | null;
  mdns: string;
};
export function useNetwork(enabled: boolean, visible: boolean) {
  const [info, setInfo] = useState<Network>();
  useEffect(() => {
    if (!enabled) return;
    let dead = false,
      timer: number;
    const controller = new AbortController();
    async function load() {
      try {
        const r = await fetch("/api/network", {
          cache: "no-store",
          signal: controller.signal,
        });
        if (r.ok) {
          const data: Network = await r.json();
          if (!dead) setInfo(data);
        }
      } catch {}
      if (!dead) timer = window.setTimeout(load, visible ? 5000 : 20000);
    }
    load();
    return () => {
      dead = true;
      controller.abort();
      clearTimeout(timer);
    };
  }, [enabled, visible]);
  return info;
}
export function origin(info: Network | undefined, host?: string | null) {
  const url = new URL("/", location.href);
  if (host) url.hostname = host;
  if (info && location.protocol === "http:") url.port = String(info.port);
  return url;
}
export function serverName(info?: Network) {
  return origin(info, info?.domain || info?.primary).host;
}
export function Invite({
  network: n,
  sid,
  close,
}: {
  network?: Network;
  sid: string;
  close: () => void;
}) {
  const [ip, choose] = useState(""),
    [domain, useDomain] = useState(false),
    [zoom, setZoom] = useState(false);
  const [copied, setCopied] = useState(""),
    [manual, setManual] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const options = n?.interfaces || [];
  const address = options.some((row) => row.ip === ip)
    ? ip
    : n?.primary || undefined;
  const byName = domain && !!n?.domain;
  const link = origin(n, byName ? n?.domain : address);
  link.searchParams.set("join", sid);
  const local = ["localhost", "127.0.0.1", "[::1]"].includes(link.hostname);
  const qr = (
    <QRCodeSVG
      size={320}
      className="qr"
      value={link.href}
      marginSize={4}
      level="M"
    />
  );
  async function copy() {
    setManual(false);
    try {
      if (!navigator.clipboard) throw Error();
      await navigator.clipboard.writeText(link.href);
      setCopied(link.href);
    } catch {
      input.current?.select();
      try {
        if (document.execCommand("copy")) setCopied(link.href);
        else setManual(true);
      } catch {
        setManual(true);
      }
    }
  }
  return (
    <Modal title={t.invite} close={() => (zoom ? setZoom(false) : close())}>
      {zoom ? (
        <div className="qr-large">
          <button aria-label={t.shrink} onClick={() => setZoom(false)}>
            {qr}
            <span>
              <Minimize2 />
              {t.shrink}
            </span>
          </button>
          <b>{link.host}</b>
        </div>
      ) : (
        <>
          <p className="invite-note">{t.instructions}</p>
          {n?.domain && (
            <div className="tabs net-tabs">
              <button
                className={!byName ? "current" : ""}
                aria-pressed={!byName}
                onClick={() => useDomain(false)}
              >
                {t.ip}
              </button>
              <button
                className={byName ? "current" : ""}
                aria-pressed={byName}
                onClick={() => useDomain(true)}
              >
                {t.domain}
              </button>
            </div>
          )}
          {!byName &&
            (options.length > 1 || (!n?.primary && options.length > 0)) && (
              <select
                aria-label={t.adapter}
                value={address || ""}
                onChange={(e) => choose(e.target.value)}
              >
                {!n?.primary && <option value="">{t.adapter}</option>}
                {options.map((row) => (
                  <option key={row.ip} value={row.ip}>
                    {row.ip} · {row.name || t.ip}
                    {row.virtual ? " (" + t.virtual + ")" : ""}
                  </option>
                ))}
              </select>
            )}
          <button
            className="qr-open"
            aria-label={t.expand}
            onClick={() => setZoom(true)}
          >
            {qr}
            <Maximize2 />
          </button>
          <h3 className="invite-host">
            <Wifi />
            {link.host}
          </h3>
          {local ? (
            <p className="invite-warning">
              {n?.mdns === "local_only" ? t.localOnly : t.noLan}
            </p>
          ) : n?.domain ? (
            <p className="invite-note">{byName ? t.domainHelp : t.ipHelp}</p>
          ) : n?.mdns === "unavailable" ? (
            <p className="invite-note">{t.unavailable}</p>
          ) : null}
          <input
            aria-label={t.link}
            ref={input}
            readOnly
            value={link.href}
            onClick={(e) => e.currentTarget.select()}
          />
          {manual && <p role="status">{t.manual}</p>}
          <div className="shareActions">
            <button
              className="primary"
              onClick={async () => {
                if (!(await shareLink(link.href))) await copy();
              }}
            >
              <Share2 />
              {saveText.share}
            </button>
            <button className="secondary" onClick={copy}>
              {copied === link.href ? <Check /> : <Copy />}
              {copied === link.href ? t.copied : t.copy}
            </button>
          </div>
        </>
      )}
    </Modal>
  );
}
