# Changelog

## 1.0.0

- Added Windows and POSIX launchers that prepare a local virtual environment and reuse it offline.
- Reduced runtime dependencies and added game, tool, theme and language counts at startup.
- Added HTTP body and player WebSocket budgets. Removed wildcard CORS. Use the same origin or the Vite development proxy.
- Improved loading, retry and empty-library screens. Hosts can inspect a module layout before restarting.
- Documented the Game API v1 compatibility policy, test scenarios and release checks.
- Added GitHub checks and contribution templates. Adopted PolyForm Noncommercial 1.0.0 for original Fun code.

### Upgrade from 0.9.3

Export results before stopping your server. Keep your games, install dependencies from the new requirements and reload open pages. The FUN1 save format and module API numbers are unchanged. Custom clients must respect the new transport limits. Add the new UI keys to external translations using en.json as the reference.

## 0.9.3

Five isolated browser scenarios for voting, cards, roles, shared drawing and team play.

## 0.9.2

Participant selection, spectators and tools without scoring.

## 0.9.1

Action receipts, phase checks and player lifecycle events.
