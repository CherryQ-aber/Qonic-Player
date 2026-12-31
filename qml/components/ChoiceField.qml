import QtQuick
import QtQuick.Controls

ComboBox {
    id: field
    required property var theme
    property var previewKeys: []
    property var previewColors: []
    function sample(i) {
        if (i < 0 || i >= previewKeys.length) return ""
        return previewKeys[i] === "artwork" && previewKeys[0] === "studio" ? "artworkPalette" : previewKeys[i]
    }
    implicitHeight: 38
    popup.padding: 6
    popup.contentItem.clip: true
    popup.background: PopupSurface {
        paletteTheme: field.theme
        radius: 12
    }
    popup.onOpened: {
        if (field.popup.contentItem instanceof ListView && currentIndex >= 0)
            field.popup.contentItem.positionViewAtIndex(currentIndex, ListView.Contain)
    }
    popup.margins: 8
    popup.closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    popup.popupType: Popup.Item
    popup.height: Math.min(count * 42 + 12, Math.max(38, field.Window.height - 16))
    palette.window: theme.surface
    delegate: ItemDelegate {
        required property int index
        width: field.popup.availableWidth
        height: 42
        leftPadding: field.previewKeys.length ? 68 : 12
        rightPadding: 32
        ArtSample {
            x: 8; y: 7; width: 52; height: 28
            visible: field.previewKeys.length > 0
            styleKey: field.sample(index)
            colors: field.previewColors
        }
        Glyph {
            anchors.right: parent.right
            anchors.rightMargin: 10
            anchors.verticalCenter: parent.verticalCenter
            visible: field.currentIndex === index
            kind: "check"
            ink: field.theme.accent
        }
        highlighted: index === field.highlightedIndex
        text: field.textAt(index)
        hoverEnabled: true
        QonicTip { message: parent.text; theme: field.theme; requested: parent.hovered && label.truncated }
        contentItem: Label {
            id: label
            text: parent.text
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
            color: !parent.enabled ? field.theme.disabledText : index === field.currentIndex ? field.theme.accent : field.theme.primaryText
        }
        background: Rectangle {
            radius: 8
            color: field.theme.glass ? field.theme.interaction(parent.highlighted || parent.hovered,
                       parent.pressed, index === field.currentIndex, false, true)
                   : parent.pressed ? field.theme.pressed : parent.highlighted || parent.hovered
                     ? field.theme.hover : index === field.currentIndex ? field.theme.selected : "transparent"
        }
    }
    leftPadding: previewKeys.length ? 68 : 12
    ArtSample {
        x: 8; anchors.verticalCenter: parent.verticalCenter
        width: 52; height: 28
        visible: field.previewKeys.length > 0
        styleKey: field.sample(field.currentIndex)
        colors: field.previewColors
    }
    rightPadding: 36
    hoverEnabled: true
    palette.base: theme.surface
    palette.text: theme.primaryText
    palette.button: theme.input
    palette.buttonText: theme.primaryText
    palette.highlight: theme.selected
    palette.highlightedText: theme.accent
    indicator: Glyph {
        anchors.verticalCenter: parent.verticalCenter
        anchors.right: parent.right
        anchors.rightMargin: 12
        kind: "down"
        ink: field.theme.secondaryText
    }
    contentItem: Text {
        text: field.displayText
        color: field.enabled ? field.theme.primaryText : field.theme.disabledText
        font.pixelSize: field.theme.typeControl
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }
    background: Rectangle {
        radius: field.theme.inputRadius
        color: field.theme.glass && field.enabled
               ? (field.hovered || field.down ? field.theme.interaction(field.hovered, field.down, false, false, false) : field.theme.well)
               : field.hovered ? field.theme.hover : field.theme.input
        border.width: field.visualFocus || field.down ? 1 : 0
        border.color: field.theme.accent
    }
}
