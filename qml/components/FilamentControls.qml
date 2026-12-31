import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: panel
    required property var theme
    required property var settings
    required property var appearance
    required property bool songScope
    readonly property bool aether: appearance.visualPreset === "aether"
    readonly property string prefix: aether ? "aether" : "nexus"
    readonly property string title: aether ? "以太" : "织界"
    readonly property var values: appearance[prefix]
    readonly property string paletteKey: values[prefix+"Palette"]
    readonly property var knobs: aether ? [
        ["Scatter","震散强度"], ["Dispersion","粒子松散度"], ["ReturnMs","自然归位"],
        ["Speed","曲面流速"], ["Particles","粒子亮度"], ["Glow","辉光强度"]
    ] : [
        ["Response","张力强度"], ["Pulse","弹性脉冲"], ["Recovery","回收速度"], ["Local","局部形变"],
        ["Speed","丝线转速"], ["Thickness","环体厚度"], ["Inner","内部丝线亮度"], ["Glow","辉光强度"]
    ]
    readonly property var advanced: aether ? [
        ["Count","轨迹数量"], ["Thickness","帷幕宽度"], ["Separation","空间纵深"],
        ["Inner","内层亮度"], ["Wave","曲面褶皱"]
    ] : [
        ["Count","丝线数量"], ["Separation","空间分离"], ["Wave","自主扰动"], ["Bass","低频支撑"],
        ["Propagation","波动传导"], ["Particles","粒子亮度"], ["Detail","高频细节"], ["Stereo","双声道响应"]
    ]
    function change(key, value) {
        if (songScope) settings.setSongValue(key,value)
        else if (aether) settings.setAether(key,value)
        else settings.setNexus(key,value)
    }
    spacing: 6
    Label {
        visible: panel.aether ? !panel.theme.aetherAvailable : !panel.theme.nexusAvailable
        Layout.fillWidth: true
        text: panel.aether ? "当前渲染环境无法显示粒子曲面，已使用简化圆环。主题设置已保留。"
            : "当前渲染环境无法显示丝线，已使用简化圆环。主题设置已保留。"
        wrapMode: Text.Wrap
        color: panel.theme.secondaryText
    }
    RowLayout {
        Layout.fillWidth: true
        Label { Layout.preferredWidth: 84; text: panel.title+"配色"; color: panel.theme.primaryText }
        ChoiceField {
            theme: panel.theme
            objectName: panel.prefix+"Palette"
            Layout.fillWidth: true
            readonly property var keys: ["gold","mint","ice","violet","rose","duet","artwork","custom","random"]
            model: ["金黄","青碧","冰蓝","紫罗兰","玫红","青紫双光","封面取色","自定义","随机渐变"]
            currentIndex: keys.indexOf(panel.paletteKey)
            Accessible.name: panel.title+"配色"
            onActivated: index => panel.change(panel.prefix+"Palette",keys[index])
        }
    }
    ColorPairEditor {
        visible: panel.paletteKey === "custom"
        theme: panel.theme
        prefs: ({primary: panel.values[panel.prefix+"Primary"], secondary: panel.values[panel.prefix+"Secondary"]})
        defaultFirst: panel.aether ? "#08dafb" : "#35dcff"
        defaultSecond: panel.aether ? "#fc29ed" : "#ed52cf"
        onChange: (key,value) => panel.change(panel.prefix+(key === "primary" ? "Primary" : "Secondary"), value)
    }
    component Knob: RowLayout {
        id: row
        required property var modelData
        readonly property string key: panel.prefix+modelData[0]
        readonly property bool count: modelData[0] === "Count"
        readonly property bool milliseconds: key === "aetherReturnMs"
        Layout.fillWidth: true
        Label {
            Layout.preferredWidth: Math.max(84,implicitWidth)
            text: row.modelData[1]
            color: panel.theme.primaryText
        }
        QonicSlider {
            id: amount
            objectName: row.key+"Slider"
            theme: panel.theme
            Layout.fillWidth: true
            Accessible.name: row.modelData[1]
            from: row.count ? 30 : row.milliseconds ? 120 : 0
            to: row.count ? 260 : row.milliseconds ? 520 : 100
            stepSize: 1
            snapMode: Slider.SnapAlways
            value: panel.values[row.key] ?? from
            onMoved: panel.change(row.key, Math.round(value))
        }
        Label {
            Layout.preferredWidth: row.key === "nexusRecovery" || row.milliseconds ? Math.max(52,implicitWidth) : 46
            horizontalAlignment: Text.AlignRight
            color: panel.theme.secondaryText
            text: row.key === "nexusRecovery" ? Math.round(300-2*amount.value)+" ms"
                : Math.round(amount.value)+(row.count ? "" : row.milliseconds ? " ms" : "%")
        }
    }
    Repeater { model: panel.knobs; Knob {} }
    AppButton {
        id: details
        objectName: panel.aether ? "aetherSurfaceDetails" : "nexusTensionDetails"
        Layout.fillWidth: true
        theme: panel.theme
        checkable: true
        selected: checked
        text: (checked ? "收起" : "展开")+(panel.aether ? "曲面细节" : "张力细节")
    }
    Repeater {
        model: details.checked ? panel.advanced : []
        Knob {}
    }
    AppButton {
        objectName: panel.aether ? "resetAether" : "resetNexus"
        Layout.fillWidth: true
        theme: panel.theme
        text: panel.songScope ? panel.title+"参数跟随全局" : "恢复"+panel.title+"默认参数"
        onClicked: {
            if (panel.aether) panel.settings.resetAether(panel.songScope)
            else panel.settings.resetNexus(panel.songScope)
        }
    }
}
