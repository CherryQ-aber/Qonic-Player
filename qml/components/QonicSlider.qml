import QtQuick
import QtQuick.Controls

Slider {
    id: control
    required property var theme
    property bool edgeTrack: false
    property bool onPaleBar: false
    readonly property bool lightTrack: (onPaleBar || theme.lightPanel) && theme.interfaceStyle.active
    property color fill: theme.accentFill
    readonly property bool outlineFill: Qt.colorEqual(fill, theme.accentFill)
        && (lightTrack ? theme.interfaceStyle.paleButton : theme.interfaceStyle.darkButton)
    readonly property bool engaged: hovered || pressed || visualFocus

    implicitHeight: 24
    hoverEnabled: true

    background: Item {
        x: control.leftPadding
        y: control.topPadding + (control.availableHeight - height) / 2
        width: control.availableWidth
        height: Math.max(14, control.theme.spaceMd)

        Rectangle {
            anchors.verticalCenter: parent.verticalCenter
            width: parent.width
            height: control.edgeTrack ? (control.engaged ? 2.5 : 1.4) : control.hovered || control.pressed ? 5 : 3
            radius: height / 2
            color: control.edgeTrack ? control.theme.interfaceStyle.seekTrack
                   : control.enabled && control.lightTrack ? control.theme.interfaceStyle.lightPalette.border
                   : control.enabled && control.theme.glass ? "#50ffffff" : control.enabled ? control.theme.border : control.theme.disabledSurface
        }

        // Separate a very light or dark custom fill from glass of similar brightness.
        Rectangle {
            visible: control.outlineFill && control.enabled && width > 0
            anchors.centerIn: played
            width: played.width
            height: played.height + 1.5
            radius: height / 2
            color: control.lightTrack ? "#66313840" : "#9cffffff"
        }
        Rectangle {
            id: played
            anchors.verticalCenter: parent.verticalCenter
            width: Math.max(0, parent.width * control.visualPosition)
            height: control.edgeTrack ? (control.engaged ? 3.5 : 2.6) : control.hovered || control.pressed ? 5 : 3
            radius: height / 2
            color: control.enabled ? control.fill : control.theme.disabledText
        }
    }

    handle: Rectangle {
        opacity: !control.edgeTrack || control.engaged ? 1 : 0
        x: control.leftPadding + control.visualPosition * (control.availableWidth - width)
        y: control.topPadding + (control.availableHeight - height) / 2
        implicitWidth: control.pressed || control.hovered ? 14 : 9
        implicitHeight: implicitWidth
        radius: width / 2
        color: !control.enabled ? control.theme.disabledText
               : control.lightTrack ? control.theme.interfaceStyle.lightPalette.primaryText : control.theme.primaryText
        border.width: control.visualFocus ? 2 : 1
        border.color: control.visualFocus ? control.theme.accent : control.theme.surface

        Behavior on implicitWidth {
            NumberAnimation { duration: control.theme.feedbackMs }
        }
    }
}
