# Konfiguration

*[English version](configuration.md)*

Das Einstellungsfenster deckt all das ab. Diese Seite ist für alle, die
`config.local.yaml` von Hand bearbeiten oder wissen wollen, was ein Wert bewirkt.


Geladen wird in dieser Reihenfolge:

1. die Umgebungsvariable `$EDGE_CONFIG`, ein ausdrücklicher Pfad, nützlich für
   Tests
2. `config.local.yaml` im Projektverzeichnis, falls vorhanden; das ist nach dem
   Einzeiler `~/.local/share/edge-dashboard/app`. Beim Paket stattdessen
   `~/.config/edge-dashboard/config.yaml`
3. `config.yaml`, die mitgelieferte Vorlage

**Bearbeitet wird im Einstellungsfenster, nicht in der Datei.** Was dort
gespeichert wird, landet in `config.local.yaml`, die nicht in Git liegt. Die
eingecheckte `config.yaml` bleibt eine saubere Vorlage. Ist `$EDGE_CONFIG`
gesetzt, landet es stattdessen in dieser Datei, also in derselben, die
geladen wurde. Geschrieben wird atomar, und die ersetzte Fassung bleibt als
`.bak`-Datei daneben liegen.

## Oberste Ebene

```yaml
server:
  host: "127.0.0.1"    # Bindeadresse, localhost heißt nur diese Maschine
  port: 8765

logging:
  level: "INFO"        # TRACE | DEBUG | INFO | WARNING | ERROR | CRITICAL
  json: false          # true ergibt ein JSON-Objekt je Zeile, für journald

default_theme: "cyberpunk"
default_language: "auto"   # auto | en | de, gilt für die Anzeige
update_check: true         # zweimal am Tag bei GitHub nach einer neuen Version fragen

display: { ... }       # Einbrennschutz, siehe unten
appearance: { ... }    # eigene Bilder und Deckkraft über jedem Design, siehe unten
modules: { ... }       # je Modul, siehe unten
pages:   [ ... ]       # Seitenlayouts, siehe unten
```

Solange es an `127.0.0.1` gebunden ist, beantwortet das Backend nur Anfragen an
`127.0.0.1`, `localhost` oder `::1`. So kann eine Webseite, deren Domain auf
diesen Rechner umgebogen wurde (DNS-Rebinding), die API nicht auslesen.
Weitere Namen erlaubt `EDGE_ALLOWED_HOSTS=name1,name2` in der Umgebung des
Dienstes.

### Einbrennschutz

Das Display läuft den ganzen Tag, und ein Bild, das sich nie bewegt, kann eine
schwache Spur auf dem Panel hinterlassen. Der Block `display` hat zwei
Gegenmittel. Beide stellst du im Settings-Fenster unter **System** ein:

```yaml
display:
  pixel_shift: true          # das Bild ab und zu um einen Pixel verschieben
  pixel_shift_range: 3       # höchstens so viele Pixel in jede Richtung
  pixel_shift_minutes: 5     # ein Schritt alle so viele Minuten
  night:
    enabled: false
    start: "23:00"           # HH:MM, ein Start nach dem Ende geht über Mitternacht
    end: "07:00"
    brightness: 0            # Prozent der normalen Helligkeit, 0 ist schwarz
    wake_minutes: 2          # so lange bleibt das Display nach einem Tippen hell
```

Der Pixel-Shift führt das ganze Bild, Hintergrund und Seitenpunkte
eingeschlossen, Pixel für Pixel durch jede Position im Quadrat. So steht jeder
Pixel gleich lange an jeder Stelle. Ein Schritt von einem Pixel fällt nicht
auf und wird nicht animiert, zwischen den Schritten kostet er also nichts.

Der Xeneon Edge reagiert nicht auf DDC/CI, der PC kann seine
Hintergrundbeleuchtung also nicht ändern. Nachts legt der Kiosk deshalb Schwarz
über das Bild. Bei `brightness: 0` werden die Seiten gar nicht gezeichnet. Dann
stehen auch die Timer der Widgets still, und die Grafikkarte hat Pause. Das
erste Tippen in der Nacht weckt nur das Display und löst darunter nichts aus.

### Grafikkarte

`display.gpu` legt fest, auf welcher Grafikeinheit das Anzeigefenster läuft.
Du stellst es im Settings-Fenster unter **System**, **Anzeige** ein. Beim
Speichern einer Änderung startet das Fenster neu, weil es die Einheit nur beim
Start wählt.

```yaml
display:
  gpu: auto                  # auto, nvidia, amd oder intel
```

Ein Video in einer Kachel, etwa der Stream des Twitch-Widgets, dekodiert die
Grafikeinheit über VA-API. AMD und Intel können das. Auf einer NVIDIA-Karte
kommt Chromium nicht an den Dekoder, dann dekodiert der Prozessor. Auf einem
PC mit NVIDIA-Karte und AMD- oder Intel-Grafik im Prozessor (die meisten Ryzen
ab der 7000er-Serie, die meisten Intel-Desktop-Chips) lässt `auto` das Fenster
deshalb auf der Grafik im Prozessor laufen. Gemessen mit einem Twitch-Stream in
einer Kachel sank die Last damit von etwa 30 % eines Kerns auf 10 %. Auf einem
PC mit nur einer Einheit ändert `auto` nichts. In der Wayland-Sitzung von
Cinnamon lässt `auto` das Fenster ebenfalls auf der NVIDIA-Karte: Cinnamon kann
dort keine Bilder anzeigen, die auf einer zweiten Einheit gezeichnet wurden,
und schließt das Fenster. Cinnamon unter X11 kann das. Dasselbe gilt im
Gerätemodus mit dem Edge an der NVIDIA-Karte: Der Kiosk bleibt dann auf dieser
Karte, weil Bilder von der Grafik im Prozessor dort Pixelfehler zeigten.

`nvidia` hält das Fenster auf der NVIDIA-Karte, `amd` oder `intel` verlangt
diese Einheit. Drei Variablen im Kiosk-Dienst (`systemctl --user edit
edge-kiosk.service`) gehen der Konfiguration vor:

| Variable | Wirkung |
|---|---|
| `EDGE_KIOSK_GPU` | `auto`, `nvidia`, `amd` oder `intel`, gilt vor `display.gpu` |
| `EDGE_KIOSK_HWDEC=0` | keine Hardware-Dekodierung für Videos in Kacheln |
| `EDGE_KIOSK_WEB=0` | gar keine Webseiten in Kacheln, das Twitch-Widget öffnet den Stream dann im Videofenster |

### Einheiten

`display.units` legt fest, wie Temperaturen auf der ganzen Anzeige erscheinen:
Prozessor, Grafikkarte, Sensoren, Verlauf und Wetter. Du stellst es im
Settings-Fenster unter **System**, **Anzeige** ein.

```yaml
display:
  units: metric              # metric (°C) oder imperial (°F)
  system_units: same         # same, metric oder imperial
```

`display.system_units` (**Systemtemperaturen**) legt die Einheit für
Prozessor, Grafikkarte, Arbeitsspeicher, Sensoren und Sensor-Verlauf eigens
fest. `same` folgt `units`. Mit `units: imperial` und `system_units: metric`
steht das Wetter in Fahrenheit und die Hardware in Celsius.

Module melden immer Celsius, und die Anzeige rechnet um. So bleibt der Verlauf
eines Messwerts in einer Einheit, wenn der Schalter wechselt. Eine
Konfiguration, die `units` noch beim Wetter-Modul setzt, behält diese Wahl:
Beim nächsten Speichern wandert sie nach `display`.

### Eigene Bilder und Deckkraft

`appearance` enthält, was über jedem gewählten Design gilt. Beides stellst du
im Settings-Fenster unter **Design** ein.

```yaml
appearance:
  wallpapers:                # Bilder hinter den Seiten, jede Seite das nächste
    - 3f1c0a9b2e7d4c61.jpg
  tile_opacity: 80           # Prozent, 0 bis 100; weglassen behält das Design
```

`wallpapers` ersetzt die Bilder des Designs, bei einer leeren Liste gelten
die des Designs. Die Namen sind Kopien, die das Settings-Fenster in
`~/.local/share/edge-dashboard/wallpapers/` ablegt (`EDGE_WALLPAPERS_DIR`
verlegt den Ordner). Ein hinzugefügtes Bild erscheint sofort, beim Entfernen
wird die Kopie gelöscht. `tile_opacity` behält die Kachelfarbe, wie das
Design sie zeigt (`--card-bg` über `--bg`), und legt fest, wie deckend sie ist.

## Module

Jeder Schlüssel unter `modules:` entspricht dem `name` einer `Module`-Klasse.
Gemeinsam haben alle `enabled` und `interval`, alles Weitere reicht das
Backend an das Modul durch.

> Im Einstellungsfenster schaltet unter **Plugins** der Schalter auf der
> Karte eines Widgets dessen Module an und aus, und **Plugin-Einstellungen**
> zeigt für jedes Feld, das diese Module deklarieren, eine Eingabe: das
> Intervall und was das Modul selbst anbietet, etwa die API-Schlüssel der
> Lampen, `min_size_gb` und Einhängepunkte der Datenträger, die Zeilenzahl der
> Prozessliste, die Zeitgrenzen der Quick Actions oder den Speicherort der
> Notizen. Geheimnisse werden maskiert und nur überschrieben, wenn ein neuer
> Wert eingegeben wird. Das YAML unten erklärt,
> was die Felder bedeuten, es ist kein Ort, an dem man normalerweise
> schreibt.

```yaml
modules:
  heartbeat:
    enabled: true
    interval: 1.0          # die Verbindungsanzeige oben am Dashboard; drei
                           # verpasste Schläge, mindestens 5 s, machen ihren Punkt rot

  system:                  # CPU, RAM und Netzwerkzähler über psutil
    enabled: true
    interval: 1.0

  gpu:                     # GPU-Werte, NVIDIA über nvml, AMD über amdgpu
    enabled: true
    interval: 1.0

  sensors:                 # Temperaturen aus /sys/class/hwmon
    enabled: true
    interval: 2.0

  media:                   # MPRIS-Steuerung für Spotify, Browser, MPV
    enabled: true          # ohne Intervall: meldet sich bei Änderungen am Player

  weather:
    enabled: true
    interval: 600          # Open-Meteo empfiehlt mindestens zehn Minuten
    name: ""               # nur die Beschriftung; das Wetter gilt für lat/lon
    lat: 0                 # beides setzt die Ortssuche im Einstellungsfenster
    lon: 0                 # unter Plugins
    timezone: "auto"

  youtube:
    enabled: true
    interval: 3600         # oEmbed-Daten ändern sich selten
    entries:               # im Einstellungsfenster unter Plugins
      - "https://www.youtube.com/watch?v=dQw4w9WgXcQ"   # Video-Adresse
      - "fh-i7gw4Dwg"                                   # oder die reine ID
      - "https://www.youtube.com/playlist?list=PL..."   # oder eine Playlist
                           # eine Kachel mit `options: {entries: [...]}` in ihrer
                           # Platzierung zeigt stattdessen ihre eigene Liste

  disk_usage:
    enabled: true
    interval: 30
    min_size_gb: 1.0       # blendet Winzlinge wie /boot/efi aus
    # mounts: ["/", "/home"]    # optionale Auswahl, sonst alle echten Platten

  top_processes:
    enabled: true
    interval: 3
    limit: 6               # Anzahl der Zeilen

  notes:
    enabled: true
    interval: 5            # wie oft nach Änderungen von außen gesehen wird
    storage: local         # local | joplin
    joplin_token: ""       # freiwillig; leer: "Mit Joplin verbinden" in der Kachel fragt danach
    joplin_notebook: "Edge Dash"   # das Joplin-Notizbuch für Schnellnotizen
    joplin_port: 0         # 0: Joplin auf den Ports 41184 bis 41194 suchen
```

**Notizen in Joplin.** Die Joplin-Desktop-App stellt eine lokale API bereit,
sobald ihr Web-Clipper-Dienst eingeschaltet ist (Einstellungen → Web Clipper).
Mit `storage: joplin` liegt alles dort: Notizbücher werden zu Ordnern,
Unter-Notizbücher erscheinen als „Eltern › Kind“, Checklisten bleiben Markdown
(`- [ ]`) und lassen sich auf dem Display abhaken, Schnellnotizen landen im
Notizbuch aus `joplin_notebook`. Für die Verbindung braucht es einen Token,
entweder in den Plugin-Einstellungen eingetragen oder über **Mit Joplin
verbinden** in der Kachel angefordert und in Joplin bestätigt. Anheften kennt
Joplin nicht, welche Notizen angeheftet sind, merkt sich Edge Dash auf diesem
Rechner.

**Notizen schreiben.** Eine Notiz ist Markdown, auf diesem PC wie in Joplin.
Die Werkzeugleiste setzt die Zeichen, und der Editor zeigt, was sie bedeuten.
Ohne Auswahl formatiert ein Knopf das Wort am Cursor. Tastenkürzel: Strg+B
fett, Strg+I kursiv, Strg+K Link, Strg+` Code, Tab und Umschalt+Tab rücken
ein, Strg+Z macht rückgängig. Das Auge schaltet zur Leseansicht mit Tabellen
und Bildern um. Dateien anhängen und zeichnen geht nur in Joplin, der Knopf
mit dem Pfeil öffnet die Notiz dort.

## Quick Actions

Ein **Kachelraster nach Art eines Stream Decks**. Jede Kachel führt einen
lokalen Befehl aus, schickt eine HTTP-Anfrage, startet ein Programm oder
öffnet einen Ordner mit weiteren Kacheln. Das Frontend kennt ausschließlich
undurchsichtige Kennungen; die eigentlichen Befehle, Adressen und HTTP-Header
bleiben in der Konfiguration des Backends und erreichen den Browser nie.
Befehle laufen als Argumentliste, ohne Shell dazwischen, also ohne Globbing,
ohne Einsetzen von Variablen, ohne Pipes.

Das Deck verteilt die Kacheln auf ein festes Raster aus `columns` mal `rows`
(voreingestellt 4 mal 3) und blättert, was nicht passt, auf weitere Seiten.
Kacheln dürfen mehrere Zellen einnehmen, eigene Farben tragen, auf einer
festen Zelle sitzen und einen Statuspunkt zeigen.

**Bearbeitet** wird das unter `Aktionen` im Einstellungsfenster: das Deck wird
als Raster gezeichnet, ein Klick wählt eine Kachel aus, rechts stehen Symbol,
Beschriftung, Art, Befehl oder Adresse, HTTP-Header, Rückfrage, Farben, Größe,
Position und die Statusabfrage. Kacheln lassen sich mit der Maus umsortieren,
ein Doppelklick öffnet einen Ordner, und `Ausführen` löst die Aktion aus, um
sie zu prüfen, ohne den Editor zu verlassen.

**Ohne eigene Kachel.** Das Deck braucht keinen Platz auf der Seite: Mit
**Schnellaktionen-Taste** unter „Herzschlag einstellen“ auf einem Streifen
öffnet eine Taste neben der Uhr dasselbe Deck über der Seite. Eine Aktion,
die durchgeht, schließt es wieder, ebenso ein Tippen daneben oder eine halbe
Minute ohne Berührung.

![Das Quick-Action-Deck auf dem Display](screenshots/kiosk-actions.png)

### YAML

```yaml
modules:
  quick_actions:
    enabled: true
    interval: 60             # die Liste ist statisch, der Takt frischt den Status auf
    timeout_seconds: 30      # Höchstlaufzeit je Aktion
    status_timeout_seconds: 8   # Höchstlaufzeit je Statusabfrage
    columns: 4               # Rasterbreite (1 bis 8)
    rows: 3                  # Rasterhöhe (1 bis 8), Überzähliges blättert
    actions:
      # Befehl als Argumentliste, keine Shell, keine Platzhalter.
      - id: lock
        label: "Sperren"
        icon: "🔒"            # Emoji, Text, oder "ti:<name>" für ein Tabler-Symbol
        kind: shell
        command: ["loginctl", "lock-session"]

      # confirm: true fragt vorher nach.
      - id: reboot
        label: "Neustart"
        icon: "🔄"
        kind: shell
        command: ["systemctl", "reboot"]
        confirm: true

      # Ein Programm starten. detach: true schickt es in eine eigene Sitzung
      # und kehrt sofort zurück, damit die Zeitgrenze es nicht abwürgt.
      - id: launch_firefox
        label: "Firefox"
        icon: "app:firefox"   # wird über /api/apps/icon/<name> aufgelöst
        kind: shell
        command: ["firefox"]
        detach: true

      # HTTP-Aktion, etwa an Home Assistant. Die Header bleiben im Backend.
      - id: lights_off
        label: "Licht aus"
        icon: "💡"
        kind: http
        method: POST
        url: "http://homeassistant.local:8123/api/services/light/turn_off"
        headers:
          Authorization: "Bearer DEIN_TOKEN"
        json:
          entity_id: "all"

      # Eigene Farben, feste Zelle, zwei Spalten breit, mit Statusabfrage.
      # `state` (on/off/unknown) steuert den Punkt auf der Kachel.
      - id: vpn
        label: "VPN"
        icon: "ti:shield-lock"
        kind: shell
        command: ["nmcli", "connection", "up", "vpn"]
        color: "#1e293b"       # Kachelhintergrund, hexadezimal
        text_color: "#38bdf8"  # Symbol und Beschriftung
        w: 2                   # zwei Zellen breit (1 bis 4)
        h: 1                   # eine Zelle hoch (1 bis 4)
        page: 0                # welche Deckseite
        x: 0                   # Spalte, ab 0 gezählt
        y: 1                   # Zeile, ab 0 gezählt
        status:                # die Abfrage verlässt das Backend nie
          kind: shell
          command: ["nmcli", "-t", "-f", "NAME", "connection", "show", "--active"]
          match: "^vpn$"       # trifft zu, also an; sonst aus; Fehler heißt unbekannt

      # Ein Ordner mit eigenem Unterdeck.
      - id: system
        label: "System"
        icon: "ti:settings"
        kind: folder
        tiles:
          - id: suspend
            label: "Bereitschaft"
            icon: "ti:moon"
            kind: shell
            command: ["systemctl", "suspend"]
```

Zu den Feldern:

- `icon`: Emoji oder Text, `ti:<name>` für ein mitgeliefertes
  [Tabler-Symbol](https://tabler.io/icons), `app:<name>` für das Symbol eines
  installierten Programms.
- `color` und `text_color`: nur hexadezimal (`#rgb` oder `#rrggbb`), ohne
  Angabe erbt die Kachel vom Design.
- `w` und `h`: Ausdehnung in Zellen (1 bis 4). `page`, `x` und `y` nageln die
  Kachel fest; ohne `x` und `y` rutscht sie in die nächste freie Zelle. Im
  Editor werden Spalte und Zeile ab 1 angezeigt, in der Datei ab 0 gezählt.
- `status`: eine freiwillige Abfrage (`shell` oder `http`). Mit `match` gilt
  an, wenn die Ausgabe passt, sonst aus; ohne `match` zählt der Erfolg (Ende
  mit 0, HTTP 2xx). Eine fehlgeschlagene Abfrage ergibt unbekannt. Zum
  Frontend geht nur der abgeleitete Zustand.
- `detach` (nur bei `shell`): startet und vergisst, in einer eigenen Sitzung.
  Für alles, was länger läuft als die Zeitgrenze, also für Programme mit
  Fenster.
- `label_size` und `icon_size`: Schriftgröße (10 bis 48) und Symbolgröße
  (16 bis 128) nur dieser Kachel, in Pixeln; ohne Angabe gilt die des Decks.

## Smarte Lampen

```yaml
modules:
  smart_lights:
    enabled: true
    interval: 30
    govee:
      # Schlüssel: Govee-Home-App, Profil, "Apply for API Key".
      # Kostenlos rund 10 000 Anfragen am Tag, weit mehr als dieses Widget braucht.
      api_key: "DEIN-GOVEE-SCHLUESSEL"
    tuya:
      # Deckt Smart Life, Tuya Smart, Antela und die meisten Tuya-Ableger ab.
      # Einrichtung auf https://iot.tuya.com:
      #   1. Anmelden und ein Cloud-Projekt anlegen, kostenlos
      #   2. Reiter Devices, "Link Tuya App Account", QR-Code mit Smart Life scannen
      #   3. Access ID und Access Secret aus "Authorization Key" kopieren
      #   4. Die UID des verknüpften Kontos steht nach dem Scannen dort
      client_id: "DEINE-TUYA-CLIENT-ID"
      secret:    "DEIN-TUYA-SECRET"
      uid:       "DEINE-TUYA-UID"
      region:    "eu"       # eu | us | cn | in, je nach Konto
```

Einen der beiden Blöcke leer lassen (`api_key: ""`) schaltet diesen Anbieter
ab. Das Widget zeigt dann einen Hinweis statt eines Fehlers.

## Seiten und Platzierung

Jede Seite ist ein CSS-Grid. `grid.columns` und `grid.rows` sind wörtliche
Werte für `grid-template-columns` und `grid-template-rows`. Jedes Widget
bekommt `col` und `row`, ab 1 gezählt, dazu wahlweise `colspan` und `rowspan`.

`variant` wählt eine der Darstellungen, die ein Widget anbietet. Ein Widget
deklariert sie in seinem Manifest (`variants` in `widgets/<id>.json`), das
Backend liest sie beim Durchsehen des Verzeichnisses, und der Layout-Editor
bietet genau diese zur Auswahl an. Ohne Angabe gilt die Standarddarstellung.

Die Messwert-Widgets (cpu, gpu, ram, network, sensors, disk_usage) kennen
`compact`: nur die Zahl und ihre Unterzeile. Gedacht für kleine Kacheln. Das
Diagramm wird dabei gar nicht erst geladen, kostet also weder Zeichenzeit noch
Speicher.

```yaml
pages:
  - id: main
    title: "Haupt"
    grid:
      # 1.66 / 1 / 1 / 1.66 entspricht etwa 800 / 480 / 480 / 800 auf 2560 Pixeln
      columns: "minmax(0, 1.66fr) minmax(0, 1fr) minmax(0, 1fr) minmax(0, 1.66fr)"
      rows: "32px 1fr 1fr"
    widgets:
      - { id: heartbeat, col: 1, row: 1, colspan: 4, rowspan: 1 }
      - { id: clock,     col: 1, row: 2 }
      - { id: cpu,       col: 2, row: 2 }
      - { id: gpu,       col: 3, row: 2 }
      - { id: media,     col: 4, row: 2, rowspan: 2 }
      - { id: weather,   col: 1, row: 3 }
      - { id: ram,       col: 2, row: 3 }
      - { id: network,   col: 3, row: 3 }

  - id: detail
    title: "Detail"
    grid:
      columns: "1fr 1fr"
      rows: "1fr 1fr"
    widgets:
      - { id: cpu,     col: 1, row: 1, variant: compact }
      - { id: gpu,     col: 2, row: 1, variant: compact }
      - { id: network, col: 1, row: 2 }
      - { id: sensors, col: 2, row: 2 }
```

Bequemer geht das unter `Layout` im Einstellungsfenster: Seiten als Reiter,
und ein Entwurf jeder Seite im Maßstab der Anzeige. Eine Kante eines Feldes
(oder eine Linie auf den Linealen) ziehen ändert diese Spalte oder Zeile, die
Ecke, wie viele Zellen das Feld belegt, die Mitte verschiebt es; Klicken oder
Ziehen über leere Zellen legt ein Feld an. Die Schaltfläche Widget, ein
Rechtsklick oder ein Doppelklick wählt ein Widget für ein Feld; ein Feld auf
ein anderes ziehen tauscht ihre Widgets. Per Rechtsklick lässt sich das Widget
eines Feldes auch einstellen: die Variante und die eigenen Einstellungen des
Widgets für dieses Feld, dazu die Einstellungen des Plugins, die sich alle
Felder mit diesem Widget teilen. Die Lineale zeigen für jede Spur ihren Anteil
und ihre Breite auf der Anzeige in Pixeln.

Um ein Widget mitsamt seinen Einstellungen auf eine andere Seite zu bringen,
wird es kopiert oder ausgeschnitten (Rechtsklick, oder `Strg+C` und `Strg+X`),
dann die andere Seite geöffnet und das Widget auf eine freie Zelle oder ein
Feld eingefügt (Rechtsklick, oder `Strg+V`). Ausschneiden entfernt auch das
Feld; beim Einfügen entsteht wieder eines in derselben Größe, wo sie passt.
Die Pfeile neben `Seite löschen` oder ein Rechtsklick auf den Reiter einer
Seite verschieben sie nach links oder rechts. Der Kiosk startet mit
der zuletzt geöffneten Seite, oder mit der ersten, wenn es diese nicht mehr
gibt.

Ein Eintrag mit leerer `id` ist ein Feld ohne Widget. Der Kiosk lässt es leer,
es taugt also auch als gewollte Lücke.

### Einen Streifen anheften

Ein Streifen kann auf jeder Seite zu sehen sein und beim Wischen stehen
bleiben, etwa ein Herzschlag-Streifen am linken Rand. Dafür bekommt sein
Eintrag `pinned: true` (im Einstellungsfenster: **Auf jeder Seite anheften**
unter Einstellen bei einem Widget, das es anbietet, etwa dem
Herzschlag-Streifen). Anheften geht mit einem Feld, das an einem ganzen Rand
seiner Seite entlangläuft: die ganze linke oder rechte Spalte oder die ganze
obere oder untere Zeile. Anderswo bewirkt die Markierung nichts, und
Einstellen graut den Schalter aus und sagt, warum.

Die eigene Seite sieht genau so aus wie entworfen. Jede andere Seite wird in
dem angelegt, was der Streifen übrig lässt; eine Seite, die ohne ihn
entworfen wurde, wird also nur etwas schmaler (oder niedriger), und der
Entwurf zeigt den Streifen dort als Band, das nicht zu ihrem Raster gehört.
Die Seiten wischen, zeigen ihre Punkte und folgen den Tastenkürzeln für die
Seiten wie bisher, im übrigen Platz. Es ist nur ein Streifen auf einmal
angeheftet: der erste markierte in Seitenreihenfolge, der an einem Rand
sitzt. Ohne ihn ändert sich an den Seiten nichts.

```yaml
    widgets:
      - { id: heartbeat, col: 1, row: 1, rowspan: 4, pinned: true,
          options: { orientation: vertical } }
```

### Elemente im Herzschlag-Streifen

Der Herzschlag-Streifen kann in seiner Mitte bis zu drei kleine Elemente
anderer Widgets zeigen: Unter „Herzschlag einstellen“ listet
**Elemente anderer Widgets** jedes Widget auf, das eines anbietet, und der
Streifen zeigt die gewählten in dieser Reihenfolge. Das Wetter bietet das
Symbol und die Temperatur von jetzt mit dem Höchst- und Tiefstwert von heute
an. Jedes Element sitzt in einer Pille in seiner eigenen Farbe, ist in der
Länge begrenzt, hält Abstand zu den eigenen Teilen des Streifens und dreht
sich mit einem senkrechten Streifen mit. Der Streifen zeigt so viele, wie
Platz haben, der Reihe nach; auf einem senkrechten Streifen mit seinen
eigenen Teilen kann das eines sein.

```yaml
      - { id: heartbeat, col: 1, row: 1, colspan: 4, rowspan: 1,
          options: { items: [weather] } }
```

### Seiten wechseln

Außer per Wischen auf dem Display lassen sich die Seiten auf drei Wegen
umschalten:

* **Globale Tastenkürzel.** Das Backend meldet über das Desktop-Portal drei
  Tasten an: nächste Seite, vorige Seite und erste Seite, vorgeschlagen als
  `Strg+Alt+Bild ab`, `Strg+Alt+Bild auf` und `Strg+Alt+Pos1`. Beim ersten
  Start fragt der Desktop, welche Tasten es sein sollen. Danach stehen sie
  unter "Edge Dashboard" in seinen Kurzbefehl-Einstellungen (bei Plasma:
  Systemeinstellungen → Tastatur → Kurzbefehle) und lassen sich dort ändern.
  Das braucht einen Desktop, dessen Portal GlobalShortcuts anbietet: KDE
  Plasma 6, GNOME 48 oder Hyprland. `EDGE_SHORTCUTS=0` im Dienst schaltet es
  ab.
* **Die Kommandozeile**, für andere Desktops oder eine selbst belegte Taste:

  ```bash
  edge-dashboard page next        # auch: previous, first oder eine Seitenzahl ab 1
  ```

  In einem Checkout: `uv run python -m backend.main page next`.
* **Die API**: `POST /api/kiosk/page` mit `{"action": "next"}`,
  `"previous"`, `"first"` oder `{"action": "show", "index": 2}` (ab 0 gezählt).

Weiter und zurück fangen nach der letzten Seite wieder vorne an. Ein
Seitenwechsel im Nachtfenster weckt das Display wie ein Tippen. Für Knöpfe auf
dem Display selbst gibt es das Seitenmenü im Plugin-Store.

![Pomodoro, Datenträger und Sensoren auf der zweiten Seite](screenshots/kiosk-tools.png)

---

[Einrichtung und Entwicklung](setup.de.md) · [Ein Widget schreiben](widgets.de.md) · [Ein Theme schreiben](themes.de.md) · [README](../README.de.md)
