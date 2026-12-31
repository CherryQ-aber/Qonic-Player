import QtQuick
import QtQuick.Controls

TextField {
    id: control
    required property var theme

    readonly property bool visualFocus: activeFocus && (focusReason === Qt.TabFocusReason
                                      || focusReason === Qt.BacktabFocusReason || focusReason === Qt.ShortcutFocusReason)
    readonly property bool highlightedFocus: visualFocus || (activeFocus && theme.interfaceStyle.active)
    implicitHeight: theme.controlHeight
    property bool header: false
    readonly property var inkPalette: header ? theme.interfaceStyle.headerInk : theme
    property bool showSearchIcon: true
    leftPadding: showSearchIcon ? 38 : 12
    Glyph {
        visible: control.showSearchIcon
        anchors.left: parent.left
        anchors.leftMargin: 11
        anchors.verticalCenter: parent.verticalCenter
        kind: "search"
        ink: control.highlightedFocus ? control.theme.accent : control.theme.mutedText
    }
    rightPadding: theme.spaceMd
    color: inkPalette.primaryText
    placeholderTextColor: inkPalette.mutedText
    selectionColor: theme.accentFill
    selectedTextColor: theme.accentInk
    font.pixelSize: theme.typeControl
    hoverEnabled: true

    background: Rectangle {
        radius: control.theme.inputRadius
        readonly property var materials: control.theme.interfaceStyle
        color: !control.enabled ? control.theme.disabledSurface
               : materials.fade(control.theme.glass ? control.theme.well : control.theme.input)
        SoftGlassSurface {
            style: control.theme.interfaceStyle
            layerSpec: (control.header && style.stageBars) || control.theme.lightPanel ? style.headerField : style.field
            visible: control.enabled
        }
        // Path, name and colour editors share this component with the search fields.
        border.width: control.highlightedFocus && !control.header && !control.showSearchIcon ? 1 : 0
        border.color: materials.choose(control.theme.accent, control.theme.lightPanel ? control.inkPalette.accent : materials.focus)
    }
}
