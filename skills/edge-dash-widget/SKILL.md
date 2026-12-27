---
name: edge-dash-widget
description: Build or change a widget for Edge Dash, the Linux dashboard for the Corsair Xeneon Edge touch display. Covers store plugins (a folder with manifest.json, a QML view, an optional Python backend module and de/en texts) and, briefly, built-in widgets. Use when asked to create, extend, fix, test or package an Edge Dash widget or plugin, or to work on files under plugin-sources/, examples/plugins/ or skills/edge-dash-widget/template/.
---

# Writing an Edge Dash widget

Edge Dash shows tiles on a 2560 × 720 touch display. A widget has up to three
parts that never import each other:

| Part | File in a store plugin | Job |
|---|---|---|
| Backend module | `module.py` | Python, produces data on a clock or on events |
| View | `Widget.qml` | QML, draws the data, handles taps |
| Manifest | `manifest.json` | Makes the widget known to the store, the layout editor and the loader |

The hub runs every module, sends each answer over one WebSocket, and the kiosk
hands it to the views that subscribed:

```text
poll() / emit() → hub → {"module", "data", "ts"} → WebSocket → bridge → receive(module, data)
```

A widget without data of its own (a clock, a drawing pad) is only a view and a
manifest.

`docs/widgets.md` explains every part in depth. This file is the working
order and the rules. Read the relevant section of `docs/widgets.md` when a
detail is not covered here.

## Start from the template

`skills/edge-dash-widget/template/` is a complete, working store plugin: a
tally counter with a setting, layout options, a command, a confirmation
dialog and a compact variant. Copy it and rename it:

1. Pick an id: 3 to 40 characters, lowercase letters, digits and hyphens,
   starting with a letter. It must not be the name of a built-in widget
   (`weather`, `disk-usage`, ...). The id is the folder name, the widget id in
   the layout and usually the module name too.
2. Copy the folder. Outside a checkout of this repository any place works;
   inside it, use `plugin-sources/<id>/`, which git ignores.
3. Replace `my-widget` with the id in all five files: `manifest.json` (`id`,
   `modules`, every `label_key`/`help_key`), `module.py` (`NAME`),
   `Widget.qml` (`moduleNames`, the `tr()` prefix, the command URL) and both
   files in `locales/`. Rename the class `MyWidgetModule`.
4. Fill in `name`, `summary`, `description` (each `de` and `en`), `author`,
   `category`, `accent`, `symbol`.
5. Replace the counter with the real thing, keeping the structure.

## The manifest

```json
{
  "app": "edgedash",
  "type": "widget",
  "id": "my-widget",
  "version": "1.0.0",
  "min_app_version": "1.7.3",
  "name": { "de": "…", "en": "…" },
  "summary": { "de": "…", "en": "…" },
  "category": "other",
  "view": "Widget.qml",
  "module": "module.py",
  "modules": ["my-widget"],
  "variants": ["compact"]
}
```

| Field | Rule |
|---|---|
| `app`, `type` | always `edgedash` and `widget`. Without `app` the store treats it as a DECK//SWITCH plugin and refuses it. |
| `version` | `MAJOR.MINOR.PATCH`. The store refuses a version it already has, so raise it for every upload. |
| `min_app_version` | `1.7.3` or newer when the view uses `Ui`, `Card`, `Chip`, `IconButton`, `ActionButton`, `Fab`, `SectionHeader`, `Slider` or `Glyph`. At least `1.7.0` for `dependencies`. |
| `category` | one of `system`, `monitoring`, `media`, `time`, `productivity`, `smarthome`, `weather`, `video`, `other`. |
| `accent`, `symbol` | card colour (`#rrggbb`) and a Tabler icon (`ti:<name>`) for the store and the widget list. |
| `icon`, `screenshots` | optional image files in the folder. Screenshots are 1280 px wide. Use invented data in them, never real names, accounts or devices. |
| `screenshots_i18n` | optional, screenshots of their own per language: `{"en": ["screenshots/en.png"]}`. A language without an entry shows `screenshots`. |
| `module`, `modules` | the Python file, and every module name it registers. A module may register only names listed here, and none that already exists. |
| `variants` | `["compact"]` lets the layout pick a smaller look; the view receives it as `compact`. |
| `options` | per-tile fields for the layout editor, see below. |
| `dependencies` | `{"python": ["pkg>=1.0"], "system": ["ffmpeg"]}`. Wheels only, no URLs. See "Dependencies" in `docs/widgets.md`. |
| `settings` | an HTML page of its own for the settings dialog, only when fields are not enough (accounts, logins). See `plugin-sources/calendar/settings.html`, if present, and `docs/widgets.md`. |

`options` and the module's `settings_schema` use the same field format:

| Key | Meaning |
|---|---|
| `key` | name in `options` (view) or in the module's config block |
| `type` | `bool`, `int`, `float`, `text`, `select`, `list`, `color` |
| `label_key`, `help_key` | translation keys |
| `default` | the value of an untouched field |
| `min`, `max`, `step` | for numbers |
| `options`, `option_label_keys` | the values of a `select` and their translation keys |
| `depends_on` | `{"other_key": "value"}` shows the field only while another has that value |
| `secret` | masks the value in the API; for API keys and passwords (settings only) |

Per tile (it differs between two tiles of the same widget) goes into the
manifest's `options`. Per installation (an account, a server address) goes
into the module's `settings_schema`.

## The backend module

```python
from backend.modules.base import Module, SettingField, register_module

@register_module
class MyWidgetModule(Module):
    name = "my-widget"
    default_interval = 60.0            # seconds between poll() calls
    settings_schema = [SettingField(key="step", type="int",
                                    label_key="settings.mod.my-widget.step", default=1)]

    def __init__(self, config):
        super().__init__(config)
        self.step = int(config.get("step", 1))   # same default as the schema

    async def setup(self): ...          # once, before the first poll: open connections
    async def poll(self) -> dict: ...   # JSON-serialisable dict
    async def teardown(self): ...       # on reload and shutdown: close what setup opened
    async def command(self, action, args) -> dict: ...   # taps from the view
```

Rules:

* **Absolute import**: `from backend.modules.base import ...`. Helper files in
  the plugin folder are imported relatively: `from .helpers import x`.
* **Never block the event loop.** File reads, subprocesses, psutil and other
  blocking calls go through `await asyncio.to_thread(...)`. HTTP uses
  `httpx.AsyncClient` with a timeout (10 seconds is usual). D-Bus uses
  `dbus_next.aio`.
* **Choose the largest interval the view tolerates.** An hour for a moon
  phase, ten minutes for weather, a second for CPU load. When the source
  signals changes itself, call `await self.emit(data)` and keep the interval
  long.
* **Always answer.** When there is nothing to show, return
  `{"available": False, "reason": "<key>"}` and let the view show the reason
  as text. When a fetch fails but an older answer exists, send the older one
  with `"stale": True`. Never let `poll()` raise on an expected failure.
* **Defaults match.** The default in `__init__` and the one in
  `settings_schema` must be the same, and values from the config are checked,
  not trusted.
* **Commands**: `command(action, args)` returns `{"ok": True, ...}` or
  `{"ok": False, "error": "<key>"}` (HTTP 400). An unknown action raises
  `NotImplementedError` (HTTP 404). Push the new state with `emit()` instead
  of returning it, so every tile updates.
* **Check what reaches the system.** Anything from `args` that is passed to a
  shell, a file path, D-Bus or a URL is checked against what the module
  itself listed before. `plugin-sources/bluetooth/module.py`, if present,
  only accepts device paths its last answer contained.
* **Secrets** are `SettingField(..., secret=True)` and never appear in the
  `poll()` answer or in logs.
* Log with `from loguru import logger`; `logger.debug` for repeated failures,
  `logger.warning` once.

## The view

```qml
import QtQuick
import QtQuick.Layouts
import EdgeDash

Item {
    id: root
    property var theme                     // set by the window
    readonly property var moduleNames: ["my-widget"]
    property var options: ({})             // the tile's `options` from the layout
    property bool compact: false           // true for the compact variant
    property var confirm: null             // the shared question dialog

    property var payload: null
    function receive(module, data) { payload = data }

    function tr(key) { return bridge.tr("widget.my-widget." + key) }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0
        Heading { theme: root.theme; label: root.tr("title"); Layout.bottomMargin: Style.headingBottom }
        // ...
    }
}
```

The window sets `theme`, `options`, `compact`, `confirm` and `online` only
when the view declares them. `receive()` is also called once with the last
known payload when the tile loads, so the tile never starts empty on a
running display.

What `import EdgeDash` provides:

| Name | Use |
|---|---|
| `Ui` (singleton) | colours `Ui.fg`, `Ui.muted`, `Ui.accent`, `Ui.accent2`, `Ui.ok`, `Ui.warn`, `Ui.bad`, `Ui.surface`, `Ui.border`, `Ui.pressed`, `Ui.track`, `Ui.onAccent`; `Ui.font`; `Ui.corner`, `Ui.pill(height)`, `Ui.touch` (44); `Ui.color(key, fallback)` for any other theme key such as `"font-mono"` |
| `Style` (singleton) | sizes the same in every theme: `headingBottom`, `subSize`, `subBottom`, `axisSize`, `chartMinHeight`, ... |
| `Heading` | the tile heading; needs `theme: root.theme` |
| `Card` | a surface; `interactive: true` and `onTapped` make it a button |
| `ActionButton` | a button with text: `label`, `icon`, `filled`, `onTapped` |
| `IconButton` | a symbol to tap: `icon`, `tint`, `iconSize`, `on`, `onTapped` |
| `Chip` | a filter or tab: `label`, `on`, `onTapped` |
| `Fab` | the round main button in a corner: `icon`, `onTapped` |
| `SectionHeader` | a heading inside a tile: `text`, `alert` |
| `Slider` | `value`, `maximum`, `vertical`, `moved()`, `finished()` |
| `Glyph` | an icon: `name` (Tabler name, without `ti:`), `tint`, `size` |
| `Chart`, `MetricWidget`, `CoreBars` | the sparkline and the metric tile of the CPU and GPU widgets |
| `Confirm` | the dialog behind `confirm`; widgets use the injected one |

From the bridge:

| | |
|---|---|
| `bridge.tr(key)` | a translated string, the key itself when missing |
| `bridge.api` | base URL of the backend, for commands and REST calls |
| `bridge.metrics.metric_size` | the large figure size of the current theme |
| `bridge.cached(module)` | the last payload of a module |
| `bridge.iconUrl("ti:<name>", colour)` | an icon file, when `Glyph` does not fit |
| `bridge.pages`, `bridge.currentPage` | the layout's pages (`title`, ...) and the index in view (1.8.0) |
| `bridge.nextPage()`, `previousPage()`, `firstPage()`, `showPage(i)` | turn the display's page (1.8.0) |

Icons are the Tabler outline set (`frontend/vendor/tabler/tabler-sprite.svg`,
about 5000 names such as `bluetooth`, `device-gamepad-2`, `battery-3`).

### Commands from a tap

```qml
function send(action, args) {
    var xhr = new XMLHttpRequest()
    xhr.open("POST", bridge.api + "/api/modules/my-widget/command/" + action)
    xhr.setRequestHeader("Content-Type", "application/json")
    xhr.onreadystatechange = function () {
        if (xhr.readyState !== XMLHttpRequest.DONE) return
        // On failure the body is {"ok": false, "error": "<key>"}: show tr("error." + key).
    }
    xhr.send(JSON.stringify(args || {}))
}
```

Destructive actions ask first:
`confirm.ask(text, buttonLabel, isDanger, function (ok) { if (ok) send(...) })`.

## Rules that break things

* **No continuous animation.** Anything that moves all the time redraws the
  whole window and costs about 20 CPU points, however small it is. Animate a
  change, not a state. A repeating `Timer` runs only while the tile is shown:
  `running: root.visible && ...`, with `triggeredOnStart: true` when it keeps
  something current.
* **Check colours from the config.** An invalid value in a `color` property
  crashes Qt. Test against `/^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/` and fall back
  to a `Ui` colour (see `ownColour` in the template).
* **Bindings, not assignments.** A value set in `Component.onCompleted` or in
  a handler replaces the binding and never updates again. Compute through a
  `readonly property` instead.
* **Rebuild lists only when the set changes.** Bind a `ListView` model to an
  array from the payload, or keep a `ListModel` and rebuild it only when a key
  built from the item ids changes. Clearing a model on every frame resets
  scrolling and reloads images.
* **Do not name a property `data`**: it collides with `Item.data`.
* **One character for "no value"**: the en dash `–`.
* **Store views import `EdgeDash`**, never `".."`. Built-in views do the
  opposite.

## Design rules

Recommendations; nothing rejects a plugin that ignores them. They make a tile
fit next to the others in every theme:

* Colours from `Ui`. `ok`, `warn`, `bad` only for what they mean. No fixed hex
  colours except where the colour is data (a calendar's colour, a picture). No
  `Qt.rgba(1, 1, 1, …)`: it disappears on a light theme; use `Ui.pressed` or
  `Ui.track`.
* Corners from `Ui.corner`, round things with `Ui.pill(height)`.
* Anything tappable is at least `Ui.touch` (44 px) high. The display is used
  with a finger.
* Tiles are wide and short. Plan for about 840 × 700 px at full height and a
  third of that when stacked; the compact variant drops secondary lines and
  charts. Leave charts out with a `Loader` rather than `visible: false`, which
  still costs a texture.
* One main action per view (a filled `ActionButton` or a `Fab`), everything
  else plain.
* Error and empty states say what is going on in one short line, in the
  widget's own words, never a raw exception.
* Temperatures follow `display.units` (Celsius or Fahrenheit, under System).
  The module always reports Celsius; the view shows it with
  `Temperatures.format(celsius, decimals, withUnit)`, converts chart values
  with `Temperatures.convert()` and takes the sign from `Temperatures.unit`.
  A hardware reading (processor, graphics card, drive, sensor) uses
  `formatSystem()`, `convertSystem()` and `systemUnit` instead; they follow
  `display.system_units` (Edge Dash 1.9.2). Never write "°C" in a view.

## Texts

Every visible string comes from `locales/de.json` and `locales/en.json`, flat
and dotted, with `{name}` placeholders. Only keys in the widget's own space
are loaded:

* `widget.<id>.…` for the view
* `settings.widget.<id>.…` for manifest `options`
* `settings.mod.<module>.…` for the module's `settings_schema`

Both files have the same keys. A key built at run time (`tr("error." + key)`)
ends the literal part with a dot, and every possible completion exists in
both files. When the user writes German, both languages are still needed.

## Check your work

From the root of an Edge Dash checkout (`uv sync` once):

```bash
# hard rules: manifest, texts, install like the store, module answers
PLUGIN=plugin-sources/my-widget uv run pytest skills/edge-dash-widget/checks/test_plugin.py

# the view: typos, unknown properties, missing imports
/usr/lib/qt6/bin/qmllint -I shell/qml_kiosk/qml plugin-sources/my-widget/Widget.qml
```

`qmllint` reports `Unqualified access` for `bridge` and `modelData` and
`var declaration ... hoisted` in every widget; those are expected. Anything
else is worth fixing.

Write a test for the module's own logic as well. Pure functions (parsing an
API answer, a calculation) go into a separate file such as `parse.py` and are
tested with plain dicts. For the module itself, install the folder the way
`checks/test_plugin.py` does, instantiate the class from `get_registry()`,
replace the network or bus with a fake, and `await` `poll()` and `command()`.
`plugin-sources/tests/test_bluetooth.py`, if present, is a full example.
Keep test files outside the plugin folder: everything in the folder ships.

To see it on a running Edge Dash: settings window → **Plugins** → **Install
plugins**, then choose the folder. That installs without the store, and the
widget can be placed in **Layout**. Then:

```bash
curl -s localhost:8765/api/snapshot | python3 -m json.tool | less   # what the module last sent
journalctl --user -u edge-dashboard -u edge-kiosk -f                # errors from both sides
```

If a value is in the snapshot, the module works and the view is where to look.

**Never write to the user's real config or plugins folder to test.** The
tests above use a temporary folder. A backend started by hand for testing
gets its own copy: `EDGE_CONFIG=/tmp/x/config.yaml EDGE_PLUGINS_DIR=/tmp/x/plugins`
and a different `server.port`. Do not stop or restart the user's running
services unless asked.

## Packaging

The store takes a zip of the folder. Build it with the same packer the
install uses, which skips caches:

```bash
uv run python -c "import sys; from pathlib import Path; from backend import store; \
  Path(sys.argv[2]).write_bytes(store.pack(Path(sys.argv[1])))" plugin-sources/my-widget my-widget-1.0.0.zip
```

Submitting happens in the settings window under **Plugins → Submit a plugin**,
signed in with GitHub. Leave that to the user.

## A built-in widget instead

Only when the change goes into Edge Dash itself (a pull request, not the
store). The same three parts live in the repository and are found by name:

* `backend/modules/<name>.py`, importing `from .base import ...`
* `shell/qml_kiosk/qml/widgets/<CamelCase>.qml`, importing `".."` instead of
  `EdgeDash` (`disk_usage` becomes `DiskUsage.qml`)
* `widgets/<name>.json` with `modules`, `variants`, `options`
* texts in `frontend/locales/de.json` and `en.json`
* a row in the widget tables of `README.md` and `README.de.md`, a test in
  `tests/`, an entry under "Unreleased" in `CHANGELOG.md`

Ids of built-in widgets use underscores. Run `uv run pytest` for the whole
suite. `docs/widgets.md` covers this path in full.

## Before handing over

- [ ] `checks/test_plugin.py` passes, `qmllint` shows only the expected notes
- [ ] the module has its own test with a fake source
- [ ] every visible text is in both locale files
- [ ] empty, unavailable and error states show a line of text, not a blank tile
- [ ] taps are at least 44 px, nothing animates continuously
- [ ] the compact variant was looked at, if declared
- [ ] `version` raised when the plugin was published before
- [ ] screenshots, if any, show invented data
