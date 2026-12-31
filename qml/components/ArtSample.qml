import QtQuick

Row {
    id: swatch
    required property string styleKey
    property var colors: []
    readonly property int offset: ({custom: 0, artworkPalette: 2, theme: 4, studio: 6})[styleKey] ?? 0
    spacing: 2
    Repeater {
        model: swatch.visible ? 2 : 0
        Rectangle {
            required property int index
            width: (swatch.width - swatch.spacing) / 2
            height: swatch.height
            radius: 3
            color: swatch.colors[swatch.offset + index] || "transparent"
        }
    }
}
