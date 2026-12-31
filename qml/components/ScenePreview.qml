import QtQuick
import QtQuick.Controls

// A static composition guide. The live stage continues to own rendering and audio.
Rectangle {
    id: preview
    objectName: "sceneCombinationPreview"
    required property var theme
    required property string environment
    required property string composition
    required property string description
    radius: 13
    color: theme.well
    Accessible.role: Accessible.Graphic
    Accessible.name: "构图示意，" + description
    CoverTile {
        id: sceneImage
        anchors.fill: parent
        theme: preview.theme
        radius: preview.radius
        showPlaceholder: false
        color: preview.theme.well
        decodeSize: 520
        source: visible ? Qt.resolvedUrl("previews/" + preview.environment + ".png") : ""
    }
    Rectangle {
        anchors.fill: parent
        radius: preview.radius
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: "#6606101f" }
            GradientStop { position: .5; color: "#3006101f" }
            GradientStop { position: 1; color: "#5706101f" }
        }
        border.color: preview.theme.hairline
    }
    Label {
        x: 12
        y: 8
        text: "构图示意"
        color: "#e0eaf8"
        font.pixelSize: preview.theme.typeCaption
    }
    SceneDiagram {
        objectName: "stageDiagram"
        anchors.centerIn: parent
        visible: mode !== "environment"
        mode: preview.composition
        framed: false
        width: Math.min(parent.width * .48, height * 1.8)
        height: parent.height * .8
        ink: "#effcff"
    }
}
