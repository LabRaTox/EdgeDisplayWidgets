import QtQuick
import QtQuick.Layouts
import EdgeDash

/*
 * A tally counter. A tap on the number counts up, the reset button asks
 * first. Compact: the number only, without the line underneath.
 *
 * Template for an Edge Dash store widget, see SKILL.md.
 */
Item {
    id: root
    // Set by the window. Declare only what you use.
    property var theme
    readonly property var moduleNames: ["my-widget"]
    property var options: ({})
    property bool compact: false
    property var confirm: null

    property var payload: null

    function receive(module, data) { payload = data }

    function tr(key) { return bridge.tr("widget.my-widget." + key) }

    function send(action) {
        var xhr = new XMLHttpRequest()
        xhr.open("POST", bridge.api + "/api/modules/my-widget/command/" + action)
        xhr.setRequestHeader("Content-Type", "application/json")
        xhr.send(JSON.stringify({}))
    }

    function reset() {
        if (confirm)
            confirm.ask(tr("reset_confirm"), tr("reset"), true, function (ok) { if (ok) send("reset") })
        else
            send("reset")
    }

    // A colour from the layout, or "" when it is unset or not a colour.
    // An invalid value in a `color` property crashes Qt.
    readonly property string ownColour: {
        var c = options ? options.color : ""
        return typeof c === "string" && /^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/.test(c) ? c : ""
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        Heading {
            theme: root.theme
            label: (root.options && root.options.label) || root.tr("title")
            Layout.fillWidth: true
            Layout.bottomMargin: Style.headingBottom
        }

        Card {
            Layout.fillWidth: true
            Layout.fillHeight: true
            interactive: root.payload !== null
            onTapped: root.send("add")

            Text {
                anchors.centerIn: parent
                text: root.payload ? root.payload.count : "–"
                color: root.ownColour !== "" ? root.ownColour : Ui.accent
                font.pixelSize: bridge.metrics.metric_size
                font.family: Ui.color("font-mono", "monospace")
            }
        }

        RowLayout {
            visible: !root.compact
            Layout.fillWidth: true
            Layout.topMargin: 8
            spacing: 12

            Text {
                Layout.fillWidth: true
                text: root.payload ? root.tr("step").replace("{step}", root.payload.step) : ""
                color: Ui.muted
                elide: Text.ElideRight
                font.pixelSize: Style.subSize
                font.family: Ui.font
            }
            ActionButton {
                label: root.tr("reset")
                icon: "restore"
                onTapped: root.reset()
            }
        }
    }
}
