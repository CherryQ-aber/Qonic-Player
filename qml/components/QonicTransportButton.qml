import QtQuick
import QtQuick.Controls

Button {
    id: control
    required property var theme
    required property string iconKind
    readonly property var inkPalette: theme.interfaceStyle.dockInk
    property bool selected: false
    property bool prominent: false
    readonly property color prominentFill: hovered ? theme.interfaceStyle.playHover : theme.interfaceStyle.playLight
    readonly property color prominentInk: theme.interfaceStyle.playInk
    property string badgeText: ""

    implicitWidth: prominent ? 44 : 40
    implicitHeight: prominent ? 44 : 40
    leftPadding: 0
    rightPadding: 0
    topPadding: 0
    bottomPadding: 0
    hoverEnabled: true

    scale: pressed && enabled ? 0.94 : 1
    Behavior on scale { NumberAnimation { duration: control.theme.feedbackMs } }
    contentItem: Item {
        objectName: "qonicTransportIconContainer"
        Glyph {
            objectName: "transportGlyph"
            anchors.centerIn: parent
            width: control.prominent ? 23 : 20
            height: width
            kind: control.iconKind
            ink: !control.enabled ? control.inkPalette.disabledText
                : control.prominent ? control.prominentInk
                : control.selected || control.hovered ? control.inkPalette.accent : control.inkPalette.primaryText
        }
        Label {
            objectName: "qonicTransportBadge"
            visible: control.badgeText.length > 0
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            anchors.rightMargin: -2
            anchors.bottomMargin: -2
            text: control.badgeText
            color: control.enabled ? control.inkPalette.primaryText : control.inkPalette.disabledText
            font.pixelSize: 9
            font.weight: Font.Bold
        }
    }

    background: Rectangle {
        objectName: "qonicTransportSurface"
        radius: width / 2
        Behavior on color { ColorAnimation { duration: control.theme.feedbackMs } }
        color: !control.enabled
               ? "transparent"
               : control.prominent ? control.prominentFill
               : control.theme.glass ? control.inkPalette.interaction(control.hovered, control.pressed, control.selected, false, true)
               : control.pressed
                 ? (control.selected ? control.theme.selectedPressed : control.theme.pressed)
                 : control.hovered
                   ? (control.selected ? control.theme.selectedHover : control.theme.hover)
                   : "transparent"
        readonly property bool paleBar: control.theme.interfaceStyle.active && control.theme.interfaceStyle.pale
        readonly property bool outline: control.prominent && control.enabled
            && (paleBar ? control.theme.interfaceStyle.paleButton : control.theme.interfaceStyle.darkButton)
        border.width: control.visualFocus || outline || (control.theme.glass && control.enabled && !control.down
                      && (control.selected || control.hovered)) ? 1 : 0
        border.color: control.visualFocus ? control.inkPalette.accent : outline ? (paleBar ? "#55313840" : "#90ffffff")
                      : control.theme.interfaceStyle.active ? control.inkPalette.border : control.theme.lightWash(.38)
    }
}
