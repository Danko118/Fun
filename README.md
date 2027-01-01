<p align="center">
  <img src="docs/brand/fun.svg" alt="Fun" width="260">
  <br>
  <img src="docs/brand/ai-en.svg" alt="Developed with AI">
</p>

# Fun Local Games · 1.0.0

**English** · [Читать на русском](README.ru.md)

[Contribute a theme or translation](CONTRIBUTING.md) · [Project author](https://github.com/Danko118)

Host a game night on one computer or phone. Friends join over the same Wi-Fi network using a QR code or a link. The Python server serves the prebuilt React client, runs the games and tracks scores in memory. Players only need a browser.

## Fun-Games

[Fun-Games](https://github.com/Danko118/Fun-Games) is the official library of 15 games and 3 tools. For your first game night, download **Fun-Standard.zip** from [Fun releases](https://github.com/Danko118/Fun/releases), extract it into a fresh folder and follow the quick start below.

| Archive | Contents |
| --- | --- |
| Fun-Core.zip | Server and client with an empty catalog |
| Fun-Standard.zip | All games and tools without the 18+ packs |
| Fun-Full.zip | Everything in Standard plus 8 optional 18+ packs |

**Code → Download ZIP** gives you the source without the library. To get the full collection with Git, run

```sh
git clone --recurse-submodules https://github.com/Danko118/Fun.git
```

In an existing clone, run `git submodule update --init --recursive` from the Fun root after pulling updates. The server loads the pinned library from `games/Fun-Games/games/`. A local folder at `games/<id>/` takes priority for that ID. Restart the server after changes.

## Quick start

Install Python 3.11+ with pip and venv, extract the full project into a writable directory and run the launcher from the root.

| Platform | Command |
| --- | --- |
| Windows | Double-click `start.bat` or run `.\start.bat` |
| Linux, macOS, Termux | `sh start.sh` or `./start.sh` with execute permission |

The first run downloads Python dependencies into .venv. Later runs reuse the environment offline until requirements.txt changes. On Termux use your home directory and install Python first. Building third-party dependencies may require a compiler and Rust. If you move the project or change Python versions, recreate the virtual environment.

Run `start.bat validate` or `sh start.sh validate` to check installed content. Pass `--host 127.0.0.1` for local use only. Stop with Ctrl+C. Export results before stopping.

### Manual installation

From the project root on Windows, run

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m app
```

On Linux or Termux, run

```sh
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m app
```

Open the address printed in the terminal. The server tries port 80, then 8080, 8081 and up if the port is busy or restricted. Use the actual port with `http://fun.local`. If local name resolution fails, use the IP address shown in the lobby. To specify a fixed port, pass `--port 9000`. Use `--host 127.0.0.1` for single-device testing.

Choose a name and avatar, create a session and select **Invite friends**. [Developer examples](examples/) are kept separately.

## Participants and tools in 0.9.2

Before starting a game or tool, the host can select connected players, including or excluding themselves. Everyone else watches the public screen. Observers keep their room seats and scores. The host can still stop the module.

Tools run one at a time in the same slot as games. Closing a tool leaves scores, game count and the last result unchanged. To try the optional [dice example](examples/dice/), copy that folder into games/dice and restart the server before creating a room.

[Module contract](docs/GAME_API.md) · [UI helpers](docs/FRONTEND_GAME_API.md)

## TV mode

1. Open **TV mode** in the lobby to see the eight-digit display code.
2. On the TV or projector, open the same server address, choose **TV mode** on the welcome screen and enter the code. You can also open a display tab on your computer.
3. Players scan the QR code on the display. They answer on their phones. The screen shows the lobby, public game state, scores and latest results without taking a seat.

The code is valid while the room exists. Treat it as a public invitation within your trusted network. It grants no host access. If the screen uses a different network interface, share a working invitation from the lobby.

## Room controls and game library

In **Room settings** the host can name the party, set the seat limit, close admission or approve new guests. Compare the guest’s six-digit code with the request before accepting. Existing players can reconnect. Occupied and reserved seats count toward capacity.

Between games the host can reset scores while retaining match history or transfer hosting to a connected player. Keep the original server running. Transferring the role does not move the server. Room settings, pending requests and the TV code are local to the live session and are not exported.

Use **Games** to search by name, ID, description or author. Filter by category, player count, current group or favorites. Stars are saved locally. Duration is an estimate.

## Themes and languages

Choose Midnight or Ocean on the welcome screen or in Settings. System default follows the browser’s preferred languages, matching regional tags and then their base language. English is the fallback. In Settings you can upload a background for the selected theme or reset it. Manual choices and custom images stay in the local browser. About credits the project author and the authors of the active theme and translation.

[Theme and translation submission guide](CONTRIBUTING.md) · [Инструкция на русском](CONTRIBUTING.ru.md)

## Resume a party

Between games, select **Save** and share or download the .fun file. The browser also keeps the latest save for up to five rooms per site address. A different browser, host or port may show a different list.

Select **Load save**, choose the host profile and create a new lobby. Guests scan the new QR code, choose their previous names and show the host a six-digit code. The host selects **Return seat** beside each name and enters the code within five minutes.

Saves contain player profiles, scores and game history. Anyone with the file can read it or start an independent copy. Access tokens stay out of the file. Unsaved sessions disappear when the server stops.

## Shared game assets

[Browse the shared library](shared/README.md) for a 52-card deck, a card back and all six faces of a die. The server provides these local SVGs to every game at `/shared/`.

## Game API updates in 0.9.1

Game API 1 adds an optional player lifecycle hook and private action receipts. Use a stable action ID for retries. Set `phase_guard` in the game manifest to require a matching phase. See the [server contract](docs/GAME_API.md), [client example](docs/FRONTEND_GAME_API.md) and [wire format](docs/WEBSOCKET_PROTOCOL.md). Existing modules can keep their API versions.

## Development

Run `python -m app validate` from the root to check installed game modules, environments, translations and themes without starting a server. It imports Python modules, so only check trusted code. The command exits with 1 on validation errors. It checks files and contracts, not actual gameplay or visual quality.

The bundled client runs without Node.js, nginx or a database. To rebuild after changing a theme, translation or client component, run `npm ci` and `npm run build` inside `frontend/`. Run `npm run test:ui` there with Chrome installed and Python available on PATH.

Run the server and package tests from the project root in an activated Python environment

```sh
python -m pip install -r requirements-test.txt
python -m unittest discover -s tests -v
```

Copy trusted game modules into `games/{id}/`, restart the server and refresh the browser. Compatible modules use frontend_api_version 1 and frontend/index.js. Modules run with server and browser privileges. Use a single server process on a trusted LAN. Avoid logging WebSocket URLs because they contain credentials.

### Technical references in Russian

[Network and Termux](docs/NETWORK.md) · [Saves](docs/SAVES.md) · [HTTP](docs/BACKEND_API.md) · [WebSocket](docs/WEBSOCKET_PROTOCOL.md) · [Creating games](docs/GAME_CREATION.md) · [Game API](docs/GAME_API.md) · [Game UI](docs/FRONTEND_GAME_API.md) · [Question packs](docs/ENVIRONMENT_FORMAT.md) · [Client](docs/FRONTEND_COMPONENTS.md)

## Game API checks in 0.9.3

Run `python -B tests/check_scenarios.py` from the project root after installing the test dependencies, Chrome and running `npm ci` in frontend/. The [five scenarios](docs/GAME_API_CHECK_0_9_3.md) cover private voting, cards, roles, shared drawing and team scoring. They run in a temporary directory and leave games/ untouched.

## Release and license

[Changes](CHANGELOG.md) · [Compatibility](docs/COMPATIBILITY.md) · [Security](SECURITY.md)

Original Fun code is licensed under the [PolyForm Noncommercial License 1.0.0](LICENSE). See the [official terms](https://polyformproject.org/licenses/noncommercial/1.0.0). Third-party materials retain their own terms, including the [client notices](frontend/THIRD_PARTY.txt).


## Building releases

In a clone with the submodule initialized and Python dependencies installed, run `python scripts/build_release.py`. It packages the committed HEAD and pinned Fun-Games revision, validates the archives and saves them in `release/`. Run **Fun packages** manually in GitHub Actions to build artifacts. Pushing a `v*` tag also publishes the archives to GitHub Releases.
