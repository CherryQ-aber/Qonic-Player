import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Switch {
    id: control
    required property var theme
    Layout.fillWidth: true
    Accessible.name: text
    implicitHeight: 37
    padding: 0
    indicator: Rectangle {
        anchors.verticalCenter: parent.verticalCenter
        anchors.right: parent.right
        width: 40
        height: 23
        radius: height/2
        color: control.checked ? control.theme.accentFill : control.theme.border
        border.width: control.visualFocus ? 2 : control.checked && control.theme.interfaceStyle.darkButton ? 1 : 0
        border.color: control.theme.primaryText
        Rectangle {
            width: 17
            height: 17
            radius: 9
            y: 3
            x: control.checked ? 20 : 3
            color: control.checked ? control.theme.accentInk : control.theme.primaryText
            Behavior on x { NumberAnimation { duration: control.theme.feedbackMs } }
        }
    }
    contentItem: Label {
        text: control.text
        color: control.theme.primaryText
        font.pixelSize: 14
        verticalAlignment: Text.AlignVCenter
    }
}
