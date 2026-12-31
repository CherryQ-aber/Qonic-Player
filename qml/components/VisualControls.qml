import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "VisualPresetPolicy.js" as PresetPolicy

ColumnLayout {
    id: root
    required property var theme
    required property var settingsViewModel
    // Keep the selected editing scope when navigating from quick to full settings.
    property bool songScope: settingsViewModel.songScope === true
    onSongScopeChanged: if (settingsViewModel && settingsViewModel.setSongScope)
                            settingsViewModel.setSongScope(songScope)
    Connections {
        target: root.settingsViewModel
        ignoreUnknownSignals: true
        function onSongScopeChanged() { root.songScope = root.settingsViewModel.songScope }
    }
    readonly property var values: songScope ? settingsViewModel
        : settingsViewModel.globalAppearance || settingsViewModel
    readonly property bool canEdit: !songScope || settingsViewModel.songAppearanceAvailable === true
    function setSpectrum(style) {
        if (songScope) settingsViewModel.setSongValue("spectrumStyle", style)
        else settingsViewModel.setSpectrumStyle(style)
    }
    function setSize(percent) {
        if (songScope) settingsViewModel.setSongValue("coreSize", percent)
        else settingsViewModel.setCoreSize(percent)
    }
    AppearanceScope {
        quick: root.quick
        theme: root.theme
        settings: root.settingsViewModel
        songScope: root.songScope
        onSelected: song => root.songScope = song
    }
    property int maximumCorePercent: 150
    readonly property bool supportsCoreSize: PresetPolicy.supportsCoreSize(values.visualPreset)
    property bool fullSettings: false
    readonly property bool quick: !fullSettings
    // Share extra height across four rows, keeping the rhythm switch in reach at 700 DIP.
    readonly property int presetHeight: Math.min(quick ? 68 : 92,
        (quick ? 56 : 64) + Math.max(0, Math.floor((Window.height - 700) / 4)))
    spacing: quick ? 6 : 11
    property bool spatial: false
    readonly property alias spatialAnchor: environmentHeader
    signal spatialScopeChanging()
    SlidingTabs {
        objectName: "visualScopeTabs"
        visible: root.quick
        Layout.fillWidth: true
        implicitHeight: root.theme.controlHeight
        theme: root.theme
        leftName: "themeOptions"
        leftText: "主题＆音乐主体"
        rightName: "spaceOptions"
        rightText: "背景环境＆舞台"
        rightSelected: root.spatial
        onRequested: right => root.spatial = right
    }
    readonly property bool echo: values.visualPreset === "echo"
    readonly property bool rave: values.visualPreset === "rave"
    readonly property bool filaments: PresetPolicy.isFilament(values.visualPreset)
    readonly property string effectiveSpectrumStyle: PresetPolicy.effectiveSpectrumStyle(
        values.visualPreset, values.spectrumStyle)

    ColumnLayout {
        Layout.fillWidth: true
        visible: root.fullSettings || !root.spatial
        enabled: root.canEdit
        spacing: root.quick ? 6 : 11
        Label {
            visible: root.fullSettings
            text: "主题＆音乐主体"
            color: root.theme.primaryText
            font.weight: Font.DemiBold
        }
        GridLayout {
            objectName: "visualPresetSelector"
            Layout.fillWidth: true
            columns: 2
            columnSpacing: 6
            rowSpacing: 6
            Repeater {
                model: ["pulse","flow","osu","nexus","aether","echo","rave"]
                ArtOption {
                    required property string modelData
                    required property int index
                    objectName: "preset-" + modelData
                    theme: root.theme
                    Layout.columnSpan: modelData === "pulse" ? 2 : 1
                    Layout.preferredHeight: root.presetHeight
                    emblem: true
                    sample: modelData
                    tint: ["#acb0ff","#76e6cb","#ff91bc","#ffdb73","#51def9","#b3dfbd","#eda3f4"][index]
                    text: ["Pulse · 脉冲","Flow · 流动","osu! · 律动圆环","Nexus · 织界","Aether · 以太","唱片世界","Rave · 狂欢"][index]
                    selected: root.values.visualPreset === modelData
                    onClicked: root.songScope
                        ? root.settingsViewModel.setSongValue("visualPreset", modelData)
                        : root.settingsViewModel.setVisualPreset(modelData)
                }
            }
        }
        PreferenceSwitch {
            id: coreRhythm
            objectName: "coreRhythmSwitch"
            theme: root.theme
            text: root.echo ? "Core 律动 · 唱片世界" : root.rave ? "镜球与灯光律动"
                  : root.filaments ? "节拍辅助与背景律动" : "Core 律动"
            checked: PresetPolicy.rhythmEnabled(root.values)
            Accessible.description: root.echo
                ? "仅对唱片世界生效。关闭后保留唱片旋转、动态背景和实时频谱。"
                : root.rave
                ? "有节拍分析时，镜球随拍收缩，Club 灯束交替亮起。关闭后保留镜球旋转和环境反光。"
                : root.values.visualPreset === "aether"
                ? "用节拍时间轴辅助震散并联动背景。关闭后粒子仍会响应实时频谱。"
                : root.filaments
                ? "用节拍时间轴辅助冲击并联动背景。关闭后丝线仍会响应实时频谱。"
                : "关闭后停止核心下沉、波纹和背景随音乐变化，保留背景动画、封面旋转和频谱。"
            onClicked: root.songScope
                ? root.settingsViewModel.setSongValue(root.echo ? "echoCoreRhythm" : "coreRhythm", checked)
                : root.echo ? root.settingsViewModel.setEcho("echoCoreRhythm", checked)
                : root.settingsViewModel.setCoreRhythm(checked)
            QonicTip { theme: root.theme; message: coreRhythm.Accessible.description }
        }
        PreferenceSwitch {
            theme: root.theme
            objectName: "showCoreArtworkSwitch"
            visible: !root.filaments && !root.rave
            text: "音乐核心显示专辑封面"
            checked: root.values.showCoreArtwork
            onClicked: root.songScope
                ? root.settingsViewModel.setSongValue("showCoreArtwork", checked)
                : root.settingsViewModel.setShowCoreArtwork(checked)
        }
        Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: root.theme.hairline }
        Label {
            visible: !root.quick && !root.filaments && !root.echo && !root.rave
            text: "频谱布局"
            color: root.theme.primaryText
            font.pixelSize: root.theme.typeBody
        }
        RowLayout {
            Layout.fillWidth: true
            visible: !root.filaments && !root.echo && !root.rave
            Label { visible: root.quick; text: "频谱"; color: root.theme.secondaryText }
            AppButton {
                Accessible.checkable: true
                Accessible.checked: selected
                Layout.preferredWidth: 1
                objectName: "spectrumOffRadioButton"
                text: "关闭频谱"
                theme: root.theme
                Layout.fillWidth: true
                selected: root.effectiveSpectrumStyle === "off"
                onClicked: if (!selected) root.setSpectrum("off")
            }
            AppButton {
                Accessible.checkable: true
                Accessible.checked: selected
                Layout.preferredWidth: 1
                objectName: "spectrumOrbitRadioButton"
                text: "环绕频谱"
                theme: root.theme
                Layout.fillWidth: true
                selected: root.effectiveSpectrumStyle === "orbit"
                onClicked: if (!selected) root.setSpectrum("orbit")
            }
        }

        Loader {
            Layout.fillWidth: true
            active: root.rave
            visible: active
            sourceComponent: RaveControls {
                theme: root.theme
                appearance: root.values
                settings: root.settingsViewModel
                songScope: root.songScope
            }
        }
        Loader {
            Layout.fillWidth: true
            active: root.echo
            visible: active
            sourceComponent: EchoControls {
                theme: root.theme
                appearance: root.values
                settings: root.settingsViewModel
                songScope: root.songScope
            }
        }
        Loader {
            Layout.fillWidth: true
            active: root.filaments
            visible: active
            sourceComponent: FilamentControls {
                theme: root.theme
                appearance: root.values
                settings: root.settingsViewModel
                songScope: root.songScope
            }
        }
        Label {
            visible: !root.quick || !root.theme.frostAvailable
            text: root.songScope ? "材质 · 跟随全局" : root.theme.frostAvailable ? "材质"
                  : root.theme.requestedMaterial === "frosted" ? "磨砂不可用，暂用透明" : "材质 · 磨砂不可用"
            Layout.fillWidth: true
            color: root.theme.primaryText
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: 6
            enabled: !root.songScope
            opacity: enabled ? 1 : .65
            Label { visible: root.quick; text: root.songScope ? "全局材质" : "材质"; color: root.theme.secondaryText }
            AppButton {
                Accessible.checkable: true
                Accessible.checked: selected
                Layout.preferredWidth: 1
                Layout.fillWidth: true
                objectName: "solidMode"
                theme: root.theme
                text: "实体"
                selected: root.theme.requestedMaterial === "solid"
                onClicked: root.settingsViewModel.setMaterial("solid")
            }
            AppButton {
                Accessible.checkable: true
                Accessible.checked: selected
                Layout.preferredWidth: 1
                Layout.fillWidth: true
                objectName: "glassMode"
                theme: root.theme
                text: "透明"
                selected: root.theme.requestedMaterial === "clear"
                onClicked: root.settingsViewModel.setMaterial("clear")
            }
            AppButton {
                Accessible.checkable: true
                Accessible.checked: selected
                Layout.preferredWidth: 1
                Layout.fillWidth: true
                objectName: "frostMode"
                theme: root.theme
                text: "磨砂"
                enabled: root.theme.frostAvailable
                selected: root.theme.requestedMaterial === "frosted"
                onClicked: root.settingsViewModel.setMaterial("frosted")
            }
        }

        Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: root.theme.hairline }
        Label {
            objectName: "independentCoreHint"
            visible: !root.supportsCoreSize && !root.echo && !root.rave
            Layout.fillWidth: true
            text: "osu! 圆盘随舞台自动适配，其他主题的尺寸偏好已保留。"
            color: root.theme.secondaryText
            font.pixelSize: 12
            wrapMode: Text.Wrap
        }
        ColumnLayout {
            visible: root.supportsCoreSize
            Layout.fillWidth: true
            spacing: 6
            RowLayout {
                Layout.fillWidth: true
                Label {
                    text: "音乐核心尺寸"
                    color: root.theme.primaryText
                    font.pixelSize: root.theme.typeBody
                }
                Label {
                    objectName: "coreSizeValue"
                    text: root.values.coreSize + "%"
                    color: root.theme.accent
                    font.weight: Font.DemiBold
                }
                Label {
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                    text: root.values.coreSize > root.maximumCorePercent
                          ? "当前限至 " + root.maximumCorePercent + "%" : ""
                    color: root.theme.secondaryText
                    font.pixelSize: 12
                }
                AppButton {
                    objectName: "resetCoreSize"
                    Layout.preferredWidth: 76
                    theme: root.theme
                    quiet: true
                    text: "恢复默认"
                    enabled: root.values.coreSize !== 100
                    onClicked: root.setSize(100)
                }
            }
            QonicSlider {
                objectName: "coreSizeSlider"
                Layout.fillWidth: true
                theme: root.theme
                Accessible.name: "音乐核心尺寸（百分比）"
                from: 70
                to: 150
                stepSize: 1
                snapMode: Slider.SnapAlways
                value: root.values.coreSize
                onMoved: root.setSize(Math.round(value))
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: 6
                Repeater {
                    model: [80, 100, 120, 140]
                    AppButton {
                        required property int modelData
                        required property int index
                        objectName: "coreSize-" + modelData
                        Layout.fillWidth: true
                        Layout.preferredWidth: 1
                        theme: root.theme
                        text: ["紧凑", "标准", "大型", "巨幕"][index]
                        Accessible.name: text + " " + modelData + "%"
                        Accessible.checkable: true
                        Accessible.checked: selected
                        QonicTip { message: parent.Accessible.name; theme: root.theme; requested: parent.hovered || parent.visualFocus }
                        selected: root.values.coreSize === modelData
                        onClicked: root.setSize(modelData)
                    }
                }
            }
        }

    }
    Label {
        id: environmentHeader
        objectName: "environmentHeading"
        visible: root.fullSettings
        Layout.topMargin: 16
        text: "背景环境＆舞台"
        color: root.theme.primaryText
        font.weight: Font.DemiBold
    }
    AppearanceScope {
        visible: root.fullSettings
        secondary: true
        theme: root.theme
        settings: root.settingsViewModel
        songScope: root.songScope
        onSelected: song => {
            if (song === root.songScope) return
            root.spatialScopeChanging()
            root.songScope = song
        }
    }
    EnvironmentControls {
        values: root.values
        compact: root.quick
        enabled: root.canEdit
        songScope: root.songScope
        visible: root.fullSettings || root.spatial
        Layout.fillWidth: true
        theme: root.theme
        settings: root.settingsViewModel
    }
}
