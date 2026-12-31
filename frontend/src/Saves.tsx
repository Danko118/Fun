import { language, ui } from "./locale";
import { MissingSession } from "./api";
import { useEffect, useRef, useState } from "react";
import {
  Archive,
  Share2,
  Download,
  Copy,
  Trash2,
  FolderOpen,
  Check,
  ArrowRight,
  KeyRound,
} from "lucide-react";
import {
  api,
  read,
  type Player,
  type Avatar,
  type Room,
  type Auth,
} from "./api";
import { Modal } from "./widgets";
import { txt as t } from "./save.ru";
import "./saves.css";

type Seat = {
  id: string;
  display_name: string;
  score: number;
  avatar_id: string | null;
};
type Summary = {
  saved_at: string;
  players: Seat[];
  games_played: number;
  host_id: string;
};
type Backup = Summary & { data: string };
type Stored = Backup & { sid: string };
type Credentials = {
  session_id: string;
  admin_token: string;
  rejoin_token: string;
  host_player: Player;
};
export type Login = (auth: Auth, player: Player) => void;
const recent = () => read<Stored[]>("saves", []);
const date = (s: string) =>
  new Date(s).toLocaleString(language, {
    dateStyle: "medium",
    timeStyle: "short",
  });
function persist(items: Stored[]) {
  try {
    localStorage.setItem("fun.saves", JSON.stringify(items));
    return true;
  } catch {
    return false;
  }
}
function error(e: unknown) {
  return e instanceof TypeError ? t.unavailable : (e as Error).message;
}

function fileOf(b: Backup) {
  return new File(
    [b.data],
    "Fun-" + b.saved_at.slice(0, 19).replaceAll(":", "-") + ".fun",
    { type: "text/plain" },
  );
}
function download(file: File) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(file);
  a.download = file.name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 30000);
}
export async function shareLink(url: string) {
  if (!navigator.share) return false;
  try {
    await navigator.share({ title: t.invite, url });
    return true;
  } catch (e) {
    return (e as Error).name === "AbortError";
  }
}

export function SaveDialog({
  auth,
  close,
  finish,
}: {
  auth: Auth;
  close: () => void;
  finish?: () => void;
}) {
  const [backup, set] = useState<Backup>(),
    [note, tell] = useState(""),
    [saved, stored] = useState(false),
    [fail, setFail] = useState("");
  const input = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    let active = true;
    api<Backup>("sessions/" + auth.sid + "/save", {}, auth.admin)
      .then((b) => {
        if (!active) return;
        set(b);
        stored(
          persist(
            [
              { ...b, sid: auth.sid },
              ...recent().filter((i) => i.sid !== auth.sid),
            ].slice(0, 5),
          ),
        );
      })
      .catch((e) => {
        if (active) setFail(error(e));
      });
    return () => {
      active = false;
    };
  }, [auth]);
  async function share(b: Backup) {
    const file = fileOf(b);
    if (navigator.share) {
      try {
        const data = navigator.canShare?.({ files: [file] })
          ? { files: [file] }
          : { text: b.data };
        await navigator.share({ title: t.copyTitle, ...data });
        tell(t.shared);
        return;
      } catch (e) {
        if ((e as Error).name === "AbortError") return;
      }
    }
    download(file);
    tell(t.fallback);
  }
  async function copy(b: Backup) {
    try {
      await navigator.clipboard.writeText(b.data);
      tell(t.pasted);
    } catch {
      input.current?.select();
      try {
        tell(document.execCommand("copy") ? t.pasted : t.manual);
      } catch {
        tell(t.manual);
      }
    }
  }
  return (
    <Modal title={t.saveTitle} close={close}>
      {backup ? (
        <div className="saveBox">
          <div className="saveLine">
            <Archive />
            <div>
              <b>{date(backup.saved_at)}</b>
              <small>
                {t.persons}: {backup.players.length} · {t.games}:{" "}
                {backup.games_played}
              </small>
            </div>
          </div>
          <p className={saved ? "success" : "warn"}>
            {saved ? t.saved : t.failed}
          </p>
          <p>{t.privacy}</p>
          <button className="primary full" onClick={() => share(backup)}>
            <Share2 />
            {t.share}
          </button>
          <button
            className="secondary full"
            onClick={() => download(fileOf(backup))}
          >
            <Download />
            {t.file}
          </button>
          <textarea
            aria-label={t.code}
            ref={input}
            value={backup.data}
            readOnly
            onClick={(e) => e.currentTarget.select()}
          />
          <button className="outline full" onClick={() => copy(backup)}>
            <Copy />
            {t.copy}
          </button>
          {note && <p role="status">{note}</p>}
          {finish && (
            <button className="danger full" onClick={finish}>
              {t.end}
            </button>
          )}
        </div>
      ) : (
        <p>{fail || t.loading}</p>
      )}
    </Modal>
  );
}

export function RestoreDialog({
  avatars,
  enter,
  close,
}: {
  avatars: Avatar[];
  enter: Login;
  close: () => void;
}) {
  const [items, setItems] = useState(recent),
    [text, setText] = useState(""),
    [preview, setPreview] = useState<Summary>(),
    [host, setHost] = useState(""),
    [busy, setBusy] = useState(false),
    [notice, tell] = useState("");
  const input = useRef<HTMLInputElement>(null);
  async function check(value: string | File) {
    tell("");
    setBusy(true);
    try {
      if ((typeof value === "string" ? value.length : value.size) > 1048576)
        throw Error(t.limit);
      const data = (
        typeof value === "string" ? value : await value.text()
      ).trim();
      const info = await api<Summary>("saves/preview", { data });
      setText(data);
      setPreview(info);
      setHost(info.host_id);
    } catch (e) {
      tell(error(e));
    } finally {
      setBusy(false);
    }
  }
  async function restore() {
    setBusy(true);
    tell("");
    try {
      const r = await api<Credentials>("saves/restore", {
        data: text,
        host_id: host,
      });
      enter(
        {
          sid: r.session_id,
          pid: r.host_player.id,
          admin: r.admin_token,
          token: r.rejoin_token,
        },
        r.host_player,
      );
    } catch (e) {
      tell(error(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal title={t.restore} close={close}>
      <div className="saveBox">
        {preview ? (
          <>
            <p>
              {date(preview.saved_at)} · {t.games}: {preview.games_played}
            </p>
            <h3>{t.asHost}</h3>
            <p>{t.hint}</p>
            {preview.players.map((p) => (
              <SeatButton
                key={p.id}
                seat={p}
                avatars={avatars}
                selected={p.id === host}
                choose={() => setHost(p.id)}
              />
            ))}
            <button className="primary full" disabled={busy} onClick={restore}>
              {t.newRoom}
              <ArrowRight />
            </button>
            <button
              className="link full"
              disabled={busy}
              onClick={() => {
                setPreview(undefined);
                tell("");
              }}
            >
              {t.back}
            </button>
          </>
        ) : (
          <>
            <input
              ref={input}
              hidden
              style={{ display: "none" }}
              type="file"
              accept=".fun,text/plain"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) check(f);
                e.target.value = "";
              }}
            />
            <button
              className="primary full"
              disabled={busy}
              onClick={() => input.current?.click()}
            >
              <FolderOpen />
              {t.open}
            </button>
            <textarea
              aria-label={t.code}
              placeholder={t.empty}
              value={text}
              onChange={(e) => setText(e.target.value)}
            />
            <button
              className="secondary full"
              disabled={busy || !text.trim()}
              onClick={() => check(text)}
            >
              {t.preview}
            </button>
            {items.length > 0 && (
              <>
                <h3>{t.recent}</h3>
                {items.map((i) => (
                  <div key={i.sid} className="savedRow">
                    <button disabled={busy} onClick={() => check(i.data)}>
                      <div>
                        {date(i.saved_at)}
                        <small>
                          {i.players.map((p) => p.display_name).join(", ")}
                        </small>
                      </div>
                    </button>
                    <button
                      className="icon"
                      aria-label={t.del}
                      onClick={() => {
                        if (confirm(t.confirmDelete)) {
                          const next = items.filter((x) => x.sid !== i.sid);
                          if (persist(next)) setItems(next);
                          else tell(t.failed);
                        }
                      }}
                    >
                      <Trash2 />
                    </button>
                  </div>
                ))}
              </>
            )}
            <p>{t.storage}</p>
          </>
        )}
        {notice && (
          <p role="alert" className="errorBanner">
            {notice}
          </p>
        )}
      </div>
    </Modal>
  );
}

function SeatButton({
  seat,
  avatars,
  selected,
  choose,
}: {
  seat: Seat;
  avatars: Avatar[];
  selected?: boolean;
  choose: () => void;
}) {
  return (
    <button
      type="button"
      className="seat"
      aria-pressed={selected}
      onClick={choose}
    >
      <img
        className="avatar"
        alt=""
        src={
          avatars.find((a) => a.id === seat.avatar_id)?.url || avatars[0]?.url
        }
      />
      <b>{seat.display_name}</b>
      <span>{seat.score}</span>
      {selected ? <Check /> : <ArrowRight />}
    </button>
  );
}

export function ApproveDialog({
  player,
  auth,
  close,
}: {
  player: Player;
  auth: Auth;
  close: () => void;
}) {
  const [code, setCode] = useState(""),
    [busy, setBusy] = useState(false),
    [notice, tell] = useState("");
  return (
    <Modal title={t.approveTitle} close={close}>
      <form
        className="saveBox"
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          try {
            await api(
              "sessions/" + auth.sid + "/claims/approve",
              { player_id: player.id, code },
              auth.admin,
            );
            close();
          } catch (e) {
            tell(error(e));
            setBusy(false);
          }
        }}
      >
        <h3>
          <KeyRound />
          {player.display_name}
        </h3>
        <p>{t.enterCode}</p>
        <input
          aria-label={t.prompt}
          autoFocus
          inputMode="numeric"
          className="pin"
          maxLength={6}
          value={code}
          onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
        />
        {notice && (
          <p role="alert" className="errorBanner">
            {notice}
          </p>
        )}
        <button disabled={busy || code.length !== 6} className="primary full">
          {t.confirm}
        </button>
      </form>
    </Modal>
  );
}

export type Claim = {
  pending?: boolean;
  ticket: string;
  code: string;
  pid: string;
  name: string;
};
export function cacheTicket(sid: string, claim: Claim | null) {
  try {
    if (claim)
      sessionStorage.setItem("fun.claim." + sid, JSON.stringify(claim));
    else sessionStorage.removeItem("fun.claim." + sid);
  } catch {}
}
function loadTicket(sid: string): Claim | null {
  try {
    return JSON.parse(sessionStorage.getItem("fun.claim." + sid) || "null");
  } catch {
    return null;
  }
}
export function Seats({
  incoming,
  clearIncoming,
  sid,
  avatars,
  enter,
  children,
}: {
  sid: string;
  avatars: Avatar[];
  enter: Login;
  incoming?: Claim;
  clearIncoming: () => void;
  children: React.ReactNode;
}) {
  const [ticket, setTicket] = useState(() => incoming || loadTicket(sid)),
    [room, setRoom] = useState<Room>(),
    [fresh, setFresh] = useState(false),
    [notice, tell] = useState(""),
    [busy, setBusy] = useState(false);
  const [seconds, setSeconds] = useState(300);
  useEffect(() => {
    let dead = false,
      timer: number;
    async function poll() {
      try {
        if (ticket) {
          const r = await api<{
            status: string;
            player: Player;
            expires_in: number;
          }>("sessions/" + sid + "/claims/status", {
            player_id: ticket.pid,
            ticket: ticket.ticket,
          });
          if (dead) return;
          if (r.status === "approved") {
            cacheTicket(sid, null);
            clearIncoming();
            enter({ sid, pid: r.player.id, token: ticket.ticket }, r.player);
            return;
          }
          if (r.status === "expired") {
            cacheTicket(sid, null);
            clearIncoming();
            setTicket(null);
            tell(ticket.pending ? ui.rejected : t.lost);
            return;
          }
          setSeconds(r.expires_in);
          tell("");
        } else {
          const next = await api<Room>("sessions/" + sid);
          if (dead) return;
          setRoom(next);
          if (!next.players.some((p) => p.reserved)) return;
        }
      } catch (e) {
        if (dead) return;
        if (e instanceof MissingSession) {
          cacheTicket(sid, null);
          clearIncoming();
          setTicket(null);
          setRoom(undefined);
          tell(t.missing);
          return;
        }
        tell(t.waitOffline);
      }
      if (!dead) timer = window.setTimeout(poll, ticket ? 1300 : 4500);
    }
    poll();
    return () => {
      dead = true;
      clearTimeout(timer);
    };
  }, [ticket, sid]);
  async function claim(p: Player) {
    if (busy) return;
    setBusy(true);
    tell("");
    try {
      const r = await api<{ ticket: string; code: string; expires_in: number }>(
        "sessions/" + sid + "/claims",
        { player_id: p.id },
      );
      const c = {
        ticket: r.ticket,
        code: r.code,
        pid: p.id,
        name: p.display_name,
      };
      cacheTicket(sid, c);
      setSeconds(r.expires_in);
      setTicket(c);
    } catch (e) {
      tell(error(e));
    } finally {
      setBusy(false);
    }
  }
  if (ticket)
    return (
      <div className="saveBox pending">
        <h3>{ticket.name}</h3>
        <p>{ticket.pending ? ui.pendingGuest : t.showCode}</p>
        <output className="pin">{ticket.code}</output>
        <p role="status">
          {notice || t.wait} · {Math.floor(seconds / 60)}:
          {String(seconds % 60).padStart(2, "0")}
        </p>
        <button
          type="button"
          className="link full"
          disabled={busy}
          onClick={async () => {
            setBusy(true);
            try {
              const response = await api<{ status: string; player?: Player }>(
                "sessions/" + sid + "/claims/cancel",
                { player_id: ticket.pid, ticket: ticket.ticket },
              );
              cacheTicket(sid, null);
              clearIncoming();
              if (response.status === "approved" && response.player) {
                enter(
                  { sid, pid: ticket.pid, token: ticket.ticket },
                  response.player,
                );
                return;
              }
              setTicket(null);
              tell("");
            } catch (e) {
              tell(error(e));
            } finally {
              setBusy(false);
            }
          }}
        >
          {ticket.pending ? ui.cancel : t.change}
        </button>
      </div>
    );
  if (!room) return <p>{notice || t.loading}</p>;
  const free = room.players.filter((p) => p.reserved);
  if (!free.length)
    return (
      <>
        {notice && <p>{notice}</p>}
        {children}
      </>
    );
  if (fresh)
    return (
      <>
        {notice && <p>{notice}</p>}
        {children}
        <button
          type="button"
          className="link full"
          onClick={() => setFresh(false)}
        >
          {t.seats}
        </button>
      </>
    );
  return (
    <div className="saveBox">
      <h3>{t.seats}</h3>
      <p>{room.match ? t.active : t.sharedSeats}</p>
      {free.map((p) => (
        <SeatButton
          key={p.id}
          avatars={avatars}
          seat={{ ...p, score: room.scores[p.id] }}
          choose={() => claim(p)}
        />
      ))}
      {notice && <p role="alert">{notice}</p>}
      <button
        type="button"
        disabled={busy}
        className="link full"
        onClick={() => setFresh(true)}
      >
        {t.more}
      </button>
    </div>
  );
}
