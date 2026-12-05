import QtQuick
import "widgets"

/*
 * A small button that opens the quick action deck over the page, for a strip
 * too thin to hold the deck itself (the heartbeat along the top, or stood on
 * its end in a narrow column).
 *
 * The panel is the deck widget itself, so it has the same tiles, folders,
 * pages, status dots and confirmations as a deck placed on a page, and the
 * same editor in the settings window. It is lifted out of the strip into the
 * window while open: a strip is a few dozen pixels wide, and the panel has to
 * lie over the tiles next to it. It sits under the shared confirm dialog
 * (z 100), so a tile that asks first is asked about on top of it.
 *
 * Closing: a tap outside the panel, a run that went through (after its green
 * flash), half a minute without a touch, or the page going out of view. The
 * next opening starts again at the top of the deck.
 */
Item {
    id: root
    property var theme
    /** The window's confirm dialog, passed on to the deck. */
    property var confirm: null
    /** The host strip runs top to bottom: the panel opens beside it, not below. */
    property bool vertical: false
    /** Counter-rotation for a strip that is turned, so the symbol stays upright. */
    property real glyphRotation: 0
    property int size: 36
    property bool open: false

    /** How big a deck cell is in the panel. */
    readonly property int cell: 104
    readonly property int cellGap: 8                 // the deck's own gap
    readonly property int pad: 12
    readonly property int pager: 26                  // the deck's pager strip and its spacing
    readonly property int margin: 12                 // kept free at the window's edge

    implicitWidth: size
    implicitHeight: size

    onVisibleChanged: if (!visible) open = false

    Rectangle {
        anchors.fill: parent
        radius: Ui.pill(height)
        color: root.open || press.pressed ? Ui.pressed : "transparent"
        Glyph {
            anchors.centerIn: parent
            rotation: root.glyphRotation
            name: "bolt"
            tint: root.open ? Ui.accent : Ui.muted
            size: Math.round(root.size * 0.56)
        }
    }
    MouseArea {
        id: press
        // A little more than it shows: the strip around it is thin.
        anchors.fill: parent
        anchors.margins: -6
        onClicked: root.open = !root.open
    }

    /* The window's content, where the confirm dialog lives too. */
    readonly property Item stage: Window.window ? Window.window.contentItem : null

    Item {
        id: overlay
        parent: root.stage
        anchors.fill: parent
        z: 90
        visible: opacity > 0
        opacity: root.open ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 140 } }

        // Anywhere outside the panel closes it. Faint, so the page still reads.
        Rectangle {
            anchors.fill: parent
            color: Qt.rgba(0, 0, 0, 0.35)
            MouseArea { anchors.fill: parent; onClicked: root.open = false }
        }

        Rectangle {
            id: panel
            readonly property int columns: deck.item ? deck.item.columns : 4
            readonly property int rows: deck.item ? deck.item.rows : 3
            width: 2 * root.pad + columns * root.cell + (columns - 1) * root.cellGap
            height: Math.min(overlay.height - 2 * root.margin,
                             2 * root.pad + rows * root.cell + (rows - 1) * root.cellGap + root.pager)
            x: root.spot.x
            y: root.spot.y
            onWidthChanged: root.reposition()
            onHeightChanged: root.reposition()
            radius: Math.max(Ui.corner, 6)
            color: Qt.tint(Ui.bg, Ui.surface)
            border.width: 1
            border.color: Ui.border
            scale: root.open ? 1 : 0.96
            Behavior on scale { NumberAnimation { duration: 140 } }

            // Taps on the panel's own margin stay on the panel.
            MouseArea { anchors.fill: parent }

            Loader {
                id: deck
                anchors.fill: parent
                anchors.margins: root.pad
                // Built on the first opening and kept, so a run still in
                // flight when the panel closes has its tile to report to.
                active: root.used
                sourceComponent: QuickActions {
                    theme: root.theme
                    confirm: root.confirm
                    onRan: function (id, ok) {
                        idle.restart()
                        if (ok) closer.restart()
                    }
                    onPathChanged: idle.restart()
                    onPageChanged: idle.restart()
                }
                onLoaded: {
                    var data = bridge.cached("quick_actions")
                    if (data) item.receive("quick_actions", data)
                }
                Connections {
                    target: bridge
                    enabled: deck.item !== null
                    function onModuleUpdated(module) {
                        if (module === "quick_actions") deck.item.receive(module, bridge.cached(module))
                    }
                }
            }
        }
    }

    // Long enough for the tile's green border to be seen.
    Timer { id: closer; interval: 450; onTriggered: root.open = false }
    Timer { id: idle; interval: 30000; running: root.open; onTriggered: root.open = false }
    property bool used: false
    onOpenChanged: {
        if (open) {
            used = true
            // Each opening starts at the top level, on the first page.
            if (deck.item && (deck.item.path.length > 0 || deck.item.page > 0)) {
                deck.item.path = []
                deck.item.page = 0
                deck.item.rebuild()
            }
            reposition()
            idle.restart()
        } else {
            closer.stop()
        }
    }

    /*
     * Where the panel goes: beside a vertical strip, on the side with more
     * room, or below (else above) a horizontal one, kept clear of the strip's
     * tile, lined up with the button (or the strip's end) and inside the
     * window. Worked out on opening,
     * when the layout has long settled, and again when the deck's size
     * arrives.
     */
    property point spot: Qt.point(0, 0)
    /* The tile the strip is drawn on (the one item that knows its widget's inset). */
    function tile() {
        for (var p = root.parent; p; p = p.parent)
            if (p.widgetPadH !== undefined) return p
        return null
    }
    function reposition() {
        if (!stage || !open) return
        var w = overlay.width, h = overlay.height, pw = panel.width, ph = panel.height
        var b = root.mapToItem(stage, Qt.rect(0, 0, root.width, root.height))
        var t = tile()
        var s = t ? t.mapToItem(stage, Qt.rect(0, 0, t.width, t.height)) : b
        var x, y
        if (vertical) {
            var right = w - (s.x + s.width), left = s.x
            x = right >= left ? s.x + s.width + root.margin : s.x - root.margin - pw
            y = b.y + b.height / 2 - ph / 2
        } else {
            var below = h - (s.y + s.height), above = s.y
            y = below >= above ? s.y + s.height + root.margin : s.y - root.margin - ph
            // Flush with the strip's right end, where the clock and the button are.
            x = s.x + s.width - pw
        }
        x = Math.min(Math.max(root.margin, x), w - root.margin - pw)
        y = Math.min(Math.max(root.margin, y), h - root.margin - ph)
        spot = Qt.point(Math.round(x), Math.round(y))
    }
}
