import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: colors
    required property var theme
    required property var prefs
    property string defaultFirst: "#52bde6"
    property string defaultSecond: "#a379ea"
    signal change(string key, string value)
    Layout.fillWidth: true
    property string channel: "primary"
    readonly property color sample: colors.prefs[channel]
    RowLayout {
        Repeater {
            model: ["primary","secondary"]
            AppButton {
                required property string modelData
                theme: colors.theme
                Layout.fillWidth: true
                text: modelData === "primary" ? "主色" : "辅助色"
                selected: colors.channel === modelData
                onClicked: colors.channel = modelData
                Rectangle {
                    width: 10; height: 10; radius: 5
                    x: 7; anchors.verticalCenter: parent.verticalCenter
                    color: colors.prefs[parent.modelData]
                    border.color: "#88ffffff"
                }
            }
        }
        AppButton {
            theme: colors.theme
            text: "默认配色"
            onClicked: {
                colors.change("primary",colors.defaultFirst)
                colors.change("secondary",colors.defaultSecond)
            }
        }
    }
    Repeater {
        model: ["红","绿","蓝"]
        RowLayout {
            id: rgb
            required property string modelData
            required property int index
            Label { text: rgb.modelData; color: colors.theme.primaryText }
            QonicSlider {
                id: valueSlider
                theme: colors.theme
                Layout.fillWidth: true
                Accessible.name: rgb.modelData
                from: 0; to: 255; stepSize: 1
                value: Math.round([colors.sample.r,colors.sample.g,colors.sample.b][rgb.index]*255)
                onMoved: {
                    let parts = colors.prefs[colors.channel].slice(1).match(/../g)
                    parts[rgb.index] = Math.round(value).toString(16).padStart(2,"0")
                    colors.change(colors.channel,"#"+parts.join(""))
                }
            }
            Label { text: Math.round(valueSlider.value); color: colors.theme.secondaryText; Layout.preferredWidth: 32 }
        }
    }
}
