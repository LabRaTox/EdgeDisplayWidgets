import QtQuick

/*
 * A button with a word on it. `filled` is for the one main action of a view,
 * in `fill`; the plain kind is for everything beside it, in `tint`.
 */
Rectangle {
    id: button
    property string label
    property string icon
    property bool filled: false
    property color fill: Ui.accent
    property color tint: filled ? Ui.onAccent : Ui.accent
    // A filled theme gives every button a colour. One a view chose, such as
    // the red of a delete button, stays, as the colour of the button.
    readonly property bool painted: Ui.solid && !filled
    readonly property color paint: Qt.colorEqual(tint, Ui.accent) ? Ui.fill(label + icon) : tint
    readonly property color ink: painted ? Ui.ink : tint
    signal tapped

    implicitWidth: content.implicitWidth + 40
    implicitHeight: Ui.touch
    radius: Ui.pill(height)
    color: painted ? (press.pressed ? Qt.darker(paint, 1.2) : paint)
         : filled ? (press.pressed ? Qt.darker(fill, 1.2) : fill) : (press.pressed ? Ui.pressed : "transparent")
    opacity: enabled ? 1 : 0.4

    Row {
        id: content
        anchors.centerIn: parent
        spacing: 8
        Glyph {
            visible: button.icon !== ""
            anchors.verticalCenter: parent.verticalCenter
            name: button.icon
            tint: button.ink
        }
        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: button.label
            color: button.ink
            font.pixelSize: 15
            font.weight: Font.DemiBold
            font.family: Ui.font
        }
    }

    MouseArea {
        id: press
        anchors.fill: parent
        onClicked: button.tapped()
    }
}
