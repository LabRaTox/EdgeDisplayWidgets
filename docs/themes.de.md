# Ein Theme schreiben

Ein Theme ist eine CSS-Datei in `frontend/css/themes/`. Die Datei in diesem
Verzeichnis ist die Anmeldung: das Backend listet sie, und das
Einstellungsfenster zeigt eine Vorschau, indem es das Stylesheet lädt.

```bash
cp frontend/css/themes/clean.css frontend/css/themes/meintheme.css
```

Auswählen unter **Design** im Einstellungsfenster, oder `default_theme:
meintheme` in der Konfiguration. Kein Neustart, die Anzeige wechselt, sobald
gespeichert ist. Auch Änderungen an der Datei des gewählten Themes erscheinen
sofort. So kann ein Programm ein Theme schreiben, das den Farben des Desktops
folgt.

## Das Theme „desktop“

Dieses hat keine Datei im Ordner. Das Backend schreibt es aus den
Einstellungen des Desktops und schreibt es neu, wenn sie sich ändern:

| Desktop | Farben | Hintergrundbild |
|---|---|---|
| KDE Plasma | das Farbschema | das des Edge, auch eine einzelne Farbe |
| GNOME | hell oder dunkel, die Akzentfarbe, hoher Kontrast; unter Ubuntu der Akzent von Yaru | der Hintergrund, auch eine Farbe oder ein Verlauf |
| XFCE, Cinnamon, MATE, Budgie | das GTK-Theme | die Einstellung des Desktops |
| LXQt | die Palette von LXQt, sonst das GTK-Theme | aus PCManFM-Qt |
| Hyprland, Sway, i3 | das Theme von Omarchy oder pywal, sonst das GTK-Theme | swww oder awww, hyprpaper, swaybg; unter i3 auch feh und nitrogen |

Außer unter Plasma gehen Farben in deiner eigenen `gtk.css` dem GTK-Theme und
denen von GNOME vor. Die Farben werden so verwendet, wie sie gespeichert sind.
Was ein GTK-Theme weglässt oder nur berechnet, kommt aus der Palette von GNOME.
Auch XFCE, Cinnamon, MATE und Budgie geben einen Hintergrund ohne Bild weiter.
LXQt, Hyprland, Sway und i3 lassen ihn weg, und bewegte Hintergründe bringen
nirgends ein Bild. Mit dem hohen Kontrast von GNOME sind die Kacheln deckend. Eigene Bilder
und eine eigene Deckkraft unter **Design** gehen denen des Desktops vor. Themes
für die GNOME Shell werden nicht gelesen.

## Was ein Theme ist

Für jede Variable gibt es einen funktionierenden Grundwert, das Theme wird
darüber gelegt. Ein Theme **überschreibt** also, es muss nicht vollständig
sein. Drei Zeilen sind ein gültiges Theme:

```css
:root {
  --bg: #101418;
  --fg: #e8eef4;
  --accent: #7dd3fc;
}
```

Alles andere behält seinen Grundwert; die Liste steht als `BASE` in
`shell/qml_kiosk/theme.py`. Ein halbfertiges Theme sieht deshalb unfertig aus,
nicht kaputt.

## Die Variablen

| Variable | Was sie färbt |
|---|---|
| `--bg` | die Fläche hinter allem |
| `--fg` | normaler Text |
| `--fg-muted` | Beschriftungen, Einheiten, zweite Zeilen |
| `--accent` | die große Zahl eines Widgets, aktive Zustände, Sparklines |
| `--accent-2` | die zweite Kurve, wo es zwei gibt (Upload im Netzwerk-Widget) |
| `--ok` `--warn` `--bad` | Zustände: verbunden, Warnung, kritisch |
| `--card-bg` | die Fläche einer Widget-Kachel |
| `--card-border` | deren Rand |
| `--font-ui` | Bedienelemente und Fließtext |
| `--font-mono` | Zahlen, alles was beim Zählen nicht springen soll |
| `--font-display` | die großen Ziffern |
| `--gap` | Abstand zwischen den Kacheln (`8px`) |
| `--wallpaper` | ein Bild hinter allen Seiten, als Pfad in doppelten Anführungszeichen: ein vollständiger oder einer relativ zum Stylesheet (`.jpg`, `.png`, `.webp`) |

`--wallpaper` braucht eine eigene Zeile. Gedacht ist es für ein Programm, das
das Stylesheet schreibt und das Hintergrundbild des Desktops kennt. Es geht den
Bildern vor, die ein Store-Theme im Manifest nennt, und entfällt, wenn die
Datei fehlt.

Ein Theme darf über Variablen hinausgehen, aber nur ein Teil davon kommt auf
der Anzeige an: der Kiosk rendert kein CSS, er liest die Datei. Gelesen werden
Innenabstand, Eckenradius, Hintergrund und die abgeschnittene Ecke von
`.widget`, Größe, Gewicht, Laufweite, Farbe und Textschatten von
`.widget h3`, das Schriftgewicht von `.clock-time`, der Schatten von
`.metric-big` sowie die Scanlines, die ein Theme mit
`repeating-linear-gradient` über die Seite legt.

**Ein Rahmen um die Kacheln.** Einige Angaben in `.widget` ersetzen die Karte
durch einen Rahmen: links eine Schiene, oben ein Balken, verbunden durch einen
geschwungenen Bogen, in farbigen Stücken. In der unteren Hälfte einer Seite
läuft der Balken unten entlang, und ein schmaler Streifen bekommt an jedem Ende
eine runde Kappe. Das braucht eine neuere Version von Edge Dash als 1.9.3,
ältere zeigen die einfache Kachel.

```css
.widget {
  --frame-side: 30px;                          /* Breite der Schiene */
  --frame-top: 16px;                           /* Höhe des Balkens */
  --frame-colors: #5f86d6, #a9c2ee, #7d8bab;   /* reihum, von Kachel zu Kachel */
  --frame-accent: #e0854a;                     /* freiwillig, für kleine Stücke */
  --frame-numbers: auto;                       /* freiwillig, kleine Zahlen in den Stücken */
}
```

Die Zahlen sind Verzierung und bedeuten nichts. Sie bleiben je Kachel gleich,
stehen in der Hintergrundfarbe und brauchen eine Schiene von mindestens
24 Pixeln.

**Gefüllte Knöpfe.** `--button-colors` in `.widget` nennt eine oder mehrere
Farben. Knöpfe werden dann zu gefüllten Flächen in diesen Farben, ihre Schrift
steht in der Hintergrundfarbe. Nimm Farben, auf denen `--bg` gut lesbar ist.
Auch das braucht eine neuere Version als 1.9.3.

```css
.widget {
  --button-colors: #a9c2ee, #5f86d6, #c7d3ea;
}
```

Alles Weitere bleibt der Browser-Darstellung vorbehalten und hat auf dem
Display keine Wirkung, etwa Animationen oder mit Pseudo-Elementen gezeichnete
Verzierungen. Was genau gelesen wird, steht in `shell/qml_kiosk/theme.py`.

## Worauf zu achten ist

**Kontrast bei schrägem Blick.** Der Xeneon Edge steht unterhalb der
Monitore, man schaut fast immer von oben darauf. `--fg-muted` mit 40 Prozent
Deckkraft liest sich frontal gut und verschwindet bei 30 Grad.

**Die Anzeige ist 2560x720.** Kacheln sind breit und flach. Ein Theme, das
vertikal Luft hinzufügt, nimmt sie den Diagrammen weg.

**Ein Film hinter den Seiten.** Ein Video neben dem Stylesheet mit demselben
Namen, etwa `steampunk.mp4` neben `steampunk.css`, läuft ohne Ton und in
Schleife hinter den Seiten. Das geht nur bei mitgelieferten Designs, ein Design
aus dem Store bringt Bilder mit. Nimm 2560x720 und H.264, das letzte Bild muss
in das erste übergehen. Halte das Video dunkel, die Kacheln brauchen eine
Deckkraft von etwa 0,8. Jedes Bild zeichnet das ganze Fenster neu, 24 Bilder pro
Sekunde reichen deshalb. Im Nachtfenster steht der Film still, und eigene Bilder
ersetzen ihn.

**Animationen bleiben in der Datei.** Der Kiosk setzt keine um, ein
pulsierender Rand bewegt sich auf dem Display also nicht. Das ist Absicht:
eine Fläche, die sich dauernd bewegt, kostet auf diesem Rechner rund zwanzig
CPU-Punkte, für etwas, das aus einem Meter Entfernung niemand ansieht.

**Beide Sprachen ansehen.** Deutsche Beschriftungen sind länger als
englische. Ein Theme, das die Kacheln enger stellt, fällt dort zuerst auf.

## Ausprobieren

```bash
systemctl --user restart edge-dashboard   # damit die neue Datei in der Liste auftaucht
systemctl --user restart edge-kiosk       # nach jeder Änderung an der Datei
```

Das Design wird beim Start gelesen, ein Neustart des Kiosks zeigt also die
Änderung. Wer nicht jedes Mal das Display umschalten will, rendert das Fenster
daneben:

```bash
cd shell
QT_QPA_PLATFORM=offscreen /usr/bin/python3 -m qml_kiosk.main --windowed
```

`clean.css` ist das kürzeste Theme zum Lesen, `cyberpunk.css` zeigt, wie weit
man gehen kann.

Bleibt eine Änderung wirkungslos, hilft die Liste oben: nur ein Teil einer
Stilvorlage kommt auf der Anzeige an.

## Ein Theme für den Store

Ein Theme lässt sich über den Plugin-Store verteilen wie ein Widget. Es liegt
dann in einem eigenen Ordner und bringt sein Stylesheet mit, optional die
Schriften, die es nennt. Ein Beispiel steht in `examples/plugins/mint-night/`.

```text
mint-night/
  manifest.json
  theme.css       dasselbe Format wie die Dateien in frontend/css/themes/
  fonts/*.ttf     optional, auch .otf und .woff2
  wallpapers/*    freiwillig: Bilder hinter den Seiten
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

* **`type: theme`** unterscheidet es von einem Widget. Ein Theme bringt kein
  Modul mit; der Store lehnt eines mit `module` ab, und Edge Dash installiert
  es nicht.
* **`id`** ist der Name, unter dem das Theme in der Konfiguration steht
  (`default_theme: mint-night`). Die Namen der mitgelieferten Themes sind im
  Store reserviert.
* **`css`** nennt das Stylesheet, ohne Angabe `theme.css`.
* **`wallpapers`** nennt Bilder, die hinter den Seiten liegen, eine Liste von
  Pfaden im Ordner (`.jpg`, `.png`, `.webp`). Jede Seite bekommt das nächste,
  nach dem letzten geht es von vorn los, beim Seitenwechsel wird überblendet.
  Die Bilder werden auf 2560x720 zugeschnitten, also am besten gleich in dieser
  Größe anlegen. Damit Text lesbar bleibt, braucht `--card-bg` eine Deckkraft
  von rund 0,8. Braucht Edge Dash 1.7.4, setze also `min_app_version`.

Eigene Bilder und eine Deckkraft, die jemand unter **Design** wählt, gehen
über jedes Theme, auch über dessen Bilder und `--card-bg` (siehe `appearance`
in configuration.de.md).

Installiert und entfernt wird unter **Plugins → Designs**, ausgewählt unter
**Design**. Wird das aktive Theme entfernt, wechselt die Anzeige zu `clean`.
Schriften aus `fonts/` meldet der Kiosk an, sobald das Theme gewählt wird.
Für den Kiosk gelten dieselben Regeln wie oben: Er liest die Variablen und
die Regeln aus der Liste, alles andere im Stylesheet bleibt ohne Wirkung.

---

[Ein Widget schreiben](widgets.de.md) · [Einrichtung und Entwicklung](setup.de.md) · [README](../README.de.md) · [English](themes.md)
