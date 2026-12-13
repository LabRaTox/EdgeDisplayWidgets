import QtQuick
import ".."
import "../WeatherCodes.js" as Codes

/*
 * The weather in the heartbeat strip (weather.json's `strip_item`): the sign
 * and the temperature now, then today's high and low. Small enough for the
 * strip's length cap, so nothing is cut off; the sign stays upright when the
 * strip stands on its end. Without a reading it stays out of the strip.
 */
Row {
    id: root
    property var theme
    property real glyphRotation: 0
    readonly property var moduleNames: ["weather"]
    property var payload: null
    readonly property bool ok: !!payload && payload.available === true
    /** Without a reading (the module off, or no answer yet) it takes no room. */
    readonly property bool shown: ok
    /** Its pill in the strip: a light grey-blue. */
    readonly property color pillColor: Qt.rgba(0.56, 0.68, 0.82, 0.22)
    spacing: 8

    function receive(module, data) {
        payload = data
    }

    Text {
        anchors.verticalCenter: parent.verticalCenter
        text: root.ok ? Codes.glyph(root.payload.current.weather_code,
                                           root.payload.current.is_day !== false) : "·"
        rotation: root.glyphRotation
        font.pixelSize: 17
    }

    Text {
        anchors.verticalCenter: parent.verticalCenter
        text: root.ok ? Temperatures.format(root.payload.current.temperature) : "·"
        color: root.theme ? root.theme["fg"] : "#e0e0e0"
        font.pixelSize: 17
        font.weight: Font.Medium
        font.family: root.theme ? root.theme["font-mono"] : "monospace"
    }

    Text {
        visible: root.ok && !!root.payload.daily
        anchors.verticalCenter: parent.verticalCenter
        text: visible ? "↑ " + Temperatures.format(root.payload.daily.temperature_max[0])
                        + "  ↓ " + Temperatures.format(root.payload.daily.temperature_min[0]) : ""
        color: root.theme ? root.theme["fg-muted"] : "#888888"
        font.pixelSize: 17
        font.family: root.theme ? root.theme["font-mono"] : "monospace"
    }
}
