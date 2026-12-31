import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: bar
    required property var settings
    required property var theme
    required property bool songScope
    property bool secondary: false
    property bool quick: false
    readonly property string error: settings.songAppearanceError || ""
    readonly property bool available: settings.songAppearanceAvailable === true
    readonly property int count: settings.songOverrideCount || 0
    readonly property string title: settings.songAppearanceTitle || ""
    readonly property var captions: ({
        visualPreset: "视觉主题", coreSize: "核心尺寸", showCoreArtwork: "专辑封面", coreRhythm: "Core 律动",
        nexusCount: "丝线数量", nexusThickness: "环体厚度", nexusSeparation: "空间分离",
        nexusSpeed: "丝线转速", nexusInner: "内部丝线亮度", nexusWave: "自主扰动",
        nexusParticles: "粒子亮度", nexusGlow: "辉光强度", nexusResponse: "张力强度", nexusPulse: "弹性脉冲",
        nexusBass: "低频支撑", nexusRecovery: "回收速度", nexusPropagation: "波动传导",
        nexusLocal: "局部形变", nexusDetail: "高频细节", nexusStereo: "双声道响应",
        nexusPalette: "织界配色", nexusPrimary: "织界主色", nexusSecondary: "织界辅助色",
        aetherCount: "以太轨迹数量", aetherThickness: "帷幕宽度", aetherSeparation: "空间纵深",
        aetherSpeed: "曲面流速", aetherInner: "内层亮度", aetherWave: "曲面褶皱",
        aetherParticles: "粒子亮度", aetherGlow: "以太辉光强度", aetherScatter: "震散强度",
        aetherDispersion: "粒子松散度", aetherReturnMs: "自然归位",
        aetherPalette: "以太配色", aetherPrimary: "以太主色", aetherSecondary: "以太辅助色",
        echoStyle: "唱片世界场景", echoSize: "唱片大小", echoRotation: "唱片转速", echoImpact: "沉击强度",
        echoIntensity: "涟漪强度", echoSpeed: "传播速度", echoSoftness: "涟漪柔和度",
        echoImpactEnabled: "唱片沉击", echoHeight: "弧形频谱高度", echoSpectrum: "弧形频谱",
        echoHalfSpeed: "沉击半速", echoRipples: "节拍涟漪", echoLyrics: "唱片世界歌词",
        echoAmbient: "唱片世界动态背景",
        raveScene: "Rave 场景", raveSize: "镜球大小", raveRotation: "镜球转速",
        raveImpact: "镜球沉击", raveLights: "灯光强度", raveLyrics: "Rave 歌词",
        raveAmbient: "舞池动态灯光",
        spectrumStyle: "频谱布局", echoCoreRhythm: "唱片世界 Core 律动", composition: "舞台构图",
        kind: "空间环境", palette: "环境配色", primary: "主色", secondary: "辅助色",
        brightness: "环境亮度", response: "音乐响应", speed: "流动速度"
    })
    signal selected(bool song)
    Layout.fillWidth: true
    spacing: 5
    onTitleChanged: actions.close()
    onVisibleChanged: if (!visible) actions.close()

    SlidingTabs {
        visible: !bar.quick
        objectName: bar.secondary ? "spaceScopeTabs" : "appearanceScopeTabs"
        Layout.fillWidth: true
        implicitHeight: bar.theme.controlHeight
        theme: bar.theme
        leftName: bar.secondary ? "spaceGlobalScope" : "appearanceGlobalScope"
        leftText: "全局外观"
        rightName: bar.secondary ? "spaceSongScope" : "appearanceSongScope"
        rightText: "仅当前歌曲" + (bar.count ? " · " + bar.count : "")
        rightSelected: bar.songScope
        rightEnabled: bar.available
        rightHint: bar.available ? "为《" + bar.title + "》设置外观" : "请先播放音乐库中的歌曲"
        onRequested: song => bar.selected(song)
    }

    Item {
        // Reserve one line in either scope so both sections keep the same vertical anchor.
        Layout.fillWidth: true
        implicitHeight: more.implicitHeight
        Label {
            id: summary
            objectName: bar.secondary ? "spaceScopeSummary" : "appearanceScopeSummary"
            anchors.verticalCenter: parent.verticalCenter
            width: Math.min(implicitWidth, Math.max(0, parent.width - (more.visible ? more.width + 6 : 0)))
            textFormat: Text.PlainText
            text: bar.error || (bar.songScope
                  ? (!bar.available ? "请先播放音乐库中的歌曲"
                     : (bar.count ? bar.title + "  ·  " + (bar.quick ? bar.count + " 项 · " : "")
                                    + bar.settings.songOverrideKeys.map(k => bar.captions[k]).join("、")
                                    : bar.title + "  ·  全部跟随全局"))
                  : bar.count ? "当前歌曲有 " + bar.count + " 项单独设置，不随全局变化"
                              : "适用于所有跟随全局外观的歌曲")
            color: bar.error ? bar.theme.error : bar.theme.secondaryText
            font.pixelSize: 12
            elide: Text.ElideRight
            HoverHandler { id: hover }
            QonicTip { theme: bar.theme; requested: hover.hovered && parent.truncated; message: parent.text }
        }
        AppButton {
            id: more
            objectName: bar.secondary ? "spaceAppearanceMenu" : "songAppearanceMenu"
            theme: bar.theme
            visible: bar.songScope && bar.available
            anchors.verticalCenter: parent.verticalCenter
            x: bar.quick ? parent.width - width : summary.width + 6
            implicitWidth: bar.quick ? 36 : 32
            implicitHeight: bar.quick ? 30 : 26
            quiet: !bar.quick
            glyph: "more"
            iconOnly: true
            text: "保存本曲外观或恢复全局"
            Accessible.name: text
            QonicTip { theme: bar.theme; message: parent.text }
            onClicked: actions.popupAtAnchor(more)
            onVisibleChanged: if (!visible && actions) actions.close()
        }
    }
    QonicMenu {
        id: actions
        theme: bar.theme
        QonicMenuItem {
            objectName: "saveSongAppearance"
            theme: bar.theme
            text: "保存当前效果为本曲外观"
            onTriggered: bar.settings.saveSongAppearance()
        }
        QonicMenuItem {
            objectName: "clearSongAppearance"
            theme: bar.theme
            text: "全部恢复跟随全局"
            enabled: bar.count > 0
            onTriggered: bar.settings.clearSongAppearance()
        }
        QonicMenuSeparator { theme: bar.theme; visible: bar.count > 0 }
        Repeater {
            model: bar.settings.songOverrideKeys || []
            QonicMenuItem {
                required property string modelData
                objectName: "inherit-" + modelData
                theme: bar.theme
                text: (bar.captions[modelData] || modelData) + "  ·  恢复跟随全局"
                onTriggered: {
                    // Removing the key rebuilds the menu delegate immediately.
                    const key = modelData
                    actions.close()
                    bar.settings.resetSongValue(key)
                }
            }
        }
    }
}
