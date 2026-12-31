import { ui, format, language, gameLabel } from "./locale";
import { useEffect, useRef, useState } from "react";
import type { ActionOptions, Game, Room, State, Private } from "./api";
import { components } from "./game-ui";
import styles from "./game-ui.css?inline";

type Props = {
  game?: Game;
  display?: boolean;
  events: EventTarget;
  room: Room;
  state: State | null;
  personal: Private | null;
  playerId: string;
  online: boolean;
  action: (payload: object, options?: ActionOptions) => string | undefined;
};
type Instance = { update: (snapshot: object) => void; destroy?: () => void };

export function Board(props: Props) {
  const host = useRef<HTMLDivElement>(null);
  const latest = useRef(props);
  const refresh = useRef<() => void>(() => {});
  const [status, setStatus] = useState<"loading" | "ready" | "error">(
    "loading",
  );
  const [attempt, retry] = useState(0);
  const id = props.game?.id;
  const version = props.game?.version;
  const hasStyles = props.game?.has_styles;
  const supported = props.game?.frontend_api_version === 1;
  const match = props.room.match!.match_id;
  useEffect(() => {
    if (!id) return;
    if (!supported) {
      setStatus("error");
      return;
    }
    const node = host.current!;
    const shadow = node.shadowRoot ?? node.attachShadow({ mode: "open" });
    const controller = new AbortController();
    const { signal } = controller;
    const base = "/api/games/" + encodeURIComponent(id) + "/";
    const suffix =
      "?v=" + encodeURIComponent(version || "") + "&retry=" + attempt;
    let instance: Instance | undefined;
    const cleanup = () => {
      if (signal.aborted) return;
      controller.abort();
      refresh.current = () => {};
      try {
        instance?.destroy?.();
      } catch {
        console.warn("Game cleanup failed", id);
      }
      shadow.replaceChildren();
    };
    function failed(error?: unknown) {
      if (signal.aborted) return;
      console.warn(
        "Game UI failed",
        id,
        error instanceof Error ? error.name : "Invalid module",
      );
      cleanup();
      setStatus("error");
    }
    async function load() {
      setStatus("loading");
      const common = document.createElement("style");
      common.textContent = styles;
      const root = document.createElement("div");
      shadow.replaceChildren(common, root);
      const css = hasStyles
        ? new Promise<void>((resolve, reject) => {
            const link = document.createElement("link");
            link.rel = "stylesheet";
            link.onload = () => resolve();
            link.onerror = reject;
            link.href = base + "frontend/style.css" + suffix;
            shadow.append(link);
          })
        : Promise.resolve();
      const url = base + "frontend/index.js" + suffix;
      const [mod] = await Promise.all([import(/* @vite-ignore */ url), css]);
      if (signal.aborted) return;
      instance = mod.mount(root, {
        version: 1,
        display: !!props.display,
        spectator: !props.room.match!.player_ids.includes(props.playerId),
        signal,
        ui: components(
          signal,
          !props.room.match!.player_ids.includes(props.playerId),
        ),
        language,
        translate: (key: string, fallback: string, params = {}) =>
          format(gameLabel(id!, key, fallback), params),
        on: (type: string, handler: (payload: unknown) => void) => {
          latest.current.events.addEventListener(
            type,
            (e) => {
              if (signal.aborted) return;
              try {
                handler((e as CustomEvent).detail);
              } catch {
                failed();
              }
            },
            { signal },
          );
        },
        asset: (name: string) =>
          base + "assets/" + name.split("/").map(encodeURIComponent).join("/"),
        send: (payload: object, options?: ActionOptions) => {
          const p = latest.current;
          if (
            !signal.aborted &&
            p.online &&
            p.personal &&
            p.room.match?.match_id === match
          )
            return p.action(payload, options);
        },
      });
      if (typeof instance?.update !== "function") throw Error("Missing update");
      refresh.current = () => {
        const { room, state, personal, playerId, online } = latest.current;
        if (!state || signal.aborted || room.match?.match_id !== match) return;
        try {
          const data = {
            state,
            personal,
            playerId,
            online,
            match: room.match,
            players: room.players,
            scores: room.scores,
            participants: room.match.player_ids
              .map((id) => room.players.find((p) => p.id === id))
              .filter(Boolean),
            spectator: !room.match.player_ids.includes(playerId),
            participantScores: Object.fromEntries(
              room.match.player_ids.map((id) => [id, room.scores[id] ?? 0]),
            ),
          };
          instance!.update(JSON.parse(JSON.stringify(data)));
          if (data.spectator) {
            root
              .querySelectorAll<
                | HTMLButtonElement
                | HTMLInputElement
                | HTMLSelectElement
                | HTMLTextAreaElement
              >("button,input,select,textarea")
              .forEach((control) => (control.disabled = true));
          }
          setStatus("ready");
        } catch {
          failed();
        }
      };
      refresh.current();
    }
    load().catch(failed);
    return cleanup;
  }, [language, id, version, hasStyles, match, supported, attempt]);
  useEffect(() => {
    latest.current = props;
    refresh.current();
  }, [props]);
  return (
    <section className="panel board">
      {status === "loading" && <p>{ui.loading}</p>}
      {status === "error" && (
        <>
          <p role="alert">{ui.loadError}</p>
          <button
            className="secondary full"
            onClick={() => retry((n) => n + 1)}
          >
            {ui.retry}
          </button>
        </>
      )}
      <div
        ref={host}
        data-spectator={
          !props.room.match!.player_ids.includes(props.playerId) || undefined
        }
        data-display={props.display || undefined}
        hidden={status !== "ready"}
      />
      {status === "ready" && !props.personal && !props.display && (
        <p>{props.room.match?.kind === "tool" ? ui.watchTool : ui.watch}</p>
      )}
    </section>
  );
}
