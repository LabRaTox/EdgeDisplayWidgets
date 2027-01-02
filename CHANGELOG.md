# Changelog

## Unreleased

### New

- **A theme can draw frames around the tiles.** A rail down the side and a bar
  along the top, joined in a sweeping corner, in the theme's own colours, with
  small numbers in the pieces if it likes. A few properties in the stylesheet
  are enough, see [Writing a theme](docs/themes.md).
- **A theme can fill the buttons.** With `--button-colors` they become solid
  blocks in the colours it names, in the built-in widgets and in plugins that
  support it.

![The Edge Dashboard with a theme that draws coloured frames around the tiles and fills the buttons](docs/screenshots/kiosk-frames.png)

*The changes make themes like this one possible.*

- **Pictures in the release notes.** The settings window shows them when it
  offers an update. A click opens one in full size in the browser.

### Fixed

- **The heartbeat strip in a narrow column cut off its text.** It kept the
  inset of a strip that lies flat.
- **A power supply's case temperature was called "Gehäuse" in English too.** It
  now follows the language of the display.

## 1.9.3 · 28 December 2026

### New

- **Discover: a start page for the plugins.** The plugins page opens with the
  newest plugin large on top and rows from the store below: new, popular,
  recently updated and top rated, each plugin with a picture. The categories
  are one click away, and the search there covers widgets and themes at once.
- **Updates from within the app.** Edge Dash looks for new releases on GitHub
  twice a day, says so with a notification, in the tray menu and in the top bar
  of the settings window, shows what is new and installs it with one click. That
  works for the one-line installation and for the Arch package. If the new
  version does not start, or the display stays black, the one-line
  installation goes back to the old one. Afterwards the settings window starts
  itself again; on KDE Plasma it comes back where it was.
  Under System the search can be switched off or started by hand. A git
  checkout is only told about new versions, never changed. The first version
  that can be installed this way is the one after this.
- **Screenshots in your language.** A plugin can bring its own screenshots per
  language (`screenshots_i18n`), and the settings window shows those of its
  language. Plugins without them look the same as before.
- **A real text editor in the notes.** The tool bar has what Joplin's has:
  undo and redo, bold, italic, strikethrough, link, code, the three kinds of
  lists, indent, headings, quote, line, table and date. Bold shows as bold
  while you write, Enter goes on with a list, and Ctrl+B, Ctrl+I and Ctrl+K
  work as usual. A reading view shows tables and the pictures from Joplin, and
  one tap opens the note in Joplin itself. Changes made in Joplin now appear
  even while the cursor is in the note.
- **Lists can suggest their entries.** A plugin's list option can offer values
  to choose from while you type, such as the installed apps for the
  notifications plugin. Your own text still works.
- **A theme that looks like your desktop.** The new theme "desktop" takes the
  colours, fonts and wallpaper of the desktop and follows every change. On KDE
  Plasma it reads the colour scheme and the wallpaper of the Edge itself, on
  GNOME light or dark, the accent (on Ubuntu that of Yaru), high contrast and
  the background, a plain colour included. Cinnamon, MATE, XFCE
  and LXQt bring their own as well. On Hyprland, Sway and i3 it knows Omarchy,
  pywal, swww, hyprpaper, swaybg, feh and nitrogen.
- **A theme's file can change while it is in use.** The display watches the
  stylesheet of the current theme and shows a change right away. A program
  that follows the desktop's colours can write a theme this way, and working
  on a theme needs no switching back and forth. Built by
  [James Smith](https://github.com/JimiSmith).
- **A theme's stylesheet can name a background picture.** `--wallpaper` takes
  the path of a picture anywhere on the computer, so a program that writes the
  theme can also bring the desktop's wallpaper to the display. Built by
  [James Smith](https://github.com/JimiSmith).

### Changed

- **What you set at a tile counts for that tile only.** The dialog of a space
  in the layout no longer mixes in the settings that all tiles of a widget
  share. Those, such as accounts, are under Plugins.
- **"Back" on a plugin's page leads to where you were.** The list and the rows
  of the start page keep their place.
- **Steampunk: a moving background.** Behind the pages of the steampunk theme
  brass gears turn, a small steam engine runs, gauges tremble and steam rises
  from the pipes, in a loop without a visible seam. The tiles are darker, so
  text stays readable over it. The film stands still in the night window, and
  your own background pictures replace it. Measured on a Ryzen 9 7950X3D it
  costs the display about two points of one processor core where the graphics
  card decodes the film, and more where it cannot.

### Fixed

- **Long notes from Joplin stay whole.** Editing a note of more than 50,000
  characters on the display cut off the rest when it was saved.
- **Downloads on a plugin's page count every version.** The number was that of
  the latest version only and started at zero with each release. The list of
  your own plugins shows the total as well.
- **Settings window:** the value beside the slider for the tile opacity stays
  on one line, and the note that the autostart cannot be switched without a
  systemd user session comes in the window's language.
- **KDE Plasma 6.8: the installer deleted your other window rules.** Since
  Plasma 6.8 KWin keeps the list of its rules in another place. The installer
  and `edge-dashboard-window-rule` still wrote the old one, and KWin then
  deleted every rule that was not on it. They now leave your rules alone.
- **No clock on some Ubuntu and Debian systems.** Without `libva2` and
  `libva-drm2` the clock tile stayed empty. The installer now notices and names
  the packages.

## 1.9.2 · 24 December 2026

### New

- **Device mode: the Edge as a device of its own instead of a monitor.** Under
  System the settings window checks whether it can work on this computer, sets
  it up, updates it and takes it back. The desktop then leaves the Edge alone:
  no window or pointer ends up on it, and touch stays on the dashboard. The
  work is done by [edgedash-device](https://github.com/rtylerdavis/edgedash-device),
  a project of its own by Tyler Davis, which is only downloaded on request, as
  a fixed release with a checksum. The About page names and links it ([#14](https://github.com/LabRaTox/EdgeDisplayWidgets/issues/14))
- **Your own background pictures and tile opacity.** Under Theme in the
  settings window, add pictures to lay behind the pages, one per page in
  turn, and set how opaque the tiles are. Both apply over any theme: your
  pictures replace the theme's, and the opacity changes only how much shows
  through the tiles, the colour stays the theme's. The pictures are copied,
  so moving the originals does no harm ([#9](https://github.com/LabRaTox/EdgeDisplayWidgets/issues/9))
- **System temperatures in their own unit.** Under System, Display a second
  switch sets the processor, graphics card, memory, sensors and sensor
  history to Celsius or Fahrenheit on their own, so the weather can read in
  °F while the hardware stays in °C. "Same as above" is the default and
  changes nothing. Store widgets that show hardware can follow it with
  `Temperatures.formatSystem()` ([#15](https://github.com/LabRaTox/EdgeDisplayWidgets/issues/15))

### Changed

- **The display remembers its page.** After a restart it opens the page that
  was in view last instead of always the first one.
- Comments in the code reviewed throughout: descriptions that only showed an
  example or a bare list are now plain sentences that say what the code
  does, and outdated ones are corrected. Log messages, the installer's
  warning and the settings window's "no value" mark no longer use a long
  dash. The widget docs name 1.8.0, not 1.7.5, as the version that brought
  `bridge.pages` and the page functions.

### Fixed

- **Weather: the days no longer drop out of the forecast now and then.** With
  hours and days in one tile, the days disappeared when a fetch had failed
  while rain was forecast, or when temperatures reached two digits below zero.
  The note on an old forecast now moves beside the felt temperature when the
  room is needed, and highs and lows stay side by side.
- **Steampunk: the tiles were black** instead of the theme's dark brown. The
  kiosk could not read a tile colour made of several layers.
- A store widget whose view has no `theme` property got no options, no
  compact variant and no confirmation dialog: the kiosk stopped setting up
  the tile at the missing property. It now skips it like the others.
- Settings window, System: the row under "Start at login" that lists the
  services was labelled "Units", like the temperature units further down. It
  says "Services" again ([#16](https://github.com/LabRaTox/EdgeDisplayWidgets/pull/16))
- **With Qt 6.10 the heartbeat strip stayed empty.** Qt 6.10 refuses a QML
  function named `goto`, so the quick actions deck did not load, and with it
  the whole strip. The function is now called `goToPage` ([#11](https://github.com/LabRaTox/EdgeDisplayWidgets/pull/11))
- **On Ubuntu the installer said the system PySide6 fits, and the kiosk then
  could not load.** Debian and Ubuntu ship the QML modules apart from PySide6.
  The installer now loads every QML module the kiosk imports. If one is
  missing, it asks: install the packages it names (recommended, keeps H.264)
  or take PySide6 from PyPI. `--kiosk-pyside=system` or `pypi` decides
  beforehand ([#13](https://github.com/LabRaTox/EdgeDisplayWidgets/pull/13))
- **On GNOME, logging out could stall the next session** for a minute or
  two, with apps waiting on the desktop portal. Closing the page shortcuts'
  portal session at logout started the portal again; it no longer does
  ([#12](https://github.com/LabRaTox/EdgeDisplayWidgets/pull/12))
- **A laptop started without the Edge** had the kiosk full screen on its own
  screen, hiding the desktop. The one-screen rule now skips a laptop's built-in
  panel, and the kiosk waits in a window until the Edge appears
  ([#17](https://github.com/LabRaTox/EdgeDisplayWidgets/pull/17))
- **On GNOME the kiosk opened on the main screen** instead of the Edge, while
  its log said it was placed on the Edge. The window is now shown only once it
  is on its screen. With only one screen it is mapped before it asks for full
  screen, which cage 0.2 needs, and on Hyprland it is moved onto the Edge
  once mapped, which keeps it full screen with the window rule. When the
  desktop moves it off the Edge by itself, as GNOME did across a suspend, it
  goes back ([#17](https://github.com/LabRaTox/EdgeDisplayWidgets/pull/17))
- **Under Cinnamon on Wayland the kiosk crashed at start** on a PC with an
  NVIDIA card and processor graphics. With `display.gpu: auto` it drew on the
  processor graphics, and Cinnamon cannot show frames from a second unit, so
  it closed the window. `auto` now keeps the window on the NVIDIA card in
  Cinnamon's Wayland session. On X11 it stays on the processor graphics
  ([#20](https://github.com/LabRaTox/EdgeDisplayWidgets/issues/20))
- **Pixel errors in device mode with the Edge on an NVIDIA card.** With
  [edgedash-device](https://github.com/rtylerdavis/edgedash-device), the
  kiosk runs in cage on the card the Edge is plugged into. With
  `display.gpu: auto` it drew on the processor graphics, and opening the
  page menu's overview showed pixel errors. `auto` now keeps the kiosk on
  the NVIDIA card when device mode shows the Edge through it
  ([#14](https://github.com/LabRaTox/EdgeDisplayWidgets/issues/14))
- **With Hyprland's Lua config the window rule was never read.** Hyprland
  0.55 and later with `hyprland.lua` (Omarchy, for one) load neither
  `hyprland.conf` nor its `windowrule` lines. The script now writes the rule
  as a Lua module there, for `hyprland.lua` to load with
  `require("edge-dashboard")` ([#21](https://github.com/LabRaTox/EdgeDisplayWidgets/pull/21))
- **On Hyprland, taps on the Edge landed on the main screen.** The Edge's
  touchscreen names no output, so Hyprland maps it to the focused monitor.
  The Lua module now binds it to the monitor whose description names the
  Edge, also when the Edge is plugged in later ([#21](https://github.com/LabRaTox/EdgeDisplayWidgets/pull/21))
- **On Hyprland the Edge could come up scaled** (1.6 on CachyOS, from its
  automatic scale), which left the dashboard only 1600x450. The Lua module
  sets the Edge to scale 1. That also sets the Edge's mode and position to
  Hyprland's defaults, so a config that places the Edge itself runs the
  script with `EDGE_KIOSK_KEEP_SCALE=1` ([#21](https://github.com/LabRaTox/EdgeDisplayWidgets/pull/21))
- **On KDE Plasma and GNOME, taps on the Edge could land on another screen.**
  The Edge's touchscreen names no output, so the desktop mapped it to the main
  monitor or a laptop's own panel. `scripts/window-rule.sh`, which the
  installer runs, now binds it to the Edge: the touchscreen's target display
  on Plasma, and on GNOME the Edge's entry in
  `org.gnome.desktop.peripherals.touchscreen`. A binding already set is left
  alone ([#22](https://github.com/LabRaTox/EdgeDisplayWidgets/pull/22))
- **On GNOME the Edge came up at 125 %,** its automatic scale, with the
  dashboard laid out for 2048x576 and a quarter too large. On Plasma and GNOME
  `scripts/window-rule.sh` now sets the Edge to 100 %, which GNOME asks to
  keep. `EDGE_KIOSK_KEEP_SCALE=1` leaves the scale alone ([#22](https://github.com/LabRaTox/EdgeDisplayWidgets/pull/22))

## 1.9.1 · 14 December 2026

### New

- **Heartbeat: items from other widgets in the strip.** Configure picks up to
  three widgets that offer a small view for the strip, and the strip shows
  them in its middle, in that order, each in a pill of its own colour,
  capped in length and clear of the parts on either side, as many as fit.
  They turn with a vertical strip. The weather offers one: the sign and
  temperature now, and today's high and low, in light grey-blue. A widget
  offers its item through `strip_item` in its manifest, a store widget as
  well as a built-in one (see widgets.md)
- **Heartbeat: the orientation follows the space by default.** The new
  setting "Auto (match shape)" stands the strip on its end in a space
  taller than wide, so one moved into a side column with Change widget no
  longer comes in lying flat across it. Horizontal and Vertical still fix it

## 1.9.0 · 8 December 2026

### New

- **Layout: copy, cut and paste widgets.** The menu of a space has Copy and
  Cut, a free cell or a space has Paste, also as `Ctrl+C`, `Ctrl+X` and
  `Ctrl+V`. The copy keeps the widget's variant and settings and stays when
  another page is opened, so a widget moves to another page as it is set up
- **Layout: move pages.** Arrows next to `Delete page` and a right click on a
  page's tab move a page left or right or make it the start page
- **The video window plays Twitch channels**: `player.html?kind=twitch&id=<channel>`
  shows Twitch's own embed, the stream on the left and its chat on the right.
  The Twitch widget from the store uses it from its wide tile
- **Web pages inside a tile**: the kiosk prepares QtWebEngine at start, and
  `bridge.webView` tells a widget it may load a `WebEngineView`. No Chromium
  process runs until a tile creates one. The Twitch widget plays its stream in
  the tile that way. `EDGE_KIOSK_WEB=0` in the kiosk service leaves it out
- **Video decoded on the graphics card** (VA-API) on AMD and Intel. On a PC
  with an NVIDIA card and an AMD or Intel unit next to it, the kiosk now
  renders on that unit by itself, because Chromium cannot decode on NVIDIA:
  a Twitch stream in a tile went from about 30 % of a core to 10 %.
  **System**, **Display** in the settings window has the choice of graphics
  card (`display.gpu`); saving it restarts the display window
- **Celsius or Fahrenheit for the whole display**: **System**, **Display**
  in the settings window has a units switch (`display.units`). Processor,
  graphics card, sensors, sensor history and weather all follow it. It
  replaces the weather module's own units setting; a config that chose
  Fahrenheit there keeps it. Store widgets get the same through
  `Temperatures.format()` in `EdgeDash`
- **Weather place search**: type a ZIP or postal code, a town, or
  "City, ST", and pick the place; that sets the name and the coordinates
  together. The weather settings moved from their own tab to the widget,
  like every other widget's (Plugins, or Configure on a weather tile)
- **Daily forecast on the weather tile**: a per-tile Forecast option (by
  the hour, by the day, or both) in Configure. A day shows its weekday,
  condition, high over low and chance of rain
- The weather tile's strips use the tile: a few boxes share its width
  instead of huddling on the left, they grow with a tall tile, and they
  shrink a little to fit before they scroll. On a wide tile a day's high
  and low sit side by side, and with both strips on a tight tile the
  location line makes room for them
- **A YouTube list per tile**: Configure on a YouTube tile has an own list
  under This space. A tile with a list of its own shows only that, a tile
  without one shows the shared list from the plugin settings. Modules see
  the options of their widget's tiles as `tile_options`
- **Heartbeat: choose what the strip shows.** Configure on a heartbeat strip
  has the connection (dot and word, the dot alone, or only when something is
  wrong), the sequence number, the uptime, the clock and its seconds. A strip
  saved before shows everything, as it did
- **Heartbeat: a vertical strip.** Orientation in Configure stands the
  strip on its end, for a narrow column at the side of a page, reading from
  the bottom up or from the top down
- **Heartbeat: a quick actions button.** A tile option puts a button next
  to the strip's clock that opens the quick action deck over the page, with
  its folders, pages and confirmations: below a horizontal strip, beside a
  vertical one. It closes after a run goes through, on a tap outside, or
  after half a minute untouched. Plugins can use the same button
  (`QuickActionsButton` in `import EdgeDash`)
- **Pin a strip to every page.** Pin to every page in Configure keeps a
  strip on every page, still while the pages swipe: a heartbeat strip down
  the left, say. It pins from a space along a whole edge of its page (the
  full left or right column, the full top or bottom row; elsewhere the
  switch is greyed out and says why). Its page keeps its look, the other
  pages make room, and the designer shows the strip on them as a band.
  Without a pinned strip the pages work exactly as before. Widgets offer it
  with `"pinnable": true` in their manifest. Besides the heartbeat, the page
  menu from the store can be pinned from version 1.0.1 on, as a bar of page
  buttons on every page

### Changed

- The YouTube list moved from its own tab to the widget's settings
  (Plugins, or Configure on a YouTube tile). Entries in any list setting
  move up and down there, and blank lines are dropped on save
- The video window keeps its cookies in a profile of its own under
  `~/.local/share/edge-dashboard/QtWebEngine/player`, so a cookie notice
  answered once stays answered

### Fixed

- **Saving with `EDGE_CONFIG` set** went to `config.local.yaml` instead of
  the file that was loaded, so a backend started on a copy overwrote the
  real config. It now saves to the file from `EDGE_CONFIG`
- Typing a town into the weather's place name only renamed the tile: the
  weather stayed for the old coordinates, by default somewhere in Germany
- The hourly strip stopped at 24 hours whatever the "hours ahead" setting,
  and the daily forecast was fetched but never shown
- The hourly strip showed one hour less than "hours ahead" from half past
  the hour on: the forecast starts at the current hour, which the tile drops
  by then. Two spare hours are fetched now, and the tile shows the count set
- A German, Austrian or Swiss postal code in the weather's place search
  found a town in the US or nothing: Open-Meteo knows few of them. Postal
  codes are looked up at Zippopotam now, in the countries of the window's
  language or the one named with the code (`10115, DE`)
- The heartbeat's dot stayed green while the backend hung with the
  connection still open. It turns red now when nothing has come through for
  three beats (at least five seconds), and the word says "no data"

## 1.8.0 · 5 December 2026

### New

- **Switching pages with the keyboard**: the backend registers next page,
  previous page and first page as global shortcuts through the desktop portal
  (KDE Plasma 6, GNOME 48, Hyprland), suggested as `Ctrl+Alt+Page Down`,
  `Ctrl+Alt+Page Up` and `Ctrl+Alt+Home`; the desktop asks once and lists them
  in its shortcut settings. Elsewhere `edge-dashboard page next|previous|first|<n>`
  can be bound to a key, and `POST /api/kiosk/page` does the same. Widgets get
  `bridge.currentPage` and `bridge.nextPage()` and friends, which the new page
  menu in the store uses
- **Skill for coding assistants** in `skills/edge-dash-widget/`: the widget
  rules as an Agent Skill, with a template store plugin and checks any plugin
  folder can be run against. `AGENTS.md` points Codex, Cursor and Copilot to
  it, Claude Code finds it under `.claude/skills/`
- **Sensor history** widget: the course of any reading over five minutes to a
  day. CPU load and clock, memory, swap, the network, every value of every
  graphics card, each hwmon temperature and the outside weather can be
  picked per tile. The backend keeps the last day of each in memory, so the
  graph is full when the tile appears and survives a layout save; it starts
  empty after a backend restart
- **Burn-in protection** under `System`: the picture moves by one pixel every
  few minutes, and a night window dims the display or turns it black. A tap
  wakes it for a few minutes without pressing anything. The Xeneon Edge does
  not answer DDC/CI, so the dimming is black laid over the picture; at 0 % the
  pages are not drawn at all

- **Layout designer**: the preview under `Layout` is now a design of the page
  drawn to the panel's scale. Drag a space's edge or a ruler line to resize a
  column or row, its corner to change how many cells it covers, its middle to
  move it; click or drag across empty cells to add a space and pick its widget
  in the list. Buttons add columns, rows and spaces, a picked column or row
  can be inserted beside or removed, and changes can be undone (Ctrl+Z).
  Arrow keys move the selected space, or swap its widget with the space next
  to it when no cell is free; a step that is not possible shakes the space.
  Many thanks to [rtylerdavis](https://github.com/rtylerdavis), who built
  the designer, for the great help
- **Widgets in the designer**: a Widget button and a picker with icons and a
  filter; drag a space onto another to swap their widgets; a right-click menu
  per space (configure, change, remove the widget, delete the space) and per
  empty cell (add a widget or a space there); double-click or Enter
  configures
- **Configure dialog** for the widget in a space: its variant and its own
  options (the GPU's card, a clock's zone), saved with the layout, and the
  plugin's settings from the Plugins page, saved on their own since every
  space with that widget shares them
- The old widgets list under the design is gone: the design and the Configure
  dialog do everything it did
- **Empty spaces**: a placement without a widget stays blank on the display
  instead of showing a warning

### Fixed

- The kiosk reads `.5fr` as half a share and writes out `repeat(3, 1fr)`, as
  the settings window always did; before, both came out as equal shares

### Changed

- The settings window runs on Tauri 2.13; the Python, Rust and npm
  dependencies are at their current compatible versions
- `About` shows one version for the whole app. The backend's appears next to
  it only when it differs, which means the backend still runs the old code

## 1.7.4 · 8 November 2026

### New

- **Wallpapers in themes**: a theme plugin can bring pictures that lie behind
  the pages, one per page in turn, fading on a page change
- **Plugins by the same author**: a click on an author's name, on a card or
  a detail page, shows all of their plugins

### Changed

- Other distributions and desktops:
  - the installer stops early without systemd, and on NixOS
  - package hints for openSUSE (zypper) and for image-based systems such as
    Bazzite and Silverblue (rpm-ostree)
  - the window rule works on Plasma 5
  - KWin reloads without `qdbus6`, and the tray check no longer needs it
  - the installer and the settings window hand the display variables to the
    user services, so the kiosk finds its screen on sway, Hyprland and X11
    window managers
  - `XDG_CONFIG_HOME` is honoured for the user units
  - Flatpak and Snap apps get their icons in the quick action app picker
  - GPU names are found on Debian, Ubuntu and openSUSE
- The kiosk only rebuilds its pages when the layout really changed. Saving a
  module option no longer resets running countdowns
- After the backend comes back, the kiosk reads the config again
- The network chart scales back down once a peak has scrolled out
- The config file is written readable for its owner only, it holds API keys
- The kiosk finds the Xeneon by its model name and in device pixels, so a
  scaled or rotated output works. With several screens and no match it waits
  in a window instead of covering the main monitor, and it hides while the
  display is unplugged
- Programs started from quick actions, Steam games and the settings window
  run in a systemd scope of their own and survive a restart of the backend
- Autostart on XFCE, Cinnamon, MATE, LXQt and other sessions without
  `graphical-session.target`, through an XDG autostart entry. The installer
  names the line to add on Hyprland, Sway and i3
- The tray icon appears when the panel starts after the backend or restarts
- The backend refuses requests for foreign host names while bound to
  loopback (DNS rebinding). `EDGE_ALLOWED_HOSTS` adds names
- The Hyprland snippet uses the `windowrule` syntax of 0.53 and later, and
  `windowrulev2` on older versions
- Kiosk: pages out of view are no longer drawn, and clocks, weather age,
  heartbeat and media progress rest while their page is hidden. A running
  countdown still rings. Widget guide: rest while out of view
- Kiosk: a data frame is converted once per widget that wants it rather than
  once per tile, sensor and disk rows are updated in place, and the media
  progress ticks once a second instead of four times
- Dependencies updated

### Fixed

- Saving the settings of the Quick Actions widget deleted the commands, URLs
  and folders of every action
- Clicking into a secret field and saving something else erased the stored
  secret
- Wallpapers: the picture darkened while fading, loaded twice at start,
  jumped to the first page's picture on every save and stayed in memory
  after switching to a theme without wallpapers
- The kiosk opened two connection attempts per failure while the backend was
  away
- Two saves at the same moment could overwrite each other or tear modules
  down twice
- A probe that hung kept running after every reload
- A note typed just before a page rebuild was lost
- The settings window froze while reading a large dropped file or starting
  the services, and left a zombie process per opened link
- Dashboard texts were missing in the settings window when it started before
  the backend
- A store sign-in that expired or was declined kept polling forever
- An installation that failed for lack of disk space was reported as
  "installed, but its module failed to load"
- The weather tile cut off the rain line under the hourly forecast once an
  hour with rain came in after the tile was built
- Smaller fixes: version numbers with unusual digits, media actions with a
  `name` field, Joplin answers that are not JSON, autostart status when
  systemctl hangs, Tuya errors no longer show the user id

## 1.7.3 · 1 November 2026

### New

- **Building blocks for widgets** in `EdgeDash`: `Card`, `Chip`, `IconButton`,
  `ActionButton`, `Fab`, `SectionHeader`, `Slider`, `Glyph` and the `Ui`
  singleton. They follow the theme, down to its corners. Using them is a
  choice, the guide has the design rules

### Fixed

- A plugin no longer counts a Python package another plugin brought as its
  own, which left it broken once that plugin was removed

## 1.7.1 · 1 November 2026

### New

- **One-line install and update** for systems without the Arch package:
  `scripts/get.sh`

### Changed

- On Arch the installer names the packages for the system PySide6 when the
  kiosk cannot load
- README brought up to date

## 1.7.0 · 1 November 2026

### New

- **Plugin dependencies**: a plugin names what it needs under `dependencies`
  in its manifest, Python packages and packages of the distribution, on Arch,
  Debian, Ubuntu and Fedora. They show on the plugin
  page and install along with the plugin. Python packages need no rights and
  land in a folder of the plugin's own; system packages ask for the password.
  What cannot be installed blocks the plugin and names the command to run.
  The package now depends on `uv` and `python-packaging`
- **Plugin settings pages**: a plugin can bring its own page for the settings
  dialog, in a sandboxed frame
- **Search and sorting** on the plugin page: by name in both directions,
  newest first and best rated
- The settings window comes as a finished program with every release, built
  on an old Ubuntu so it runs on current distributions too. `install.sh`
  downloads it when `npm` and `cargo` are missing
- **More distributions**: `install.sh` now runs through on Ubuntu 22.04 and
  24.04, Debian 13, Fedora 43 and Bazzite. Without a recent PySide6 on the
  system the kiosk gets a virtualenv of its own with PySide6 from PyPI, and
  the installer names the system libraries it needs, with the command
- The installer pins Python 3.13 and leaves out the development packages
- Plugins install off the event loop, so the display keeps
  updating during a long installation

## 1.6.0 · 25 October 2026

The first release with a package. Backend and settings window share one
version number from here on.

### New

- **Arch package**: `packaging/aur/` builds `edge-dashboard` with `makepkg`,
  and every release carries a built package. Installed this way the
  settings live in `~/.config/edge-dashboard/config.yaml`
- **Plugin store**: widgets and themes install, update and uninstall from
  the store, checked by SHA-256. Local install from a zip or a folder, and
  sign-in and submission from the settings window
- **Plugins page** in the settings window: built-in and store widgets by
  category, a switch for each widget's modules, plugin settings, detail
  pages with screenshots and ratings
- **Notes**: folders with their own colours, search, pinning and checklists
  that tick with a tap. Stored locally or in Joplin, over its local API
- **Clock**: local time or any time zone, 11 analog and 11 digital faces,
  ten colour schemes (one follows the theme), countdown with a gong
- **World clock**: up to six time zones side by side, with the difference
  to local time
- **GPU module** for NVIDIA and AMD, integrated graphics included
- Quick actions: text and icon size per tile; YouTube playlists expand into
  their videos
- Help menu: links to the issue tracker and the Discord server

### Changed

- The layout editor shows widget names, and an arrow opens a tile's
  options; options that do not apply are hidden
- Modules that are new in `config.yaml` run for older local configs too
- README rewritten, with new screenshots

### Fixed

- Confirm dialogs (delete a note, run a quick action) open again under
  Qt 6.12
- Installing a plugin no longer crashes the backend on NVIDIA systems
- Two-digit sizes can be typed into the quick action fields
- Shared `youtu.be/…?list=` links start at the shared video
- Store images are served sandboxed
