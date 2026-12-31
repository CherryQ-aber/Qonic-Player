import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: root
    required property var theme
    required property var settings
    readonly property var optics: theme.interfaceStyle
    spacing: root.theme.spaceSm

    Label {
        text: "浮窗外观"
        color: root.theme.primaryText
        font.pixelSize: root.theme.typeBody
        font.weight: Font.DemiBold
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: root.theme.spaceMd
        Repeater {
            model: [
                {key: "card", label: "A  一体横卡"},
                {key: "strip", label: "B  桌面窄条"},
                {key: "cover", label: "C  封面大卡"}
            ]
            delegate: AbstractButton {
                id: option
                required property var modelData
                readonly property bool poster: modelData.key === "cover"
                readonly property bool strip: modelData.key === "strip"
                readonly property bool chosen: root.settings.miniPlayerStyle === modelData.key
                objectName: "miniStyle-" + modelData.key
                text: modelData.label
                Accessible.name: text
                Accessible.selected: chosen
                hoverEnabled: true
                Layout.fillWidth: true
                Layout.preferredWidth: 1
                Layout.minimumWidth: 132
                implicitHeight: 128
                onClicked: root.settings.setMiniPlayerStyle(modelData.key)
                background: Rectangle {
                    radius: root.theme.rowRadius
                    border.color: option.chosen || option.visualFocus ? root.theme.accent : root.theme.hairline
                    border.width: option.visualFocus ? 2 : 1
                    color: option.chosen ? Qt.alpha(root.theme.accent, .14) : option.hovered ? root.theme.hover : root.theme.well
                }
                contentItem: Item {
                    Rectangle {
                        id: sample
                        anchors.horizontalCenter: parent.horizontalCenter
                        y: 44 - height / 2
                        width: option.poster ? 63 : Math.min(154, parent.width - 25)
                        height: option.poster ? 70 : Math.round(width * (option.strip ? .20 : .315))
                        color: root.optics.choose("#1c2c38", "#39223e")
                        radius: 7
                        border.color: root.optics.choose("#35e0f7ff", root.optics.line)
                        Image {
                            id: image
                            source: "previews/aurora.png"
                            fillMode: Image.PreserveAspectCrop
                            clip: true
                            x: option.poster ? 2 : 5
                            y: option.poster ? 2 : root.optics.active ? (sample.height - height) / 2 : 5
                            visible: option.poster || !root.optics.active
                            height: option.poster ? 34 : sample.height - (option.strip ? 10 : 16)
                            width: option.poster ? sample.width - 4 : height
                        }
                        Rectangle {
                            visible: !option.poster && root.optics.active
                            x: image.x
                            y: image.y
                            width: image.width
                            height: width
                            radius: width / 2
                            border.width: 2
                            border.color: root.optics.disc
                            gradient: Gradient {
                                GradientStop { position: 0; color: "#ffdda5" }
                                GradientStop { position: 1; color: "#9f448f" }
                            }
                        }
                        Rectangle {
                            id: line
                            x: option.poster ? 7 : image.x + image.width + 6
                            y: option.poster ? 39 : 7
                            width: option.poster ? 32 : Math.min(48, sample.width / 3.5)
                            height: 3
                            radius: 2
                            color: "#dce9f5"
                        }
                        Rectangle { x: line.x; y: line.y + 6; width: line.width * .7; height: 2; color: "#91a8bf" }
                        Row {
                            x: option.poster ? (sample.width - width) / 2 : option.strip ? sample.width - 42 : line.x
                            y: option.poster ? 53 : option.strip ? (sample.height - height) / 2 : 19
                            spacing: 4
                            Glyph { anchors.verticalCenter: parent.verticalCenter; kind: "previous"; ink: "white"; width: 7 }
                            Rectangle {
                                width: option.poster ? 12 : 11
                                height: width
                                radius: width / 2
                                color: root.optics.playLight
                                Glyph { anchors.centerIn: parent; kind: "pause"; width: 6; ink: root.optics.playInk }
                            }
                            Glyph { anchors.verticalCenter: parent.verticalCenter; kind: "next"; ink: "white"; width: 7 }
                        }
                        Rectangle {
                            visible: !option.poster
                            x: option.strip || root.optics.active ? line.x : 6
                            y: parent.height - 7
                            width: parent.width - x - (option.strip ? 47 : 6)
                            height: 2
                            color: "#6091a8bf"
                            Rectangle { width: parent.width * .42; height: 2; color: root.optics.playLight }
                        }
                    }
                    Label {
                        anchors.horizontalCenter: parent.horizontalCenter
                        anchors.bottom: parent.bottom
                        anchors.bottomMargin: 12
                        text: option.text
                        font.pixelSize: root.theme.typeControl
                        font.weight: option.chosen ? Font.DemiBold : Font.Normal
                        color: option.chosen ? root.theme.accent : root.theme.secondaryText
                    }
                    Glyph {
                        visible: option.chosen
                        anchors.top: parent.top
                        anchors.right: parent.right
                        anchors.margins: 9
                        width: 16
                        kind: "check"
                        ink: root.theme.accent
                    }
                }
            }
        }
    }
    Label {
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        text: "下次打开浮窗时使用所选外观。拖动封面或歌名可以移动浮窗，双击可返回完整窗口。"
        font.pixelSize: root.theme.typeMetadata
        color: root.theme.mutedText
    }
}
