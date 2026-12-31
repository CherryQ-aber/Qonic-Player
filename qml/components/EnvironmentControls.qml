import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "EchoStyle.js" as EchoStyle

ColumnLayout {
    id: panel
    required property var theme
    required property var settings
    property bool songScope: false
    required property var values
    readonly property var prefs: !songScope && settings.globalAppearance
        ? settings.globalAppearance.environment : settings.environment
    function change(key, value) {
        if (songScope) settings.setSongValue(key, value)
        else settings.setEnvironment(key, value)
    }
    readonly property bool echo: values.visualPreset === "echo"
    readonly property bool rave: values.visualPreset === "rave"
    readonly property bool customStage: echo || rave
    readonly property bool beach: echo && values.echo.echoStyle === "beach"
    readonly property bool dynamic: !customStage && theme.environmentAvailable && prefs.kind !== "static"
    readonly property bool travel: prefs.kind === "geometry" || prefs.kind === "starfield"
    readonly property var studio: ({
        field: ["#27eada","#9762ff"], aurora: ["#45ffcd","#967aff"],
        geometry: ["#44a4ff","#746bff"], nebula: ["#51a9ef","#c46abc"],
        artwork: ["#e6ad83","#769bd5"], starfield: ["#a2d9ff","#948afa"]
    })[prefs.kind] || ["#65a3c9","#ce879d"]
    spacing: 9
    required property bool compact
    component SceneHeading: RowLayout {
        required property string title
        required property string caption
        Layout.fillWidth: true
        Label {
            Layout.fillWidth: true
            text: parent.title
            color: panel.theme.primaryText
            font.pixelSize: panel.theme.typeBody
        }
        Label {
            text: parent.caption
            color: panel.theme.secondaryText
            font.pixelSize: panel.theme.typeMetadata
        }
    }
    component SceneGrid: GridLayout {
        id: choices
        required property var keys
        required property var captions
        required property string setting
        required property string current
        readonly property bool scenery: setting === "kind"
        readonly property string caption: captions[keys.indexOf(current)] || ""
        Layout.fillWidth: true
        columnSpacing: 7
        rowSpacing: 7
        Repeater {
            model: choices.keys
            AppButton {
                id: choice
                required property string modelData
                required property int index
                objectName: (choices.scenery ? "environment-" : "composition-") + modelData
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                Layout.preferredWidth: 1
                Layout.preferredHeight: panel.compact ? 36 : 42
                theme: panel.theme
                text: choices.captions[index]
                selected: modelData === choices.current
                Accessible.name: text
                Accessible.checkable: true
                Accessible.checked: selected
                opacity: enabled ? 1 : .60
                onClicked: panel.change(choices.setting, modelData)
                background: Rectangle {
                    radius: 10
                    color: choice.theme.glass
                         ? choice.theme.interaction(choice.hovered, choice.pressed, choice.selected, false, false)
                         : choice.pressed ? choice.theme.pressed : choice.selected ? choice.theme.selected
                         : choice.hovered ? choice.theme.hover : choice.theme.well
                    border.color: choice.visualFocus ? choice.theme.primaryText
                                : choice.selected ? choice.theme.accent
                                : choice.hovered ? choice.theme.secondaryText : choice.theme.hairline
                    border.width: choice.visualFocus ? 2 : 1
                }
                contentItem: Item {
                    Row {
                        anchors.centerIn: parent
                        spacing: panel.compact ? 5 : 8
                        Loader {
                            anchors.verticalCenter: parent.verticalCenter
                            sourceComponent: choices.scenery ? swatch : layoutMark
                            active: choice.visible && (!choices.scenery || choice.width >= caption.implicitWidth + 30)
                            visible: active
                        }
                        Label {
                            id: caption
                            anchors.verticalCenter: parent.verticalCenter
                            text: choice.text
                            font.pixelSize: panel.compact ? 13 : 14
                            font.weight: choice.selected ? Font.DemiBold : Font.Normal
                            color: choice.selected ? choice.theme.accent : choice.theme.primaryText
                        }
                    }
                    Component {
                        id: swatch
                        CoverTile {
                            width: panel.compact ? 16 : 21
                            height: width
                            radius: width / 2
                            theme: choice.theme
                            showPlaceholder: false
                            decodeSize: 56
                            source: Qt.resolvedUrl("previews/" + choice.modelData + ".png")
                            Rectangle {
                                anchors.fill: parent
                                z: 1
                                radius: parent.radius
                                color: "transparent"
                                border.color: choice.theme.lightWash(.27)
                            }
                        }
                    }
                    Component {
                        id: layoutMark
                        SceneDiagram {
                            width: panel.compact ? 31 : 38
                            height: width * .56
                            mode: choice.modelData
                            ink: choice.selected ? choice.theme.accent : choice.theme.secondaryText
                        }
                    }
                }
            }
        }
    }
    ScenePreview {
        visible: !panel.customStage
        Layout.fillWidth: true
        Layout.preferredHeight: panel.compact ? 102 : panel.Window.height <= 720 ? 114 : 144
        theme: panel.theme
        environment: spaces.current
        composition: stages.current
        description: spaces.caption + "，" + stages.caption
    }
    SceneHeading {
        visible: panel.rave
        title: "Rave · 狂欢"
        caption: !panel.rave ? "" : panel.values.rave.raveScene === "club" ? "Club" : "Festival"
    }
    PreferenceSwitch {
        objectName: "raveAmbientSwitch"
        theme: panel.theme
        visible: panel.rave
        text: "动态灯光"
        checked: panel.rave && panel.values.rave.raveAmbient
        onClicked: panel.songScope ? panel.settings.setSongValue("raveAmbient", checked)
                                    : panel.settings.setRave("raveAmbient", checked)
    }
    PreferenceSwitch {
        objectName: "raveLyricsSwitch"
        theme: panel.theme
        visible: panel.rave
        text: "歌词模式 · 镜球置顶"
        checked: panel.rave && panel.values.rave.raveLyrics
        onClicked: panel.songScope ? panel.settings.setSongValue("raveLyrics", checked)
                                    : panel.settings.setRave("raveLyrics", checked)
    }
    Label {
        visible: panel.rave
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        color: panel.theme.secondaryText
        text: panel.rave && panel.settings.visualPreset === "rave"
              && panel.settings.raveLyricsVisible !== panel.values.rave.raveLyrics
            ? (!panel.songScope && (panel.settings.songOverrideKeys || []).includes("raveLyrics")
               ? "这首歌有独立的歌词设置，可在「仅当前歌曲」中修改。"
               : panel.settings.raveLyricsVisible ? "播放栏已临时开启歌词模式，镜球置顶。"
                                                   : "播放栏已临时关闭歌词模式，镜球居中。")
            : "开启后镜球移至顶部，歌词显示在下方。播放栏的「词」可临时切换。"
    }
    SceneHeading {
        visible: panel.echo
        title: "唱片世界"
        caption: panel.echo ? EchoStyle.get(panel.values.echo.echoStyle).title : ""
    }
    PreferenceSwitch {
        objectName: "echoAmbientSwitch"
        theme: panel.theme
        visible: panel.echo
        text: "动态背景"
        checked: panel.echo && panel.values.echo.echoAmbient
        onClicked: panel.songScope ? panel.settings.setSongValue("echoAmbient", checked)
                                    : panel.settings.setEcho("echoAmbient", checked)
    }
    PreferenceSwitch {
        objectName: "echoLyricsSwitch"
        theme: panel.theme
        visible: panel.echo
        text: "右侧显示歌词"
        checked: panel.echo && panel.values.echo.echoLyrics
        onClicked: panel.songScope ? panel.settings.setSongValue("echoLyrics", checked)
                                    : panel.settings.setEcho("echoLyrics", checked)
    }
    Label {
        visible: panel.echo
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        color: panel.theme.secondaryText
        text: !panel.theme.echoAvailable || (panel.beach && !panel.theme.echoBeachAvailable)
            || (panel.echo && EchoStyle.isWorld(panel.values.echo.echoStyle) && !panel.theme.echoWorldAvailable)
            || (panel.echo && panel.values.echo.echoStyle === "deep" && !panel.theme.echoDeepAvailable)
            || (panel.echo && panel.values.echo.echoStyle === "study" && !panel.theme.echoStudyAvailable)
            ? "当前渲染环境使用静态背景，已保留动效设置。"
            : panel.theme.reduced ? "已减少动态效果，暂时使用静态背景。"
            : "背景随风格切换，暂停时停留在当前画面。播放栏的歌词按钮可临时切换右侧歌词。"
    }
    SceneHeading {
        visible: !panel.customStage
        title: "空间环境"
        caption: spaces.caption
    }
    SceneGrid {
        id: spaces
        objectName: "environmentSelector"
        visible: !panel.customStage
        columns: 4
        keys: ["static","quiet","field","aurora","geometry","nebula","artwork","starfield"]
        captions: ["静态","静谧","共振场","极光","量子隧道","星云","封面环境","星海"]
        setting: "kind"
        current: panel.theme.environmentAvailable ? panel.prefs.kind : "static"
        enabled: panel.theme.environmentAvailable
    }
    SceneHeading {
        visible: !panel.customStage
        title: "舞台构图"
        caption: stages.caption + (panel.settings.temporaryComposition ? " · 临时" : "")
    }
    SceneGrid {
        id: stages
        visible: !panel.customStage
        objectName: "compositionSelector"
        columns: 3
        keys: ["center","environment","lyrics","panorama","minimal","spectrum"]
        captions: ["音乐主体","仅环境","歌词","全景","极简","频谱"]
        setting: "composition"
        current: panel.settings.temporaryComposition || panel.prefs.composition
    }
    RowLayout {
        Layout.fillWidth: true
        enabled: !panel.songScope
        opacity: enabled ? 1 : .65
        Label {
            text: panel.songScope ? "歌词归位 · 跟随全局" : "滚动歌词后自动归位"
            color: panel.theme.primaryText
            Layout.fillWidth: true
            elide: Text.ElideRight
        }
        ChoiceField {
            objectName: "lyricReturnSelector"
            theme: panel.theme
            Layout.preferredWidth: 138
            readonly property var delays: [3, 5, 8, 10, 0]
            model: ["3 秒", "5 秒", "8 秒", "10 秒", "仅手动归位"]
            currentIndex: delays.indexOf(panel.settings.lyricReturnSeconds ?? 5)
            Accessible.name: "滚动歌词后自动归位"
            onActivated: index => panel.settings.setLyricReturnSeconds(delays[index])
        }
    }
    RowLayout {
        Layout.fillWidth: true
        enabled: !panel.songScope
        opacity: enabled ? 1 : .65
        Label {
            text: panel.songScope ? "歌词字号 · 跟随全局" : "主舞台歌词字号"
            color: panel.theme.primaryText
            Layout.fillWidth: true
            elide: Text.ElideRight
        }
        Repeater {
            model: [75, 100, 120]
            AppButton {
                required property int index
                required property int modelData
                objectName: "lyricScale-" + modelData
                Layout.preferredWidth: 42
                theme: panel.theme
                text: ["小", "中", "大"][index]
                selected: (panel.settings.lyricScale ?? 75) === modelData
                Accessible.name: "主舞台歌词字号 · " + text
                Accessible.checkable: true
                Accessible.checked: selected
                onClicked: panel.settings.setLyricScale(modelData)
            }
        }
    }
    ColumnLayout {
        visible: !panel.customStage
        enabled: !panel.songScope
        opacity: enabled ? 1 : .65
        Layout.fillWidth: true
        spacing: 0
        PreferenceSwitch {
            objectName: "frequencyRipplesSwitch"
            theme: panel.theme
            text: panel.songScope ? "频段波纹 · 跟随全局" : "频段波纹"
            Accessible.description: rippleHint.text
            checked: panel.settings.frequencyRipples === true
            onClicked: panel.settings.setFrequencyRipples(checked)
        }
        Label {
            id: rippleHint
            Layout.fillWidth: true
            text: panel.values.coreRhythm === false ? "Core 律动已关闭，重新开启后恢复波纹设置。"
                                                    : "显示由低频与高频驱动的独立扩散波纹。"
            color: panel.theme.secondaryText
            font.pixelSize: panel.theme.typeMetadata
            wrapMode: Text.Wrap
        }
    }
    Label {
        Layout.fillWidth: true
        visible: !panel.customStage && !panel.theme.environmentAvailable
        text: "动态环境不可用，当前使用静态背景。"
        color: panel.theme.secondaryText
        wrapMode: Text.Wrap
    }
    RowLayout {
        visible: panel.dynamic
        Layout.fillWidth: true
        Label { Layout.preferredWidth: 84; text: "环境配色"; color: panel.theme.primaryText }
        ChoiceField {
            theme: panel.theme
            objectName: "environmentPalette"
            Layout.fillWidth: true
            previewKeys: keys
            previewColors: [panel.prefs.primary, panel.prefs.secondary, panel.theme.artworkAccent,
                            panel.theme.mixedColor(panel.theme.artworkSurface,panel.theme.artworkAccent,0.55),
                            panel.theme.stageAccent, panel.theme.artworkSurface, panel.studio[0], panel.studio[1]]
            readonly property var keys: ["studio","artwork","theme","custom"]
            model: ["环境原色","封面取色","界面主题","自定义"]
            currentIndex: keys.indexOf(panel.prefs.palette)
            Accessible.name: "环境配色"
            onActivated: function(index) { panel.change("palette",keys[index]) }
        }
    }
    Repeater {
        model: ["brightness","response","speed"]
        RowLayout {
            required property string modelData
            readonly property string caption: modelData === "brightness" ? "环境亮度"
                : modelData === "response" ? (panel.prefs.kind === "geometry" ? "发光响应强度"
                    : panel.prefs.kind === "starfield" ? "推进响应强度" : "音乐响应")
                : ({quiet:"呼吸速度",field:"流动速度",aurora:"光带速度",geometry:"通道速度",
                    nebula:"漂移速度",artwork:"纹理速度",starfield:"漂移速度"})[panel.prefs.kind] || "速度"
            visible: panel.dynamic
            Layout.fillWidth: true
            Label { Layout.preferredWidth: Math.max(84, implicitWidth); text: parent.caption; color: panel.theme.primaryText }
            QonicSlider {
                id: amount
                objectName: "environment-" + parent.modelData
                Layout.fillWidth: true
                theme: panel.theme
                Accessible.name: parent.caption
                from: 0
                to: 100
                stepSize: 1
                value: panel.prefs[parent.modelData]
                onMoved: panel.change(parent.modelData,Math.round(value))
            }
            Label {
                Layout.preferredWidth: 46
                horizontalAlignment: Text.AlignRight
                color: panel.theme.secondaryText
                text: parent.modelData === "speed" && !panel.travel ? (.25+.015*amount.value).toFixed(2)+"×"
                      : Math.round(amount.value)+"%"
            }
        }
    }

    ColorPairEditor {
        visible: panel.dynamic && panel.prefs.palette === "custom"
        theme: panel.theme
        prefs: panel.prefs
        onChange: (key,value) => panel.change(key,value)
    }
    AppButton {
        objectName: "resetEnvironmentProfile"
        visible: panel.dynamic
        Layout.fillWidth: true
        text: "恢复当前环境默认参数"
        theme: panel.theme
        onClicked: {
            const defaults = panel.settings.environmentDefaults(panel.prefs.kind)
            for (const key in defaults) panel.change(key,defaults[key])
        }
    }
    Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: panel.theme.border }
    Label { text: panel.songScope ? "切歌信息 · 跟随全局" : "切歌信息"; color: panel.theme.primaryText; font.weight: Font.DemiBold }
    RowLayout {
        enabled: !panel.songScope
        opacity: enabled ? 1 : .65
        Layout.fillWidth: true
        Label { Layout.preferredWidth: 84; text: "显示方式"; color: panel.theme.primaryText }
        ChoiceField {
            theme: panel.theme
            Layout.fillWidth: true
            readonly property var keys: ["overlay","stage","off"]
            model: ["左上角浮层","原有舞台文字","关闭"]
            currentIndex: keys.indexOf(panel.prefs.trackStyle)
            objectName: "trackStyleSelector"
            Accessible.name: "切歌信息"
            onActivated: function(index) { panel.change("trackStyle",keys[index]) }
        }
    }
    RowLayout {
        visible: panel.prefs.trackStyle !== "off"
        enabled: !panel.songScope
        opacity: enabled ? 1 : .65
        Layout.fillWidth: true
        Label { Layout.preferredWidth: 84; text: "停留时间"; color: panel.theme.primaryText }
        QonicSlider {
            theme: panel.theme
            Layout.fillWidth: true
            Accessible.name: "停留时间"
            from: 30; to: 60; stepSize: 5
            value: panel.prefs.hold
            onMoved: panel.change("hold",Math.round(value))
        }
        Label { text: (panel.prefs.hold/10).toFixed(1)+" 秒"; color: panel.theme.secondaryText }
    }
}
