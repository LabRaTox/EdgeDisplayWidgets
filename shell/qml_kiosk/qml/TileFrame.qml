import QtQuick
import QtQuick.Shapes

/*
 * The frame a theme asks for with `--frame-side` and `--frame-colors`: a rail
 * down the left and a bar along the top, joined in a sweeping corner, both
 * broken into coloured pieces. `flipped` puts the bar at the bottom.
 *
 * A tile too thin for that, such as the heartbeat strip, gets a round cap at
 * each end instead.
 *
 * `leftRoom` and the other three say how much room the frame takes, for
 * the tile to keep its content out of it. Nothing in here moves.
 */
Item {
    id: frame
    /** What the theme asks for (see theme.effects). */
    property real side: 0
    property real bar: 0
    property var colours: []
    /** One more for a small piece here and there, or "" for none. */
    property string accent: ""
    /** Whether small numbers stand in the larger pieces, and in what colour. */
    property bool numbers: false
    property color ink: "black"
    /** What lies behind the content. */
    property color ground: "transparent"
    /** Which colour comes first, so neighbouring tiles differ. */
    property int variety: 0
    property bool flipped: false

    readonly property bool strip: Math.min(width, height) < 90
    readonly property bool upright: strip && height > width
    // A small tile gets a thinner frame rather than less content.
    readonly property real scaled: Math.min(1, width / 420, height / 220)
    readonly property real rail: Math.round(Math.max(10, side * Math.max(0.5, scaled)))
    readonly property real beam: Math.round(Math.max(6, bar * Math.max(0.6, scaled)))
    readonly property real cap: Math.round(Math.min(width, height) / 2)
    readonly property real gap: 4

    readonly property real leftRoom: strip ? (upright ? 0 : cap + gap) : rail + gap
    readonly property real rightRoom: strip && !upright ? cap + gap : 0
    readonly property real topRoom: strip ? (upright ? cap + gap : 0) : (flipped ? 0 : beam + gap)
    readonly property real bottomRoom: strip ? (upright ? cap + gap : 0) : (flipped ? beam + gap : 0)

    function colour(step) {
        var n = colours.length
        return n > 0 ? colours[(variety + step) % n] : "transparent"
    }

    /** A small piece: every other tile has the accent on its bar, the rest on the rail. */
    function small(step, onBar) {
        return accent !== "" && (variety % 2 === 0) === onBar ? accent : colour(step)
    }

    // -- a thin strip: a cap at each end ---------------------------------------
    Rectangle {
        visible: frame.strip
        anchors.fill: parent
        anchors.leftMargin: frame.leftRoom; anchors.rightMargin: frame.rightRoom
        anchors.topMargin: frame.topRoom; anchors.bottomMargin: frame.bottomRoom
        color: frame.ground
    }
    Repeater {
        model: frame.strip ? 2 : 0
        // Half of a pill: Qt rounds a corner by half the shorter side at most.
        Item {
            required property int index
            readonly property bool far: index === 1
            clip: true
            width: frame.upright ? frame.width : frame.cap
            height: frame.upright ? frame.cap : frame.height
            x: far && !frame.upright ? frame.width - width : 0
            y: far && frame.upright ? frame.height - height : 0
            Rectangle {
                width: 2 * frame.cap; height: 2 * frame.cap; radius: frame.cap
                x: parent.far && !frame.upright ? -frame.cap : 0
                y: parent.far && frame.upright ? -frame.cap : 0
                color: frame.colour(parent.index)
                antialiasing: true
            }
        }
    }

    // -- the usual tile ----------------------------------------------------------
    Item {
        id: sweep
        anchors.fill: parent
        visible: !frame.strip
        // Drawn with the bar at the top; flipped it is the same thing mirrored.
        transform: Scale { origin.y: sweep.height / 2; yScale: frame.flipped ? -1 : 1 }

        readonly property real outer: Math.min(frame.rail + frame.beam, height / 2, width / 2)
        readonly property real inner: frame.rail * 0.7
        /** Where the corner piece ends, along the bar and down the rail. */
        readonly property real across: Math.round(width * [0.52, 0.38, 0.6][frame.variety % 3])
        readonly property real down: Math.round(height * [0.46, 0.58, 0.38][frame.variety % 3])

        Rectangle {
            x: frame.rail; y: frame.beam
            width: parent.width - x; height: parent.height - y
            color: frame.ground
        }
        Shape {
            anchors.fill: parent
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                strokeWidth: -1
                fillColor: frame.colour(0)
                startX: sweep.outer; startY: 0
                PathLine { x: sweep.across; y: 0 }
                PathLine { x: sweep.across; y: frame.beam }
                PathLine { x: frame.rail + sweep.inner; y: frame.beam }
                PathArc {
                    x: frame.rail; y: frame.beam + sweep.inner
                    radiusX: sweep.inner; radiusY: sweep.inner
                    direction: PathArc.Counterclockwise
                }
                PathLine { x: frame.rail; y: sweep.down }
                PathLine { x: 0; y: sweep.down }
                PathLine { x: 0; y: sweep.outer }
                PathArc { x: sweep.outer; y: 0; radiusX: sweep.outer; radiusY: sweep.outer }
            }
        }

        // The bar goes on: a short piece, a long one, and the round end.
        Rectangle {
            id: shortPiece
            x: sweep.across + frame.gap
            width: Math.round(sweep.width * 0.09); height: frame.beam
            color: frame.small(1, true)
        }
        Rectangle {
            id: longPiece
            x: shortPiece.x + shortPiece.width + frame.gap
            width: Math.max(0, sweep.width - x - endPiece.width - frame.gap); height: frame.beam
            color: frame.colour(2)
        }
        Rectangle {
            id: endPiece
            x: sweep.width - width
            width: Math.round(frame.beam * 1.6); height: frame.beam
            color: frame.colour(0)
            topRightRadius: height / 2; bottomRightRadius: height / 2
            antialiasing: true
        }

        // The rail goes on as well.
        Rectangle {
            id: railShort
            y: sweep.down + frame.gap
            width: frame.rail; height: Math.round(sweep.height * 0.12)
            color: frame.small(3, false)
        }
        Rectangle {
            y: railShort.y + railShort.height + frame.gap
            width: frame.rail; height: Math.max(0, sweep.height - y)
            color: frame.colour(2)
        }
    }

    // -- numbers in the free pieces ----------------------------------------------
    // Decoration only: made up, but the same ones for a tile every time.
    component Digits: Text {
        id: digits
        /** The end of the piece it stands in, counted from the bar's side. */
        required property real pieceEnd
        required property int which
        property bool onBar: false
        readonly property int number: (frame.variety * 1373 + which * 2791 + 407) % 9900 + 100
        text: number
        color: frame.ink
        font.family: Ui.font
        font.weight: Font.DemiBold
        font.pixelSize: onBar ? Math.min(15, frame.beam - 3) : Math.min(14, Math.round(frame.rail * 0.46))
        // Set by the height of a digit: fonts leave uneven room above and below.
        FontMetrics { id: metrics; font: digits.font }
        readonly property real digit: metrics.tightBoundingRect("0").height
        height: digit
        verticalAlignment: Text.AlignVCenter
        x: onBar ? pieceEnd - width - 6 : frame.rail - width - 3
        readonly property real from: onBar ? (frame.beam - digit) / 2 : pieceEnd - digit - 5
        y: frame.flipped ? frame.height - from - digit : from
    }
    Loader {
        active: frame.numbers && !frame.strip && frame.rail >= 24
        sourceComponent: Item {
            Digits { which: 1; pieceEnd: sweep.down }
            Digits { which: 2; pieceEnd: railShort.y + railShort.height; visible: railShort.height >= 24 }
            Digits { which: 3; pieceEnd: sweep.height }
            Digits { which: 4; onBar: true; pieceEnd: sweep.across }
            Digits { which: 5; onBar: true; pieceEnd: longPiece.x + longPiece.width; visible: longPiece.width >= 80 }
        }
    }
}
