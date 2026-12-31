import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "../components"

Item {
    id: root
    required property var theme
    required property var settingsViewModel
    required property var player
    property var library: null
    property var extension: null
    required property var extensionModel
    property var catalog: null
    readonly property bool hasAccount: !!catalog && !!catalog.account
    readonly property var sourcePanels: catalog && catalog.musicSources && catalog.musicSources.panels || ({})
    onHasAccountChanged: if (!hasAccount && category === 7) navigate(extensionsCategory)
    signal accountBrowseRequested()
    signal aboutRequested()
    property int category: 0
    readonly property int shortcutsCategory: 6
    readonly property int extensionsCategory: 9
    readonly property int interfaceAppearanceCategory: 10
    readonly property bool extensionReady: extensionLoader.status === Loader.Ready
    function openExtensions() { navigate(extensionsCategory) }
    function openShortcuts() { navigate(shortcutsCategory) }
    property bool appearanceExpanded: true
    readonly property bool appearanceActive: category === 2 || category === 5

    function scrollToCategory() {
        const flick = settingsScroll.contentItem
        flick.cancelFlick()
        // Both appearance entries align their heading ten pixels below the clip.
        let target = 0
        if (category === 2) target = theme.spaceLg - 10
        if (category === 5) target = appearance.spatialAnchor.mapToItem(flick.contentItem, 0, 0).y - 10
        flick.contentY = Math.max(0, Math.min(target, flick.contentHeight - flick.height))
    }
    // Different presets insert different controls above the second scope switch.
    // Track its viewport position through the layout pass, even when scrolled by hand.
    function holdSpatialScope() {
        const flick = settingsScroll.contentItem
        flick.cancelFlick()
        scopePlacement.anchorY = appearance.spatialAnchor.mapToItem(flick, 0, 0).y
        scopePlacement.restart()
    }
    function navigate(key) {
        scopePlacement.stop()
        scopePlacement.scrollFloor = 0
        // Only an explicit visit to a child should reopen a collapsed group.
        if (key === 2 || key === 5 || key === interfaceAppearanceCategory) appearanceExpanded = true
        if (category === key) Qt.callLater(scrollToCategory)
        else category = key
    }
    onCategoryChanged: {
        if (category === 5) spatialPlacement.restart()
        else {
            spatialPlacement.stop()
            Qt.callLater(scrollToCategory)
        }
        if (!theme.reduced) reveal.restart()
    }
    // On the first visit, callLater can still see the previous section's
    // contentHeight. Let one layout pass finish before mapping the anchor.
    FrameAnimation {
        id: spatialPlacement
        onTriggered: {
            if (currentFrame < 2) return
            stop()
            root.scrollToCategory()
        }
    }
    FrameAnimation {
        id: scopePlacement
        property real anchorY
        property real scrollFloor: 0
        function align() {
            const flick = settingsScroll.contentItem
            const target = appearance.spatialAnchor.mapToItem(flick.contentItem, 0, 0).y - anchorY
            // Keep the new position in bounds even when the new section is shorter.
            scrollFloor = Math.max(0, target)
            if (Math.abs(flick.contentY - scrollFloor) > 0.01)
                flick.contentY = scrollFloor
        }
        onTriggered: {
            align()
            if (currentFrame >= 2) stop()
        }
    }
    Connections {
        target: appearance.spatialAnchor
        enabled: scopePlacement.running
        function onYChanged() { scopePlacement.align() }
    }
    NumberAnimation {
        id: reveal
        target: settingsScroll
        property: "opacity"
        from: 0.46
        to: 1
        duration: root.theme.feedbackMs
    }

    // A light navigation rail. The settings themselves remain on the field.
    SoftGlassSurface {
        objectName: "settingsNavigationGlass"
        style: root.theme.interfaceStyle
        layerSpec: style.rail
        anchors.rightMargin: root.width - categoryList.width - root.theme.spaceSm
    }
    RowLayout {
        anchors.fill: parent
        spacing: root.theme.spaceLg
        ColumnLayout {
            id: categoryList
            readonly property bool compactTabs: root.height < (root.extension ? 640 : 590)
            Layout.alignment: Qt.AlignTop
            Layout.topMargin: root.theme.interfaceStyle.amount * Math.min(16, Math.max(0, root.height - implicitHeight - 6))
            Layout.preferredWidth: 186
            Layout.maximumWidth: 206
            spacing: compactTabs ? 4 : 7
            Label {
                text: "设置"
                Layout.leftMargin: 14
                Layout.bottomMargin: categoryList.compactTabs ? 8 : 18
                color: root.theme.primaryText
                font.pixelSize: root.theme.typeSection
            }
            Repeater {
                model: [
                    { key: 0, name: "常规与窗口", icon: "window" },
                    { key: 1, name: "播放与音频", icon: "audio" },
                    { key: root.shortcutsCategory, name: "快捷键", icon: "keyboard" },
                    { key: -1, name: "外观", icon: "visual" },
                    { key: 2, name: "主题＆音乐主体" },
                    { key: 5, name: "背景环境＆舞台" },
                    { key: root.interfaceAppearanceCategory, name: "软件外观" },
                    { key: 3, name: "高级 · 节奏分析", icon: "settings" },
                    { key: 4, name: "音乐库", icon: "library" },
                ].concat(root.hasAccount ? [{ key: 7, name: root.catalog.accountTitle, icon: "artists" }] : []).concat([
                    { key: root.extensionsCategory, name: "扩展管理", icon: "extensions" }
                ]).concat(root.extension ? [{ key: 8, name: root.extension.title, icon: "audio" }] : [])
                AppButton {
                    id: tab
                    required property var modelData
                    objectName: modelData.key === -1 ? "appearanceGroup" : "settingsCategory-" + modelData.key
                    visible: !!modelData.icon || root.appearanceExpanded
                    Layout.fillWidth: true
                    // In glass mode, indent child labels inside the same highlight as the main tabs.
                    readonly property int childIndent: modelData.icon ? 0 : 30
                    Layout.leftMargin: Math.round(childIndent * (1 - root.theme.interfaceStyle.amount))
                    leftInset: root.theme.spaceSm * root.theme.interfaceStyle.amount
                    theme: root.theme
                    text: modelData.name
                    quiet: true
                    implicitHeight: categoryList.compactTabs ? (modelData.icon ? 35 : 31) : (modelData.icon ? 43 : 37)
                    contentItem: Row {
                        leftPadding: 14 + tab.childIndent - tab.Layout.leftMargin
                        spacing: 12
                        Glyph {
                            visible: !!tab.modelData.icon
                            kind: tab.modelData.icon || ""
                            ink: tab.foreground
                            anchors.verticalCenter: parent.verticalCenter
                        }
                        Label {
                            anchors.verticalCenter: parent.verticalCenter
                            text: tab.text
                            color: tab.foreground
                            font.pixelSize: 14
                        }
                    }
                    Glyph {
                        visible: tab.modelData.key === -1
                        anchors.right: parent.right
                        anchors.rightMargin: 12
                        anchors.verticalCenter: parent.verticalCenter
                        kind: "down"
                        rotation: root.appearanceExpanded ? 0 : -90
                        ink: tab.foreground
                    }
                    selected: modelData.key === root.category
                              || (modelData.key === -1 && !root.appearanceExpanded
                                  && (root.appearanceActive || root.category === root.interfaceAppearanceCategory))
                    onClicked: {
                        if (modelData.key === -1) root.appearanceExpanded = !root.appearanceExpanded
                        else root.navigate(modelData.key)
                    }
                }
            }
        }
        QonicScrollView {
            theme: root.theme
            id: settingsScroll
            objectName: "settingsScroll"
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.maximumWidth: 880
            clip: true
            contentWidth: availableWidth
            contentHeight: Math.max(sections.implicitHeight,
                                    root.appearanceActive ? scopePlacement.scrollFloor + availableHeight : 0)
            // Keep the editor alive so switching categories never discards a draft.
            ColumnLayout {
                id: sections
                width: settingsScroll.availableWidth - root.theme.spaceLg
                SettingsSection {
                    visible: root.category === root.extensionsCategory
                    title: "扩展管理"
                    theme: root.theme
                    Loader {
                        id: extensionLoader
                        Layout.fillWidth: true
                        active: root.visible && root.enabled && root.category === root.extensionsCategory
                        sourceComponent: ExtensionManager {
                            theme: root.theme
                            manager: root.extensionModel
                            onReturnToTop: Qt.callLater(root.scrollToCategory)
                        }
                    }
                }
                SettingsSection {
                    visible: !!root.extension && root.category === 8
                    title: root.extension ? root.extension.title : ""
                    theme: root.theme
                    Loader {
                        Layout.fillWidth: true
                        active: !!root.extension && root.category === 8
                        Component.onCompleted: {
                            if (root.extension)
                                setSource(root.extension.panelUrl, {theme: root.theme, manager: root.extension})
                        }
                    }
                }
                SettingsSection {
                    visible: root.category === 7 && root.hasAccount
                    title: root.hasAccount ? root.catalog.accountTitle : ""
                    theme: root.theme
                    SourcePanel {
                        id: sourceSettings
                        Layout.fillWidth: true
                        active: root.visible && root.category === 7 && root.hasAccount
                        panel: root.sourcePanels.settings || null
                        initial: () => ({theme: Qt.binding(() => root.theme), catalog: root.catalog})
                        Connections {
                            target: sourceSettings.item
                            function onBrowseRequested() { root.accountBrowseRequested() }
                        }
                    }
                }
                SettingsSection {
                    visible: root.category === root.shortcutsCategory
                    title: "快捷键"
                    theme: root.theme
                    Loader {
                        Layout.fillWidth: true
                        active: root.category === root.shortcutsCategory
                        sourceComponent: ShortcutSettings {
                            theme: root.theme
                            shortcuts: root.settingsViewModel.shortcuts
                        }
                    }
                }
                SettingsSection {
                    visible: root.category === 4
                    title: "音乐库"
                    theme: root.theme
                    MusicSources { theme: root.theme; library: root.library }
                    LibrarySafety { settings: true; library: root.library; theme: root.theme }
                    Label {
                        text: "歌曲黑名单  ·  " + blocked.count
                        font.weight: Font.DemiBold
                        color: root.theme.primaryText
                        Layout.topMargin: 18
                    }
                    Label {
                        text: "按文件路径排除。解除后可重新扫描或手动添加，原有歌单和收藏不会自动恢复。"
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        color: root.theme.secondaryText
                    }
                    ListView {
                        id: blocked
                        objectName: "blockedSongsList"
                        model: root.category === 4 && root.library ? root.library.blockedSongs || [] : []
                        visible: count > 0
                        Layout.fillWidth: true
                        Layout.preferredHeight: Math.min(5, count) * 56
                        clip: true
                        ScrollBar.vertical: QonicScrollBar { theme: root.theme }
                        delegate: RowLayout {
                            required property var modelData
                            width: blocked.width - 16
                            height: 56
                            ColumnLayout {
                                Layout.fillWidth: true
                                Label {
                                    text: modelData.title
                                    textFormat: Text.PlainText
                                    color: root.theme.primaryText
                                    Layout.fillWidth: true
                                    elide: Text.ElideRight
                                }
                                Label {
                                    text: modelData.path
                                    textFormat: Text.PlainText
                                    color: root.theme.secondaryText
                                    Layout.fillWidth: true
                                    elide: Text.ElideMiddle
                                    HoverHandler { id: pathHover }
                                    QonicTip { message: parent.text; theme: root.theme; requested: pathHover.hovered && parent.truncated }
                                }
                            }
                            AppButton {
                                objectName: "unblockSong"
                                theme: root.theme
                                text: "解除"
                                enabled: !root.library.isScanning
                                onClicked: root.library.unblockSong(modelData.path)
                            }
                        }
                    }
                }
                SettingsSection {
                    visible: root.category === 0
                    title: "常规与窗口"
                    theme: root.theme
                    Label {
                        text: "关闭按钮行为"
                        color: root.theme.primaryText
                        font.pixelSize: root.theme.typeBody
                        font.weight: Font.DemiBold
                    }
                    ChoiceField {
                        objectName: "closeBehaviorSelector"
                        Accessible.name: "关闭按钮行为"
                        theme: root.theme
                        Layout.fillWidth: true
                        model: ["退出程序", "最小化到系统托盘"]
                        readonly property var keys: ["exit_application", "close_to_tray"]
                        currentIndex: keys.indexOf(root.settingsViewModel.closeBehavior)
                        onActivated: function(index) { root.settingsViewModel.setCloseBehavior(keys[index]) }
                    }
                    ColumnLayout {
                        Layout.topMargin: root.theme.spaceMd
                        Layout.fillWidth: true
                        spacing: root.theme.spaceSm
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: root.theme.spaceSm
                            PreferenceSwitch {
                                id: startupSwitch
                                objectName: "awakeningEnabled"
                                Layout.fillWidth: true
                                theme: root.theme
                                text: "启动动画 · 唱片声纹"
                                Accessible.description: "启动时准备当前主题和首屏，支持自动进入或点击进入"
                                checked: root.settingsViewModel.environment.awakening === "on"
                                onClicked: root.settingsViewModel.setEnvironment("awakening", checked ? "on" : "off")
                            }
                            AppButton {
                                objectName: "awakeningPreview"
                                Layout.preferredWidth: 86
                                theme: root.theme
                                text: "预览"
                                glyph: "play"
                                enabled: !root.theme.reduced
                                Accessible.name: "预览唱片声纹启动动画"
                                onClicked: root.settingsViewModel.startupPreviewRequested()
                            }
                        }
                        SlidingTabs {
                            id: entryMode
                            objectName: "awakeningEntry"
                            Layout.fillWidth: true
                            Layout.preferredHeight: 36
                            theme: root.theme
                            leftName: "awakeningEntryAuto"
                            rightName: "awakeningEntryClick"
                            leftText: "自动进入"
                            rightText: "点击进入"
                            rightSelected: root.settingsViewModel.environment.awakeningEntry === "click"
                            onRequested: right => root.settingsViewModel.setEnvironment(
                                "awakeningEntry", right ? "click" : "auto")
                        }
                        Label {
                            Layout.fillWidth: true
                            text: root.theme.reduced ? "已开启减少动态效果，启动时将跳过动画。"
                                  : !startupSwitch.checked ? "启动动画已关闭。可以先预览，开启后下次启动时生效。"
                                  : entryMode.rightSelected ? "准备好后，点击画面任意位置或按回车、空格进入。"
                                  : "首屏准备好后自动进入。点击画面或按回车、空格可提前跳过。"
                            wrapMode: Text.Wrap
                            color: root.theme.mutedText
                            font.pixelSize: root.theme.typeMetadata
                        }
                    }
                    MiniAppearance {
                        Layout.topMargin: root.theme.spaceMd
                        Layout.fillWidth: true
                        settings: root.settingsViewModel
                        theme: root.theme
                    }
                }
                SettingsSection {
                    visible: root.category === 0
                    title: "关于 Qonic"
                    theme: root.theme
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: root.theme.spaceMd
                        Glyph { kind: "brand"; ink: root.theme.mint }
                        Label {
                            Layout.fillWidth: true
                            text: typeof qonicUpdates !== "undefined" && qonicUpdates && qonicUpdates.view.badge
                                  ? "有新版本可用" : "版本、自动检查与更新日志"
                            color: root.theme.primaryText
                            font.pixelSize: root.theme.typeControl
                            wrapMode: Text.Wrap
                        }
                        AppButton {
                            objectName: "settingsSoftwareUpdate"
                            text: "软件更新"
                            theme: root.theme
                            onClicked: root.aboutRequested()
                        }
                    }
                }

                SettingsSection {
                    visible: root.category === 1
                    title: "播放与音频"
                    theme: root.theme
                    Label {
                        Layout.fillWidth: true
                        visible: root.player.hasPlaybackError
                        text: root.player.lastErrorMessage
                        color: root.theme.error
                        wrapMode: Text.Wrap
                    }
                    Label {
                        text: "双击歌曲行为"
                        color: root.theme.primaryText
                        font.pixelSize: root.theme.typeBody
                        font.weight: Font.DemiBold
                    }
                    ChoiceField {
                        objectName: "doubleClickPolicySelector"
                        Accessible.name: "双击歌曲行为"
                        theme: root.theme
                        Layout.fillWidth: true
                        model: ["替换当前播放上下文并播放", "加入当前队列并播放"]
                        readonly property var keys: ["replace_context", "add_to_queue_and_play"]
                        currentIndex: keys.indexOf(root.settingsViewModel.doubleClickPolicy)
                        onActivated: function(index) { root.settingsViewModel.setDoubleClickPolicy(keys[index]) }
                    }
                    Label {
                        text: "音频输出"
                        Layout.topMargin: root.theme.spaceLg
                        font.weight: Font.DemiBold
                        color: root.theme.primaryText
                    }
                    ChoiceField {
                        theme: root.theme
                        objectName: "settingsOutput"
                        Accessible.name: "当前输出设备"
                        QonicTip { message: parent.displayText; theme: root.theme; requested: parent.hovered }
                        Layout.fillWidth: true
                        model: root.player.outputDevices
                        textRole: "displayName"
                        enabled: root.player.hasOutputDevices
                        currentIndex: root.player.currentOutputDeviceIndex
                        displayText: enabled && currentIndex >= 0 ? currentText : "没有可用设备"
                        onActivated: function(index) {
                            const device = root.player.outputDevices[index]
                            if (device) root.player.selectOutputDevice(device.deviceId)
                        }
                    }
                    Label {
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        text: "音量与静音可直接在底部播放栏调整。"
                        color: root.theme.secondaryText
                    }
                }

                SettingsSection {
                    visible: root.category === 1 && !!root.catalog && !!root.catalog.features.quality
                    theme: root.theme
                    title: root.catalog ? root.catalog.platformName + " · 音质与节奏" : ""
                    SourcePanel {
                        Layout.fillWidth: true
                        active: visible
                        panel: root.sourcePanels.quality || null
                        initial: () => ({theme: Qt.binding(() => root.theme), catalog: root.catalog})
                    }
                }

                SettingsSection {
                    visible: root.category === root.interfaceAppearanceCategory
                    title: "软件外观"
                    theme: root.theme
                    RowLayout {
                        id: interfaceChoices
                        Layout.fillWidth: true
                        spacing: root.theme.spaceLg
                        Repeater {
                            model: interfaceChoices.visible ? root.settingsViewModel.interfaceAppearances : []
                            ArtOption {
                                required property var modelData
                                objectName: "interfaceAppearance-" + modelData.key
                                theme: root.theme
                                sample: "library-" + modelData.key
                                        + (modelData.key === "softGlass" && !root.theme.interfaceStyle.adaptiveBars
                                           ? "-dark" : "")
                                text: modelData.title
                                Layout.preferredHeight: 29 + Math.max(60, (width - 12) / 1.6)
                                selected: root.settingsViewModel.interfaceAppearance === modelData.key
                                QonicTip { theme: root.theme; message: "也可右键点击顶栏的「音乐库」切换软件外观。" }
                                onClicked: if (!selected) root.settingsViewModel.setInterfaceAppearance(modelData.key)
                            }
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Layout.topMargin: root.theme.spaceXs
                        spacing: root.theme.spaceMd
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: root.theme.spaceXs
                            Label {
                                text: "玻璃底色"
                                color: root.theme.primaryText
                                font.pixelSize: root.theme.typeBody
                                font.weight: Font.DemiBold
                            }
                            Label {
                                Layout.fillWidth: true
                                text: barTintTabs.saveFailed ? "底色未能保存，请重试。"
                                      : !barTintTabs.enabled ? "选择「柔边玻璃」后可以更换底色。"
                                      : root.settingsViewModel.barTint === "auto"
                                        ? "亮背景用白色，暗背景用黑蓝。封面背景随歌曲切换。"
                                      : root.settingsViewModel.barTint === "dark"
                                        ? "顶栏、播放器和两侧面板沿用原版黑蓝玻璃。"
                                      : "顶栏、播放器和两侧面板随场景明暗调整白色浓度。"
                                color: barTintTabs.saveFailed ? root.theme.error : root.theme.secondaryText
                                wrapMode: Text.Wrap
                            }
                        }
                        BarTintTabs {
                            id: barTintTabs
                            objectName: "barTintTabs"
                            theme: root.theme
                            settings: root.settingsViewModel
                        }
                    }
                    Rectangle {
                        Layout.fillWidth: true
                        implicitHeight: 1
                        color: root.theme.hairline
                    }
                    Loader {
                        Layout.fillWidth: true
                        active: interfaceChoices.visible
                        sourceComponent: AccentColorSettings {
                            theme: root.theme
                            settings: root.settingsViewModel
                        }
                    }
                }

                SettingsSection {
                    visible: root.appearanceActive
                    title: "沉浸外观"
                    theme: root.theme
                    VisualControls {
                        id: appearance
                        fullSettings: true
                        onSpatialScopeChanging: root.holdSpatialScope()
                        Layout.fillWidth: true
                        theme: root.theme
                        settingsViewModel: root.settingsViewModel
                    }
                }

                SettingsSection {
                    visible: root.category === 3
                    title: "高级 · 节奏分析"
                    theme: root.theme
                    Label {
                        Layout.fillWidth: true
                        text: "当前运行：" + root.settingsViewModel.rhythmRuntimeText
                        wrapMode: Text.Wrap
                        color: root.theme.primaryText
                    }
                    Label {
                        Layout.fillWidth: true
                        visible: text.length > 0
                        text: root.settingsViewModel.rhythmStartupWarning
                        wrapMode: Text.Wrap
                        color: root.theme.secondaryText
                    }
                    Label {
                        text: "分析引擎"
                        color: root.theme.primaryText
                        font.weight: Font.DemiBold
                    }
                    ChoiceField {
                        theme: root.theme
                        id: rhythmEngineSelector
                        objectName: "rhythmEngineSelector"
                        Layout.fillWidth: true
                        model: ["Beat This! / DBN · 推荐", "Librosa · 兼容模式"]
                        currentIndex: root.settingsViewModel.rhythmConfig.engine === "librosa" ? 1 : 0
                        Accessible.name: "节奏分析引擎"
                    }
                    Label {
                        Layout.fillWidth: true
                        text: rhythmEngineSelector.currentIndex === 0
                              ? (root.settingsViewModel.bundledRhythm
                                 ? "使用随附的 Beat This! / DBN 和 Final0 模型。移动程序时请保留完整目录。"
                                 : "请选择已安装 Beat This! 1.1.0 和 DBN 依赖的独立 Python 环境及 Final0 模型。没有这些文件时可手动选择 Librosa，播放和频谱不受影响。")
                              : "Librosa 使用播放器环境，无需外部模型。正式结果可导出，手动校准需要 Beat This! / DBN。"
                        color: root.theme.secondaryText
                        wrapMode: Text.Wrap
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        visible: !root.settingsViewModel.bundledRhythm && rhythmEngineSelector.currentIndex === 0
                        LibrarySearchField {
                            showSearchIcon: false
                            theme: root.theme
                            id: rhythmPythonPath
                            objectName: "rhythmPythonPath"
                            Layout.fillWidth: true
                            text: root.settingsViewModel.rhythmConfig.interpreter
                            placeholderText: "Beat This! 环境的 python.exe"
                            Accessible.name: "独立 Python 解释器"
                            selectByMouse: true
                        }
                        AppButton {
                            theme: root.theme
                            text: "浏览"
                            Accessible.name: "选择独立 Python 解释器"
                            onClicked: rhythmPythonDialog.open()
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        visible: !root.settingsViewModel.bundledRhythm && rhythmEngineSelector.currentIndex === 0
                        LibrarySearchField {
                            showSearchIcon: false
                            theme: root.theme
                            id: rhythmCheckpointPath
                            objectName: "rhythmCheckpointPath"
                            Layout.fillWidth: true
                            text: root.settingsViewModel.rhythmConfig.checkpoint
                            placeholderText: "Final0 模型文件"
                            Accessible.name: "Final0 模型文件"
                            selectByMouse: true
                        }
                        AppButton {
                            theme: root.theme
                            text: "浏览"
                            Accessible.name: "选择 Final0 模型文件"
                            onClicked: rhythmCheckpointDialog.open()
                        }
                    }
                    FileDialog {
                        id: rhythmPythonDialog
                        title: "选择 Beat This! 独立 Python 解释器"
                        fileMode: FileDialog.OpenFile
                        onAccepted: rhythmPythonPath.text = root.settingsViewModel.rhythmLocalPath(selectedFile)
                    }
                    FileDialog {
                        id: rhythmCheckpointDialog
                        title: "选择 Final0 模型文件"
                        fileMode: FileDialog.OpenFile
                        onAccepted: rhythmCheckpointPath.text = root.settingsViewModel.rhythmLocalPath(selectedFile)
                    }
                    AppButton {
                        theme: root.theme
                        implicitWidth: 190
                        objectName: "saveRhythmConfigButton"
                        text: "保存配置（重启后生效）"
                        onClicked: {
                            const error = root.settingsViewModel.saveRhythmConfig(
                                rhythmEngineSelector.currentIndex === 0 ? "phase12" : "librosa",
                                rhythmPythonPath.text, rhythmCheckpointPath.text)
                            rhythmSaveFeedback.text = error || "已保存。请完全退出播放器（含托盘）后重新启动。"
                        }
                    }
                    Label {
                        id: rhythmSaveFeedback
                        objectName: "rhythmSaveFeedback"
                        Layout.fillWidth: true
                        visible: text.length > 0
                        text: ""
                        color: root.theme.primaryText
                        wrapMode: Text.Wrap
                    }
                }

            }
        }
        Item { Layout.fillWidth: true; Layout.maximumWidth: Math.max(0, root.width - 1110) }
    }

    DropArea {
        id: extensionDrop
        objectName: "extensionFileDrop"
        x: settingsScroll.x
        y: settingsScroll.y
        width: settingsScroll.width
        height: settingsScroll.height
        enabled: root.visible && root.enabled && root.category === root.extensionsCategory
                 && !!root.extensionModel && !root.extensionModel.busy && !root.extensionModel.packageReview.id
        function accepts(event) {
            return event.hasUrls && event.urls.length === 1
                    && event.urls[0].toString().toLowerCase().endsWith(".qonicext")
        }
        onEntered: function(drag) { drag.accepted = accepts(drag) }
        onDropped: function(drop) {
            if (accepts(drop)) {
                drop.accept(Qt.CopyAction)
                root.extensionModel.inspectPackage(drop.urls[0])
                Qt.callLater(root.scrollToCategory)
            }
        }
        Rectangle {
            anchors.fill: parent
            visible: extensionDrop.containsDrag
            color: root.theme.selected
            border.color: root.theme.accent
            radius: root.theme.rowRadius
            Label {
                anchors.centerIn: parent
                // Soft Glass selection is translucent. Keep the prompt legible over the offer list.
                padding: root.theme.spaceMd
                leftPadding: root.theme.spaceLg
                rightPadding: root.theme.spaceLg
                background: Rectangle {
                    color: root.theme.panel
                    radius: root.theme.rowRadius
                    border.color: root.theme.hairline
                }
                text: "松开以检查扩展包"
                color: root.theme.primaryText
                font.pixelSize: root.theme.typeSection
            }
        }
    }

    component SettingsSection: Item {
        id: sectionRoot
        required property string title
        required property var theme
        default property alias contentData: sectionContent.data
        Layout.fillWidth: true
        implicitHeight: sectionContent.implicitHeight + sectionRoot.theme.spaceLg * 2

        ColumnLayout {
            id: sectionContent
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: sectionRoot.theme.spaceLg
            spacing: sectionRoot.theme.spaceMd

            Label {
                text: sectionRoot.title
                color: sectionRoot.theme.primaryText
                font.pixelSize: 18
                Layout.bottomMargin: 12
                font.weight: Font.DemiBold
            }
            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: sectionRoot.theme.hairline }
        }
    }
}
