import QtQuick
import QtQuick.Controls

MenuSeparator {
    id: control
    required property var theme
    implicitHeight: visible ? theme.spaceSm + 1 : 0

    padding: 0
    contentItem: Item {
        Rectangle {
            anchors.verticalCenter: parent.verticalCenter
            x: control.theme.spaceSm
            width: Math.max(0, parent.width - x * 2)
            height: 1
            color: control.theme.hairline
        }
    }
}
