import QtQuick

Item {
    id: control
    required property var theme
    required property var libraryViewModel
    property string text: ""
    property bool emphasized: false
    readonly property bool hovered: pointer.containsMouse
    signal clicked()

    implicitWidth: 104
    implicitHeight: 40
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: text
    Accessible.onPressAction: clicked()

    Rectangle {
        anchors.fill: parent
        radius: control.theme.controlRadius
        color: control.theme.glass ? control.theme.interaction(control.hovered, pointer.pressed, control.emphasized, false, false)
            : pointer.pressed ? control.theme.pressed : control.emphasized
            ? control.theme.selected : pointer.containsMouse ? control.theme.hover : control.theme.input
        border.width: control.activeFocus ? 1 : 0
        border.color: control.theme.accent
        Behavior on color { ColorAnimation { duration: control.theme.feedbackMs } }
    }

    Text {
        anchors.fill: parent
        leftPadding: 10
        rightPadding: 10
        text: control.text
        color: control.enabled
               ? (control.emphasized ? control.theme.accent : control.theme.primaryText)
               : "#75808c"
        font.pixelSize: 13
        font.weight: Font.Medium
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }

    MouseArea {
        id: pointer
        anchors.fill: parent
        enabled: control.enabled
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: {
            control.forceActiveFocus()
            control.clicked()
        }
    }

    Keys.onReturnPressed: clicked()
    Keys.onEnterPressed: clicked()
    Keys.onSpacePressed: clicked()
}
