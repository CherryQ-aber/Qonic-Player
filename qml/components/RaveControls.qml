pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: panel
    required property var theme
    required property var settings
    required property var appearance
    required property bool songScope
    readonly property var options: appearance.rave
    readonly property bool reactive: appearance.coreRhythm !== false
    function change(key, value) {
        if (songScope) settings.setSongValue(key, value)
        else settings.setRave(key, value)
    }
    spacing: 7
    RowLayout {
        Layout.fillWidth: true
        spacing: 7
        Repeater {
            model: ["festival", "club"]
            ScenePreviewButton {
                required property string modelData
                objectName: "raveScene-" + modelData
                Layout.preferredHeight: Math.min(132, Math.max(103, Math.round(panel.width / 6)))
                theme: panel.theme
                text: modelData === "club" ? "Club · 午夜" : "Festival · 音乐节"
                textColor: "#f7f6ff"
                shade: modelData === "club" ? "#080e22" : "#160d24"
                previewSource: Qt.resolvedUrl("rave/" + modelData + ".png")
                previewAlignment: Image.AlignTop
                selected: panel.options.raveScene === modelData
                onClicked: if (!selected) panel.change("raveScene", modelData)
                illustration: Image {
                    anchors.horizontalCenter: parent.horizontalCenter
                    anchors.top: parent.top
                    anchors.topMargin: 6
                    height: parent.height * .66
                    width: height
                    source: "rave/mirror.png"
                    sourceSize.width: 144
                    asynchronous: true
                    mipmap: true
                }
            }
        }
    }
    Label {
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        color: panel.theme.secondaryText
        font.pixelSize: 12
        text: !panel.theme.raveAvailable ? "当前渲染环境使用静态镜球，已保留动效设置。"
            : panel.theme.reduced ? "已减少动态效果，镜球和舞台保持静止。"
            : panel.options.raveScene === "club" ? "镜球缓缓旋转，蓝紫灯束随节拍交替亮起。"
            : "旋转的镜球，交错扫过舞池的彩色光束。"
    }
    component Amount: RowLayout {
        id: row
        required property string key
        required property string title
        required property int maximum
        property int minimum: 0
        Layout.fillWidth: true
        opacity: enabled ? 1 : .55
        Label { Layout.preferredWidth: 86; text: row.title; color: panel.theme.primaryText }
        QonicSlider {
            id: amount
            objectName: row.key + "Slider"
            Layout.fillWidth: true
            theme: panel.theme
            Accessible.name: row.title
            from: row.minimum
            to: row.maximum
            stepSize: 1
            snapMode: Slider.SnapAlways
            value: panel.options[row.key]
            onMoved: panel.change(row.key, Math.round(value))
        }
        Label {
            Layout.preferredWidth: 46
            horizontalAlignment: Text.AlignRight
            text: Math.round(amount.value) + "%"
            color: panel.theme.secondaryText
        }
    }
    Amount { key: "raveSize"; title: "镜球大小"; minimum: 70; maximum: 120 }
    Amount { key: "raveRotation"; title: "镜球转速"; maximum: 180 }
    Amount { key: "raveLights"; title: "灯光强度"; maximum: 130 }
    Amount { key: "raveImpact"; title: "沉击强度"; maximum: 130; enabled: panel.reactive }
    AppButton {
        objectName: "resetRave"
        Layout.fillWidth: true
        theme: panel.theme
        text: panel.songScope ? "Rave 参数跟随全局" : "恢复 Rave 默认参数"
        onClicked: panel.settings.resetRave(panel.songScope)
    }
}
