import QtQuick
import QtQuick.Controls

ToolButton {
    id: root
    // The explicit input remains the visual authority. These guarded tokens
    // keep construction and mode transitions safe before the binding arrives.
    property var theme: null
    readonly property color primaryTextColor: theme ? theme.primaryText : "#f2f5fa"
    readonly property color mutedTextColor: theme ? theme.mutedText : "#91a0b4"
    readonly property color selectedColor: theme ? theme.selected : "#273447"
    readonly property color hoverColor: theme ? theme.hover : "#1c2632"
    readonly property color accentColor: theme ? theme.accent : "#70e6ca"

    property bool prominent: false
    property bool selected: false
    implicitWidth: prominent ? 44 : 36
    implicitHeight: implicitWidth
    padding: 0
    QonicTip { theme: root.theme; message: root.Accessible.name; requested: root.hovered }
    hoverEnabled: true

    required property string glyph
    contentItem: Item {
        Glyph {
            anchors.centerIn: parent
            kind: root.glyph
            width: root.prominent ? 23 : 20
            height: width
            ink: !root.enabled ? root.mutedTextColor : root.prominent && root.theme
                 ? root.theme.interfaceStyle.playInk
                 : root.selected || root.hovered ? root.accentColor : root.primaryTextColor
        }
    }

    background: Rectangle {
        radius: width / 2
        readonly property var optics: root.theme ? root.theme.interfaceStyle : null
        readonly property bool outline: root.prominent && root.enabled && !!optics && optics.darkButton
        color: root.pressed ? (root.prominent && optics ? Qt.darker(optics.playLight, 1.12) : root.selectedColor)
               : root.prominent && root.enabled && optics ? (root.hovered ? optics.playHover : optics.playLight)
               : root.hovered ? root.hoverColor : "transparent"
        border.width: root.activeFocus || outline ? 1 : 0
        border.color: root.activeFocus ? root.accentColor : "#90ffffff"
    }
}
