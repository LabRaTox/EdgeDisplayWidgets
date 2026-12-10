import QtQuick

/*
 * One item in the heartbeat strip: the small view a widget offers through its
 * manifest's `strip_item`, loaded by id and fed its modules' data the same way
 * a tile is (see PlacedTile.qml).
 *
 * The item lays itself out along the strip and gives its natural length as
 * implicitWidth. The strip grants it at most `maxLength`; an item longer than
 * that is cut off at the end, so it should keep within it, or elide a text to
 * the width it gets. It is turned with the strip, and `glyphRotation` is what
 * keeps an icon upright on a vertical one.
 */
Item {
    id: slot
    required property string widgetId
    property var theme
    property bool vertical: false
    property real glyphRotation: 0
    property var confirm: null
    property int maxLength: 280

    implicitWidth: loader.item ? Math.min(loader.item.implicitWidth, maxLength) : 0
    implicitHeight: loader.item ? loader.item.implicitHeight : 0
    // A widget without an item, or one no longer installed, takes no room.
    visible: loader.item !== null
    clip: true

    Loader {
        id: loader
        anchors.fill: parent
        source: bridge.stripItemUrl(slot.widgetId)

        // Each item is handed only the modules it asks for, as a tile is.
        Connections {
            target: bridge
            enabled: loader.item !== null && typeof loader.item.receive === "function"
            function onModuleUpdated(module) {
                if ((loader.item.moduleNames || []).indexOf(module) >= 0)
                    loader.item.receive(module, bridge.cached(module))
            }
        }

        onLoaded: {
            if (item.hasOwnProperty("theme"))
                item.theme = Qt.binding(function () { return slot.theme })
            if (item.hasOwnProperty("vertical"))
                item.vertical = Qt.binding(function () { return slot.vertical })
            if (item.hasOwnProperty("glyphRotation"))
                item.glyphRotation = Qt.binding(function () { return slot.glyphRotation })
            if (item.hasOwnProperty("online"))
                item.online = Qt.binding(function () { return bridge.online })
            if (item.hasOwnProperty("confirm"))
                item.confirm = slot.confirm
            // Whatever arrived before this item existed.
            if (typeof item.receive === "function") {
                var names = item.moduleNames || []
                for (var i = 0; i < names.length; i++) {
                    var cached = bridge.cached(names[i])
                    if (cached)
                        item.receive(names[i], cached)
                }
            }
        }
    }
}
