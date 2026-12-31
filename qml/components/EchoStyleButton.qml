pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts

ScenePreviewButton {
    id: button
    required property var art
    Layout.preferredHeight: 76
    text: art.title
    textColor: art.words
    shade: art.paper
    previewSource: Qt.resolvedUrl("echo/" + art.backing)
    illustration: [
        Repeater {
            model: [1.14, 1, .88, .74, .60, .35]
            Rectangle {
                required property real modelData
                x: 11 - radius
                y: 9 - radius
                radius: (button.compact ? 28 : 36) * modelData
                width: radius * 2
                height: width
                color: modelData === 1 ? button.art.vinyl : modelData === .35 ? button.art.label : "transparent"
                border.color: modelData > 1 ? button.art.crest : button.art.rim
                opacity: modelData === 1 || modelData === .35 ? 1 : modelData > 1 ? .28 : .16
            }
        },
        Rectangle {
            x: 9.5
            y: 7.5
            width: 3
            height: width
            radius: width / 2
            color: button.art.vinyl
        }
    ]
}
