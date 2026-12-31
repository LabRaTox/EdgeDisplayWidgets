# Writing a theme

A theme is one CSS file in `frontend/css/themes/`. The file being in that
directory is the registration: the backend lists it, and the settings window
renders a preview by loading the actual stylesheet.

```bash
cp frontend/css/themes/clean.css frontend/css/themes/mytheme.css
```

Pick it under **Design** in the settings window, or set `default_theme:
mytheme` in the config. No restart, the display switches over as soon as the
setting is saved. Changes to the file of the theme in use show up right away
as well, so a program can write a theme that follows the desktop's colours.

## The theme "desktop"

This one has no file in the folder. The backend writes it from the settings of
the desktop, and writes it anew when they change:

| Desktop | Colours | Wallpaper |
|---|---|---|
| KDE Plasma | the colour scheme | that of the Edge, a plain colour as well |
| GNOME | light or dark, the accent, high contrast; on Ubuntu the accent of Yaru | the background, a plain colour or gradient as well |
| XFCE, Cinnamon, MATE, Budgie | the GTK theme | the desktop's setting |
| LXQt | LXQt's palette, else the GTK theme | from PCManFM-Qt |
| Hyprland, Sway, i3 | Omarchy's theme or pywal, else the GTK theme | swww or awww, hyprpaper, swaybg; on i3 also feh and nitrogen |

Except on Plasma, colours in your own `gtk.css` go before the GTK theme and
GNOME's. Colours are used as they are stored. What a GTK theme leaves out or
only calculates comes from GNOME's palette. XFCE, Cinnamon, MATE and Budgie pass
on a background without a picture too. LXQt, Hyprland, Sway and i3 leave it
out, and moving wallpapers bring no picture anywhere. With GNOME's high contrast the tiles are
opaque. Your own pictures and your own tile opacity under **Theme** go before
those of the desktop. Themes for GNOME Shell are not read.

## What a theme actually is

Every variable has a working base value, and the theme is laid over it. A
theme therefore **overrides**, it does not have to be complete. Three lines
are a valid theme:

```css
:root {
  --bg: #101418;
  --fg: #e8eef4;
  --accent: #7dd3fc;
}
```

Everything else keeps its base value; the list is `BASE` in
`shell/qml_kiosk/theme.py`. That is why a half-finished theme looks unfinished
rather than broken.

## The variables

| Variable | What it colours |
|---|---|
| `--bg` | the page behind everything |
| `--fg` | normal text |
| `--fg-muted` | labels, units, secondary lines |
| `--accent` | the main figure of a widget, active states, sparklines |
| `--accent-2` | the second series where there are two (upload in the network widget) |
| `--ok` `--warn` `--bad` | states: connected, warning, critical |
| `--card-bg` | the surface of a widget tile |
| `--card-border` | its border |
| `--font-ui` | interface text |
| `--font-mono` | numbers, everything that should not jump around while counting |
| `--font-display` | the large figures |
| `--gap` | space between tiles (`8px`) |
| `--wallpaper` | a picture behind all pages, as a path in double quotes: a full one, or one relative to the stylesheet (`.jpg`, `.png`, `.webp`) |

`--wallpaper` needs a line of its own. It is meant for a program that writes
the stylesheet and knows the desktop's wallpaper. It goes before the pictures
a store theme names in its manifest, and is left out if the file is missing.

A theme may go beyond variables, but only some of it reaches the display: the
kiosk does not render CSS, it reads the file. What it reads is the inset,
corner radius, background and cut corner of `.widget`, the size, weight,
letter spacing, colour and text shadow of `.widget h3`, the font weight of
`.clock-time`, the shadow on `.metric-big`, and the scanlines a theme lays
over the page with `repeating-linear-gradient`.

**A frame around the tiles.** A few properties in `.widget` replace the card
with a frame: a rail down the left and a bar along the top, joined in a
sweeping corner, in coloured pieces. In the lower half of a page the bar runs
along the bottom, and a thin strip gets a round cap at each end. This needs a
version of Edge Dash newer than 1.9.3; older ones show the plain tile.

```css
.widget {
  --frame-side: 30px;                          /* width of the rail */
  --frame-top: 16px;                           /* height of the bar */
  --frame-colors: #5f86d6, #a9c2ee, #7d8bab;   /* taken in turn, tile by tile */
  --frame-accent: #e0854a;                     /* optional, for small pieces */
  --frame-numbers: auto;                       /* optional, small numbers in the pieces */
}
```

The numbers are decoration and mean nothing. They stay the same for a tile, are
written in the background colour, and need a rail of at least 24 pixels.

**Filled buttons.** `--button-colors` in `.widget` names one or more colours,
and buttons become filled blocks in those colours, with their text in the
background colour. Pick colours that `--bg` can be read on. This too needs a
version newer than 1.9.3.

```css
.widget {
  --button-colors: #a9c2ee, #5f86d6, #c7d3ea;
}
```

Everything else belongs to a browser rendering and has no effect on the panel,
animations and pseudo-element decorations among them. What is read is listed
in `shell/qml_kiosk/theme.py`.

## What to watch out for

**Contrast on a display you look at from the side.** The Xeneon Edge sits
below the monitors, usually at an angle. `--fg-muted` at 40 % opacity reads
fine straight on and disappears at 30 degrees.

**The display is 2560x720.** Widgets are wide and short. A theme that adds
vertical padding eats the space the charts need.

**A film behind the pages.** A video next to the stylesheet with the same name,
such as `steampunk.mp4` beside `steampunk.css`, plays behind the pages without
sound and in a loop. This works for built-in themes only, a store theme brings
pictures. Make it 2560x720, H.264, with a last frame that leads into the first,
and keep it dark: the tiles need an opacity of about 0.8. Every frame redraws
the whole window, so 24 frames per second are enough. The film stands still in
the night window, and the user's own pictures replace it.

**Animations stay in the file.** The kiosk runs none of them, so a pulsing
border does not move on the display. That is deliberate: a surface that keeps
moving costs about twenty points of CPU on this machine, for something nobody
is watching from a metre away.

**Test both languages.** German labels are longer than English ones, and a
theme that tightens the tiles will show it there first.

## Checking it

```bash
systemctl --user restart edge-dashboard   # picks up a new file in the theme list
systemctl --user restart edge-kiosk       # after each edit to the file
```

The theme is read at startup, so restarting the kiosk shows the change. To
avoid switching the display every time, render the window beside it:

```bash
cd shell
QT_QPA_PLATFORM=offscreen /usr/bin/python3 -m qml_kiosk.main --windowed
```

`clean.css` is the smallest theme to read, `cyberpunk.css` the one that shows
how far a theme can go.

If an edit has no effect, check the list above: only part of a stylesheet
reaches the display.

## A theme for the store

A theme can be shared through the plugin store like a widget. It then lives in
a folder of its own and brings its stylesheet, optionally with the fonts it
names. An example is in `examples/plugins/mint-night/`.

```text
mint-night/
  manifest.json
  theme.css       the same format as the files in frontend/css/themes/
  fonts/*.ttf     optional, .otf and .woff2 as well
  wallpapers/*    optional pictures behind the pages
```

```json
{
  "app": "edgedash",
  "type": "theme",
  "id": "mint-night",
  "version": "1.0.0",
  "name": { "de": "Mintnacht", "en": "Mint night" },
  "summary": { "de": "…", "en": "…" },
  "license": "MIT",
  "css": "theme.css"
}
```

* **`type: theme`** tells it apart from a widget. A theme brings no module;
  the store refuses one with `module`, and Edge Dash does not install it.
* **`id`** is the name the theme has in the config
  (`default_theme: mint-night`). The names of the shipped themes are reserved
  in the store.
* **`css`** names the stylesheet, `theme.css` if omitted.
* **`wallpapers`** names pictures that lie behind the pages, a list of paths
  in the folder (`.jpg`, `.png`, `.webp`). Each page takes the next one, after
  the last it starts over, and a page change fades between them. They are
  cropped to 2560x720, so it is best to make them that size. For text to stay
  readable `--card-bg` needs an opacity of about 0.8. This needs Edge Dash
  1.7.4, so set `min_app_version`.

Pictures and a tile opacity the user picks under **Theme** go over any
theme, its own wallpapers and `--card-bg` included (see `appearance` in
configuration.md).

Installing and removing happen under **Plugins → Designs**, choosing under
**Design**. If the active theme is removed, the display switches to `clean`.
The kiosk registers the fonts in `fonts/` once the theme is chosen. The rules
above apply as they are: the kiosk reads the variables and the listed rules,
everything else in the stylesheet has no effect.

---

[Writing a widget](widgets.md) · [Setup and development](setup.md) · [README](../README.md) · [Deutsch](themes.de.md)
