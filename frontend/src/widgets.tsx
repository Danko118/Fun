import { ui, format, gameLabel } from "./locale";
import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  Check,
  Crown,
  Gamepad2,
  Play,
  Star,
  X,
  Users,
  Trophy,
} from "lucide-react";
import {
  api,
  type Avatar,
  type Profile,
  type Game,
  type Options,
  type Room,
  type Result,
} from "./api";

export function Logo() {
  return (
    <div className="logo" aria-label="Fun">
      Fun
      <i />
      <b />
    </div>
  );
}
export function Modal({
  title,
  children,
  close,
}: {
  title: string;
  children: ReactNode;
  close: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog
      ref={ref}
      aria-label={title}
      onCancel={close}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
    >
      <section>
        <header>
          <h2>{title}</h2>
          <button className="icon" aria-label={ui.close} onClick={close}>
            <X />
          </button>
        </header>
        {children}
      </section>
    </dialog>
  );
}

export function ProfileFields({
  avatars,
  value,
  set,
}: {
  avatars: Avatar[];
  value: Profile;
  set: (p: Profile) => void;
}) {
  return (
    <>
      <label>
        {ui.name}
        <input
          autoComplete="nickname"
          maxLength={24}
          placeholder={ui.nameHint}
          value={value.name}
          onChange={(e) => set({ ...value, name: e.target.value })}
        />
      </label>
      <div className="caption">{ui.pick}</div>
      <div className="avatars">
        {avatars.map((a, i) => (
          <button
            type="button"
            aria-label={format(ui.avatar, { number: i + 1 })}
            aria-pressed={a.id === value.avatar}
            key={a.id}
            onClick={() => set({ ...value, avatar: a.id })}
          >
            <img src={a.url} alt="" />
            {a.id === value.avatar && <Check size={16} />}
          </button>
        ))}
      </div>
    </>
  );
}

export function Cover({ id }: { id: string }) {
  const [missing, set] = useState(false);
  return (
    <span className="cover">
      {missing ? (
        <Gamepad2 />
      ) : (
        <img
          src={"/api/games/" + encodeURIComponent(id) + "/cover"}
          alt=""
          onError={() => set(true)}
        />
      )}
    </span>
  );
}
export function Setup({
  game,
  players,
  start,
  busy,
}: {
  game: Game;
  players: Room["players"];
  start?: (settings: object) => void;
  busy: boolean;
}) {
  const [opts, setOpts] = useState<Options>(),
    [env, setEnv] = useState(""),
    [error, setError] = useState(false);
  const [settings, set] = useState<Record<string, unknown>>({});
  useEffect(() => {
    api<Options>("games/" + game.id + "/options")
      .then((o) => {
        setOpts(o);
        setEnv(o.default_environment || "");
        set(
          Object.fromEntries(
            Object.entries(o.settings_schema.properties).map(([k, v]) => [
              k,
              v.default,
            ]),
          ),
        );
      })
      .catch(() => setError(true));
  }, [game.id]);
  const connected = players.filter((p) => p.connected);
  const [picked, pick] = useState(() => connected.map((p) => p.id));
  const ids = connected.filter((p) => picked.includes(p.id)).map((p) => p.id);
  const count = ids.length;
  const stale = count !== picked.length;
  const valid =
    !stale && count >= game.min_players && count <= game.max_players;
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (valid && !busy)
          start?.({ player_ids: ids, settings, environment_id: env || null });
      }}
    >
      <div className="row intro">
        <Cover id={game.id} />
        <div>
          {game.description}
          <small>
            <Users size={16} /> {game.min_players}–{game.max_players}{" "}
            {ui.playerUnit}
          </small>
        </div>
      </div>
      {game.kind === "tool" && (
        <p className="toolNote">
          {ui.tool} · {ui.toolHelp}
        </p>
      )}
      <Rules game={game} />
      {game.frontend_api_version !== 1 && <p role="status">{ui.unsupported}</p>}
      {error && <p>{ui.optionsFailed}</p>}
      {opts && start && (
        <>
          <fieldset className="roster">
            <legend>
              {ui.participants} · {count} / {connected.length}
            </legend>
            <div className="row">
              <button
                type="button"
                className="link"
                onClick={() => pick(connected.map((p) => p.id))}
              >
                {ui.everyone}
              </button>
              <button type="button" className="link" onClick={() => pick([])}>
                {ui.nobody}
              </button>
            </div>
            <div className="seatsList">
              {connected.map((p) => (
                <label key={p.id}>
                  <input
                    type="checkbox"
                    checked={picked.includes(p.id)}
                    onChange={(e) =>
                      pick(
                        e.target.checked
                          ? [...ids, p.id]
                          : ids.filter((id) => id !== p.id),
                      )
                    }
                  />
                  <span>{p.display_name}</span>
                  {p.is_host && <small>{ui.host}</small>}
                </label>
              ))}
            </div>
            <small>{ui.notPlaying}</small>
            {stale && <p role="alert">{ui.rosterChanged}</p>}
          </fieldset>
          {opts.environments.length > 0 && (
            <label>
              {ui.pack}
              <select value={env} onChange={(e) => setEnv(e.target.value)}>
                {opts.environments.map((x) => (
                  <option key={x.id} value={x.id}>
                    {gameLabel(game.id, "pack." + x.id, x.name)}
                  </option>
                ))}
              </select>
            </label>
          )}
          {Object.entries(opts.settings_schema.properties).map(([key, v]) => (
            <label key={key}>
              {gameLabel(game.id, "setting." + key, v.title)}
              {v.enum ? (
                <select
                  value={String(settings[key] ?? "")}
                  onChange={(e) => set({ ...settings, [key]: e.target.value })}
                >
                  {v.enum.map((o) => (
                    <option key={o}>{o}</option>
                  ))}
                </select>
              ) : v.type === "boolean" ? (
                <input
                  type="checkbox"
                  checked={!!settings[key]}
                  onChange={(e) =>
                    set({ ...settings, [key]: e.target.checked })
                  }
                />
              ) : (
                <input
                  required
                  type={v.type === "string" ? "text" : "number"}
                  step={v.type === "number" ? "any" : 1}
                  min={v.minimum}
                  max={v.maximum}
                  value={String(settings[key] ?? "")}
                  onChange={(e) =>
                    set({
                      ...settings,
                      [key]:
                        v.type === "string"
                          ? e.target.value
                          : e.target.value === ""
                            ? undefined
                            : e.target.valueAsNumber,
                    })
                  }
                />
              )}
            </label>
          ))}
          {!valid && !stale && (
            <p>
              {format(ui.range, {
                count,
                min: game.min_players,
                max: game.max_players,
              })}
            </p>
          )}
          <button disabled={busy || !valid} className="primary full">
            <Play fill="currentColor" />
            {game.kind === "tool" ? ui.openTool : ui.start}
          </button>
        </>
      )}
    </form>
  );
}
export function Ranking({
  room,
  result,
  avatars,
}: {
  room: Room;
  result?: Result;
  avatars: Avatar[];
}) {
  const points = result?.points || room.scores;
  return (
    <div className="ranking">
      {room.players
        .filter((p) => p.id in points)
        .sort((a, b) => points[b.id] - points[a.id])
        .map((p, i) => (
          <div className="row" key={p.id}>
            {result ? (
              result.winners.includes(p.id) ? (
                <Trophy className="gold" />
              ) : (
                <Star />
              )
            ) : i === 0 ? (
              <Crown className="gold" />
            ) : (
              <span>{i + 1}</span>
            )}
            <img
              className="avatar"
              alt=""
              src={
                avatars.find((a) => a.id === p.avatar_id)?.url ||
                avatars[0]?.url
              }
            />
            <b>{p.display_name}</b>
            <strong>{points[p.id]}</strong>
          </div>
        ))}
    </div>
  );
}

function Rules({ game }: { game: Game }) {
  const [text, set] = useState("");
  useEffect(() => {
    if (!game.has_rules) return;
    let active = true;
    api<{ markdown: string }>("games/" + encodeURIComponent(game.id) + "/rules")
      .then((r) => {
        if (active) set(r.markdown);
      })
      .catch(() => {
        if (active) set(ui.rulesFailed);
      });
    return () => {
      active = false;
    };
  }, [game.id, game.has_rules]);
  if (!game.has_rules) return null;
  return (
    <details className="rules" open={text.length < 500}>
      <summary>{ui.gameRules}</summary>
      {gameLabel(game.id, "rules", text)
        .split(/\r?\n/)
        .map((line, i) => {
          if (/^#{1,6} /.test(line))
            return <h3 key={i}>{line.replace(/^#+ /, "")}</h3>;
          if (!line.trim()) return null;
          return <p key={i}>{line.replace(/^[-*] /, "• ")}</p>;
        })}
    </details>
  );
}
