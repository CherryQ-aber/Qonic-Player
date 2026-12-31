pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Qt5Compat.GraphicalEffects

AppButton {
    id: button
    required property url previewSource
    required property color shade
    property alias illustration: subject.data
    property alias previewAlignment: backdrop.verticalAlignment
    readonly property bool compact: width < 104
    readonly property real corner: compact ? 9 : 12
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    Layout.preferredWidth: 1
    Accessible.name: text
    Accessible.checkable: true
    Accessible.checked: selected
    // Tab navigation takes priority over the player's Space shortcut.
    Keys.onShortcutOverride: event => {
        if (button.visualFocus && event.key === Qt.Key_Space && !event.modifiers)
            event.accepted = true
    }
    opacity: enabled ? 1 : .58
    scale: down && !theme.reduced ? .97 : 1
    Behavior on scale { NumberAnimation { duration: button.theme.feedbackMs; easing.type: Easing.OutCubic } }

    // Crop the backdrop and illustration together. The label and focus ring stay sharp.
    background: Rectangle {
        id: scene
        color: button.shade
        clip: true
        layer.enabled: visible && GraphicsInfo.api !== GraphicsInfo.Software
        layer.effect: OpacityMask {
            maskSource: Rectangle {
                width: scene.width
                height: scene.height
                radius: button.corner
            }
        }
        Image {
            id: backdrop
            anchors.fill: parent
            source: button.previewSource
            sourceSize.width: button.width > 280 ? 768 : 384
            fillMode: Image.PreserveAspectCrop
            asynchronous: true
            mipmap: true
        }
        Item {
            id: subject
            anchors.fill: parent
        }
        Rectangle {
            anchors.fill: parent
            gradient: Gradient {
                GradientStop { position: .41; color: Qt.alpha(button.shade, 0) }
                GradientStop { position: .76; color: Qt.alpha(button.shade, .76) }
                GradientStop { position: 1; color: Qt.alpha(button.shade, .98) }
            }
        }
    }
    contentItem: Rectangle {
        radius: scene.layer.enabled ? button.corner : 0
        color: button.down ? "#26000000" : button.hovered ? "#14ffffff" : "transparent"
        border.width: button.visualFocus ? 2 : 1
        border.color: button.visualFocus ? button.theme.accentFill
                      : button.hovered ? "#80ffffff" : "#25ffffff"
        Behavior on color { ColorAnimation { duration: button.theme.feedbackMs } }
        Label {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            anchors.margins: button.compact ? 4 : 10
            anchors.bottomMargin: 7
            horizontalAlignment: button.compact ? Text.AlignHCenter : Text.AlignLeft
            text: button.text
            color: button.textColor
            font.pixelSize: button.compact ? 12 : 14
            font.weight: button.selected ? Font.DemiBold : Font.Medium
            elide: Text.ElideRight
        }
        Rectangle {
            objectName: "sceneSelectionMark"
            visible: button.selected
            anchors.top: parent.top
            anchors.right: parent.right
            anchors.margins: button.compact ? 5 : 7
            width: button.compact ? 15 : 18
            height: width
            radius: width / 2
            color: button.theme.accentFill
            border.color: button.theme.interfaceStyle.darkButton ? "#80ffffff" : "#26000000"
            Glyph {
                anchors.centerIn: parent
                kind: "check"
                width: parent.width * .75
                height: width
                ink: button.theme.accentInk
            }
        }
    }
}
