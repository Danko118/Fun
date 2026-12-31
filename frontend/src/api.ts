import { ui } from "./locale";
import { saveErrors, txt } from "./save.ru";
import { useEffect, useState } from "react";

export type Avatar = { id: string; url: string };
export type Profile = { name: string; avatar: string };
export type Auth = { sid: string; pid: string; token: string; admin?: string };
export type Player = {
  id: string;
  display_name: string;
  avatar_id: string | null;
  connected: boolean;
  is_host: boolean;
  reserved: boolean;
};
export type Game = {
  kind: "game" | "tool";
  id: string;
  name: string;
  min_players: number;
  max_players: number;
  category: string;
  author?: string;
  duration_minutes?: number;
  description?: string;
  version: string;
  frontend_api_version: number | null;
  has_styles: boolean;
  has_rules: boolean;
};
export type Result = {
  match_id: string;
  game_id: string;
  points: Record<string, number>;
  winners: string[];
};
export type ActionOptions = { actionId?: string; phaseId?: string };
export type Match = {
  kind: "game" | "tool";
  player_ids: string[];
  phase_guard?: boolean;
  api_version: number;
  game_id: string;
  match_id: string;
  deadline: number | null;
};
export type Applicant = Player & { code: string; expires: number };
export type Room = {
  options: {
    name: string;
    capacity: number;
    locked: boolean;
    approval: boolean;
  };
  tv_code: string;
  id: string;
  players: Player[];
  scores: Record<string, number>;
  match: Match | null;
  last_result: Result | null;
};
export type State = Record<string, unknown>;
export type Private = Record<string, unknown>;
export type Options = {
  default_environment: string | null;
  environments: { id: string; name: string }[];
  settings_schema: {
    properties: Record<
      string,
      {
        title: string;
        type: string;
        default?: string | number | boolean;
        minimum?: number;
        maximum?: number;
        enum?: string[];
      }
    >;
  };
};
export const invitation = new URLSearchParams(location.search).get("join");
export function read<T>(key: string, fallback: T): T {
  try {
    return JSON.parse(localStorage.getItem("fun." + key) || "null") ?? fallback;
  } catch {
    return fallback;
  }
}
export function save(key: string, value: unknown) {
  try {
    localStorage.setItem("fun." + key, JSON.stringify(value));
  } catch {}
}
export class MissingSession extends Error {}
export async function api<T>(
  url: string,
  body?: unknown,
  admin?: string,
): Promise<T> {
  const res = await fetch("/api/" + url, {
    method: body === undefined ? "GET" : "POST",
    headers: {
      "Content-Type": "application/json",
      ...(admin ? { "X-Admin-Token": admin } : {}),
    },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const info = await res.json().catch(() => ({}));
    if (res.status === 404 && info.detail === "Session not found")
      throw new MissingSession(txt.missing);
    if (
      typeof info.detail === "string" &&
      Object.hasOwn(saveErrors, info.detail)
    )
      throw Error(saveErrors[info.detail]);
    const roomErrors: Record<string, string> = {
      "game.roster": ui.rosterChanged,
      "room.full": ui.roomFull,
      "room.locked": ui.roomLocked,
      "room.capacity": ui.capacityError,
      "room.transfer": ui.transferError,
    };
    if (
      typeof info.detail === "string" &&
      Object.hasOwn(roomErrors, info.detail)
    )
      throw Error(roomErrors[info.detail]);
    const messages: Record<number, string> = {
      400: ui.checkCount,
      403: ui.denied,
      404: ui.missing,
      409: ui.wait,
      422: ui.checkData,
      500: ui.moduleError,
    };
    throw new Error(
      info.detail === "Invalid number of connected players"
        ? messages[400]
        : messages[res.status] || ui.unavailable,
    );
  }
  return res.json();
}

export function useRoom(
  auth: Auth | null,
  exit: (message: string) => void,
  notify: (message: string) => void,
  setAuth: (a: Auth) => void,
) {
  const [requests, setRequests] = useState<Applicant[]>([]);
  useEffect(() => {
    if (!requests.length) return;
    const timeout = setTimeout(
      () => setRequests((list) => list.filter((x) => x.expires > Date.now())),
      Math.max(1, Math.min(...requests.map((x) => x.expires)) - Date.now()),
    );
    return () => clearTimeout(timeout);
  }, [requests]);
  const [recovering, setRecovering] = useState(false);
  const [events] = useState(() => new EventTarget());
  const [room, setRoom] = useState<Room | null>(null),
    [online, setOnline] = useState(false),
    [ws, setWs] = useState<WebSocket | null>(null);
  const [state, setState] = useState<State | null>(null),
    [personal, setPersonal] = useState<Private | null>(null);
  const [results, setResults] = useState<Result[]>([]),
    [finished, setFinished] = useState<Result | null>(null);
  const [replaced, setReplaced] = useState(false),
    [retry, setRetry] = useState(0);
  useEffect(() => {
    setRequests([]);
    setRecovering(false);
    if (!auth) {
      setRoom(null);
      setResults([]);
      setFinished(null);
      setReplaced(false);
      return;
    }
    let dead = false,
      socket: WebSocket,
      timer: number,
      delay = 700;
    const path = "sessions/" + auth.sid;
    let lastSeen = Date.now(),
      probe: AbortController | undefined;
    const heartbeat = () => {
      if (dead || !socket) return;
      if (socket.readyState === WebSocket.OPEN) {
        if (Date.now() - lastSeen > 25000) {
          setOnline(false);
          socket.close(4000);
        } else
          socket.send(JSON.stringify({ type: "session.ping", payload: {} }));
      } else if (
        socket.readyState === WebSocket.CONNECTING &&
        Date.now() - lastSeen > 12000
      ) {
        socket.close();
      }
    };
    const tick = window.setInterval(heartbeat, 7000);
    const wake = () => {
      if (dead || document.hidden) return;
      if (socket?.readyState === WebSocket.CLOSED) {
        probe?.abort();
        clearTimeout(timer);
        open(auth!);
      } else heartbeat();
    };
    const offline = () => {
      if (dead) return;
      setOnline(false);
      setRecovering(true);
      socket?.close(4000);
    };
    window.addEventListener("offline", offline);
    window.addEventListener("online", wake);
    document.addEventListener("visibilitychange", wake);
    function open(a: Auth) {
      if (dead) return;
      const link = new URL("/ws/" + a.sid, location.href);
      link.protocol = location.protocol === "https:" ? "wss:" : "ws:";
      link.search = new URLSearchParams({
        player_id: a.pid,
        token: a.token,
      }).toString();
      lastSeen = Date.now();
      const current = (socket = new WebSocket(link));
      socket.onmessage = (e) => {
        if (dead || current !== socket) return;
        lastSeen = Date.now();
        const { type, payload: p } = JSON.parse(e.data);
        const update = (fn: (r: Room) => Room) =>
          setRoom((r) => (r ? fn(r) : r));
        switch (type) {
          case "session.control": {
            const next = { ...a, admin: p.admin_token };
            save("room." + a.sid, next);
            setAuth(next);
            setRequests(
              p.requests.map((x: Applicant & { expires_in: number }) => ({
                ...x,
                expires: Date.now() + 1000 * x.expires_in,
              })),
            );
            break;
          }
          case "session.options":
            update((r) => ({ ...r, options: p }));
            break;
          case "session.host":
            update((r) => ({
              ...r,
              players: r.players.map((x) => ({
                ...x,
                is_host: x.id === p.player_id,
              })),
            }));
            if (p.player_id === a.pid) notify(ui.promoted);
            else {
              const next = { ...a, admin: undefined };
              save("room." + a.sid, next);
              setAuth(next);
              setRequests([]);
            }
            break;
          case "session.snapshot":
            if (
              !p.session.players.find((x: Player) => x.id === a.pid)?.is_host &&
              a.admin
            ) {
              const next = { ...a, admin: undefined };
              save("room." + a.sid, next);
              setAuth(next);
              setRequests([]);
            }
            setRoom(p.session);
            setState(p.game_state);
            setPersonal(p.private_state);
            setRecovering(false);
            setOnline(true);
            setWs(socket);
            delay = 700;
            api<{ results: Result[] }>(path + "/results")
              .then(({ results }) => {
                if (!dead)
                  setResults((old) =>
                    old.length > results.length ? old : results,
                  );
              })
              .catch(() => {});
            break;
          case "seat.requested":
            notify(txt.requested);
            break;
          case "player.updated":
          case "player.joined":
          case "player.disconnected":
          case "player.reconnected":
            update((r) => ({
              ...r,
              players: r.players.some((x) => x.id === p.player.id)
                ? r.players.map((x) => (x.id === p.player.id ? p.player : x))
                : [...r.players, p.player],
            }));
            break;
          case "player.left":
          case "player.kicked":
            update((r) => ({
              ...r,
              match: r.match
                ? {
                    ...r.match,
                    player_ids: r.match.player_ids.filter(
                      (id) => id !== p.player_id,
                    ),
                  }
                : null,
              players: r.players.filter((x) => x.id !== p.player_id),
            }));
            break;
          case "session.scores":
            update((r) => ({ ...r, scores: p.scores }));
            break;
          case "game.started":
            setFinished(null);
            setState(null);
            setPersonal(null);
            update((r) => ({ ...r, match: p }));
            break;
          case "game.timer":
            update((r) => ({
              ...r,
              match: r.match ? { ...r.match, deadline: p.deadline } : null,
            }));
            break;
          case "game.ack":
            if (p.code !== "accepted")
              notify(
                p.code === "action_limit" ? ui.actionLimit : ui.invalidAction,
              );
            events.dispatchEvent(new CustomEvent(type, { detail: p }));
            break;
          case "game.state":
            setState(p);
            break;
          case "game.private_state":
            setPersonal(p);
            break;
          case "game.finished":
            setFinished(p);
            setResults((old) =>
              old.some((x) => x.match_id === p.match_id) ? old : [...old, p],
            );
            break;
          case "game.stopped":
            update((r) => ({ ...r, match: null }));
            setState(null);
            setPersonal(null);
            if (p.reason === "error") notify(ui.gameError);
            break;
          case "session.ended":
            dead = true;
            exit(ui.ended);
            break;
          default:
            if (type.startsWith("game."))
              events.dispatchEvent(new CustomEvent(type, { detail: p }));
            break;
          case "error":
            notify(ui.invalidAction);
            break;
        }
      };
      socket.onclose = async (e) => {
        if (dead || socket !== current) return;
        setRecovering(true);
        setOnline(false);
        setWs(null);
        if (e.code === 4001) {
          dead = true;
          setReplaced(true);
          return;
        }
        if ([4002, 4003, 4004].includes(e.code)) {
          exit(
            e.code === 4002 ? ui.kicked : e.code === 4004 ? ui.left : ui.ended,
          );
          return;
        }
        const controller = (probe = new AbortController());
        const timeout = window.setTimeout(() => controller.abort(), 3500);
        try {
          const check = await fetch("/api/" + path + "/rejoin", {
            signal: controller.signal,
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ player_id: a.pid, rejoin_token: a.token }),
          });
          if (dead || socket !== current) return;
          if ([403, 404, 422].includes(check.status)) {
            exit(ui.expired);
            return;
          }
        } catch {
        } finally {
          clearTimeout(timeout);
        }
        if (!dead && socket === current) {
          timer = window.setTimeout(() => open(a), delay);
          delay = Math.min(5000, delay * 2);
        }
      };
    }
    open(auth);
    return () => {
      dead = true;
      clearTimeout(timer);
      clearInterval(tick);
      probe?.abort();
      window.removeEventListener("offline", offline);
      window.removeEventListener("online", wake);
      document.removeEventListener("visibilitychange", wake);
      socket?.close();
      setOnline(false);
      setWs(null);
    };
  }, [auth?.sid, auth?.pid, auth?.token, retry]);
  function action(payload: object, options: ActionOptions = {}) {
    if (ws?.readyState !== WebSocket.OPEN || !room?.match) return;
    const actionId =
      options.actionId ??
      Array.from(crypto.getRandomValues(new Uint8Array(16)), (x) =>
        x.toString(16).padStart(2, "0"),
      ).join("");
    ws.send(
      JSON.stringify({
        type: "game.action",
        match_id: room.match.match_id,
        action_id: actionId,
        phase_id:
          options.phaseId ??
          (room.match.phase_guard ? state?.phase_id : undefined),
        payload,
      }),
    );
    return actionId;
  }
  return {
    room,
    requests,
    online,
    state,
    personal,
    results,
    finished,
    setFinished,
    recovering,
    replaced,
    resume: () => {
      setReplaced(false);
      setRetry((v) => v + 1);
    },
    events,
    action,
  };
}
