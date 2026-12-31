import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

AppButton {
    id: option
    required property string sample
    property color tint: theme.accent
    property bool emblem: false
    Layout.fillWidth: true
    Layout.preferredWidth: 1
    Layout.preferredHeight: emblem ? 86 : 75
    Accessible.checkable: true
    Accessible.checked: selected
    Accessible.name: text
    opacity: enabled ? 1 : .52
    background: Rectangle {
        radius: 12
        color: option.pressed ? option.theme.pressed : option.hovered ? option.theme.hover
               : option.selected ? option.theme.selected : option.theme.well
        border.width: option.visualFocus ? 2 : 1
        border.color: option.visualFocus ? option.theme.primaryText :
                      option.selected ? option.theme.accent : option.hovered ? option.theme.secondaryText : "transparent"
    }
    contentItem: Item {
        Loader {
            width: Math.min(Math.max(1, parent.width - 12), height * 2.8)
            height: Math.max(1, parent.height - 29)
            anchors.horizontalCenter: parent.horizontalCenter
            y: 6
            sourceComponent: option.emblem ? emblemView : sampleView
        }
        Component {
            id: emblemView
            Item {
                PresetEmblem {
                    anchors.centerIn: parent
                    scale: Math.min(parent.width, parent.height) / 44
                    preset: option.sample
                    ink: option.selected ? option.theme.accent
                         : option.theme.lightPanel ? option.theme.mixedColor(option.tint, "#081322", .49) : option.tint
                }
            }
        }
        Component {
            id: sampleView
            Image {
                source: Qt.resolvedUrl("previews/" + option.sample + ".png")
                fillMode: Image.PreserveAspectCrop
                mipmap: true
                clip: true
            }
        }
        Label {
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 6
            font.pixelSize: 12
            font.weight: option.selected ? Font.DemiBold : Font.Normal
            text: option.text
            color: option.selected ? option.theme.accent : option.theme.primaryText
        }
    }
}