import { useState, useEffect } from "react";
import { Tv, Maximize2, Minimize2, Trophy, Users, Home } from "lucide-react";
import { QRCodeSVG } from "qrcode.react";
import { api, type Avatar, type Game, type Room, type State } from "./api";
import { Modal, Logo, Ranking } from "./widgets";
import { ui, format, gameLabel } from "./locale";
import { usePreferences } from "./Preferences";
import { origin, serverName, useNetwork } from "./network";
import { networkText } from "./network.ru";
import { Board } from "./Board";

export function DisplayDialog({
  room,
  close,
}: {
  room?: Room;
  close: () => void;
}) {
  const network = useNetwork(true, true);
  const [code, setCode] = useState(room?.tv_code || "");
  return (
    <Modal title={ui.tv} close={close}>
      <form
        className="displayForm"
        onSubmit={(e) => {
          e.preventDefault();
          const url = "/?tv=" + code;
          if (room) window.open(url, "_blank", "noopener,noreferrer");
          else location.assign(url);
        }}
      >
        <p>
          {room
            ? format(ui.tvIntro, { address: serverName(network) })
            : ui.tvHelp}
        </p>
        <label>
          {ui.code}
          <input
            autoFocus={!room}
            inputMode="numeric"
            className="digits"
            readOnly={!!room}
            value={code}
            onChange={(e) =>
              setCode(e.target.value.replace(/\D/g, "").slice(0, 8))
            }
          />
        </label>
        <button disabled={code.length !== 8} className="primary full">
          <Tv />
          {room ? ui.tvOpen : ui.tvStart}
        </button>
      </form>
    </Modal>
  );
}
type Snapshot = { session: Room; game_state: State | null };
export function TV({ code }: { code: string }) {
  usePreferences();
  const [data, show] = useState<Snapshot>(),
    [online, connected] = useState(false),
    [ended, finish] = useState(!/^\d{8}$/.test(code));
  const [avatars, setAvatars] = useState<Avatar[]>([]),
    [games, setGames] = useState<Game[]>([]);
  const [events] = useState(() => new EventTarget()),
    [full, setFull] = useState(false),
    [page, turn] = useState(0);
  const network = useNetwork(!ended, false);
  useEffect(() => {
    if (ended) return;
    let dead = false,
      ws: WebSocket,
      retry: number;
    function connect() {
      const link = new URL("/tv/" + code, location.href);
      link.protocol = location.protocol === "https:" ? "wss:" : "ws:";
      ws = new WebSocket(link);
      ws.onopen = () => {
        Promise.all([api<Avatar[]>("avatars"), api<Game[]>("games")])
          .then(([a, g]) => {
            if (!dead) {
              setAvatars(a);
              setGames(g);
            }
          })
          .catch(() => {});
      };
      ws.onmessage = (e) => {
        if (!dead) {
          show(JSON.parse(e.data));
          connected(true);
        }
      };
      ws.onclose = (e) => {
        if (dead) return;
        connected(false);
        if (e.code === 4003) {
          finish(true);
          show(undefined);
        } else retry = window.setTimeout(connect, 1600);
      };
    }
    function resize() {
      setFull(!!document.fullscreenElement);
    }
    document.addEventListener("fullscreenchange", resize);
    connect();
    const timer = setInterval(() => turn((x) => x + 1), 8000);
    return () => {
      dead = true;
      clearTimeout(retry);
      clearInterval(timer);
      ws.close();
      document.removeEventListener("fullscreenchange", resize);
    };
  }, [code, ended]);
  const room = data?.session;
  if (!room || ended)
    return (
      <main className="center">
        <Logo />
        <h2>{ended ? ui.tvMissing : networkText.connecting}</h2>
        <button className="outline" onClick={() => location.assign("/")}>
          {ui.home}
        </button>
      </main>
    );
  const link = origin(network, network?.primary);
  link.searchParams.set("join", room.id);
  const match = room.match,
    result = room.last_result;
  const title = (id: string) =>
    gameLabel(id, "name", games.find((g) => g.id === id)?.name || id);
  const sorted = [...room.players].sort(
    (a, b) => room.scores[b.id] - room.scores[a.id],
  );
  const pages = Math.ceil(sorted.length / 6),
    offset = (page % pages) * 6;
  const lastPlayers = result
    ? room.players
        .filter((p) => p.id in result.points)
        .sort((a, b) => result.points[b.id] - result.points[a.id])
    : [];
  const lastOffset =
    (page % Math.max(1, Math.ceil(lastPlayers.length / 6))) * 6;
  const count = room.players.filter((p) => p.connected).length;
  const avatar = (id: string | null) =>
    avatars.find((a) => a.id === id)?.url || avatars[0]?.url;
  return (
    <main className="television">
      <header>
        <Logo />
        <h1>{room.options.name || ui.party}</h1>
        <span className="pill">
          <i className={online ? "dot" : "dot off"} />
          {online ? ui.tvLive : networkText.recovering}
        </span>
        <button
          className="icon"
          aria-label={ui.home}
          onClick={() => location.assign("/")}
        >
          <Home />
        </button>
        {document.fullscreenEnabled && (
          <button
            className="icon"
            aria-label={full ? ui.tvExit : ui.tvFull}
            onClick={() =>
              void (
                full
                  ? document.exitFullscreen()
                  : document.documentElement.requestFullscreen()
              ).catch(() => {})
            }
          >
            {full ? <Minimize2 /> : <Maximize2 />}
          </button>
        )}
      </header>
      <div className="tvGrid">
        <section className="panel tvStage">
          {match ? (
            <>
              <h2>{title(match.game_id)}</h2>
              <Board
                key={match.match_id}
                game={games.find((g) => g.id === match.game_id)}
                room={room}
                playerId=""
                display
                state={data?.game_state || null}
                personal={null}
                events={events}
                action={() => undefined}
                online={online}
              />
            </>
          ) : result ? (
            <>
              <small>{ui.tvLast}</small>
              <h2>{title(result.game_id)}</h2>
              <Ranking
                room={{
                  ...room,
                  players: lastPlayers.slice(lastOffset, lastOffset + 6),
                }}
                avatars={avatars}
                result={result}
              />
            </>
          ) : (
            <>
              <div className="tvFaces">
                {room.players.slice(0, 7).map((p) => (
                  <img key={p.id} alt="" src={avatar(p.avatar_id)} />
                ))}
              </div>
              <h2>{ui.tvReady}</h2>
              <span className="row">
                <Users />
                {format(ui.online, { count, total: room.players.length })}
              </span>
            </>
          )}
        </section>
        <section className="panel tvRanks">
          <h2>
            <Trophy className="gold" />
            {ui.ranking}
            {pages > 1 && (
              <small>
                {(page % pages) + 1}/{pages}
              </small>
            )}
          </h2>
          {sorted.slice(offset, offset + 6).map((p, i) => (
            <div className="row" key={p.id}>
              <small>{offset + i + 1}</small>
              <img alt="" src={avatar(p.avatar_id)} />
              <b>{p.display_name}</b>
              <i className={p.connected ? "dot" : "dot off"} />
              <strong>{room.scores[p.id]}</strong>
            </div>
          ))}
        </section>
        <section className="panel tvInvite">
          <QRCodeSVG size={240} marginSize={4} value={link.href} />
          <div>
            <h2>{network?.mdns === "local_only" ? ui.tv : ui.tvJoin}</h2>
            <p>{link.host}</p>
            {room.options.locked && <small>{ui.roomLocked}</small>}
          </div>
        </section>
      </div>
    </main>
  );
}
