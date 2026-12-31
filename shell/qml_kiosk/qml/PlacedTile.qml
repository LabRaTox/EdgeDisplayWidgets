import QtQuick

/*
 * One placed widget: the tile with its view loaded into it.
 *
 * Shared by the tiles of a page and a pinned strip, which is the same tile drawn
 * once outside the pages. Where it sits is up to whoever places it.
 */
Tile {
    id: tile
    /** The placement: id, variant, options (and where it sits, for the page). */
    required property var modelData
    /** The window's confirm dialog, handed to a widget that asks for one. */
    property var confirm: null
    readonly property bool compact: modelData.variant === "compact"

    // A space with no widget is a gap the layout
    // designer left on purpose: nothing is drawn.
    visible: modelData.id !== ""

    /*
     * A widget may ask for its own inset. Which of the two applies is the
     * tile's decision, because it depends on the tile's size (see Tile.insetV).
     */
    function takeInset() {
        var item = loader.item;
        if (item && item.hasOwnProperty("padH"))
            widgetPadH = item.padH;
        if (item && item.hasOwnProperty("padV"))
            widgetPadV = item.padV;
    }

    Loader {
        id: loader
        anchors.fill: parent

        /*
       * Each widget is handed only the modules it
       * asked for, and decides itself what to do
       * with each. Routing everything through one
       * shared object instead made every widget
       * recompute on every foreign frame, so tiles
       * updated five times a second for data that
       * arrives once.
       */
        Connections {
            target: bridge
            enabled: loader.item !== null && typeof loader.item.receive === "function"
            function onModuleUpdated(module) {
                // `|| []`: a store widget without the list
                // would otherwise throw on every frame.
                if ((loader.item.moduleNames || []).indexOf(module) >= 0)
                    loader.item.receive(module, bridge.cached(module));
            }
        }

        /*
         * The file is found by name, not by a
         * table: `disk_usage` is `DiskUsage.qml`
         * (see Bridge.viewUrl). A new widget
         * therefore needs no entry here.
         */
        source: bridge.viewUrl(tile.modelData.id)

        /*
         * No file for this id: a widget that
         * still has to be written, or one that is
         * no longer installed. A tile without an
         * id never gets here; it is an empty
         * space from the layout designer and the
         * tile is hidden.
         */
        Heading {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            visible: loader.source == ""
            theme: tile.theme
            label: bridge.tr("kiosk.no_widget").replace("{id}", tile.modelData.id)
        }

        onLoaded: {
            if (item.hasOwnProperty("theme"))
                item.theme = Qt.binding(function () {
                    return tile.theme;
                });
            // Bound, not assigned: the heartbeat
            // strip has to follow the connection.
            if (item.hasOwnProperty("online"))
                item.online = Qt.binding(function () {
                    return bridge.online;
                });
            if (item.hasOwnProperty("compact"))
                item.compact = tile.compact;
            if (item.hasOwnProperty("confirm"))
                item.confirm = tile.confirm;
            if (item.hasOwnProperty("options"))
                item.options = tile.modelData.options;
            tile.takeInset();
            // The heartbeat strip swaps the two once it knows that it stands
            // upright, which it only does after the layout. Later rather than
            // bound: its shape follows from the inset in turn.
            if (item.hasOwnProperty("padH"))
                item.padHChanged.connect(function () { Qt.callLater(tile.takeInset); });
            if (item.hasOwnProperty("padV"))
                item.padVChanged.connect(function () { Qt.callLater(tile.takeInset); });
            // Whatever arrived before this tile existed.
            if (typeof item.receive === "function") {
                var names = item.moduleNames || [];
                for (var i = 0; i < names.length; i++) {
                    var m = names[i];
                    var cached = bridge.cached(m);
                    if (cached)
                        item.receive(m, cached);
                }
            }
        }
    }
}
