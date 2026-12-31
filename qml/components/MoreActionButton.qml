import QtQuick
import QtQuick.Controls

ToolButton {
    id: root
    required property var theme

    Accessible.name: "更多操作"
    implicitWidth: theme.libraryTrackMoreSize
    implicitHeight: theme.libraryTrackMoreSize
    hoverEnabled: true

    contentItem: Item {
        Glyph {
            anchors.centerIn: parent
            kind: "more"
            ink: root.hovered ? root.theme.accent : root.theme.secondaryText
        }
    }

    background: Rectangle {
        radius: root.theme.controlRadius
        color: root.pressed ? root.theme.pressed
              : root.hovered ? root.theme.hover : "transparent"
        border.width: root.visualFocus ? 1 : 0
        border.color: root.theme.accent
    }
}
