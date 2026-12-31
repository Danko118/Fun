import { Tv, SlidersHorizontal } from "lucide-react";
import { TV, DisplayDialog } from "./TV";
import { Controls, Requests, Catalog } from "./Party";
import "./party.css";
import { ui, format, language, gameLabel } from "./locale";
import {
  SaveDialog,
  RestoreDialog,
  Seats,
  cacheTicket,
  type Claim,
  ApproveDialog,
  type Login,
} from "./Saves";
import { txt as saveText } from "./save.ru";
import { Save, FolderOpen } from "lucide-react";
import { Board } from "./Board";
import { createPortal } from "react-dom";
import { useEffect, useState, useRef } from "react";
import { createRoot } from "react-dom/client";
import { Invite, serverName, useNetwork } from "./network";
import { networkText as netText } from "./network.ru";
import {
  House,
  Gamepad2,
  Trophy,
  Settings,
  Info,
  Crown,
  Wifi,
  WifiOff,
  Users,
  Plus,
  QrCode,
  Square,
  Menu,
  ChevronRight,
  LogOut,
  UserMinus,
  ArrowRight,
  Play,
  PartyPopper,
} from "lucide-react";
import {
  api,
  invitation,
  read,
  save,
  useRoom,
  type Auth,
  type Avatar,
  type Game,
  type Profile,
  type Player,
} from "./api";
import { Logo, ProfileFields, Modal, Setup, Cover, Ranking } from "./widgets";
import "@fontsource/roboto-condensed/cyrillic-400.css";
import "@fontsource/roboto-condensed/cyrillic-600.css";
import "@fontsource/roboto-condensed/cyrillic-700.css";
import "@fontsource/roboto-condensed/latin-400.css";
import "@fontsource/roboto-condensed/latin-600.css";
import "@fontsource/roboto-condensed/latin-700.css";
import "@fontsource/fredoka/latin-700.css";
import "./midnight.css";
import "./style.css";
import {
  Preferences,
  BackgroundPicker,
  Credits,
  usePreferences,
} from "./Preferences";

const icons = [House, Gamepad2, Trophy, Settings, Info];
const getAuth = () =>
  read<Auth | null>("room." + (invitation || read("active", "")), null);
function App() {
  usePreferences();

  const [incoming, receive] = useState<{
    sid: string;
    claim?: Claim;
    seq: number;
  }>();
  const [auth, setAuth] = useState(getAuth),
    [profile, setProfile] = useState<Profile>(() =>
      read("profile", { name: "", avatar: "" }),
    );
  const [avatars, setAvatars] = useState<Avatar[]>([]),
    [catalog, setGames] = useState<Game[]>([]);
  const [join, setJoin] = useState(!!invitation),
    [code, setCode] = useState(invitation || "");
  const [menu, toggle] = useState(false),
    [page, setPage] = useState(0),
    [dialog, show] = useState(""),
    [selected, select] = useState<Game>(),
    [kick, setKick] = useState<Player>();
  const [busy, setBusy] = useState(false),
    [problem, setProblem] = useState(""),
    [loaded, setLoaded] = useState(false),
    [fatal, setFatal] = useState(false);
  const pages = [
    ui.lobby,
    catalog.length && catalog.every((g) => g.kind === "tool")
      ? ui.tools
      : ui.games,
    ui.ranking,
    ui.settings,
    ui.about,
  ];
  const games = catalog
    .map((g) => ({
      ...g,
      name: gameLabel(g.id, "name", g.name),
      description: gameLabel(g.id, "description", g.description || ""),
    }))
    .sort((a, b) => a.name.localeCompare(b.name, language));
  const network = useNetwork(!!auth, dialog === "invite");
  const timer = useRef(0);
  function notify(msg: string) {
    setProblem(msg);
    clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setProblem(""), 5000);
  }
  function close() {
    show("");
    setProblem("");
  }
  function exit(msg: string) {
    if (auth) {
      save("room." + auth.sid, null);
      if (read("active", "") === auth.sid) save("active", "");
    }
    setAuth(null);
    receive(undefined);
    setPage(0);
    setJoin(false);
    setCode("");
    close();
    notify(msg);
    history.replaceState(null, "", "/");
  }
  const {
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
    resume,
    events,
    action,
  } = useRoom(auth, exit, notify, setAuth);
  useEffect(() => {
    if (room?.match) {
      setPage(0);
      toggle(false);
      close();
    }
  }, [room?.match?.match_id]);
  useEffect(() => {
    Promise.all([api<Avatar[]>("avatars"), api<Game[]>("games")])
      .then(([av, g]) => {
        setAvatars(av);
        setProfile((p) => ({
          ...p,
          avatar: av.find((a) => a.id === p.avatar)?.id || av[0]?.id || "",
        }));
        setGames(g);
        setLoaded(true);
      })
      .catch(() => setFatal(true));
  }, []);
  const host = !!auth?.admin,
    base = "sessions/" + auth?.sid;
  const count = room?.players.filter((p) => p.connected).length || 0;
  const me = room?.players.find((p) => p.id === auth?.pid);
  async function run(fn: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setProblem("");
    try {
      await fn();
    } catch (err) {
      notify(err instanceof TypeError ? ui.noServer : (err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  function remember(a: Auth, p: Profile) {
    save("profile", p);
    setProfile(p);
    save("active", a.sid);
    save("room." + a.sid, a);
    setAuth(a);
    receive(undefined);
    history.replaceState(null, "", "/?join=" + a.sid);
    close();
  }
  const login: Login = (a, player) =>
    remember(a, { name: player.display_name, avatar: player.avatar_id || "" });
  let joinId = code.trim();
  try {
    joinId = new URL(joinId).searchParams.get("join") || "";
  } catch {}
  const validId = /^[a-f0-9-]{36}$/i.test(joinId);
  async function enter() {
    const name = profile.name.trim();
    if (!name) return notify(ui.nameRequired);
    const avatar_id = profile.avatar || undefined;
    let a: Auth;
    if (join) {
      const sid = joinId;
      if (!validId) return notify(ui.needInvite);
      const old = read<Auth | null>("room." + sid, null);
      if (old) {
        a = old;
      } else {
        const data = await api<
          Claim | { player: Player; rejoin_token: string }
        >("sessions/" + sid + "/join", { display_name: name, avatar_id });
        if ("ticket" in data) {
          cacheTicket(sid, data);
          receive({ sid, claim: data, seq: Date.now() });
          return;
        }
        a = { sid, pid: data.player.id, token: data.rejoin_token };
      }
    } else {
      const data = await api<{
        host_player: Player;
        session_id: string;
        rejoin_token: string;
        admin_token: string;
      }>("sessions", { host_name: name, avatar_id });
      a = {
        sid: data.session_id,
        pid: data.host_player.id,
        token: data.rejoin_token,
        admin: data.admin_token,
      };
    }
    remember(a, profile);
  }
  function navigate(i: number) {
    toggle(false);
    if (i === 3) {
      setProfile({
        name: me?.display_name || "",
        avatar: me?.avatar_id || avatars[0]?.id || "",
      });
      show("profile");
    } else if (i === 4) show("about");
    else setPage(i);
  }
  function openGame(g: Game) {
    select(g);
    show("setup");
  }
  function invite() {
    show("invite");
  }
  function command(path: string, body: object = {}) {
    return run(async () => {
      await api(base + path, body, auth?.admin);
      close();
    });
  }
  const game = games.find((g) => g.id === room?.match?.game_id);
  const nav = pages.map((title, i) => {
    const Icon = icons[i];
    return (
      <button
        key={i}
        className={page === i ? "current" : ""}
        onClick={() => navigate(i)}
      >
        <Icon />
        {title}
      </button>
    );
  });
  const status = problem && (
    <div className="toast" role="status">
      {problem}
    </div>
  );
  const avatarUrl = (p: Player) =>
    avatars.find((x) => x.id === p.avatar_id)?.url || avatars[0]?.url;
  const emptyLibrary = (
    <section className="panel emptyLibrary">
      <div className="emptyIcon" aria-hidden="true"><Gamepad2 size={38} /></div>
      <h2>{ui.emptyLibrary}</h2>
      <p>{host ? ui.installHint : ui.waitLibrary}</p>
      {host && (
        <details>
          <summary>{ui.folderExample}</summary>
          <pre>{"games/my_game/\n  manifest.json\n  game.py\n  frontend/index.js"}</pre>
          <p>{ui.restartWarning}</p>
        </details>
      )}
    </section>
  );
  const tool = room?.match?.kind === "tool";
  const [showTools, switchKind] = useState(false);
  const tools = games.filter((g) => g.kind === "tool");
  const regular = games.filter((g) => g.kind !== "tool");
  const viewingTools = !!tools.length && (showTools || !regular.length);
  const library = viewingTools ? tools : regular;
  const gameList = !games.length ? (
    emptyLibrary
  ) : (
    <section className="panel games">
      <header>
        <h2>
          <Gamepad2 />
          {viewingTools ? ui.tools : ui.available}
        </h2>
        {page === 0 && (
          <button className="link" onClick={() => setPage(1)}>
            {viewingTools ? ui.allTools : ui.all} <ArrowRight />
          </button>
        )}
      </header>
      {tools.length > 0 && regular.length > 0 && (
        <div className="kindSwitch">
          <button
            aria-pressed={!viewingTools}
            onClick={() => switchKind(false)}
          >
            {ui.games}
          </button>
          <button aria-pressed={viewingTools} onClick={() => switchKind(true)}>
            {ui.tools}
          </button>
        </div>
      )}
      <div className="gameList">
        {library.slice(0, 4).map((g) => (
          <button key={g.id} className="game" onClick={() => openGame(g)}>
            <Cover id={g.id} />
            <span className="copy">
              <b>{g.name}</b>
              <small>{g.description}</small>
              <small className="limits">
                <Users />
                {g.min_players}–{g.max_players}
              </small>
            </span>
            <span className="primary">
              {host && !room?.match && g.frontend_api_version === 1
                ? ui.select
                : ui.rules}
            </span>
          </button>
        ))}
      </div>
    </section>
  );
  const onlineTag = (
    <span className="pill">
      <i className={online ? "dot" : "dot off"} />
      {online
        ? format(ui.online, { count, total: room?.players.length || 0 })
        : netText.retrying}
    </span>
  );
  const [approval, setApproval] = useState<Player>();
  const reserved = room?.players.some((p) => p.reserved);
  const players = room && (
    <section className="panel players">
      <header>
        <h2>
          <Users />
          {ui.players}{" "}
          <em>
            ({count} / {room.players.length})
          </em>
        </h2>
        <span>{ui.points}</span>
      </header>
      <div className={host ? "playerList admin" : "playerList"}>
        {room.players.map((p) => (
          <div key={p.id} className={p.reserved ? "player reserved" : "player"}>
            <span className="face">
              <img src={avatarUrl(p)} className="avatar" alt="" />
              {p.is_host && <Crown className="gold" />}
              <i
                className={p.connected ? "dot" : "dot off"}
                title={p.connected ? ui.connected : ui.offline}
              />
            </span>
            <b>{p.display_name}</b>
            {p.is_host && <span className="badge">{ui.host}</span>}
            <strong>{room.scores[p.id] || 0}</strong>
            {p.reserved &&
              (host ? (
                <button
                  className="secondary seatAction"
                  onClick={() => {
                    setApproval(p);
                    show("approve");
                  }}
                >
                  {saveText.approve}
                </button>
              ) : (
                <span className="badge">{saveText.reserved}</span>
              ))}
            {host && !p.is_host && (
              <button
                className="icon"
                aria-label={format(ui.remove, { name: p.display_name })}
                onClick={() => {
                  setKick(p);
                  show("kick");
                }}
              >
                <UserMinus />
              </button>
            )}
          </div>
        ))}
      </div>
      {host && reserved && <p className="seatNote">{saveText.savedInvite}</p>}
      <button className="secondary full" onClick={invite}>
        <Plus />
        {ui.invite}
      </button>
    </section>
  );
  const manage = (
    <section className="panel manage">
      <div className="sessionHeading">
        <h2>
          <Settings />
          {host ? ui.manage : ui.party}
        </h2>
        {host && !room?.match && (
          <button className="link" onClick={() => show("save")}>
            <Save />
            {saveText.save}
          </button>
        )}
      </div>
      <div className="partyLinks">
        <button className="link" onClick={() => show("tv")}>
          <Tv />
          {ui.tv}
        </button>
        {host && (
          <button className="link" onClick={() => show("options")}>
            <SlidersHorizontal />
            {ui.roomSettings}
          </button>
        )}
      </div>
      <div className="controls">
        <div className="stat">
          <Trophy className="gold" />
          <div>
            <b>{results.length}</b>
            <small>{ui.played}</small>
          </div>
        </div>
        {room?.match ? (
          host ? (
            <button className="primary" onClick={() => show("stop")}>
              <Square fill="currentColor" />
              {tool ? ui.closeTool : ui.stop}
            </button>
          ) : (
            <button className="primary" onClick={() => setPage(0)}>
              {tool ? ui.returnTool : ui.returnGame}
            </button>
          )
        ) : !games.length ? null : host ? (
          <button className="primary" onClick={() => setPage(1)}>
            <Play fill="currentColor" />
            {viewingTools ? ui.pickTool : ui.choose}
          </button>
        ) : (
          <span className="muted">{ui.waitHost}</span>
        )}
        <button className="outline" onClick={() => show("exit")}>
          {host ? <Square fill="currentColor" /> : <LogOut />}
          {host ? ui.end : ui.leave}
        </button>
      </div>
    </section>
  );
  const server = (
    <section className={online ? "panel server" : "panel server offline"}>
      <h3>
        {online ? <Wifi /> : <WifiOff />}
        {online ? netText.online : netText.offline}
      </h3>
      <span>{serverName(network)}</span>
      <button className="link" onClick={invite}>
        <QrCode />
        {ui.qr}
      </button>
    </section>
  );
  const newFields = (
    <>
      {" "}
      <ProfileFields avatars={avatars} value={profile} set={setProfile} />
      <button disabled={busy || !profile.name.trim()} className="primary full">
        <PartyPopper />
        {join ? ui.enter : ui.create}
      </button>{" "}
    </>
  );
  if (!loaded && !fatal)
    return (
      <main className="center" role="status">
        <Logo />
        <p>{netText.connecting}</p>
      </main>
    );
  if (fatal)
    return (
      <main className="center">
        <Logo />
        <h2 role="alert">{ui.unavailable}</h2>
        <button className="primary" onClick={() => location.reload()}>
          {ui.retry}
        </button>
      </main>
    );
  if (!auth)
    return (
      <main className="welcome">
        <div className="splash">
          <Logo />
          <h1>{ui.title}</h1>
          <p>{ui.tagline}</p>
          <Preferences />
        </div>
        <form
          className="panel signin"
          onSubmit={(e) => {
            e.preventDefault();
            run(enter);
          }}
        >
          <div className="tabs">
            <button
              className={!join ? "current" : ""}
              type="button"
              onClick={() => setJoin(false)}
            >
              {ui.createTab}
            </button>
            <button
              type="button"
              className={join ? "current" : ""}
              onClick={() => setJoin(true)}
            >
              {ui.joinTab}
            </button>
          </div>
          <h2>{join ? ui.joinRoom : ui.newParty}</h2>
          {join && (!invitation || code !== invitation) && (
            <label>
              {ui.roomId}
              <input
                placeholder={ui.paste}
                value={code}
                onChange={(e) => setCode(e.target.value)}
              />
            </label>
          )}
          {join && validId ? (
            <Seats
              key={joinId + incoming?.seq}
              incoming={incoming?.sid === joinId ? incoming.claim : undefined}
              clearIncoming={() =>
                receive((prev) => (prev ? { ...prev, claim: undefined } : prev))
              }
              sid={joinId}
              avatars={avatars}
              enter={login}
            >
              {newFields}
            </Seats>
          ) : (
            newFields
          )}
          {!join && (
            <button
              className="link full"
              type="button"
              onClick={() => show("restore")}
            >
              <FolderOpen />
              {saveText.restore}
            </button>
          )}
          {status}
        </form>
        <button className="link tvWelcome" onClick={() => show("tv")}>
          <Tv />
          {ui.tv}
        </button>
        {dialog === "tv" && <DisplayDialog close={close} />}
        {dialog === "restore" && (
          <RestoreDialog avatars={avatars} enter={login} close={close} />
        )}
      </main>
    );
  if (replaced || !room)
    return (
      <main className="center">
        <Logo />
        <h2>{replaced ? ui.otherTab : netText.connecting}</h2>
        {!replaced && recovering && (
          <>
            <p role="status">{netText.failed}</p>
            <button className="primary" onClick={resume}>
              {netText.reconnect}
            </button>
          </>
        )}
        {replaced && (
          <button onClick={resume} className="primary">
            {ui.continueHere}
          </button>
        )}
        <button
          className="outline"
          onClick={() => {
            save("active", null);
            location.href = "/";
          }}
        >
          {ui.home}
        </button>
      </main>
    );
  return (
    <div className="shell">
      <aside>
        <Logo />
        <button
          className="icon burger"
          aria-label={ui.menu}
          onClick={() => toggle(!menu)}
        >
          <Menu />
        </button>
        <nav className={menu ? "visible" : ""}>{nav}</nav>
      </aside>
      {menu && <div className="scrim" onClick={() => toggle(false)} />}
      <main className="content">
        <div className="top">
          <div>
            <h1>
              {page === 0 && game
                ? game.name
                : page === 0 && room.options.name
                  ? room.options.name
                  : pages[page]}
            </h1>
            <p>
              {!games.length && page !== 2
                ? ui.tagline
                : page === 0
                  ? game
                    ? tool
                      ? ui.toolHelp
                      : ui.inProgress
                    : host
                      ? ui.welcome
                      : ui.waiting
                  : page === 1
                    ? ui.readRules
                    : ui.allPoints}
            </p>
          </div>
          <div className="pills">
            <button className="pill" onClick={() => setPage(2)}>
              <Crown className="gold" />
              {ui.myScore} {room.scores[auth.pid] || 0}
            </button>
            {onlineTag}
          </div>
        </div>
        {host && requests.length > 0 && (
          <Requests
            room={room}
            requests={requests}
            auth={auth}
            notify={notify}
          />
        )}
        {!online && (
          <div className="reconnect" role="status">
            {netText.recovering}
            <button className="link" onClick={resume}>
              {netText.reconnect}
            </button>
          </div>
        )}
        {room.match && page !== 0 && (
          <button onClick={() => setPage(0)} className="primary full">
            {tool ? ui.returnTool : ui.returnGame}
          </button>
        )}
        {page === 0 ? (
          <>
            {room.match ? (
              <Board
                key={room.match.match_id}
                game={game}
                playerId={auth.pid}
                room={room}
                state={state}
                personal={personal}
                events={events}
                action={action}
                online={online}
              />
            ) : (
              <div className="lobby">
                {players}
                {gameList}
              </div>
            )}
            <div className="bottom">
              {manage}
              {server}
            </div>
          </>
        ) : page === 1 ? (
          games.length ? (
            <Catalog
              games={games}
              tools={viewingTools}
              switchKind={switchKind}
              count={count}
              choose={openGame}
            />
          ) : (
            emptyLibrary
          )
        ) : (
          <div className="lobby">
            <section className="panel">
              <header>
                <h2>
                  <Trophy />
                  {ui.ranking}
                </h2>
              </header>
              <Ranking room={room} avatars={avatars} />
            </section>
            <section className="panel">
              <header>
                <h2>
                  <Gamepad2 />
                  {ui.history}
                </h2>
              </header>
              {results.length === 0 && <p>{ui.first}</p>}
              {[...results].reverse().map((r, i) => (
                <div className="history" key={r.match_id}>
                  <b>
                    #{results.length - i} ·{" "}
                    {games.find((g) => g.id === r.game_id)?.name || r.game_id}
                  </b>
                  <Ranking room={room} avatars={avatars} result={r} />
                </div>
              ))}
            </section>
          </div>
        )}
      </main>
      {dialog === "tv" && <DisplayDialog room={room} close={close} />}
      {dialog === "options" && host && (
        <Controls room={room} auth={auth} close={close} />
      )}
      {dialog === "approve" && approval && (
        <ApproveDialog auth={auth} player={approval} close={close} />
      )}
      {(dialog === "save" || dialog === "saveExit") && (
        <SaveDialog
          auth={auth}
          close={close}
          finish={dialog === "saveExit" ? () => command("/end") : undefined}
        />
      )}
      {dialog === "invite" && (
        <Invite sid={auth.sid} network={network} close={close} />
      )}
      {dialog === "profile" && (
        <Modal title={ui.profile} close={close}>
          <Preferences />
          <BackgroundPicker />
          <form
            onSubmit={(e) => {
              e.preventDefault();
              run(async () => {
                await api(base + "/rejoin", {
                  player_id: auth.pid,
                  rejoin_token: auth.token,
                  display_name: profile.name.trim(),
                  avatar_id: profile.avatar || undefined,
                });
                save("profile", profile);
                close();
              });
            }}
          >
            <ProfileFields avatars={avatars} value={profile} set={setProfile} />
            <button
              className="primary full"
              disabled={busy || !profile.name.trim()}
            >
              {ui.save}
            </button>
          </form>
        </Modal>
      )}
      {dialog === "setup" && selected && (
        <Modal title={selected.name} close={close}>
          <Setup
            game={selected}
            players={room.players}
            busy={busy || !online}
            start={
              host && !room.match && selected.frontend_api_version === 1
                ? (body) =>
                    command(
                      "/games/" + encodeURIComponent(selected.id) + "/start",
                      body,
                    )
                : undefined
            }
          />
        </Modal>
      )}
      {dialog === "about" && (
        <Modal title={ui.about} close={close}>
          <Logo />
          <p>Fun 1.0.0 · {ui.intro}</p>
          <Credits />
        </Modal>
      )}
      {["exit", "kick", "stop"].includes(dialog) && (
        <Modal
          title={
            dialog === "kick"
              ? ui.kickAsk
              : dialog === "stop"
                ? tool
                  ? ui.closeToolAsk
                  : ui.stopAsk
                : host
                  ? ui.endAsk
                  : ui.leaveAsk
          }
          close={close}
        >
          <p>
            {dialog === "kick"
              ? format(ui.loss, { name: kick?.display_name || "" })
              : dialog === "stop"
                ? tool
                  ? ui.toolHelp
                  : room.match?.api_version === 0
                    ? ui.keep
                    : ui.noPoints
                : host
                  ? ui.loseAll
                  : ui.lose}
          </p>
          {dialog === "exit" && host && !room.match && (
            <button className="primary full" onClick={() => show("saveExit")}>
              <Save />
              {saveText.saveAndExit}
            </button>
          )}
          <div className="row">
            <button className="outline" onClick={close}>
              {ui.cancel}
            </button>
            <button
              className="danger"
              disabled={busy}
              onClick={() =>
                dialog === "stop"
                  ? command("/games/stop")
                  : dialog === "kick"
                    ? command("/players/" + kick?.id + "/kick")
                    : host
                      ? command("/end")
                      : command("/leave", {
                          player_id: auth.pid,
                          rejoin_token: auth.token,
                        })
              }
            >
              {ui.confirm}
            </button>
          </div>
        </Modal>
      )}
      {finished && !dialog && (
        <Modal title={ui.results} close={() => setFinished(null)}>
          <Ranking room={room} avatars={avatars} result={finished} />
          <button
            className="primary full"
            onClick={() => {
              setPage(0);
              setFinished(null);
            }}
          >
            {ui.back}
            <ChevronRight />
          </button>
        </Modal>
      )}
      {dialog && problem && document.querySelector("dialog section")
        ? createPortal(
            <div className="errorBanner">{problem}</div>,
            document.querySelector("dialog section")!,
          )
        : status}
    </div>
  );
}
const tvCode = new URLSearchParams(location.search).get("tv");
createRoot(document.getElementById("root")!).render(
  tvCode === null ? <App /> : <TV code={tvCode} />,
);
