# Ein Widget schreiben

Ein Widget besteht aus drei Dateien, die einander nie importieren:

* ein **Backend-Modul** in `backend/modules/`, das Daten erzeugt
* eine **Anzeige** in `shell/qml_kiosk/qml/widgets/`, die sie zeichnet
* ein **Manifest** in `widgets/`, das es dem Layout-Editor bekannt macht

Verbunden werden sie vom Hub. Er ruft jedes Modul auf dessen eigenem Takt
auf und schickt das Ergebnis über einen WebSocket; im Kiosk landet jeder Frame
bei den Widgets, die dieses Modul abonniert haben. Keine Seite weiß von der
anderen. Deshalb lässt sich eine Anzeige austauschen, ohne die Datenquelle
anzufassen, und ein Modul kann mehrere Widgets versorgen.

```text
poll() / emit() → Hub → {"module", "data", "ts"} → WebSocket → Bridge → receive(module, data)
```

Ein Widget, das keine eigenen Daten braucht, kommt ohne Backend-Teil aus, so
wie Uhr und Pomodoro: nur eine Anzeige und ein Manifest.

## Kurzfassung

```bash
# 1. die Quelle
$EDITOR backend/modules/mondphase.py
# 2. die Anzeige
$EDITOR shell/qml_kiosk/qml/widgets/Mondphase.qml
# 3. die Anmeldung
$EDITOR widgets/mondphase.json
# 4. einschalten und platzieren
$EDITOR config.local.yaml
systemctl --user restart edge-dashboard edge-kiosk
```

Alle drei werden über ihren Namen gefunden: das Modul meldet sich per
Dekorator an, das Manifest liegt unter seiner id, und die Anzeige heißt wie
die id in CamelCase. Platzieren lässt sich das Widget statt im Editor auch
im Einstellungsfenster, das dasselbe YAML schreibt. Welche Änderung welchen
Neustart braucht, steht in der Tabelle unter [Einbinden](#einbinden).

## Mit einem KI-Assistenten

`skills/edge-dash-widget/` enthält die Regeln dieser Seite als [Agent
Skill](https://agentskills.io): `SKILL.md` mit der Reihenfolge der Arbeit,
ein Vorlage-Plugin für den Store in `template/` und die Prüfungen, die jedes
Plugin bestehen sollte, in `skills/edge-dash-widget/checks/test_plugin.py`.
Claude Code findet sie unter `.claude/skills/`, und die `AGENTS.md` im
Wurzelordner schickt Codex, Cursor, Copilot und andere Assistenten dorthin.
Repository klonen, im Assistenten öffnen und das Widget beschreiben. Die
Prüfungen für einen Plugin-Ordner lassen sich auch selbst starten:

```bash
PLUGIN=pfad/zu/mein-widget uv run pytest skills/edge-dash-widget/checks/test_plugin.py
```

## Wie der Hub die Teile verbindet

Wer verstehen will, was sein Modul tut, liest am besten `backend/hub.py`. Der
Ablauf in Kürze:

1. **Entdecken.** Beim Start importiert der Hub jede Datei in
   `backend/modules/` (außer `base` und den mit Unterstrich beginnenden).
   Schon das Importieren lässt die `@register_module`-Dekoratoren laufen,
   dadurch füllt sich die Registry. Ein Modul, das beim Importieren scheitert,
   wird protokolliert und übersprungen; es reißt die anderen nicht mit.
2. **Instanziieren.** Für jeden in der Konfiguration aktivierten Block wird
   die zugehörige Klasse aus der Registry erzeugt und mit dem per
   `model_dump()` serialisierten Block übergeben. Danach bekommt das Modul
   über `bind()` die Möglichkeit, von sich aus zu senden.
3. **Takt.** Pro Modul läuft eine Aufgabe, die `poll()` im Abstand von
   `interval` aufruft, aber nie öfter als alle 50 Millisekunden, selbst wenn
   die Konfiguration weniger verlangt. Ein Fehler in `poll()` wird protokolliert,
   der nächste Takt kommt trotzdem.
4. **Senden.** Jede Antwort wandert als `{"module": name, "data": …, "ts": …}`
   an alle offenen Verbindungen, außer sie ist byteidentisch mit der
   vorherigen und das Modul hat `dedupe = True` (Standardeinstellung). Im
   Cache landet sie trotzdem, denn der Cache ist es, der einen frisch
   verbundenen Kiosk sofort versorgt.
5. **Nachreichen.** Ein Client, der sich verbindet, bekommt für jedes Modul
   die zuletzt bekannte Antwort. Dasselbe gilt innerhalb des Fensters: Ein
   Widget, das nachträglich geladen wird, etwa weil das Layout gerade
   gespeichert wurde, erhält die gecachten Werte über `bridge.cached()`
   nachgereicht und startet nie leer.
6. **Neuladen.** Speichert das Einstellungsfenster, werden die Module
   abgerissen und mit der neuen Konfiguration neu erzeugt; die Klassen
   werden dabei *nicht* neu importiert, die Registry bleibt, wie sie ist.
   Zusätzlich sendet der Hub einen Steuerframe `{"event": "settings", …}`,
   auf den der Kiosk seine Konfiguration neu liest und die Seiten neu baut.
   Module-Frames tragen einen `module`-Schlüssel, Steuerframes einen
   `event`-Schlüssel; die beiden kollidieren nie.

## Das Backend-Modul

```python
"""Mondphase, eine Zahl, einmal pro Stunde."""

from __future__ import annotations

import time
from typing import Any

from .base import Module, register_module


@register_module
class MoonPhaseModule(Module):
    name = "mondphase"          # Schlüssel in config.yaml, und was Widgets abonnieren
    default_interval = 3600.0   # Sekunden zwischen zwei Abfragen, per Config änderbar

    async def setup(self) -> None:
        """Einmal vor der ersten Abfrage. Hier Verbindungen öffnen."""

    async def poll(self) -> dict[str, Any]:
        """Auf dem Takt aufgerufen. Alles zurückgeben, was JSON transportiert."""
        tage = (time.time() / 86400.0 - 6.0) % 29.53058867
        return {"fraction": tage / 29.53058867, "days": tage}

    async def teardown(self) -> None:
        """Beim Neuladen und beim Beenden. Schließen, was setup geöffnet hat."""
```

Das ist ein vollständiges Modul. Der Lebenslauf:

* `__init__(config)` bekommt den serialisierten Konfigurationsblock. Die
  Basisklasse liest daraus `interval`; alles andere liest das Modul selbst
  heraus, mit eigenen Defaults. `float(config.get("lat", 52.52))` im
  Wetter-Modul ist das Muster. Die Defaults müssen mit denen in der
  `settings_schema` übereinstimmen, sonst bietet das Fenster einen Wert an,
  der ein anderes Verhalten hat als ein unberührtes Feld.
* `setup()` läuft einmal vor dem ersten `poll()`. Schlägt es fehl, wird das
  protokolliert und das Modul übergangen; es wird nicht ständig erneut
  versucht.
* `poll()` ist die einzige abstrakte Methode und muss ein
  JSON-serialisierbares Wörterbuch zurückgeben. Blockierende Arbeit wie
  Dateien lesen oder psutil befragen gehört in `asyncio.to_thread(...)`, damit
  es nicht die gesamte Ereignisschleife anhält, wie es das Medien-Modul beim
  Lesen der Covers tut.
* `teardown()` läuft beim Neuladen und beim Beenden. Fehler darin werden
  protokolliert, der Rest läuft weiter.

Was die Basisklasse sonst noch anbietet:

| | |
|---|---|
| `default_interval` | Sekunden zwischen den Aufrufen von `poll()`, `1.0` wenn nichts angegeben. Die Konfiguration überschreibt es je Modul mit `interval`. |
| `dedupe` | Standardmäßig `True`: eine unveränderte Antwort wird nicht erneut gesendet. Auf `False` setzen für Messreihen, wo eine Sparkline auch dann einen Frame braucht, wenn der Wert gleich bleibt. Das gilt für `poll()` und `emit()` gleichermaßen. |
| `await self.emit(data)` | Sofort senden, außerhalb des Takts. Für Quellen, die sich von selbst melden, so wie das Medien-Modul bei MPRIS-Änderungen. Ein Modul darf `poll`, `emit` oder beides nutzen; `emit` ohne laufenden Hub (in Tests) ist ein No-op. |
| `settings_schema` | Felder, die das Einstellungsfenster für dieses Modul anbieten soll, siehe unten. |

### Zwei Robustheitsmuster

Ein Modul, das über HTTP, Sensoren oder D-Bus nach außen reicht, fällt
gelegentlich aus. Zwei Muster haben sich dafür eingebürgert, beide sind in
der Anzeige sichtbar:

* **`available`/`reason`** (Sensoren): Die Antwort trägt immer
  `{"available": false, "reason": "…"}`, wenn es gerade nichts zu lesen gibt,
  und die Anzeige zeigt die Begründung statt einer leeren Kachel.
* **`stale`** (Wetter): Ist die Abfrage gescheitert, aber eine alte Antwort
  da, wird die alte Antwort mit `stale: true` noch einmal gesendet. Das
  Widget zeigt weiter Werte an, statt bei einem kurzen Ausfall zu verschwinden.

### Einstellbare Felder

`enabled` und `interval` bekommt jedes Modul ohne Zutun. Alles Weitere wird
deklariert, und das Fenster baut daraus die Eingabe:

```python
import time
from typing import Any

from .base import Module, SettingField, register_module

@register_module
class MoonPhaseModule(Module):
    name = "mondphase"
    settings_schema = [
        SettingField(
            key="suedhalbkugel",
            type="bool",
            label_key="settings.mod.mondphase.suedhalbkugel",
            default=False,
        ),
    ]

    def __init__(self, config: dict[str, Any]) -> None:
        super().__init__(config)
        # Derselbe Default wie in settings_schema, sonst verhält sich ein
        # unberührtes Feld anders als eines, das einmal gespeichert wurde.
        self.sueden = bool(config.get("suedhalbkugel", False))

    async def poll(self) -> dict[str, Any]:
        tage = (time.time() / 86400.0 - 6.0) % 29.53058867
        # Von Süden gesehen liegt die beleuchtete Seite links, also spiegelt
        # eine Anzeige, die die Scheibe zeichnet, sie bei gesetztem Feld.
        return {"fraction": tage / 29.53058867, "days": tage,
                "southern": self.sueden}
```

Die Felder im Einzelnen:

| | |
|---|---|
| `key` | Der Konfigurationsschlüssel, relativ zum Modulblock. Ein Punkt greift in verschachtelte Konfiguration (`govee.api_key`). |
| `type` | `bool`, `int`, `float`, `text`, `select`, `list` oder `color`. |
| `label_key` | Übersetzungsschlüssel für die Beschriftung, siehe unten. Fehlt der Eintrag, zeigt das Fenster den Schlüssel selbst. |
| `default` | Der Wert, den ein unberührtes Feld hat. Muss dem Default im Konstruktor entsprechen. |
| `help_key` | Optionale Erläuterung unter dem Feld. |
| `group_key` | Optionale Überschrift, unter der das Fenster Felder zusammenfasst. |
| `placeholder_key` | Optionaler Platzhaltertext für leere Eingaben. |
| `secret` | `True` maskiert den Wert in der API als `***`. Kommt das Feld unverändert maskiert zurück, bleibt der gespeicherte Wert erhalten. So wird ein API-Schlüssel nicht versehentlich mit `***` überschrieben. |
| `min`, `max`, `step` | Grenzen und Schrittweite für Zahlenfelder. |
| `options` | Die Werte eines `select`. |
| `option_label_keys` | Übersetzungsschlüssel zu einer festen `options`-Liste, eins zu eins. |
| `option_labels` | Bereits lesbare Namen zu einer zur Laufzeit ermittelten Liste; das Fenster übersetzt sie nicht noch einmal. |

**Ein neues Feld braucht einen Backend-Neustart.** Das Einstellungsfenster
holt die Feldliste vom laufenden Prozess (`/api/modules/schema`), und der Hub
importiert Modulcode nur beim Start; Neuladen erzeugt die Klassen neu, liest
aber keine neuen Dateien. Von Hand eingetragene unbekannte Schlüssel in der
Konfiguration sind erlaubt und werden an das Modul durchgereicht; das Fenster
bietet nur an, was es kennt.

### Nicht dauerhaft nachfragen

`interval` so groß zu wählen, wie es die Anzeige verträgt, gehört zum Design.
Die Mondphase braucht eine Abfrage pro Stunde, das Wetter zehn Minuten, und
CPU-Last sieht einmal je Sekunde nach. `dedupe` hilft zusätzlich: Ein Widget,
das seinen Zustand beschreibt, muss nicht bei jedem Takt einen Frame senden.

## Die Anzeige

Die Anzeige ist eine QML-Datei in `shell/qml_kiosk/qml/widgets/`. Sie heißt wie
das Widget, in CamelCase: `mondphase` wird zu `Mondphase.qml`. Die Regel
(`disk_usage` wird zu `DiskUsage.qml`, Unterstriche trennen die Wörter) steht
in `shell/qml_kiosk/views.py`; eine id, die nicht aus kleinen Buchstaben,
Ziffern und Unterstrichen besteht, wird gar nicht erst gesucht.

```qml
import QtQuick
import QtQuick.Layouts
import ".."

Item {
    id: root
    // Wird vom Fenster gesetzt, sobald das Widget geladen ist.
    property var theme
    // Welche Module ankommen. Leer, wenn das Widget keine Daten braucht.
    readonly property var moduleNames: ["mondphase"]
    // Was im Layout unter `options` steht, unverändert.
    property var options: ({})
    // Ist die Kachel als `compact` platziert?
    property bool compact: false

    property var payload: null

    // Wird für jeden Frame eines abonnierten Moduls gerufen. Bei mehreren
    // Einträgen in `moduleNames` sagt `module`, um welches es geht.
    function receive(module, data) {
        payload = data
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        Heading {
            theme: root.theme
            label: bridge.tr("widget.mondphase.title")
            Layout.bottomMargin: Style.headingBottom
        }

        Text {
            text: root.payload ? Math.round(root.payload.fraction * 100) + "%" : "–"
            color: root.theme ? root.theme["accent"] : "#00e0ff"
            font.pixelSize: bridge.metrics.metric_size
            font.family: root.theme ? root.theme["font-mono"] : "monospace"
        }

        Text {
            // `show_days` hat den Default true; ausdrücklich abgeschaltet
            // muss es erst werden. Options kommen nur an, wenn sie im Layout
            // gesetzt wurden; ein Default im Manifest ist noch kein Wert.
            visible: !root.compact
                     && (root.options && root.options.show_days !== false)
            text: root.payload ? root.payload.days.toFixed(1) + " d" : "–"
            color: root.theme ? root.theme["fg-muted"] : "#888888"
            font.pixelSize: Style.subSize
            font.family: root.theme ? root.theme["font-mono"] : "monospace"
        }
    }
}
```

Der Vertrag ist klein:

* **`moduleNames`** bestimmt, was ankommt. Das Fenster stellt nur diese Frames
  zu, damit eine Kachel nicht bei jedem fremden Frame neu rechnet.
* **`receive(module, data)`** wird pro Frame gerufen. Beim Laden bekommt das
  Widget zusätzlich die zuletzt bekannte Antwort nachgereicht, damit es auf
  einem laufenden Kiosk nicht leer beginnt.
* **`theme`** wird vom Fenster als Bindung gesetzt und folgt einem
  Themenwechsel von selbst. **`online`** (der Verbindungszustand, gebunden),
  **`compact`**, **`options`** und **`confirm`** setzt das Fenster, sofern
  das Widget sie deklariert. `confirm` ist der gemeinsame Rückfrage-Dialog,
  `ask(text, knopf, gefährlich, callback)`. Der Callback erhält `true` bei
  Bestätigung.
* **`padH`** und **`padV`** sind der Innenabstand, den die Kachel nehmen
  soll. Ohne Deklaration gelten die Maße des Themes. Ein Theme darf sie
  überschreiben, solange die Kachel Platz dafür hat.

Das Aufräumen übernimmt QML: mit dem Objekt geht alles, was daran hängt.

Findet sich zur id keine Datei, zeigt die Kachel das an („kein Widget: …“),
statt leer zu bleiben, damit ein Tippfehler in der id sichtbar bleibt. Eine
Kachel, die ganz ohne id gespeichert wurde, zeigt „Kachel ohne Widget“. Beide
Texte stehen in den Locale-Dateien (`kiosk.no_widget`,
`kiosk.tile_without_widget`).

### Farben, Maße, Texte

Farben kommen aus `theme`, Maße aus dem Singleton `Style`, Texte aus
`bridge.tr(...)`. Das Wörterbuch `theme` enthält die Variablen des aktiven
Themes als Zeichenketten; was ein Theme nicht setzt, fällt auf die
Grundwerte zurück. Die üblichen Schlüssel:

| | |
|---|---|
| `bg`, `fg`, `fg-muted` | Grundfläche, Vordergrund, abgeschwächter Text |
| `accent`, `accent-2` | Die beiden Akzentfarben |
| `ok`, `warn`, `bad` | Grün, Gelb, Rot für Zustände |
| `card-bg`, `card-border` | Kachelfläche und -rand |
| `gap` | Der Zeilenabstand der Seite, in Pixeln, als Zahl |
| `font-ui`, `font-mono`, `font-display` | Schriften für Text, Zahlen und große Figuren; je die erste Familie der CSS-Liste |

Was ein Theme an Größen und Verzierungen dazulegt, also Schriftgrößen der
Überschriften, Glow und Ecken, liegt nicht in `theme`, sondern in
`bridge.metrics` und `bridge.effects`, gefüllt von `shell/qml_kiosk/theme.py`.

Das Singleton `Style` (`shell/qml_kiosk/qml/Style.qml`) hält die Maße, die
in jedem Theme gleich sind: `headingBottom`, `subSize`, `subBottom`,
`axisSize`, `axisWidth`, `chartMinHeight`, `chartTicks`, die Maße der
Kernbalken und `pageGap`. Es ist in `shell/qml_kiosk/qml/qmldir`
angemeldet, ebenso der Singleton `Temperatures`; mit `import ".."` stehen
alle gemeinsamen Bausteine zur Verfügung.

### Was die Bridge anbietet

| | |
|---|---|
| `bridge.tr(key)` | Eine übersetzte Zeichenkette, der Schlüssel selbst, wenn die Übersetzung fehlt. Ein zweites Argument ist der Fallback. |
| `bridge.theme`, `bridge.metrics`, `bridge.effects` | Theme, Maße und Verzierungen, siehe oben. |
| `bridge.cached(module)` | Die zuletzt bekannte Antwort eines Moduls. |
| `bridge.iconUrl(icon, farbe)` | Eine zeichnbare Datei für ein Icon (`ti:…` Tabler, `app:…` Desktop-Symbol) oder `""` für Text und Emoji. |
| `bridge.api` | Die Basisadresse der REST-Endpunkte, für Widgets, die selbst lesen oder schreiben (Notizen, Schnellaktionen). |
| `bridge.online` | Ob der WebSocket gerade verbunden ist; das Fenster bindet es an Widgets, die `online` deklarieren. |
| `bridge.viewUrl(id)` | Die QML-Datei zu einer Widget-id; für die eigene Kachel braucht das niemand, aber es zeigt, wie das Fenster die Datei findet. |
| `bridge.pages`, `bridge.currentPage` | Die Seiten des Layouts (`id`, `title`, `widgets`) und der Index der sichtbaren. Ab Edge Dash 1.8.0. |
| `bridge.webView` | Ob eine Kachel eine Webseite zeigen darf: wahr, wenn der Kiosk QtWebEngine beim Start vorbereitet hat (`EDGE_KIOSK_WEB=0` lässt das weg). Den `WebEngineView` in eine eigene Datei legen und per `Loader` nur laden, solange er gebraucht wird. So kostet er sonst nichts, und ein Kiosk ohne ihn lädt das Widget trotzdem. Video zeichnet das ganze Fenster ständig neu; es sollte stoppen, wenn `visible` der Kachel falsch wird. Ab Edge Dash 1.8.1. |
| `bridge.nextPage()`, `previousPage()`, `firstPage()`, `showPage(index)` | Blättert das Display um; weiter und zurück fangen nach der letzten Seite wieder vorne an. Ab 1.8.0, das Seitenmenü im Store nutzt sie. |

### Fertige Bausteine

* **`Heading`**: die Kachelüberschrift, großgeschrieben, gesperrt, mit dem
  Glow des Themes.
* **`Chart`**: die Sparkline. Eigenschaften: `theme`, `series`
  (`[{ values: [...], color: c }]`), `maxValue`, `tickFormat` (eine
  Funktion), `samples` (Standard 60), `gapMs` (der gemessene Abstand zweier
  Samples) und `travel` (Standard `false`, siehe unten).
* **`MetricWidget`**: die Form, die CPU, GPU und RAM teilen. Überschrift,
  große Zahl daneben, Detailzeile darunter, Diagramm im Rest. Bei
  `compact` lässt es das Diagramm weg. Wer eine Messreihe zeigt, ruft nach
  jedem Frame `noteArrival()`, damit `Chart.gapMs` dem Modul-Takt folgt.
* **`CoreBars`**: die Balken je CPU-Kern, wie im CPU-Widget.
* **`Confirm`**: der Rückfrage-Dialog; das Widget deklariert `confirm` und
  bekommt ihn vom Fenster.
* **`Tile`**: die Kachel selbst, samt Innenabstand; ein Widget zeichnet
  normalerweise nicht selbst hinein.

`MetricWidget` und `Temperatures` sind Bausteine, keine Widgets. Sie haben
kein Manifest, und ein Test schlägt an, sollte je eines entstehen.

## Das Manifest

Erst durch `widgets/<name>.json` kennt der Layout-Editor das Widget. Dass die
Datei da ist, ist die Anmeldung; was drinsteht, ist freiwillig.

```json
{
  "modules": ["mondphase"],
  "variants": ["compact"]
}
```

`modules` wiederholt, was die Anzeige in `moduleNames` deklariert. Der Kiosk
liest es nicht, er richtet sich nach der QML-Datei; im Manifest steht es,
damit die Doku und die Anzeige gegeneinander geprüft werden können. Ein Test
schlägt an, wenn die beiden auseinanderlaufen.

### Varianten

`variants` bringt den Layout-Editor dazu, eine Auswahl statt eines Textfelds
zu zeigen. Die Variante erreicht das Widget als `compact`.

Die andere Darstellung wirklich bauen, nicht verstecken. `compact` lässt bei
den Messwert-Widgets das Diagramm über einen `Loader` ganz weg, statt es auf
`visible: false` zu setzen, denn ein verstecktes Diagramm hält weiter seine
Textur.

### Anheften

`"pinnable": true` bietet unter Einstellen **Auf jeder Seite anheften** für
das Widget an: seine Kachel darf auf jeder Seite an einem Rand stehen und
beim Wischen stehen bleiben (siehe Einen Streifen anheften in
configuration.de.md). Gedacht für Streifen wie den Herzschlag; die Anzeige
braucht dafür nichts, es ist dieselbe Kachel, nur außerhalb der Seiten
gezeichnet.

### Ein Element für den Herzschlag-Streifen

`"strip_item": "MoonphaseStripItem.qml"` bietet dem Herzschlag-Streifen eine
kleine Anzeige an. Unter Einstellen listet der Streifen jedes Widget auf, das
eine hat, und zeigt bis zu drei davon in seiner Mitte, in der gewählten
Reihenfolge und mit Abstand zu seinen eigenen Teilen links und rechts. Er
zeigt so viele, wie Platz haben; eines, das nicht passt, fällt ganz weg,
ebenso die danach (ein senkrechter Streifen ist höchstens 720 Pixel lang). Das
Element eines eingebauten Widgets liegt neben seiner Anzeige in
`shell/qml_kiosk/qml/widgets/`; ein Widget aus dem Store nennt eine Datei in
seinem eigenen Ordner.

Das Element wird wie eine Kachel versorgt: Es nennt `moduleNames`, bekommt
`receive(module, data)` für diese Module und bekommt `theme`. Daneben kann es
`vertical` (der Streifen steht hochkant), `glyphRotation` (ein Symbol um
diesen Wert drehen, damit es auf einem senkrechten Streifen aufrecht bleibt;
das Element selbst dreht sich mit dem Streifen) und `confirm` (der
Bestätigungsdialog des Fensters) sowie `pillColor` deklarieren: Jedes
Element sitzt in einer abgerundeten Pille, in ruhigem Grau, sofern das
Element keine Farbe nennt; die darf es auch ändern (ein Status, der
Aufmerksamkeit braucht, wird etwa orange). Ein Element, das gerade nichts zu
zeigen hat (keine Sitzung offen, nichts läuft), setzt `shown: false` und
nimmt keinen Platz ein, bis es das zurücksetzt. Es wird als Zeile entlang des
Streifens ausgelegt und gibt seine natürliche Länge als `implicitWidth` an.
Der Streifen gibt ihm höchstens 280 Pixel samt Pille und schneidet ab, was
länger ist; es sollte also kurz bleiben oder einen Text auf die Breite
kürzen, die es bekommt. Wie der Rest des Streifens bleibt es ruhig: keine
Daueranimation.

```qml
import QtQuick
import EdgeDash

Row {
    property var theme
    property real glyphRotation: 0
    readonly property var moduleNames: ["moonphase"]
    property var payload: null
    spacing: 8

    function receive(module, data) { payload = data }

    Text {
        text: payload ? payload.symbol : "·"
        rotation: glyphRotation
        font.pixelSize: 17
    }
    Text {
        text: payload ? payload.name : "·"
        color: theme ? theme["fg"] : "#e0e0e0"
        font.pixelSize: 17
    }
}
```

Das Element des Wetters, `WeatherStripItem.qml`, ist das eingebaute Beispiel.

### Optionen

`options` beschreibt Felder, die im Layout-Editor unter der Kachel erscheinen,
im selben Format wie die Modul-Einstellungen (`SettingField`), als JSON:

```json
{
  "modules": ["mondphase"],
  "options": [
    {
      "key": "show_days",
      "type": "bool",
      "label_key": "settings.widget.mondphase.show_days",
      "default": true
    }
  ]
}
```

Die Typen sind `bool`, `int`, `float`, `text`, `select`, `list`, `color`
und `strip_items`. Der letzte gehört dem Herzschlag: eine Liste von bis zu
drei Widget-IDs, gewählt aus den Widgets, die ein `strip_item` anbieten.
Ein `color` ist eine `#rrggbb`-Zeichenkette; leer bedeutet „was das Theme
verwendet“, deshalb bietet der Farbwähler ein Wegkreuzen an. Ein `select` kann
seine Werte vom Server erfragen, statt sie fest zu nennen:
`"options_source": "sensors"` füllt die Liste mit den aktuellen Sensoren und
setzt lesbare Beschriftungen dazu. Der Wert landet unverändert in `options`
des Widgets. Mit dem Namen eines Moduls kommen die Werte aus dessen letzter
Antwort, einer Liste von `{"value": …, "label": …}` unter `choices`. Auch eine
`list` kann eine `options_source` nennen: Dann schlägt jede Zeile diese Werte
vor, anderer Text geht weiterhin.

Auch das Modul sieht die Optionen, wenn das Widget so heißt wie das Modul:
Seine Konfiguration enthält dann `tile_options`, ein Dict pro Kachel dieses
Widgets, an der Optionen gesetzt sind. So bekommt jede YouTube-Kachel eine
eigene Liste: Das Modul löst die Listen aller Kacheln auf und schickt sie unter
`tiles`, nach der Zeile, wie sie geschrieben wurde, und jede Kachel holt sich
dort ihre Zeilen.

Was an einer Kachel eingestellt wird, gilt nur für diese Kachel. Ihr Dialog
zeigt die Variante und diese Optionen, sonst nichts; Einstellungen des Moduls
und eine eigene Einstellungsseite des Plugins stehen unter **Plugins**. Alles,
was zwei Kacheln verschieden haben könnten, etwa eine Quelle, eine Liste oder
ein Filter, gehört also in die Optionen. In die Einstellungen des Moduls
gehört nur, was sie teilen, etwa ein Konto.

Ein Feld kann von anderen abhängen: `"depends_on": {"display": "analog"}`
zeigt es nur, solange `display` auf `analog` steht, und eine Liste
(`{"scheme": ["night", "light"]}`) erlaubt mehrere Werte. Die Uhr nutzt das,
damit nur die Zifferblätter der gewählten Anzeige erscheinen. Ein
ausgeblendetes Feld behält seinen Wert, es gilt nur nicht. Bei
Moduleinstellungen geht das genauso.

Gespeichert wird dabei die id eines Messwerts, etwa `k10temp@0000:00:18.3:1`.
Sie nennt den Chip und die Adresse, an der er sitzt, also den PCI-Steckplatz
oder die i2c-Adresse. Damit zeigt eine Kachel nach einem Neustart weiter auf
denselben Sensor, und sie kann nie auf einen anderen zeigen: der Chipname
gehört zur id. Die Liste beginnt mit einem leeren Eintrag, über den das Feld
wieder geleert wird. Findet sich die id nicht mehr, sagt das Widget das,
statt einen Nachbarwert anzuzeigen.

Ein fehlerhaftes Manifest schreibt eine Warnung und legt den Editor nie
lahm; das Widget bleibt in der Auswahl. Wie viel verloren geht, hängt vom
Schaden ab. Eine Datei, die kein gültiges JSON oder kein JSON-Objekt ist,
gilt als leer und verliert Varianten und Optionen. Eine lesbare Datei mit
ungültigem `options`-Block behält ihre Varianten und verliert nur die
Optionen, und ein einziges ungültiges Feld nimmt die ganze Liste mit.

## Designregeln

Das sind Empfehlungen. Ein Widget, das bewusst anders aussieht, ist willkommen,
und nichts prüft ein Plugin darauf. Du bekommst dafür ohne Aufwand eine Kachel,
die neben den anderen gut aussieht und jedem Design folgt.

**Farben aus dem Design nehmen.** `Ui` ist ein Singleton in `EdgeDash` mit den
Werten des aktiven Designs: `Ui.fg`, `Ui.muted`, `Ui.accent`, `Ui.ok`, `Ui.warn`,
`Ui.bad`, `Ui.surface`, `Ui.border`, `Ui.font`. `ok`, `warn` und `bad` stehen für
ihre Bedeutung, nicht für Dekoration. Eine feste Farbe ist in Ordnung, wo sie
Daten sind, etwa die Farbe eines Kalenders oder ein Bild. `Qt.rgba(1, 1, 1, ...)`
besser meiden, auf einem hellen Design verschwindet es. Dafür gibt es die Töne
`Ui.pressed` und `Ui.track`.

**Gefüllten Knöpfen folgen.** Manche Designs wollen Knöpfe als volle Flächen.
Bei `Ui.solid === true` malst du einen Knopf in `Ui.fill(schlüssel)` mit Schrift
in `Ui.ink`, und einen nicht gewählten in `Ui.quiet`. Versionen bis 1.9.3 kennen
diese Werte nicht. Schreib den Vergleich deshalb aus und behalte für den anderen
Fall dein übliches Aussehen.

**Ecken aus dem Design nehmen.** `Ui.corner` ist der Radius der Kacheln, in einem
Design 0, im anderen 12. Für etwas, das gern rund wäre, gibt es `Ui.pill(height)`.

**Platz für Finger lassen.** Alles zum Antippen ist mindestens 44 Pixel groß
(`Ui.touch`). Das Display wird mit dem Finger bedient, nicht mit der Maus.

**Eine Hauptaktion je Ansicht.** Sie bekommt den gefüllten Knopf oder den `Fab`,
alles andere bleibt schlicht.

**Außerhalb des Bildes ruhen.** Jede Änderung auf der Anzeige zeichnet das
ganze Fenster neu, auch eine auf einer Seite, die gerade niemand sieht. Seiten
außerhalb des Bildes sind ausgeblendet, und ein Widget sieht das an seinem
eigenen `visible`. Ein wiederholender `Timer` sollte nur dann laufen:
`running: visible && …`. Hält der Timer etwas aktuell, etwa eine Uhr, kommt
`triggeredOnStart: true` dazu, damit es stimmt, sobald die Seite zurückkommt.
Daten vom Backend kommen auch im verdeckten Zustand an.

**Temperaturen in der gewählten Einheit.** Unter System, Anzeige stellt der
Nutzer ein, ob Temperaturen in Celsius oder Fahrenheit erscheinen
(`display.units`). Das gilt für die ganze Anzeige, also auch für dein Widget.

Die Arbeit ist so verteilt: Das Modul liefert immer Celsius und rechnet nie
um. Die Ansicht gibt den Wert über `Temperatures` aus und schreibt nie selbst
"°C" dahinter. Beispiele für 21,5 °C, wenn Fahrenheit eingestellt ist:

| Aufruf | Ergebnis |
|---|---|
| `Temperatures.format(21.5)` | `71°F` |
| `Temperatures.format(21.5, 1)` | `70.7°F` (eine Nachkommastelle) |
| `Temperatures.format(21.5, 0, false)` | `71` (ohne Einheit) |
| `Temperatures.convert(21.5)` | `70.7` (eine Zahl, etwa für ein Diagramm) |
| `Temperatures.unit` | `°F` |

Ein Widget, das Hardware zeigt (Prozessor, Grafikkarte, Laufwerk, einen
Sensor), nimmt stattdessen `formatSystem()`, `convertSystem()` und
`systemUnit`, mit denselben Argumenten. Sie folgen dem zweiten Schalter,
**Systemtemperaturen** (`display.system_units`), der dem ersten gleicht,
solange der Nutzer ihn nicht eigens einstellt: Viele lesen das Wetter in
Fahrenheit und Grenzwerte für Hardware in Celsius. Das braucht Edge Dash
1.9.2.

Steht der Aufruf in einer Bindung, wechselt die Anzeige beim Umschalten sofort.
Füllt das Widget ein Modell nur einmal in `receive()`, muss es auf
`Temperatures.onImperialChanged` (oder `onSystemImperialChanged`) neu füllen.

Farben, Ecken und Größen für Finger erledigen die Bausteine schon. `import EdgeDash` liefert:

| Baustein | Wofür | Wichtigste Eigenschaften |
|---|---|---|
| `Card` | eine Fläche in einer Kachel | `interactive`, `tapped()` |
| `Chip` | ein Filter, ein Datum, ein Reiter | `label`, `on`, `tapped()` |
| `IconButton` | ein Symbol zum Antippen | `icon`, `tint`, `iconSize`, `on`, `tapped()` |
| `ActionButton` | ein Knopf mit Text | `label`, `icon`, `filled`, `fill`, `tint`, `tapped()` |
| `Fab` | der runde Knopf in der Ecke | `icon`, `tapped()` |
| `SectionHeader` | eine Überschrift in einer Kachel | `text`, `alert` |
| `Slider` | ein Wert, in beide Richtungen | `value`, `maximum`, `vertical`, `dimmed`, `shown`, `moved()`, `finished()` |
| `Glyph` | ein Symbol in einer Farbe | `name`, `tint`, `size` |
| `QuickActionsButton` | eine Taste, die das Schnellaktionen-Deck über der Seite öffnet | `confirm`, `vertical`, `glyphRotation`, `size`, `open` |

```qml
import QtQuick
import EdgeDash

Item {
    Card {
        anchors.fill: parent
        interactive: true
        onTapped: console.log("geöffnet")
        SectionHeader { x: 12; y: 10; text: "Heute"; alert: true }
    }
    Fab { anchors.right: parent.right; anchors.bottom: parent.bottom; onTapped: add() }
}
```

Sie brauchen Edge Dash 1.7.3, setze also `min_app_version`, wenn du sie nutzt.
`plugin-sources/todo` und `plugin-sources/volume` nutzen die meisten davon.

## Einbinden

Es gibt zwei Konfigurationsdateien: `config.yaml` als Vorlage und
`config.local.yaml` als die eigene. Backend und Kiosk lesen jeweils genau
eine davon: `config.local.yaml`, wenn sie existiert, sonst `config.yaml`.
Zusammengeführt wird nichts, eine lokale Datei ersetzt die Vorlage also
vollständig. Nur die lokale schreibt das Einstellungsfenster, mit einer
`.bak`-Kopie des vorherigen Standes. Backend und Kiosk nehmen außerdem einen
Pfad aus `$EDGE_CONFIG` an, den Tests und von Hand gestartete Backends nutzen:
Beide lesen dann diese Datei, und das Einstellungsfenster schreibt auch
dorthin. Eigene Änderungen gehören in `config.local.yaml`.

```yaml
modules:
  mondphase:
    enabled: true
    interval: 3600
    # alle weiteren Schlüssel erhält das Modul unverändert

pages:
  - id: main
    grid:
      columns: "1fr 1fr 1fr"
      rows: "32px 1fr 1fr"
    widgets:
      - { id: mondphase, col: 3, row: 2, colspan: 1, rowspan: 1, variant: compact }
```

Die id unter `widgets` ist der Dateiname in `widgets/`, der Schlüssel unter
`modules` ist der `name` des Moduls. Spalten und Zeilen verstehen dieselbe
Spurliste: feste Pixelmaße (`32px`) und Anteile (`1fr`, `2fr`, auch
`minmax(0, 1fr)`, wovon nur der `fr`-Teil zählt). Feste Spuren behalten ihr
Maß, danach gehen die Abstände ab, und die Anteile teilen den Rest im
Verhältnis: `200px 1fr 2fr` ist eine 200 Pixel breite Spalte und zwei, die
sich den Rest eins zu zwei teilen. Alles andere, etwa `auto`, zählt als
`1fr`. Die Rechnung steht in `shell/qml_kiosk/grid.py`. Platzieren
geht bequemer im Layout-Bereich des Einstellungsfensters, der dasselbe YAML
schreibt.

Was wann einen Neustart braucht:

| Änderung | Greift nach |
|---|---|
| Layout, Optionen, `interval`, `enabled` | sofort; Speichern im Einstellungsfenster lädt den Hub neu und baut die Seiten neu auf |
| Neue QML-Datei | sobald die Kachel neu geladen wird. Ein Speichern im Layout-Editor genügt meist, sonst `systemctl --user restart edge-kiosk` |
| Geänderte QML-Datei | `systemctl --user restart edge-kiosk`; die QML-Engine hält eine geladene Datei im Cache, ein Speichern ersetzt sie nicht |
| Neues Modul, neue `settings_schema`, geänderter Modulcode | `systemctl --user restart edge-dashboard`; den Kiosk braucht es nur, wenn die Anzeige mitkam |

## Übersetzungen

Übersetzungen kommen nach `frontend/locales/de.json` und `en.json`. Die
Schlüssel sind flach und mit Punkten geschrieben, `{platzhalter}` ist die
Syntax zum Einsetzen. `bridge.tr` gibt bei einem fehlenden Eintrag den
Schlüssel selbst zurück, das Einstellungsfenster ebenso. Ein fehlender Text
fällt also nicht auf den Betrieb durch, bleibt aber sichtbar. Beide Sprachen
nachtragen, sonst zeigt das Fenster je Sprache unterschiedliche Reste.

## Worauf zu achten ist

**Nicht dauernd animieren.** Das ist der Fehler, der wehtut. Eine Fläche, die
sich ständig bewegt, kostet auf diesem Rechner rund 20 CPU-Punkte,
unabhängig davon, wie klein sie ist. Deshalb steht `Chart.travel` auf `false`
und deshalb zählt das Medien-Widget den Abspielkopf viermal je Sekunde weiter
statt pro Bild. Bewegung nur da, wo sie etwas erklärt.

**Bindungen statt Zuweisungen.** Ein Wert, der einmal zugewiesen wird,
ersetzt die Bindung und wird nie wieder aktualisiert. So zeigte das
GPU-Widget einmal für immer „GPU“ statt des Kartennamens, weil `text` in
`Component.onCompleted` gesetzt wurde. Wenn etwas nachträglich berechnet
werden muss: eine Hilfs-Eigenschaft deklarieren und darauf binden.

**Listen nur neu aufbauen, wenn sich der Satz ändert**, nicht bei jedem Wert.
Ein `clear()` auf einem `ListModel` wirft die Delegates weg, setzt die
Scrollposition zurück und lädt Bilder neu. Das YouTube-Widget hängt sich
`kind` und `id` aller Einträge zu einer Zeichenkette zusammen und baut die
Liste nur um, wenn die sich ändert; die Schnellaktionen tun mit `treeKey()`
dasselbe für ihren Ordnerbaum. (Das Sensoren-Widget baut seine Zeilen bei
jedem Frame neu, weil die Werte selbst im Modell liegen. Bei einer Tabelle
aus Zahlen ist das die Ausnahme, die man bewusst wählt.)

**Nur die eigenen Module verarbeiten.** `moduleNames` sorgt dafür, dass
`receive` nicht bei jedem fremden Frame läuft. Ohne das rechnet jede Kachel
fünfmal je Sekunde für Daten, die einmal je Minute kommen.

**Farben ohne Prüfung sind ein Absturz.** Was aus der Konfiguration in eine
`color`-Eigenschaft geht, muss vorher gegen `#rgb`/`#rrggbb` geprüft werden;
`safeColour` in `QuickActions.qml` und `SensorFocus.qml` macht genau das.
Leer ist das Ergebnis für alles, was kein Farbton ist, und die Anzeige fällt
auf die Farbe des Themes zurück, statt Qt mit einem ungültigen Wert
abstürzen zu lassen.

**Ein Zeichen für „kein Wert“.** Fehlende Werte sind ein einzelner
Gedankenstrich (`–`), nicht mehrere verschiedene Striche. Ein Test prüft
das über alle Anzeigen.

**Kacheln sind breit und flach**, und die Anzeige wird berührt, nicht
geklickt. Ziele unter etwa 44 Pixeln sind darauf ärgerlich.

## Testen und Debuggen

```bash
uv run pytest tests/test_mondphase.py     # ein Modultest braucht keine Anzeige
/usr/lib/qt6/bin/qmllint -I shell/qml_kiosk/qml \
    shell/qml_kiosk/qml/widgets/Mondphase.qml
systemctl --user restart edge-kiosk
```

Modultests erzeugen die Klasse und warten auf `poll()`; `asyncio`-Tests
laufen ohne Dekorator, die pytest-Konfiguration stellt den Modus automatisch
ein. Das Muster (Registry leeren, eigenes Modul anmelden, Antwort faken)
steht in `tests/test_weather.py`. Beispiele für alle Module liegen in
`tests/`. Für die Anzeige ist `qmllint` der schnelle erste Durchgang; er
findet Tippfehler und unbekannte Eigenschaften, bevor das Fenster startet.
Der Importpfad (`-I …`) ist nötig, damit er die gemeinsamen Bausteine und die
Singletons findet.

Wer nicht jedes Mal den echten Kiosk neu starten will, kann das Fenster
abseits des Displays rendern:

```bash
cd shell
QT_QPA_PLATFORM=offscreen /usr/bin/python3 -m qml_kiosk.main --windowed
```

`--windowed` öffnet ein normales Fenster in halber Größe auf dem
Hauptbildschirm, mit sichtbarem Zeiger. Ohne das Argument legt sich das
Fenster auf den Xeneon und versteckt den Zeiger. Fehler in QML landen dabei
auf der Standardfehlerausgabe.

Für die Frage „kommen die Daten überhaupt an?“ gibt es drei Anlaufstellen:

```bash
curl -s localhost:8765/api/snapshot | less    # letzter Frame je Modul
curl -s localhost:8765/api/widgets | less     # was der Layout-Editor sieht
curl -s localhost:8765/api/modules/schema | less
journalctl --user -u edge-dashboard -u edge-kiosk -f
```

Der Port steht unter `server.port`, Standard 8765. Der Snapshot zeigt, was
der Hub zuletzt gesendet hat. Steht dort ein Wert, ist das Modul in Ordnung
und die Anzeige der Ort, wo es klemmt.

## Ein Widget für den Store

Widgets lassen sich auch über den Plugin-Store verteilen, denselben, aus dem
DECK//SWITCH seine Plugins bezieht. Ein Store-Widget liegt nicht im
Repository, sondern in einem eigenen Ordner, und bringt alle drei Teile
selbst mit. Ein vollständiges Beispiel steht in
`examples/plugins/moon-phase/`.

```text
moon-phase/
  manifest.json
  Widget.qml        die Anzeige
  module.py         optional, das Backend-Modul
  locales/de.json   optional, die Texte
  locales/en.json
```

Das Manifest ist das aus [Das Manifest](#das-manifest), ergänzt um das, was
der Store braucht:

```json
{
  "app": "edgedash",
  "type": "widget",
  "id": "moon-phase",
  "version": "1.0.0",
  "min_app_version": "1.0.0",
  "name": { "de": "Mondphase", "en": "Moon phase" },
  "summary": { "de": "…", "en": "…" },
  "license": "MIT",
  "view": "Widget.qml",
  "module": "module.py",
  "modules": ["moon-phase"],
  "variants": ["compact"]
}
```

* **`app`** muss `edgedash` sein. Ohne diese Angabe hält der Store das
  Archiv für ein DECK//SWITCH-Plugin und lehnt `type: widget` ab.
* **`id`** ist zugleich die Widget-id im Layout: drei bis vierzig Zeichen,
  Kleinbuchstaben, Ziffern, Bindestriche. Die Namen der eingebauten Widgets
  sind im Store reserviert, auch in der Schreibweise mit Bindestrich
  (`disk-usage`).
* **`view`** nennt die QML-Datei, ohne Angabe `Widget.qml`. **`module`** ist
  optional; fehlt es, ist das Widget eine reine Anzeige wie die Uhr.
* **`min_app_version`** vergleicht Edge Dash mit der eigenen Version und
  installiert nichts, was eine neuere braucht.
* **`dependencies`** nennt, was das Widget außer seinen eigenen Dateien
  braucht, siehe unten. Die Liste steht auf der Plugin-Seite unter
  **Angaben**, schon vor der Installation.
* **`screenshots`** nennt Bilder im Ordner für die Plugin-Seite und den
  Store. **`screenshots_i18n`** gibt einer Sprache eigene:
  `{ "en": ["screenshots/en.png"] }`. Eine Sprache ohne Eintrag zeigt
  `screenshots`.
* **`settings`** nennt eine eigene Seite für den Einstellungsdialog, siehe
  [Eine eigene Einstellungsseite](#eine-eigene-einstellungsseite).

Drei Unterschiede zu einem eingebauten Widget:

* **Die Anzeige importiert `EdgeDash` statt `".."`.** Der Ordner liegt nicht
  neben den gemeinsamen Bausteinen. `import EdgeDash` liefert `Heading`,
  `Chart`, `CoreBars`, `Confirm`, `MetricWidget`, `Style` und
  `Temperatures`, aus denselben Dateien wie für die eingebauten Anzeigen,
  dazu die Bausteine unter [Designregeln](#designregeln).
* **Das Modul importiert absolut:** `from backend.modules.base import Module,
  SettingField, register_module`. Es darf nur die Namen anmelden, die unter
  `modules` stehen, und keinen, den es schon gibt. Ein Widget kann das
  eingebaute Wetter-Modul also nicht ersetzen.
* **Die Texte stehen im Ordner**, unter `locales/<sprache>.json`. Übernommen
  werden nur Schlüssel im eigenen Namensraum: `widget.<id>.…`,
  `settings.widget.<id>.…` und `settings.mod.<modul>.…` für die eigenen
  Module. Alles andere wird verworfen, ein Widget kann also keine Texte des
  Dashboards umschreiben.

### Abhängigkeiten

Jedes Plugin kann Pakete mitbringen, die es braucht. Das ist nicht an ein
bestimmtes Plugin gebunden: Sie stehen im Manifest, den Rest macht der
Installer.

```json
"dependencies": {
  "python": ["icalendar>=6.0", "recurring-ical-events>=3.3"],
  "system": ["ffmpeg"]
}
```

* **`python`** nennt Pakete von PyPI, in der üblichen Schreibweise mit
  Version. Direkte Adressen werden abgelehnt. Besondere Rechte sind nicht
  nötig: `uv` legt fertige Wheels nach `<plugins>/.deps/<id>/`, ein Paket ohne
  Wheel geht also nicht. Der Ordner kommt beim Laden ans Ende von `sys.path`.
  Ein Plugin kann damit Pakete ergänzen, aber keines des Backends ersetzen,
  und der Ordner verschwindet mit dem Plugin. Verlangen zwei Plugins
  verschiedene Versionen eines Pakets, teilen sie sich die zuerst geladene.
* **`system`** nennt Pakete der Distribution. Ein einfacher Name gilt überall.
  Wo die Namen abweichen, nennt ein Objekt einen je Familie:

  ```json
  "system": ["ffmpeg", {"arch": "python-gobject", "debian": "python3-gi", "fedora": "python3-gobject"}]
  ```

  `debian` gilt auch für Ubuntu. Fehlt der Name für eine Familie, blockt dort
  die Installation. Fehlt ein Paket, fragt `pkexec` nach dem Passwort, und
  pacman, apt oder dnf installieren es. Auf einem Fedora mit Image wie Bazzite
  nennt die Meldung stattdessen den `rpm-ostree`-Befehl, weil das Paket erst
  mit dem nächsten Start ankommt. Ohne einen dieser Paketmanager wird jeder
  Name als Programm gesucht.

**Die Installation blockt, bis alles da ist.** Lässt sich ein Paket nicht
installieren, weil `pkexec` fehlt, das Passwort abgelehnt wurde oder niemand
antwortet, wird das Plugin nicht installiert, und der Fehler nennt den
Befehl für die Hand. Eine ältere Fassung bleibt liegen. Danach einfach noch
einmal installieren.

Abhängigkeiten gehören nicht zur Durchsicht im Store. Nenne nur Pakete, denen
du traust, mit einer unteren Versionsgrenze. Setze `min_app_version` auf die
erste Edge-Dash-Version, die `dependencies` kennt: Ältere ignorieren das Feld,
und das Modul scheitert dann an seinem Import.

### Eine eigene Einstellungsseite

`settings_schema` deckt Felder und Listen ab. Für alles darüber hinaus, etwa
Konten mit Anmeldung, kann ein Plugin eine Seite mitbringen:

```json
"settings": "settings.html"
```

Das Fenster ist dunkel, die Seite muss das also auch angeben, mit
`<meta name="color-scheme" content="dark">`. Sonst malt der Browser den Frame
deckend weiß hinter die helle Schrift der Seite.

Die Seite erscheint im Dialog der Plugin-Einstellungen unter den allgemeinen
Feldern. Sie läuft in einem abgeschotteten Frame ohne Origin, Netzwerk und
Speicher, als eine Datei mit Skript und Styles darin. Sie spricht per
`postMessage` mit dem Fenster, und das Fenster gibt nur weiter, was zum ersten
Modul dieses Plugins gehört:

| Die Seite sendet | Bedeutung |
| --- | --- |
| `{type: "ready"}` | Die Seite ist geladen. Das Fenster antwortet mit `init`. |
| `{type: "height", height}` | Der Frame nimmt diese Höhe an. |
| `{type: "change", settings}` | Die Einstellungen des Moduls, wie sie sein sollen. Geschrieben wird beim Speichern des Dialogs. `enabled` und `interval` bleiben beim Dialog. |
| `{type: "command", id, action, args}` | Führt `command(action, args)` im Modul aus. Das Fenster antwortet mit `result`. |
| `{type: "open", url}` | Öffnet einen http(s)-Link im Browser. |

| Das Fenster sendet | Bedeutung |
| --- | --- |
| `{type: "init", settings, language, colors}` | Die aktuellen Einstellungen, die Sprache des Fensters und seine Farben als CSS-Variablen (`--bg`, `--text`, `--accent` usw.). |
| `{type: "result", id, ok, data, error}` | Die Antwort auf ein `command`. |

Ein vollständiges Beispiel mit Konten und Browser-Anmeldung ist
`plugin-sources/calendar/settings.html`.

### Befehle vom Widget an sein Modul

Ein Store-Widget hat keine eigenen Routen. Muss ein Fingertipp im Backend
etwas auslösen (Kanal betreten, stummschalten), schickt die Anzeige das an
ihr Modul:

```qml
var xhr = new XMLHttpRequest()
xhr.open("POST", bridge.api + "/api/modules/discord/command/join")
xhr.setRequestHeader("Content-Type", "application/json")
xhr.send(JSON.stringify({ channel_id: id }))
```

Das Modul antwortet in `command()`:

```python
async def command(self, action: str, args: dict) -> dict:
    if action == "join":
        ...
        return {"ok": True}
    raise NotImplementedError
```

Der Body kommt als `args` an, die Antwort geht unverändert an die Anzeige
zurück. `{"ok": False, "error": ...}` kommt mit Status 400 zurück. Eine
Aktion, die das Modul nicht kennt, oder ein Modul ohne `command()` ergibt
404. Der neue Zustand muss nicht in der Antwort stehen: Das Modul schickt
ihn mit `emit()` wie jede andere Änderung, und jede Kachel bekommt ihn.

### Installieren und Einreichen

Beides geht im Einstellungsfenster unter **Plugins**, im Reiter **Widgets**. Dort stehen eingebaute, installierte und im Store verfügbare Widgets in einer Liste. Der Schalter einer Karte schaltet die Module des Widgets, „Plugin-Einstellungen“ öffnet deren Einstellungen. Beim Installieren lädt
das Backend das Archiv, prüft die Prüfsumme aus dem Katalog, bevor es das
Archiv öffnet, und entpackt nach `~/.local/share/edge-dashboard/plugins/<id>/`.
Pfade aus dem Ordner heraus und Links werden nicht entpackt. Danach lädt es
das Modul, schaltet es in der Konfiguration ein und schickt dem Kiosk die
neue Konfiguration. Ein Neustart ist weder für die Installation noch für
ein Update nötig: Der Kiosk hängt die Prüfsumme an die Adresse der Anzeige,
und eine neue Adresse geht am QML-Cache vorbei. Das gilt für die Datei, die
`view` nennt. Lädt sie weitere QML-Dateien aus dem eigenen Ordner, sieht der
Kiosk deren neue Fassung erst nach einem Neustart.

Ein installiertes Modul läuft im Backend mit deinen Rechten, genau wie ein
DECK//SWITCH-Plugin. Der Store sieht jede Einreichung durch, Python über den
Syntaxbaum, QML und JavaScript per Textsuche, und eine Einreichung von
jemandem, der nicht als vertrauenswürdig markiert ist, geht durch die
Moderation. Was die Durchsicht findet (Adressen, Netz, Programmstarts, Code
zur Laufzeit), zeigt das Fenster vor dem Installieren an, und ein Widget mit
Funden braucht einen zweiten Klick.

Zum Einreichen meldest du dich unter **Plugins → Im Store anmelden** mit
GitHub an und öffnest **Plugin einreichen**. Dort ziehst du das Archiv in das
Feld oder klickst hinein und wählst es aus. ZIP, TAR und tar.gz gehen, mit
dem Plugin-Ordner als oberster Ebene oder den Dateien direkt in der Wurzel.
Das Archiv geht unverändert an den Store. Was der Store dazu sagt und was
seine Durchsicht gefunden hat, steht danach oben im Dialog. Darunter stehen
deine Einreichungen mit allen Fassungen und ihrem Stand. Was noch wartet
oder abgelehnt wurde, lässt sich dort löschen, Freigegebenes zurückziehen.
Eine Versionsnummer, die es schon gibt, nimmt der Store nicht an.

**Ausprobieren ohne Store:** **Plugins installieren** nimmt eine ZIP-Datei oder einen Ordner an und installiert ihn nach denselben Regeln, nur ohne Prüfsumme des Stores. So lässt sich ein eigenes Widget testen, bevor du es einreichst.

Vor dem Einreichen lohnt sich ein Durchlauf ohne Store:

```bash
/usr/lib/qt6/bin/qmllint -I shell/qml_kiosk/qml examples/plugins/moon-phase/Widget.qml
uv run pytest tests/test_plugins.py
```

Wer die Adresse des Stores ändern will, etwa für einen eigenen, setzt
`EDGE_STORE_URL` für das Backend. `EDGE_PLUGINS_DIR` verlegt den
Plugin-Ordner, das nutzen die Tests.

## Vom Wunsch zum Widget: ein Kalender

Ein Kalender-Widget, als Checkliste durch die Abschnitte oben. Der echte
Kalender ist ein Store-Plugin in `plugin-sources/calendar/`, mit Monat, Woche
und Tag, CalDAV-Konten, `dependencies` und eigener Einstellungsseite. Das hier
ist die kleine Fassung für den Anfang:

1. **Modul** `kalender`. Quelle kann eine Kalenderdatei, ein CalDAV-Server
   oder ein Skript sein. Termine ändern sich selten, also reicht
   `default_interval = 900`, und `dedupe` hält die Leitung dazwischen still.
   Die Felder `url` und `tage_voraus` kommen in die `settings_schema`. Für
   HTTP httpx mit Timeout nehmen (das Wetter-Modul nimmt 10 Sekunden) und im
   Fehlerfall das Muster `available`/`stale` verwenden.
2. **Antwort.** Klein und stabil halten, denn eine geänderte Form baut die
   Listen in der Anzeige neu auf:

   ```python
   {"available": True,
    "events": [{"title": "…", "start": "2026-10-12T09:00", "all_day": False}],
    "fetched_at": 1760000000.0}
   ```

3. **Anzeige** `Kalender.qml` mit `moduleNames: ["kalender"]`, eine Zeile je
   Termin.
4. **Manifest.** `{"modules": ["kalender"]}` genügt für den Anfang; eine
   Variante `compact` für eine kürzere Liste kann folgen.
5. **Texte und Tests.** Schlüssel in beide Locale-Dateien, ein Modultest mit
   einer festen Beispielantwort, `qmllint` für die Anzeige.

---

[Ein Theme schreiben](themes.de.md) · [Einrichtung und Entwicklung](setup.de.md) · [README](../README.de.md) · [English](widgets.md)
