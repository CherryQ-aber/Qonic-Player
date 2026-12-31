pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: picker
    required property var theme
    required property var settings
    readonly property string current: settings.accentColor
    readonly property var colors: [
        { name: "薄荷绿", value: theme.mint.toString() },
        { name: "晴空蓝", value: "#7fc5ff" },
        { name: "丁香紫", value: "#baabff" },
        { name: "蔷薇粉", value: "#ffabc8" },
        { name: "珊瑚橙", value: "#ff947c" },
        { name: "暖杏黄", value: "#ffdda5" },
        { name: "青柠绿", value: "#c9ed8a" },
        { name: "月白", value: "#f4f6fa" }
    ]
    readonly property int selectedIndex: colors.findIndex(c => c.value === current)
    property bool saveFailed: false
    spacing: theme.spaceXs

    Keys.onShortcutOverride: event => {
        if (event.key === Qt.Key_Space && !event.modifiers) event.accepted = true
    }
    function apply(value: string) {
        if (value !== current) saveFailed = !settings.setAccentColor(value)
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: picker.theme.spaceMd
        Label {
            text: "界面强调色"
            color: picker.theme.primaryText
            font.pixelSize: picker.theme.typeBody
            font.weight: Font.DemiBold
        }
        Rectangle {
            visible: picker.selectedIndex < 0
            implicitWidth: 16
            implicitHeight: 16
            radius: 8
            color: picker.current
            border.color: picker.theme.secondaryText
        }
        Label {
            objectName: "accentColorName"
            text: (picker.selectedIndex < 0 ? "自定义" : picker.colors[picker.selectedIndex].name)
                  + "  ·  " + picker.current.toUpperCase()
            color: picker.theme.secondaryText
            font.pixelSize: picker.theme.typeMetadata
        }
        Item { Layout.fillWidth: true }
        AppButton {
            objectName: "accentColorReset"
            theme: picker.theme
            quiet: true
            text: "恢复默认"
            Layout.preferredHeight: 30
            Accessible.name: "界面强调色恢复默认薄荷绿"
            enabled: picker.selectedIndex !== 0
            onClicked: picker.apply(picker.colors[0].value)
        }
    }
    RowLayout {
        Layout.fillWidth: true
        spacing: picker.theme.spaceSm
        Repeater {
            model: picker.colors
            AbstractButton {
                id: swatch
                required property var modelData
                required property int index
                readonly property bool chosen: picker.selectedIndex === index
                objectName: "accentColor-" + modelData.value.slice(1)
                text: modelData.name
                hoverEnabled: true
                implicitWidth: 40
                implicitHeight: 40
                padding: 0
                Accessible.name: "界面强调色，" + text
                Accessible.checkable: true
                Accessible.checked: chosen
                onClicked: picker.apply(modelData.value)
                QonicTip { theme: picker.theme; message: swatch.text }
                background: Rectangle {
                    radius: width / 2
                    color: "transparent"
                    border.width: swatch.chosen || swatch.visualFocus ? 2 : 1
                    border.color: swatch.visualFocus ? picker.theme.primaryText
                                  : swatch.chosen ? swatch.modelData.value : swatch.hovered ? picker.theme.secondaryText : "transparent"
                }
                contentItem: Item {
                    Rectangle {
                        anchors.centerIn: parent
                        width: swatch.pressed ? 26 : swatch.hovered ? 32 : 30
                        height: width
                        radius: width / 2
                        color: swatch.modelData.value
                        Glyph {
                            anchors.centerIn: parent
                            visible: swatch.chosen
                            width: 16
                            kind: "play"
                            ink: picker.theme.interfaceStyle.playInk
                        }
                    }
                }
            }
        }
        AppButton {
            id: custom
            objectName: "accentColorCustom"
            Layout.leftMargin: picker.theme.spaceSm
            Layout.preferredWidth: 112
            theme: picker.theme
            text: "自定义颜色"
            glyph: "rename"
            selected: picker.selectedIndex < 0
            Accessible.name: "自定义界面强调色"
            onClicked: dialog.open()
        }
        Item { Layout.fillWidth: true }
    }
    Label {
        visible: picker.saveFailed
        text: "界面强调色未能保存，请重试。"
        color: picker.theme.error
    }
    AccentColorDialog {
        id: dialog
        theme: picker.theme
        initialColor: picker.current
        onConfirmed: value => picker.apply(value)
        onClosed: if (custom.visible) custom.forceActiveFocus()
    }
}
