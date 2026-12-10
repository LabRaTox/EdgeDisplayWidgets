import QtQuick
import QtQuick.Layouts
import ".."

/*
 * The strip along the top: state dot, state word, sequence number, uptime,
 * then the clock pushed to the right edge by a spacer, with the quick action
 * button just before it when the tile asks for one. Each part is a tile
 * option, and a tile saved without them shows them all, as it always did.
 *
 * Between the two ends, up to three items from other widgets (the tile's
 * `items`): the small views their manifests offer as `strip_item`, centred,
 * each capped in length and kept clear of the parts on either side.
 * Stood on its end (`orientation: vertical`) it is the same row, turned a
 * quarter, for a thin column at the side of a page.
 *
 * Its own padding (6 by 16) and font size (0.85rem) differ from every other
 * widget, because at 32 pixels tall the usual 12 pixel inset leaves no room.
 */
Item {
    id: root
    property var theme
    readonly property var moduleNames: ["heartbeat"]
    property var payload: null
    property bool online: false
    property var options: ({})
    /** Set by the window: the shared confirm dialog, for the actions button. */
    property var confirm: null

    /** A tile option, or `fallback` for a tile saved without it. */
    function opt(key, fallback) {
        return options && options[key] !== undefined ? options[key] : fallback
    }
    readonly property bool showSeconds: opt("show_seconds", false) === true
    /** The connection: "dot_word", "dot", or "problems" (the dot only then). */
    readonly property string status: opt("status", "dot_word")
    readonly property bool showSequence: opt("show_sequence", true) !== false
    readonly property bool showUptime: opt("show_uptime", true) !== false
    readonly property bool showClock: opt("show_clock", true) !== false
    readonly property bool showActions: opt("show_actions", false) === true
    /*
     * "auto" (the default, "Auto (match shape)") goes by the space: on its
     * end in one taller than wide, so a strip moved into a side column by
     * "Change widget" does not come in lying flat across it. A strip saved before "auto" existed has
     * no orientation and is horizontal only because its space is wide.
     */
    readonly property string orientation: opt("orientation", "auto")
    readonly property bool vertical: orientation === "vertical"
                                     || (orientation !== "horizontal" && height > width)
    /** Which way a vertical strip reads: from the bottom up, or ("down") the top down. */
    readonly property bool down: opt("direction", "up") === "down"

    /** The widgets whose strip items show, in order: at most three, each once. */
    readonly property var items: {
        var chosen = opt("items", [])
        var out = []
        if (!chosen || typeof chosen.length !== "number")
            return out
        for (var i = 0; i < chosen.length && out.length < 3; i++) {
            var id = chosen[i]
            if (typeof id === "string" && id !== "" && out.indexOf(id) < 0)
                out.push(id)
        }
        return out
    }
    /** How long one item may be along the strip. */
    readonly property int itemLength: 280
    /** The clear space between the items and the strip's own parts. */
    readonly property int itemClearance: 24

    /** The gap between two items. */
    readonly property int itemSpacing: 16

    /** Whether item `index` fits along with the ones before it. */
    function fits(index) {
        var used = 0
        for (var i = 0; i <= index; i++) {
            var slot = itemRepeater.itemAt(i)
            if (!slot || !slot.showing)
                continue
            used += (used > 0 ? itemSpacing : 0) + slot.implicitWidth
        }
        return used <= itemArea.width
    }

    /** Where item `index` starts: the items that show sit centred, in order. */
    function offsetOf(index) {
        var total = 0, before = 0
        for (var i = 0; i < itemRepeater.count; i++) {
            var slot = itemRepeater.itemAt(i)
            if (!slot || !slot.showing || !fits(i))
                continue
            var step = (total > 0 ? itemSpacing : 0) + slot.implicitWidth
            if (i < index)
                before += step
            total += step
        }
        var gap = before > 0 ? itemSpacing : 0
        return Math.max(0, (itemArea.width - total) / 2) + before + gap
    }

    /*
     * A connection that stands while nothing comes through it: the backend
     * hangs. Heartbeats arrive every second (or as the module's interval
     * says), so a silence of three beats, and at least five seconds, counts
     * as a problem. One timer, restarted by every beat; nothing is drawn
     * until the state actually changes.
     */
    property bool stalled: false
    property real lastBeat: 0
    readonly property bool problem: !online || stalled
    function receive(module, data) {
        var now = Date.now()
        silence.interval = lastBeat > 0 ? Math.max(5000, 3 * (now - lastBeat)) : 5000
        lastBeat = now
        payload = data
        stalled = false
        silence.restart()
    }
    Timer {
        id: silence
        interval: 5000
        running: true
        onTriggered: root.stalled = true
    }

    property string nowText: ""
    function tick() {
        nowText = new Date().toLocaleTimeString(Qt.locale(),
            showSeconds ? "hh:mm:ss" : "hh:mm")
    }
    Component.onCompleted: tick()
    Timer {
        // Fast when seconds show, otherwise twice a minute is plenty.
        interval: root.showSeconds ? 500 : 30000
        // Only while the page is in view (Main.qml hides the others) and
        // the clock shows; the first tick on return brings it up to date.
        running: root.visible && root.showClock
        triggeredOnStart: true
        repeat: true
        onTriggered: root.tick()
    }

    function uptimeText(value) {
        var seconds = Number(value)
        // With the seconds shown the strip counts along with the backend;
        // otherwise it reads as a duration.
        if (showSeconds) return seconds.toFixed(1) + " s"
        if (!seconds || seconds < 0) return "–"
        if (seconds < 60) return "< 1 min"
        if (seconds < 3600) return Math.floor(seconds / 60) + " min"
        if (seconds < 86400) {
            let h = Math.floor(seconds / 3600), m = Math.floor((seconds % 3600) / 60)
            return m === 0 ? h + " h" : h + " h " + m + " min"
        }
        // Past a day the hours stop being the interesting part.
        var d = Math.floor(seconds / 86400), rest = Math.floor((seconds % 86400) / 3600)
        return rest === 0 ? d + " T" : d + " T " + rest + " h"
    }

    // Its own inset: 6 by 16, gap 16, items centred; turned with the strip.
    readonly property int padH: vertical ? 6 : 16
    readonly property int padV: vertical ? 16 : 6

    /*
     * Laid out as a horizontal row and then turned, so a vertical strip keeps
     * every part in the same order and spacing. Horizontal, the item is the
     * tile itself and nothing turns.
     */
    Item {
        id: strip
        anchors.centerIn: parent
        width: root.vertical ? root.height : root.width
        height: root.vertical ? root.width : root.height
        rotation: !root.vertical ? 0 : root.down ? 90 : -90

        /*
         * Centred on the tile rather than filling it. The strip is 32 pixels
         * tall, and a theme may ask for a larger inset than that leaves room for:
         * clean sets 16 top and bottom, which is the whole height. Anchoring to
         * the middle lets the row overflow evenly in both directions, so it
         * still looks centred.
         */
        RowLayout {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            height: implicitHeight
            spacing: 16

            RowLayout {
                // Set to show only problems, the dot comes back for one.
                visible: root.status !== "problems" || root.problem
                Layout.alignment: Qt.AlignVCenter
                spacing: 8
                Rectangle {
                    implicitWidth: 8; implicitHeight: 8; radius: 4
                    color: !root.problem ? (root.theme ? root.theme["ok"] : "#4ade80")
                                         : (root.theme ? root.theme["bad"] : "#f87171")
                }
                Text {
                    visible: root.status === "dot_word"
                    // The state word: 14px, uppercase, wide spacing
                    text: (!root.online ? bridge.tr("widget.heartbeat.status.disconnected")
                           : root.stalled ? bridge.tr("widget.heartbeat.status.stalled")
                           : bridge.tr("widget.heartbeat.status.connected")).toUpperCase()
                    color: root.theme ? root.theme["fg-muted"] : "#888888"
                    font.pixelSize: 14
                    font.letterSpacing: 1.4
                    font.family: root.theme ? root.theme["font-ui"] : "sans-serif"
                }
            }

            Row {
                visible: root.showSequence
                Layout.alignment: Qt.AlignVCenter
                spacing: 0
                Text {
                    // `seq <strong>…</strong>`: the gap is a space in the markup.
                    text: bridge.tr("widget.heartbeat.seq") + " "
                    color: root.theme ? root.theme["fg-muted"] : "#888888"
                    font.pixelSize: 17
                    font.family: root.theme ? root.theme["font-mono"] : "monospace"
                }
                Text {
                    text: root.payload ? root.payload.seq : "–"
                    color: root.theme ? root.theme["fg"] : "#e0e0e0"
                    font.pixelSize: 17
                    font.weight: Font.Medium
                    font.family: root.theme ? root.theme["font-mono"] : "monospace"
                }
            }

            Row {
                visible: root.showUptime
                Layout.alignment: Qt.AlignVCenter
                spacing: 0
                Text {
                    text: bridge.tr("widget.heartbeat.uptime") + " "
                    color: root.theme ? root.theme["fg-muted"] : "#888888"
                    font.pixelSize: 17
                    font.family: root.theme ? root.theme["font-mono"] : "monospace"
                }
                Text {
                    text: root.payload ? root.uptimeText(root.payload.uptime) : "–"
                    color: root.theme ? root.theme["fg"] : "#e0e0e0"
                    font.pixelSize: 17
                    font.weight: Font.Medium
                    font.family: root.theme ? root.theme["font-mono"] : "monospace"
                }
            }

            // Pushes the clock to the right edge; with items, their area does.
            Item {
                visible: root.items.length === 0
                Layout.fillWidth: true
            }

            /*
             * The items, centred in the room between the strip's own parts,
             * kept clear of them. As many as fit, in the order picked; one that
             * does not fit is left out whole rather than cut off, which a
             * vertical strip, at most 720 pixels long, needs most.
             */
            Item {
                id: itemArea
                visible: root.items.length > 0
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                Layout.leftMargin: root.itemClearance
                Layout.rightMargin: root.itemClearance
                Layout.alignment: Qt.AlignVCenter
                implicitHeight: 30

                Repeater {
                    id: itemRepeater
                    model: root.items
                    StripItemSlot {
                        required property string modelData
                        required property int index
                        widgetId: modelData
                        anchors.verticalCenter: parent.verticalCenter
                        x: root.offsetOf(index)
                        /*
                         * Left out by its opacity, not by `visible`: an item
                         * that is not visible measures as empty (a Row counts
                         * only visible children), would then fit, show, and no
                         * longer fit, for ever.
                         */
                        opacity: showing && root.fits(index) ? 1 : 0
                        enabled: opacity > 0
                        maxLength: root.itemLength
                        theme: root.theme
                        vertical: root.vertical
                        // Upright on a vertical strip, like the actions button.
                        glyphRotation: -strip.rotation
                        confirm: root.confirm
                    }
                }
            }

            // The quick action deck, one tap away, next to the clock.
            QuickActionsButton {
                visible: root.showActions
                Layout.alignment: Qt.AlignVCenter
                Layout.rightMargin: root.showClock ? -6 : 0
                theme: root.theme
                confirm: root.confirm
                size: 30
                // Beside a vertical strip rather than below it, and upright.
                vertical: root.vertical
                glyphRotation: -strip.rotation
            }

            Text {
                visible: root.showClock
                Layout.alignment: Qt.AlignVCenter
                text: root.nowText
                color: root.theme ? root.theme["fg"] : "#e0e0e0"
                font.pixelSize: 17
                font.weight: Font.Medium
                font.family: root.theme ? root.theme["font-mono"] : "monospace"
            }
        }
    }
}
