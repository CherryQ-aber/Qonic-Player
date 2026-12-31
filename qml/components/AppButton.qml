import QtQuick
import QtQuick.Controls

Button {
    id: control
    required property var theme
    property var inkPalette: theme
    property bool quiet: false
    property bool selected: false

    implicitWidth: 86
    implicitHeight: theme.controlHeight
    hoverEnabled: true

    property string glyph: ""
    property color textColor: foreground
    property color glyphColor: textColor
    property bool iconOnly: false
    property bool destructive: false
    readonly property color foreground: !enabled ? inkPalette.disabledText : destructive ? theme.error
        : selected ? inkPalette.accent : quiet && !hovered ? inkPalette.secondaryText : inkPalette.primaryText
    padding: 0
    contentItem: Item {
        Row {
            anchors.centerIn: parent
            spacing: 7
            Glyph {
                visible: control.glyph !== ""
                anchors.verticalCenter: parent.verticalCenter
                kind: control.glyph
                ink: control.glyphColor
            }
            Text {
                visible: !control.iconOnly
                text: control.text
                color: control.textColor
                width: Math.min(implicitWidth, Math.max(0,control.width - (control.glyph ? 33 : 12)))
                font.pixelSize: control.theme.typeControl
                font.weight: control.selected ? Font.DemiBold : Font.Medium
                elide: Text.ElideRight
            }
        }
    }

    background: Rectangle {
        radius: theme.buttonRadius
        color: !control.enabled
            ? (control.quiet ? "transparent" : theme.disabledSurface)
            : theme.glass ? control.inkPalette.interaction(control.hovered, control.pressed, control.selected, control.destructive, control.quiet)
            : control.selected && theme.libraryMode ? theme.selectedRowFill(control.hovered, control.pressed, false)
            : control.pressed
                ? theme.pressed
                : control.hovered
                    ? theme.hover
                    : control.selected ? theme.selected
                      : control.quiet ? "transparent" : theme.input
        border.width: control.visualFocus ? 2 : control.theme.glass && control.enabled && !control.down && (control.selected || control.hovered) ? 1 : 0
        border.color: control.visualFocus ? control.inkPalette.accent
                      : control.inkPalette !== control.theme ? control.inkPalette.border : control.theme.lightWash(.38)
        Behavior on color { ColorAnimation { duration: control.theme.feedbackMs } }
    }
}
