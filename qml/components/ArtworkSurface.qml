import QtQuick
import QtQuick.Controls

Rectangle {
    id: surface
    required property var theme
    required property var libraryViewModel
    property string fallbackText: "♪"
    property real cornerRadius: 22
    property bool highlighted: false

    radius: cornerRadius
    color: libraryViewModel.currentArtworkSurfaceColor
    border.width: highlighted ? 3 : 1
    border.color: highlighted
                  ? libraryViewModel.currentArtworkAccentColor
                  : Qt.rgba(1, 1, 1, 0.12)
    clip: true

    Image {
        anchors.fill: parent
        source: surface.libraryViewModel.currentArtworkUrl
        visible: source.toString().length > 0
        fillMode: Image.PreserveAspectCrop
        asynchronous: true
        cache: !source.toString().startsWith("image://sessionart/")
        sourceSize.width: Math.max(128, surface.width)
        sourceSize.height: Math.max(128, surface.height)
    }

    Rectangle {
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        height: Math.max(34, parent.height * 0.24)
        visible: surface.libraryViewModel.currentArtworkUrl.length > 0
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#0010151c" }
            GradientStop { position: 1.0; color: "#c810151c" }
        }
    }

    Label {
        anchors.centerIn: parent
        visible: surface.libraryViewModel.currentArtworkUrl.length === 0
        text: surface.fallbackText
        color: surface.libraryViewModel.currentArtworkTextColor
        font.pixelSize: Math.max(22, Math.min(surface.width, surface.height) * 0.28)
    }
}
