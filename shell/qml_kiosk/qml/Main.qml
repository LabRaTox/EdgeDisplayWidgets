import QtQuick
import QtQuick.Controls

/*
 * The dashboard window.
 *
 * A page is laid out from the same `grid.columns` / `grid.rows` the settings
 * window writes, and a widget sits at its `col`/`row` with its
 * `colspan`/`rowspan`. The tiles are placed by hand rather than by a
 * GridLayout, because GridLayout shares space by the items' own sizes and
 * knows neither `fr` ratios nor fixed column widths. The pixel offsets come
 * from grid.py through `bridge.trackSpans`.
 */
ApplicationWindow {
    id: win
    // main.py shows the window once it is on its screen (place(),
    // wait_windowed() or --windowed). Shown here, during engine.load(), it
    // would be mapped on the default output first, and GNOME's Mutter does
    // not move a window that is already mapped to the screen set afterwards.
    visible: false
    width: 2560
    height: 720
    color: theme ? theme["bg"] : "#0a0a0a"
    title: "Edge Dashboard"
    /*
     * Burn-in protection, part one: everything that stays put on the panel
     * moves together by a pixel every few minutes (see display.py). One
     * transform shared by the wallpaper, the pages, the scanlines and the page
     * dots. A jump of one pixel is not seen, so it is not animated: an
     * animation would keep the window redrawing for nothing.
     */
    Translate {
        id: shift
        x: bridge.shift[0]
        y: bridge.shift[1]
    }

    /*
     * Part two: the night window. The panel does not answer DDC/CI, so the
     * backlight stays as it is and black goes on top. At 0 % the pages are not
     * drawn at all, which also stops every widget's timers.
     */
    readonly property var night: bridge.display.night
    property bool woken: false
    readonly property bool dark: bridge.night && !woken
    readonly property bool blackout: dark && night.brightness === 0

    onDarkChanged: if (!bridge.night) woken = false

    Timer {
        id: wakeTimer
        interval: Math.max(1, win.night.wake_minutes) * 60000
        onTriggered: win.woken = false
    }

    // Behind everything, so it has to come first.
    Wallpaper {
        anchors.fill: parent
        transform: shift
        visible: !win.blackout
        sources: bridge.wallpapers
        // While the pages are rebuilt there is no view, and falling back to 0
        // would fade to the first page's picture and back on every save.
        page: deck.item ? deck.item.currentIndex : deck.wanted
    }

    // A theme's film, in the same place. It stands still in the night window.
    Loader {
        id: film
        anchors.fill: parent
        transform: shift
        visible: !win.blackout
        function reload() {
            if (bridge.video === "") source = ""
            else setSource("BackgroundVideo.qml", { source: bridge.video })
        }
        property string shown: bridge.video
        onShownChanged: reload()
        Component.onCompleted: reload()
        Binding {
            target: film.item
            when: film.item !== null
            property: "playing"
            value: win.visible && !win.dark
        }
    }

    /*
     * No decoration: this is a display, not a window anyone moves around.
     *
     * Qt.Tool is what keeps it out of the task list and Alt+Tab, but only on
     * X11, where it becomes _NET_WM_WINDOW_TYPE_UTILITY. Wayland has no window
     * types, so there the same job needs a compositor rule, which is what
     * scripts/window-rule.sh writes.
     */
    flags: Qt.Tool | Qt.FramelessWindowHint

    readonly property var theme: bridge.theme
    /*
     * `--gap` is a theme variable, not a constant: the default is 8 pixels and
     * the clean theme raises it to 12. Reading it here keeps the page margin
     * and the space between tiles right for every theme.
     */
    readonly property int gap: theme && theme["gap"] ? parseInt(theme["gap"]) : Style.pageGap

    /*
     * A pinned strip: one tile that stays put while the pages swipe, along
     * the edge it ran along on its own page (see grid.split_pin). The pages
     * share what it leaves, and its own page is drawn as designed. Without
     * one, every binding below comes out as it was before strips could pin.
     */
    readonly property var pin: bridge.pin
    readonly property bool pinned: !!pin
    readonly property string pinEdge: pinned ? pin.edge : ""
    readonly property bool pinAcross: pinEdge === "left" || pinEdge === "right"
    /** Its width (left, right) or height (top, bottom), as on its own page. */
    readonly property real pinSize: pinned
        ? bridge.pinThickness(pinAcross ? width - 2 * gap : height - 2 * gap, gap) : 0
    /**
     * From the window's edge to the pages on the strip's side: the margin,
     * the strip, and the gap after it. The pages start right there, with no
     * inset of their own on that side, so one sliding past is cut off a gap
     * away from the strip rather than flush against it.
     */
    readonly property real pinRoom: pinned ? gap + pinSize + gap : 0

    /*
     * The pages are rebuilt from scratch whenever the layout changes, rather
     * than left to follow the model.
     *
     * A Repeater inside a SwipeView lays the pages out correctly once, but it
     * does not survive a model reset: after the settings window saves, the
     * new page items are no longer positioned by the view and every page ends
     * up stacked on top of the first one. Recreating the view sidesteps that,
     * and costs nothing worth counting, because it only happens on a save.
     */
    Loader {
        id: deck
        anchors.fill: parent
        anchors.leftMargin: win.pinEdge === "left" ? win.pinRoom : 0
        anchors.rightMargin: win.pinEdge === "right" ? win.pinRoom : 0
        anchors.topMargin: win.pinEdge === "top" ? win.pinRoom : 0
        anchors.bottomMargin: win.pinEdge === "bottom" ? win.pinRoom : 0
        // A page sliding in or out goes under nothing: it stops at the strip.
        clip: win.pinned
        transform: shift
        visible: !win.blackout
        sourceComponent: pagesComponent
        /** The page to open: the last one before a restart, or before a rebuild. */
        property int wanted: bridge.startPage
        onLoaded: item.currentIndex = Math.max(0, Math.min(wanted, item.count - 1))
    }

    Connections {
        target: bridge
        function onPagesChanged() {
            deck.wanted = deck.item ? deck.item.currentIndex : 0;
            deck.sourceComponent = null;
            deck.sourceComponent = pagesComponent;
            // Rebuilt with the pages, so a changed option or widget arrives.
            pinTile.sourceComponent = null;
            pinTile.sourceComponent = pinComponent;
        }
        /*
         * A shortcut, the page menu or the API asked for a page. Someone
         * wants to look, so a dark night window wakes as it does on a tap.
         */
        function onPageRequested(index) {
            if (win.dark) {
                win.woken = true;
                wakeTimer.restart();
            }
            if (deck.item)
                deck.item.currentIndex = index;
            else
                deck.wanted = index;
        }
    }

    Loader {
        id: pinTile
        active: win.pinned
        x: win.pinEdge === "right" ? win.width - win.gap - win.pinSize : win.gap
        y: win.pinEdge === "bottom" ? win.height - win.gap - win.pinSize : win.gap
        width: win.pinAcross ? win.pinSize : win.width - 2 * win.gap
        height: win.pinAcross ? win.height - 2 * win.gap : win.pinSize
        // It stays put the longest of all, so it moves with the rest.
        transform: shift
        visible: !win.blackout
        sourceComponent: pinComponent
    }

    Component {
        id: pinComponent
        PlacedTile {
            modelData: win.pin ? win.pin.widget : ({ "id": "" })
            theme: win.theme
            confirm: ask
        }
    }

    Component {
        id: pagesComponent

        SwipeView {
            id: swipe
            anchors.fill: parent
            // The bridge keeps the page in view for next/previous and for
            // widgets that show it, such as the page menu.
            onCurrentIndexChanged: bridge.notePage(currentIndex)

            Repeater {
                model: bridge.pages

                Item {
                    id: pageItem
                    required property var modelData
                    required property int index
                    readonly property var page: modelData

                    /*
                     * Only pages in view are drawn. A SwipeView keeps every
                     * page visible, so each frame processed all of them and
                     * a timer on a page nobody looked at still redrew the
                     * window. Measured from the scroll position rather than
                     * the current index, so both pages stay drawn while one
                     * slides in, however the move was started. Widgets see
                     * it in their own `visible` and can stop their timers.
                     */
                    visible: Math.abs(x - swipe.contentItem.contentX) < swipe.width

                    Item {
                        id: cells
                        anchors.fill: parent
                        /*
                         * The inset sits on each page rather than on the view,
                         * so two pages keep their distance while one is being
                         * dragged in. On the view the pages would touch during
                         * a swipe and the incoming tiles look glued to the
                         * outgoing ones.
                         */
                        anchors.margins: win.gap
                        anchors.leftMargin: win.pinEdge === "left" ? 0 : win.gap
                        anchors.rightMargin: win.pinEdge === "right" ? 0 : win.gap
                        anchors.topMargin: win.pinEdge === "top" ? 0 : win.gap
                        anchors.bottomMargin: win.pinEdge === "bottom" ? 0 : win.gap

                        /*
                         * [start, size] per track. Fixed tracks keep their
                         * pixels, the rest share what is left by their `fr`:
                         * `32px 1fr 2fr` is one 32 pixel track and two that
                         * split the remainder one to two.
                         */
                        readonly property var columnSpans: bridge.trackSpans(pageItem.index, "columns", width, win.gap)
                        readonly property var rowSpans: bridge.trackSpans(pageItem.index, "rows", height, win.gap)

                        /*
                         * The extent of `count` tracks from `first` (1-based,
                         * as in the config). A position past the last track
                         * is pulled back onto it, so a tile placed outside the
                         * grid still shows up instead of vanishing off-page.
                         */
                        function extent(list, first, count) {
                            if (!list || list.length === 0)
                                return [0, 0];
                            var a = Math.max(0, Math.min(first - 1, list.length - 1));
                            var b = Math.max(a, Math.min(a + Math.max(1, count) - 1, list.length - 1));
                            return [list[a][0], list[b][0] + list[b][1] - list[a][0]];
                        }

                        Repeater {
                            model: pageItem.page.widgets

                            PlacedTile {
                                required property int index
                                variety: index
                                // Tiles in the lower half have the bar of a frame at the bottom.
                                flipped: y > cells.height * 0.4
                                readonly property var across: cells.extent(cells.columnSpans, modelData.col, modelData.colspan)
                                readonly property var down: cells.extent(cells.rowSpans, modelData.row, modelData.rowspan)
                                theme: win.theme
                                confirm: ask
                                x: across[0]
                                y: down[0]
                                width: across[1]
                                height: down[1]
                            }
                        }
                    }
                }
            }
        }
    }

    /* One confirm dialog for the whole window, handed to any widget that
       declares a `confirm` property. */
    Confirm {
        id: ask
        anchors.fill: parent
        theme: win.theme
        z: 100
    }

    /*
     * The scanline overlay four of the themes lay over the whole page with
     * `body::after`. One thin line every three pixels, drawn once: they never
     * move, so the scene graph batches them into a single node and they cost
     * nothing per frame.
     *
     * The stylesheets blend them with `screen`, which on these dark grounds
     * is close enough to painting them normally at the same alpha.
     */
    Repeater {
        model: bridge.effects.scanline_color !== "" && bridge.effects.scanline_period >= 1
               ? Math.ceil(win.height / bridge.effects.scanline_period) : 0
        Rectangle {
            required property int index
            z: 200
            x: 0
            y: index * bridge.effects.scanline_period
            transform: shift
            width: win.width
            height: bridge.effects.scanline_thickness
            color: bridge.effects.scanline_color
        }
    }

    PageIndicator {
        // `swipe` lives inside the component now, so the dots read the view
        // through the loader and fall back to nothing while it is rebuilding.
        count: deck.item ? deck.item.count : 0
        currentIndex: deck.item ? deck.item.currentIndex : 0
        // Under the pages, which a pinned strip may have moved off the window's middle.
        anchors.horizontalCenter: deck.horizontalCenter
        anchors.bottom: deck.bottom
        anchors.bottomMargin: 4
        transform: shift
        visible: !win.blackout
    }

    /*
     * The night window's black. It takes the first tap for itself, so waking
     * the display does not also press whatever button was under the finger.
     */
    Rectangle {
        anchors.fill: parent
        z: 300
        color: "black"
        visible: win.dark
        opacity: 1 - Math.max(0, Math.min(100, win.night.brightness)) / 100

        MouseArea {
            anchors.fill: parent
            onPressed: {
                win.woken = true;
                wakeTimer.restart();
            }
        }
    }
}
