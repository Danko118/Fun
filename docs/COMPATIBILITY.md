# Fun 1.x compatibility

Game API 1, Frontend Game API 1 and FUN1 are the baseline for Fun 1.0. The platform version, game release version and environment schema version are independent.

## Author checklist

1. Start with the [complete module](GAME_CREATION.md). Keep manifest.json and game.py in games/<id>/ and export mount from frontend/index.js. Set api_version and frontend_api_version to 1. The directory name must equal the manifest ID.
2. Use kind `game` for matches with results or `tool` for utilities. Keep secrets in private_state. Use context.players for participants and enforce actions on the server.
3. Give the module its own version, for example 1.2.0. Increment environment_format when the module requires an incompatible content schema. Include author, language-specific labels and rules.
4. Check [server hooks](GAME_API.md), [client components](FRONTEND_GAME_API.md) and [WebSocket events](WEBSOCKET_PROTOCOL.md). Run `python -m app validate` with trusted modules and test guests, TV, reconnects and stopping a match.

## Compatibility policy

Within v1, new optional fields, events and hooks may be added. Ignore unknown optional fields and events. Keep existing required signatures, payload semantics and defaults. An incompatible contract requires a new API number, migration notes and compatibility tests. Legacy API 0 remains a separate path. A module version string does not opt a game into a different API.

Plugins share a process and browser origin. A fresh game instance owns each match. Keep mutable state on that instance. Module globals can leak data between rooms. Never send secrets in public state or broadcast events. A private UI control alone cannot protect data already sent to a viewer.

The [five scenarios](GAME_API_CHECK_0_9_3.md) run outside the installed library. Run `python -B tests/check_module.py` to check the documented template and `python -B tests/check_scenarios.py` for multi-client behavior after installing frontend dependencies and Chrome.
