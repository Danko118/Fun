# Contributing themes and translations

[Русская инструкция](CONTRIBUTING.ru.md)

To propose a theme or translation for a Fun release, open a **GitHub pull request** (called a merge request on some platforms). The maintainer reviews each submission and may include it in a future release. Opening a PR does not guarantee inclusion.

## Prepare a package

Fork the repository, create a branch from the default branch and give your package a unique ID. Use UTF-8 JSON. Each file needs version 1, an id matching the filename without .json, a display name and a non-empty author. Use the public name or handle you want displayed in About. Keep credits when editing an existing package.

### Theme

Copy [Ocean](frontend/src/themes/ocean.json) to `frontend/src/themes/forest.json`. A minimal example is

```json
{
  "version": 1,
  "id": "forest",
  "name": "Forest",
  "author": "YourHandle",
  "tokens": {
    "accent": "#93efbd",
    "action": "linear-gradient(110deg,#126043,#175842)",
    "round": "16px"
  }
}
```

Use lowercase letters, digits and hyphens, beginning with a letter. Missing tokens inherit [Midnight](frontend/src/midnight.css). Set only the following values.

- Backgrounds and surfaces use bg, surface, panel, shell and sky.
- Borders and text use line, hair, text and muted.
- Controls and status use accent, action, glow, soft, gold, green and red.
- Panel radius, control radius and shadow use round, button and shadow.

Use hex colors, gradients, pixel lengths and CSS shadows. Keep the package offline and free of external URLs, CSS imports, scripts and custom selectors. Check contrast, focus indicators, disabled controls and dialogs.

For an optional background, put an image next to the theme JSON in `frontend/src/themes/` and add a top-level field such as `"background": "forest.webp"`. Use a unique filename with a lowercase .webp, .png, .jpg or .jpeg extension. The image covers the screen. Without an image the theme uses sky or its background color. Players can override the image in Settings.

### Translation

Copy [English](frontend/src/locales/en.json) to `frontend/src/locales/fr.json` for French, for example. Set id to `fr`, name to `Français` and author to your public credit. Use lowercase language tags such as `pt-br`. Translate the values in ui, network, save and games. Keep keys, line breaks, Markdown structure and named placeholders such as `{count}` and `{name}`. Preserve the meaning of errors and accessibility labels. Leave player names and shared question packs unchanged.

## Check your work

Use Python 3.11+, Node.js with npm and Chrome. With the Python environment activated, run from the repository root

```sh
python -m pip install -r requirements-test.txt
python -m unittest discover -s tests
cd frontend
npm ci
npm run build
npm run test:ui
cd ..
python -m app
```

Vite includes local JSON packages at build time. Rebuild after edits. Select your package on the welcome screen or in Settings. Verify About, the lobby, an invitation, a game and the save dialog on desktop and a narrow phone. For translations also test system language selection and long labels.

## Open the pull request

Use an English title such as `Theme: Forest` or `Translation: French (fr)`. Target the default branch. Include the following in the description.

- Package ID, display name, author and scope of changes
- Desktop and mobile screenshots, with private data removed
- Checks run, results and any known limitations
- Sources and permissions for any material you reused

Keep unrelated changes out of the PR. Respond to review comments in the same branch. Review covers attribution, offline use, readability, accessibility, translation accuracy and compatibility with the current release.

## Code contributions

Open a pull request with the purpose, changes and checks performed. Run the tests in [README](README.md), update both languages and follow the [API compatibility rules](docs/COMPATIBILITY.md). Include attribution and permission for contributed material. Review the [project license](LICENSE) before contributing.
