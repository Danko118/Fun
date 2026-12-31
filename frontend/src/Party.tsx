import { useState } from "react";
import { Star, Users, Clock } from "lucide-react";
import {
  api,
  read,
  save,
  type Game,
  type Room,
  type Auth,
  type Applicant,
} from "./api";
import { ui, format, language } from "./locale";
import { Modal, Cover } from "./widgets";

export function Controls({
  room,
  auth,
  close,
}: {
  room: Room;
  auth: Auth;
  close: () => void;
}) {
  const [settings, set] = useState(room.options),
    [pid, select] = useState(""),
    [error, tell] = useState(""),
    [busy, wait] = useState(false);
  const players = room.players.filter((p) => p.connected && !p.is_host);
  const target = players.find((p) => p.id === pid);
  async function submit(path: string, data: object = {}) {
    if (busy) return;
    wait(true);
    try {
      await api("sessions/" + room.id + "/" + path, data, auth.admin);
      close();
    } catch (e) {
      tell(e instanceof TypeError ? ui.noServer : (e as Error).message);
    } finally {
      wait(false);
    }
  }
  return (
    <Modal title={ui.roomSettings} close={close}>
      <form
        className="roomOptions"
        onSubmit={(e) => {
          e.preventDefault();
          submit("options", settings);
        }}
      >
        <label>
          {ui.roomName}
          <input
            maxLength={40}
            placeholder={ui.lobby}
            value={settings.name}
            onChange={(e) => set({ ...settings, name: e.target.value })}
          />
        </label>
        <label>
          {ui.capacity}
          <input
            type="number"
            min={room.players.length}
            max={256}
            required
            value={settings.capacity || ""}
            onChange={(e) =>
              set({ ...settings, capacity: Number(e.target.value) })
            }
          />
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={settings.locked}
            onChange={(e) => set({ ...settings, locked: e.target.checked })}
          />
          {ui.lock}
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={settings.approval}
            onChange={(e) => set({ ...settings, approval: e.target.checked })}
          />
          {ui.approve}
        </label>
        {room.options.approval && (settings.locked || !settings.approval) && (
          <small>{ui.clearPending}</small>
        )}
        <button className="primary full" disabled={busy}>
          {ui.save}
        </button>
      </form>
      {room.match ? (
        <p>{ui.between}</p>
      ) : (
        <div className="roomOptions actions">
          {players.length > 0 && (
            <>
              <select
                aria-label={ui.newHost}
                value={pid}
                onChange={(e) => select(e.target.value)}
              >
                <option value="">{ui.newHost}</option>
                {players.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.display_name}
                  </option>
                ))}
              </select>
              <button
                className="secondary full"
                disabled={!target || busy}
                onClick={() =>
                  target &&
                  confirm(
                    format(ui.askTransfer, { name: target.display_name }),
                  ) &&
                  submit("transfer/" + pid)
                }
              >
                {ui.transfer}
              </button>
            </>
          )}
          <button
            className="outline full"
            disabled={busy}
            onClick={() => confirm(ui.askReset) && submit("reset")}
          >
            {ui.reset}
          </button>
        </div>
      )}
      {error && <p role="alert">{error}</p>}
    </Modal>
  );
}
export function Requests({
  room,
  requests,
  auth,
  notify,
}: {
  room: Room;
  requests: Applicant[];
  auth: Auth;
  notify: (msg: string) => void;
}) {
  async function decide(id: string, decision: string) {
    try {
      await api(
        "sessions/" + room.id + "/requests/" + id + "/" + decision,
        {},
        auth.admin,
      );
    } catch (e) {
      notify(e instanceof TypeError ? ui.noServer : (e as Error).message);
    }
  }
  return (
    <section className="panel queue">
      <h2>
        <Users />
        {ui.waitingRoom}
      </h2>
      {requests.map((p) => (
        <div className="row" key={p.id}>
          <b>{p.display_name}</b>
          <code>{p.code}</code>
          <button
            className="secondary"
            disabled={!!room.match}
            onClick={() => decide(p.id, "accept")}
          >
            {ui.accept}
          </button>
          <button className="link" onClick={() => decide(p.id, "reject")}>
            {ui.reject}
          </button>
        </div>
      ))}
    </section>
  );
}
function category(key: string) {
  return (
    (
      { reaction: ui.reaction, trivia: ui.trivia, other: ui.other } as Record<
        string,
        string
      >
    )[key] ?? key
  );
}
export function Catalog({
  games,
  tools,
  switchKind,
  count,
  choose,
}: {
  games: Game[];
  tools: boolean;
  switchKind: (value: boolean) => void;
  count: number;
  choose: (g: Game) => void;
}) {
  const [term, search] = useState(""),
    [group, filter] = useState(""),
    [fit, setFit] = useState(false),
    [only, setOnly] = useState(false),
    [favorites, update] = useState(() => read<string[]>("favorites", []));
  const [size, setSize] = useState("");
  const n = fit ? count : Number(size);
  const available = games.filter((g) => (g.kind === "tool") === tools);
  function changeKind(value: boolean) {
    switchKind(value);
    filter("");
    search("");
    setFit(false);
    setOnly(false);
    setSize("");
  }
  const matches = available.filter(
    (g) =>
      (!group || g.category === group) &&
      (!n || (n >= g.min_players && n <= g.max_players)) &&
      (!only || favorites.includes(g.id)) &&
      [g.name, g.description, g.author, g.id]
        .join(" ")
        .toLocaleLowerCase(language)
        .includes(term.trim().toLocaleLowerCase(language)),
  );
  function toggle(id: string) {
    const ids = favorites.includes(id)
      ? favorites.filter((i) => i !== id)
      : [...favorites, id];
    update(ids);
    save("favorites", ids);
  }
  return (
    <section className="panel library">
      {games.some((g) => g.kind === "tool") &&
        games.some((g) => g.kind !== "tool") && (
          <div className="kindSwitch">
            <button aria-pressed={!tools} onClick={() => changeKind(false)}>
              {ui.games}
            </button>
            <button aria-pressed={tools} onClick={() => changeKind(true)}>
              {ui.tools}
            </button>
          </div>
        )}
      {tools && <p className="toolNote">{ui.toolHelp}</p>}
      <div className="filters">
        <input
          type="search"
          aria-label={ui.filter}
          placeholder={ui.filter}
          value={term}
          onChange={(e) => search(e.target.value)}
        />
        <select
          aria-label={ui.categories}
          value={group}
          onChange={(e) => filter(e.target.value)}
        >
          <option value="">{ui.categories}</option>
          {[...new Set(available.map((g) => g.category))].map((k) => (
            <option key={k} value={k}>
              {category(k)}
            </option>
          ))}
        </select>
        <input
          type="number"
          min={1}
          max={256}
          aria-label={ui.players}
          placeholder={ui.players}
          value={fit ? count : size}
          onChange={(e) => {
            setFit(false);
            setSize(e.target.value);
          }}
        />
        <button
          aria-pressed={fit}
          className={fit ? "primary" : "outline"}
          onClick={() => {
            setSize("");
            setFit(!fit);
          }}
        >
          <Users />
          {format(ui.fit, { count })}
        </button>
        <button
          aria-pressed={only}
          className={only ? "primary" : "outline"}
          onClick={() => setOnly(!only)}
        >
          <Star />
          {ui.favorites}
        </button>
      </div>
      {!matches.length && (
        <div className="row">
          <p>{ui.noGames}</p>
          <button
            className="link"
            onClick={() => {
              search("");
              filter("");
              setFit(false);
              setSize("");
              setOnly(false);
            }}
          >
            {ui.clear}
          </button>
        </div>
      )}
      <div className="shelf">
        {matches.map((g) => (
          <article key={g.id}>
            <button className="libraryCard" onClick={() => choose(g)}>
              <Cover id={g.id} />
              <small>{tools ? ui.tool : category(g.category)}</small>
              <h2>{g.name}</h2>
              <p>{g.description}</p>
              <div className="row">
                <Users />
                {g.min_players}–{g.max_players}
                {g.duration_minutes && (
                  <>
                    <Clock />
                    {format(ui.duration, { n: g.duration_minutes })}
                  </>
                )}
              </div>
              <small>
                {g.author && (
                  <>
                    {ui.author} · {g.author}
                    {" · "}
                  </>
                )}
                {ui.versionLabel} {g.version}
              </small>
            </button>
            <button
              className="star"
              aria-label={
                favorites.includes(g.id) ? ui.unfavorite : ui.favorite
              }
              aria-pressed={favorites.includes(g.id)}
              onClick={() => toggle(g.id)}
            >
              <Star className={favorites.includes(g.id) ? "gold" : ""} />
            </button>
          </article>
        ))}
      </div>
    </section>
  );
}
