# Notes for coding assistants

Edge Dash is a dashboard for the Corsair Xeneon Edge, a 2560 × 720 touch
display, on Linux. Three processes:

| Part | Where | Runs as |
|---|---|---|
| Backend: FastAPI, a hub that polls modules and broadcasts over a WebSocket | `backend/` | `edge-dashboard.service`, port 8765 |
| Kiosk: the window on the display, PySide6 and QML | `shell/qml_kiosk/` | `edge-kiosk.service` |
| Settings window: Tauri with React | `gui/` | started from the tray |

Widgets are found by name in `backend/modules/`, `shell/qml_kiosk/qml/widgets/`
and `widgets/`. Store plugins bring all parts in one folder.

## Writing a widget

Follow `skills/edge-dash-widget/SKILL.md`. It has the working order, the
rules, a template plugin in `skills/edge-dash-widget/template/` and checks
in `skills/edge-dash-widget/checks/test_plugin.py`. `docs/widgets.md` is the
long reference.

## Commands

```bash
uv sync                                   # Python environment
uv run pytest                             # backend and kiosk tests
uv run ruff check                         # lint
cd gui && npm ci && npm test              # settings window tests
cd gui && npm run build                   # type check and build the frontend
/usr/lib/qt6/bin/qmllint -I shell/qml_kiosk/qml <file.qml>
```

## Rules

* **Never test against the user's real setup.** `config.local.yaml` is the
  user's live config; the settings API writes to it. Tests and hand-started
  backends use `EDGE_CONFIG`, `EDGE_PLUGINS_DIR` and `EDGE_WALLPAPERS_DIR`
  pointing at a temporary folder and a different port. Do not stop, restart or kill the user's
  running services unless asked.
* **No continuous animation in the kiosk.** Every moving surface redraws the
  whole window and costs about 20 CPU points. The one exception is the film
  behind the steampunk theme (`BackgroundVideo.qml`): 24 frames per second,
  decoded by the graphics card, measured at about 2 points.
* **Texts in both languages.** Every visible string goes into
  `frontend/locales/de.json` and `en.json` (store plugins: their own
  `locales/`). Docs exist as `*.md` and `*.de.md`; change both.
* **Changes visible to users** get an entry under "Unreleased" in
  `CHANGELOG.md`. A new built-in widget also gets a row in the widget tables
  of `README.md` and `README.de.md`.
* **Writing style** in docs, comments and UI: plain sentences, no em dashes.
