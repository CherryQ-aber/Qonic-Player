pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "EchoStyle.js" as EchoStyle

ColumnLayout {
    id: panel
    required property var theme
    required property var settings
    required property var appearance
    required property bool songScope
    readonly property var options: appearance.echo
    readonly property bool reactive: options.echoCoreRhythm === true
    function change(key, value) {
        if (songScope) settings.setSongValue(key, value)
        else settings.setEcho(key, value)
    }
    spacing: 6
    GridLayout {
        id: scenes
        Layout.fillWidth: true
        // Keep two rows of five when possible, then fold to 3 + 3 + 2 + 2.
        columns: width >= 376 ? 5 : width >= 222 ? 6 : 2
        uniformCellWidths: true
        columnSpacing: 6
        rowSpacing: 6
        Repeater {
            model: EchoStyle.keys()
            EchoStyleButton {
                required property string modelData
                required property int index
                Layout.columnSpan: scenes.columns === 6 ? (index < 6 ? 2 : 3) : 1
                objectName: "echoStyle-" + modelData
                theme: panel.theme
                art: EchoStyle.get(modelData)
                selected: panel.options.echoStyle === modelData
                onClicked: if (!selected) panel.change("echoStyle", modelData)
            }
        }
    }
    Label {
        visible: !panel.theme.echoAvailable
        text: "当前渲染环境使用简化唱片和圆环，已保留唱片世界设置。"
        color: panel.theme.secondaryText
        Layout.fillWidth: true
        wrapMode: Text.Wrap
    }
    component Amount: RowLayout {
        id: row
        required property string key
        required property string title
        required property int minimum
        required property int maximum
        Layout.fillWidth: true
        opacity: enabled ? 1 : .5
        Label {
            Layout.preferredWidth: 86
            text: row.title
            color: panel.theme.primaryText
        }
        QonicSlider {
            id: amount
            objectName: row.key + "Slider"
            theme: panel.theme
            Layout.fillWidth: true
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
    Amount { key: "echoSize"; title: "唱片大小"; minimum: 70; maximum: 110 }
    Amount { key: "echoRotation"; title: "唱片转速"; minimum: 0; maximum: 200 }
    ColumnLayout {
        objectName: "echoRhythmControls"
        Layout.fillWidth: true
        visible: panel.reactive
        enabled: panel.reactive
        spacing: panel.spacing
        PreferenceSwitch {
            id: impact
            theme: panel.theme
            objectName: "echoImpactSwitch"
            text: "唱片沉击"
            checked: panel.options.echoImpactEnabled
            Accessible.description: "只控制唱片的随拍收缩。关闭后保留强度和涟漪设置。"
            QonicTip { theme: panel.theme; message: impact.Accessible.description }
            onClicked: panel.change("echoImpactEnabled", checked)
        }
        Amount {
            key: "echoImpact"; title: "沉击强度"; minimum: 0; maximum: 150
            enabled: panel.options.echoImpactEnabled
        }
        PreferenceSwitch {
            theme: panel.theme
            objectName: "echoRipplesSwitch"
            text: "节拍涟漪"
            checked: panel.options.echoRipples
            onClicked: panel.change("echoRipples", checked)
        }
        PreferenceSwitch {
            id: halfSpeed
            theme: panel.theme
            objectName: "echoHalfSpeedSwitch"
            text: "沉击半速"
            checked: panel.options.echoHalfSpeed
            enabled: panel.options.echoImpactEnabled || panel.options.echoRipples
            Accessible.description: "沉击和涟漪每两拍触发一次，不改变唱片转速和歌曲节拍。"
            QonicTip { theme: panel.theme; message: halfSpeed.Accessible.description }
            onClicked: panel.change("echoHalfSpeed", checked)
        }
        Label {
            objectName: "echoRhythmHint"
            Layout.fillWidth: true
            readonly property string effects: panel.options.echoImpactEnabled
                ? (panel.options.echoRipples ? "沉击和涟漪" : "沉击") : (panel.options.echoRipples ? "涟漪" : "")
            text: !effects ? "沉击和涟漪已关闭，可分别开启。唱片转速和动态背景独立控制。"
                : "有节拍分析时，" + effects + (panel.options.echoHalfSpeed ? "每两拍触发一次。" : "每拍触发一次。")
            color: panel.theme.secondaryText
            font.pixelSize: 12
            wrapMode: Text.Wrap
        }
        ColumnLayout {
            Layout.fillWidth: true
            visible: panel.options.echoRipples
            spacing: 6
            Amount { key: "echoIntensity"; title: "涟漪强度"; minimum: 0; maximum: 150 }
            Amount { key: "echoSpeed"; title: "传播速度"; minimum: 60; maximum: 160 }
            Amount { key: "echoSoftness"; title: "涟漪柔和度"; minimum: 0; maximum: 100 }
        }
    }
    PreferenceSwitch {
        theme: panel.theme
        objectName: "echoSpectrumSwitch"
        text: "双声道弧形频谱"
        checked: panel.options.echoSpectrum
        onClicked: panel.change("echoSpectrum", checked)
    }
    Amount {
        visible: panel.options.echoSpectrum
        key: "echoHeight"; title: "频谱高度"; minimum: 20; maximum: 160
    }
    AppButton {
        objectName: "resetEcho"
        Layout.fillWidth: true
        theme: panel.theme
        text: panel.songScope ? "唱片世界参数跟随全局" : "恢复唱片世界默认参数"
        onClicked: panel.settings.resetEcho(panel.songScope)
    }
}
