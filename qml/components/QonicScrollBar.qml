import QtQuick
import QtQuick.Controls

ScrollBar {
    id: root
    property var theme: null
    readonly property color accentColor: theme ? theme.accent : "#70e6ca"
    readonly property color secondaryTextColor: theme ? theme.secondaryText : "#b6c3d0"
    readonly property color borderColor: theme ? theme.border : "#4c5b6f"
    readonly property int motionDuration: theme ? theme.feedbackMs : 0
    readonly property int grooveWidth: theme ? theme.scrollBarGrooveWidth : 10
    readonly property int handleWidth: theme ? theme.scrollBarHandleWidth : 6

    policy: ScrollBar.AsNeeded
    // The custom handle replaces Basic's size-dependent opacity state.
    // A full-length handle would look like a second edge on a short menu.
    visible: policy === ScrollBar.AlwaysOn || (policy === ScrollBar.AsNeeded && size < 1)
    implicitWidth: grooveWidth
    implicitHeight: grooveWidth
    hoverEnabled: true

    // Replacing the default background avoids rendering the platform groove
    // beneath the themed handle as a second scrollbar.
    background: Item {
        implicitWidth: root.grooveWidth
        implicitHeight: root.grooveWidth
    }

    contentItem: Rectangle {
        implicitWidth: root.handleWidth
        implicitHeight: root.handleWidth
        radius: Math.min(width, height) / 2
        color: root.pressed ? root.accentColor
              : root.hovered ? root.secondaryTextColor : root.borderColor
        opacity: root.active ? 0.86 : root.hovered ? 0.66 : 0.42
        Behavior on opacity { NumberAnimation { duration: root.motionDuration } }
    }
}
