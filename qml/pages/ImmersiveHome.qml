import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs
import "../components"
import "../components/VisualPresetPolicy.js" as PresetPolicy

Item {
    id: root
    readonly property var sourceAccount: typeof externalCatalog !== "undefined" && externalCatalog && externalCatalog.musicSources ? externalCatalog.musicSources.platform : null
    required property var theme
    property var stageTheme: theme
    required property var viewModel
    required property var presentationState
    required property var libraryViewModel
    required property var visualAnalysisState
    required property var rhythmAnalysisState
    required property var settingsViewModel
    property bool bannerActive: false
    property string composition: "center"
    readonly property bool spectrumStage: composition === "spectrum"
    readonly property bool panorama: composition === "panorama"
    readonly property bool splitStage: panorama && stageBoundary >= 640
    property bool environmentOnly: composition !== "center" && !panorama
    property bool showStageLabels: true
    property bool backdropVisible: true
    property bool leftInsetActive: false
    property var desktop
    property var ecosystem
    property var extension: null
    signal coreStrike(int serial)
    signal appearanceRequested(bool spatial)
    signal rhythmSettingsRequested()
    property int detailPane: 0
    property var resumeInfo: null
    Connections {
        target: sourceAccount && sourceAccount.artist || null
        function onAbandoned() { root.resumeInfo = null }
    }
    readonly property bool calibrationPreview: requestedKey === "details" && detailPane === 1
    readonly property bool comparing: presentationState.activeContext === "visual" || calibrationPreview
    readonly property real panelWidth: Math.min(theme.sessionPanelWidth, width - 280)
    readonly property real stageWidth: width - (hasContext ? panelWidth + theme.panelGap : 0)
    readonly property bool queueSearchFocused: root.requestedKey === "queue"
        && !!contextLoader.item && !!contextLoader.item.searchFocused
    function focusQueue() {
        if (root.requestedKey === "queue" && contextLoader.item)
            contextLoader.item.focusSearch()
    }
    readonly property var osuVisualHost: coreReactiveGroup
    readonly property var beatSource: coreReactiveGroup
    // The osu orbit may extend past the Core; clip to Home, not a small radial box.
    clip: osu
    readonly property string interactionState: presentationState.immersiveInteractionState
    readonly property bool hasContext: interactionState === "context_open"
    readonly property real reactiveContextFactor: hasContext && !comparing
        ? theme.contextReactiveDimFactor : 1.0
    readonly property int motionDuration: presentationState.reducedMotion
                                          ? 0 : theme.spatialMotionDuration
    readonly property string effectiveSpectrumStyle: PresetPolicy.effectiveSpectrumStyle(
        settingsViewModel.visualPreset, settingsViewModel.spectrumStyle)
    // Reserve the real Home viewport, excluding header and transport.
    // Keep Core size stable across preset/layout changes.
    readonly property bool echo: settingsViewModel.visualPreset === "echo"
    readonly property bool rave: settingsViewModel.visualPreset === "rave"
    readonly property bool separateCore: echo || rave
    property real raveLyricTop: 0
    // The lyrics switch owns framing, even before the first lyric packet arrives.
    readonly property bool raveReading: rave && (composition === "lyrics" || requestedKey === "lyrics")
    property real raveFraming: raveReading ? 1 : 0
    readonly property Item raveReturnButton: rave && readingStageLoader.item
        ? readingStageLoader.item.returnButton : null
    Behavior on raveFraming {
        enabled: root.rave && !root.presentationState.reducedMotion
        NumberAnimation { duration: 540; easing.type: Easing.InOutCubic }
    }
    readonly property var response: visualResponseProjection
    readonly property bool osu: settingsViewModel.visualPreset === "osu"
    readonly property bool nexus: settingsViewModel.visualPreset === "nexus"
    readonly property bool filaments: effectiveSpectrumStyle === "filaments"
    readonly property bool coreRhythm: PresetPolicy.rhythmEnabled(settingsViewModel)
    readonly property bool showFrequencyRipples: coreRhythm && settingsViewModel.frequencyRipples === true
        && !environmentOnly && !osu && !filaments && !separateCore
    readonly property real idleCoreSize: osu
        ? Math.max(1, Math.min(width / 1024, height / 768) * 512 * 0.94)
        // Nexus has an expanding outer weave. Keep its neutral radius close
        // to Pulse/Flow and leave the user's size multiplier untouched.
        : filaments ? Math.max(1, Math.min(width, height) * (nexus ? .47 : .684))
        : Math.min(
        theme.musicCoreMaxDiameter,
        Math.max(1, (root.height - 62 - 14) / 1.44),
        Math.max(
            theme.musicCoreMinDiameter,
            Math.min(
                root.width * theme.musicCoreViewportWidthRatio,
                root.height - theme.musicCoreVerticalReserve
            )
        )
    )
    // Scale only the scene transform. No change to the Core or meter inputs.
    readonly property real contextStageWidth: Math.max(1, width - panelWidth - theme.panelGap)
    readonly property real contextCoreSize: comparing
        ? Math.max(idleCoreSize * 0.78, Math.min(idleCoreSize, contextStageWidth * 0.68))
        : idleCoreSize * 0.78
    readonly property real contextCoreScale: contextCoreSize / idleCoreSize
    readonly property real contextCoreX: (contextStageWidth - contextCoreSize) / 2
    readonly property real centeredCoreCenterX: root.width / 2
    property real stageCenterY: height / 2 + theme.musicCoreOpticalYOffset
    readonly property real safeCenterY: Math.min(stageCenterY,
        Math.max(height / 2 + theme.musicCoreOpticalYOffset, height - idleCoreSize * 0.72 - 14))
    readonly property real centeredCoreCenterY: Math.max(
        theme.musicCoreTopSafeInset + idleCoreSize / 2,
        root.safeCenterY
    )
    readonly property real contextCoreCenterX: contextCoreX + contextCoreSize / 2
    readonly property real contextCoreCenterY: Math.max(
        theme.musicCoreTopSafeInset + contextCoreSize / 2,
        root.safeCenterY
    )
    property real coreContextProgress: hasContext ? 1 : 0
    readonly property real coreCenterX: splitStage ? stageBoundary * .28 : centeredCoreCenterX
                                        + (contextCoreCenterX - centeredCoreCenterX)
                                        * coreContextProgress
    readonly property real coreCenterY: panorama && !splitStage ? height * .38 : centeredCoreCenterY
                                        + (contextCoreCenterY - centeredCoreCenterY)
                                        * coreContextProgress
    // Keep local artwork and meter geometry stable. Scale the whole scene
    // with the stage before applying panel transitions and the user's size.
    readonly property real stageDiameter: osu || filaments ? idleCoreSize : Math.min(idleCoreSize,
        Math.max(theme.musicCoreMinDiameter, height * 0.45))
    readonly property real adaptiveDiameter: stageDiameter * (1 + (contextCoreScale - 1) * coreContextProgress)
    // Keep a quiet lane between the reactive rim and the words.
    readonly property real baseCoreSize: panorama
        ? Math.min(adaptiveDiameter, stageBoundary * (splitStage ? .35 : .62),
                   height * (splitStage ? .67 : .44))
        : adaptiveDiameter
    readonly property bool supportsCoreSize: PresetPolicy.supportsCoreSize(settingsViewModel.visualPreset)
    readonly property real effectiveCorePercent: supportsCoreSize ? settingsViewModel.coreSize : 100
    readonly property real desiredCoreSize: baseCoreSize * effectiveCorePercent / 100
    property real presentedPercent: settingsViewModel.coreSize
    Behavior on presentedPercent {
        enabled: !root.presentationState.reducedMotion
        SmoothedAnimation { velocity: 360; maximumEasingTime: 65 }
    }
    readonly property real radialRoom: Math.max(0, Math.min(
        coreCenterX - 12, spectrumRightBoundary - coreCenterX,
        coreCenterY - 46, (panorama && !splitStage ? height*.71 : height) - coreCenterY - 14))
    // Orbit needs the support rim plus the full body and fast detail.
    // The 7 local pixels include renderer padding and the outer scene inset.
    readonly property real orbitExtent: theme.orbitSpectrumBaseLength
        + theme.orbitSpectrumMaximumLength * (1 + theme.orbitSpectrumFastDetailLengthRatio) + 7
    readonly property real radialRatio: osu ? 0.585 : filaments ? .62 : effectiveSpectrumStyle === "orbit"
        ? Math.max(0.60, 0.516 + orbitExtent / idleCoreSize) : 0.60
    readonly property real maximumCoreSize: Math.max(baseCoreSize, radialRoom / radialRatio)
    readonly property real renderedCoreSize: supportsCoreSize
        ? Math.min(maximumCoreSize, baseCoreSize * presentedPercent / 100) : baseCoreSize
    // Convert to the existing local artwork coordinates once. The spectrum,
    // Ripple, disc and pointer area retain the same origin and motion curves.
    readonly property real coreScale: renderedCoreSize / idleCoreSize
    readonly property real stageBoundary: width - (panelWidth + theme.panelGap) * coreContextProgress
    readonly property real spectrumRightBoundary: stageBoundary * (splitStage ? .54 : 1) - 12
    property Item workspaceHost
    readonly property Item contextPanel: contextSpace
    readonly property string workspaceKey: presentationState.workspaceContext || ""
    readonly property string requestedKey: workspaceKey || presentationState.activeContext || ""
    property string displayedKey: ""
    property bool inWorkspace: false
    function retainPanel() {
        if (requestedKey) {
            if (requestedKey === "details") {
                const saved = resumeInfo
                detailPane = saved && saved.key === viewModel.currentTrackId ? 2 : 0
                if (detailPane === 2) Qt.callLater(() => {
                    if (contextLoader.item && root.requestedKey === "details")
                        contextLoader.item.restoreInfo(saved.offset)
                })
                resumeInfo = null
            }
            inWorkspace = !!workspaceKey
            displayedKey = requestedKey
        }
    }
    onRequestedKeyChanged: retainPanel()
    Component.onCompleted: retainPanel()
    property real contextRevealProgress: requestedKey ? 1 : 0

    function formatTime(milliseconds) {
        const seconds = Math.max(0, Math.floor(milliseconds / 1000))
        return Math.floor(seconds / 60) + ":" + (seconds % 60 < 10 ? "0" : "") + seconds % 60
    }

    function trackIds(items) {
        const trackIds = []
        for (let index = 0; index < items.length; ++index)
            trackIds.push(items[index].trackId)
        return trackIds
    }

    function detailText(value) {
        if (value === undefined || value === null || String(value).trim().length === 0)
            return "—"
        return String(value)
    }

    function positiveDetail(value, suffix) {
        const numeric = Number(value) || 0
        return numeric > 0 ? String(numeric) + suffix : "—"
    }

    function formatDuration(milliseconds) {
        const numeric = Number(milliseconds) || 0
        return numeric > 0 ? root.formatTime(numeric) : "—"
    }

    function formatSampleRate(value) {
        const numeric = Number(value) || 0
        if (numeric <= 0)
            return "—"
        return (numeric / 1000).toLocaleString(Qt.locale(), "f", numeric % 1000 === 0 ? 0 : 1)
            + " kHz"
    }

    function formatBitrate(value) {
        const numeric = Number(value) || 0
        return numeric > 0 ? Math.round(numeric / 1000) + " kbps" : "—"
    }

    function formatChannels(value) {
        const numeric = Number(value) || 0
        if (numeric === 1)
            return "单声道"
        if (numeric === 2)
            return "立体声"
        return numeric > 0 ? numeric + " 声道" : "—"
    }

    function formatFileSize(value) {
        const numeric = Number(value) || 0
        if (numeric <= 0)
            return "—"
        const units = ["B", "KB", "MB", "GB"]
        let amount = numeric
        let unit = 0
        while (amount >= 1024 && unit < units.length - 1) {
            amount /= 1024
            unit += 1
        }
        return amount.toLocaleString(Qt.locale(), "f", unit === 0 ? 0 : 2)
            + " " + units[unit]
    }

    Behavior on coreContextProgress {
        NumberAnimation {
            duration: root.motionDuration
            easing.type: Easing.InOutCubic
        }
    }

    Behavior on contextRevealProgress {
        SequentialAnimation {
            PauseAnimation {
                duration: root.hasContext && !root.presentationState.reducedMotion
                          ? root.theme.immersiveContextEntryDelay : 0
            }
            NumberAnimation {
                duration: root.motionDuration
                easing.type: Easing.InOutCubic
            }
        }
    }

    onEnabledChanged: {
        if (enabled) {
            presentationState.refreshReducedMotion()
            if (!root.environmentOnly && !root.separateCore)
                coreReactiveGroup.forceCoreFocus()
        }
    }

    VisualResponseProjection {
        id: visualResponseProjection
        objectName: "immersiveVisualResponseProjection"
        theme: root.stageTheme
        visualAnalysisState: root.visualAnalysisState
        // A minimized Windows surface still swaps frames. Keep projection
        // available for the unshown shell during startup and offscreen use.
        playing: root.enabled && root.visible && root.viewModel.hasTrack
                 && (!root.Window.window || root.Window.window.visibility !== Window.Minimized)
                 && root.viewModel.playbackState === "正在播放"
        reducedMotion: root.presentationState.reducedMotion
        contextFactor: root.reactiveContextFactor
    }

    Loader {
        anchors.fill: parent
        active: root.osu && root.backdropVisible
        sourceComponent: OsuBackdrop {
            artwork: root.settingsViewModel.showCoreArtwork ? root.libraryViewModel.currentArtworkUrl : ""
            accent: root.libraryViewModel.currentArtworkAccentColor
            motion: !root.presentationState.reducedMotion
            centerX: root.coreCenterX
            centerY: root.coreCenterY
            visualHost: root.osuVisualHost
            sceneActive: root.enabled && root.visible
        }
    }
    ImmersiveBackdrop {
        anchors.fill: parent
        visible: root.backdropVisible && !root.osu && !root.separateCore
        theme: root.stageTheme
        libraryViewModel: root.libraryViewModel
        presentationState: root.presentationState
        visualAnalysisState: root.visualAnalysisState
        visualResponseProjection: root.coreRhythm ? visualResponseProjection : null
        sceneActive: root.enabled && root.visible
    }

    ReactiveEmitter {
        id: lowFrequencyEmitter
        objectName: "lowFrequencyEmitter"
        z: 1
        anchors.fill: parent
        emitterRole: "low"
        originX: width * root.theme.lowFrequencyFieldXRatio
        originY: height * root.theme.lowFrequencyFieldYRatio
        emitterDiameter: Math.max(
            root.theme.lowEmitterMinimumDiameter,
            Math.min(width, height) * root.theme.lowEmitterDiameterRatio
        )
        maximumRippleRadius: Math.min(
            root.theme.lowFrequencyRippleMaximumRadius,
            Math.min(width, height)
                * root.theme.lowFrequencyRippleMaximumRadiusRatio
        )
        visible: root.showFrequencyRipples
        analysisActive: visible && visualResponseProjection.reactiveActive
        bodyDrive: visualResponseProjection.lowEmitterBody
        triggerStrength: visualResponseProjection.lowEmitterTrigger
        reducedMotion: root.presentationState.reducedMotion
        contextFactor: root.reactiveContextFactor
        lifecycleGeneration: visualResponseProjection.lifecycleGeneration
        accentColor: root.libraryViewModel.currentArtworkAccentColor
        theme: root.stageTheme
    }

    ReactiveEmitter {
        id: highFrequencyEmitter
        objectName: "highFrequencyEmitter"
        z: 1
        anchors.fill: parent
        emitterRole: "high"
        originX: width * root.theme.highFrequencyFieldXRatio
        originY: height * root.theme.highFrequencyFieldYRatio
        emitterDiameter: Math.max(
            root.theme.highEmitterMinimumDiameter,
            Math.min(width, height) * root.theme.highEmitterDiameterRatio
        )
        maximumRippleRadius: Math.min(
            root.theme.highFrequencyRippleMaximumRadius,
            Math.min(width, height)
                * root.theme.highFrequencyRippleMaximumRadiusRatio
        )
        visible: root.showFrequencyRipples
        analysisActive: visible && visualResponseProjection.reactiveActive
        bodyDrive: visualResponseProjection.highEmitterBody
        triggerStrength: visualResponseProjection.highEmitterTrigger
        reducedMotion: root.presentationState.reducedMotion
        contextFactor: root.reactiveContextFactor * 0.88
        lifecycleGeneration: visualResponseProjection.lifecycleGeneration
        accentColor: root.libraryViewModel.currentArtworkAccentColor
        theme: root.stageTheme
    }

    HorizonSpectrum {
        objectName: "immersiveHorizonSpectrum"
        z: 2
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.bottomMargin: root.height * .23
        anchors.rightMargin: root.width - root.stageBoundary
        height: root.height * .52
        visible: root.spectrumStage
        meterSpectrum: visualResponseProjection.meterMixed
        meterLeftSpectrum: visualResponseProjection.meterLeft
        meterRightSpectrum: visualResponseProjection.meterRight
        meterAvailable: visualResponseProjection.meterAvailable
        lifecycleGeneration: visualResponseProjection.lifecycleGeneration
        fastSpectrum: visualResponseProjection.spectrumFastMixed
        fastLeftSpectrum: visualResponseProjection.spectrumFastLeft
        fastRightSpectrum: visualResponseProjection.spectrumFastRight
        slowSpectrum: visualResponseProjection.spectrumSlowMixed
        slowLeftSpectrum: visualResponseProjection.spectrumSlowLeft
        slowRightSpectrum: visualResponseProjection.spectrumSlowRight
        analysisActive: visualResponseProjection.spectrumAvailable
        reducedMotion: root.presentationState.reducedMotion
        accentColor: root.libraryViewModel.currentArtworkAccentColor
        theme: root.stageTheme
    }

    CoreReactiveGroup {
        id: coreReactiveGroup
        // The accepted marker already carries the visual offset and seek barriers.
        // Motion v1 can suppress a low-confidence beat even as the index advances.
        onPrimaryBeatSerialChanged: {
            if (!root.separateCore && root.coreRhythm && (osu || !rhythmAnalysisState.motionV1Enabled || rhythmAnalysisState.motionV1Scale < 1))
                root.coreStrike(primaryBeatSerial)
        }
        enabled: !root.environmentOnly && !root.separateCore
        visible: !root.environmentOnly && !root.separateCore
        objectName: "immersiveCoreVisualField"
        z: 3
        width: root.idleCoreSize * (root.osu ? 3.5 : 1.72)
        height: width
        x: root.coreCenterX - width / 2
        y: root.coreCenterY - height / 2
        scale: root.coreScale
        transformOrigin: Item.Center
        theme: root.stageTheme
        viewModel: root.viewModel
        libraryViewModel: root.libraryViewModel
        visualResponseProjection: visualResponseProjection
        rhythmAnalysisState: root.rhythmAnalysisState
        settingsViewModel: root.settingsViewModel
        interactionState: root.interactionState
        reducedMotion: root.presentationState.reducedMotion
        coreDiameter: root.idleCoreSize
        // The spectrum renderer uses this local-space bound, including
        // the animated context center/scale, not the full window size.
        maximumSpectrumRadius: root.osu && !root.panorama && !root.leftInsetActive && !root.hasContext
            && root.coreContextProgress < 0.001 ? width / 2 - 2
            : Math.max(0, Math.min(width / 2 - 2,
            root.radialRoom / Math.max(0.01, root.coreScale) - 2))
        effectiveSpectrumStyle: root.effectiveSpectrumStyle
        maximumRippleRadius: Math.min(
            root.theme.primaryRippleMaximumRadius,
            Math.min(root.width, root.height)
                * root.theme.primaryRippleMaximumRadiusRatio
        )
        accentColor: root.libraryViewModel.currentArtworkAccentColor
        contextFactor: root.reactiveContextFactor
    }

    Loader {
        id: readingStageLoader
        opacity: root.rave ? Math.max(0, (root.raveFraming - .78) / .22) : 1
        z: 2
        width: Math.max(1, root.stageBoundary)
        height: root.height
        active: root.visible && (root.rave
                ? root.viewModel.hasTrack && root.requestedKey !== "lyrics"
                  && (root.raveReading || root.raveFraming > .78)
                : !(root.requestedKey === "lyrics" && (root.panorama || root.composition === "lyrics"))
                  && ["lyrics","minimal","panorama","spectrum"].includes(root.composition))
        sourceComponent: ReadingStage {
            theme: root.stageTheme
            useCurveText: root.filaments && GraphicsInfo.api === GraphicsInfo.Direct3D11
            echoStyle: root.echo ? root.settingsViewModel.echo.echoStyle : ""
            rave: root.rave
            raveTop: root.raveLyricTop
            wide: root.echo || root.splitStage
            focusY: root.rave ? raveFocus
                    : root.echo ? height / 2 : wide ? root.coreCenterY : height / 2
            bannerActive: root.bannerActive
            mode: root.rave ? "lyrics" : root.composition
            seekGeneration: root.rhythmAnalysisState.visualSeekGeneration ?? 0
            lyricScale: root.settingsViewModel.lyricScale ?? 75
            returnSeconds: root.settingsViewModel.lyricReturnSeconds ?? 5
            player: root.viewModel
            library: root.libraryViewModel
            reduced: root.presentationState.reducedMotion
        }
    }

    RowLayout {
        opacity: root.showStageLabels ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: root.motionDuration } }
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.leftMargin: 26
        anchors.rightMargin: 26 + root.width - root.stageBoundary
        anchors.topMargin: 18
        spacing: 12

        Row {
            spacing: 7
            visible: !root.hasContext
            Rectangle {
                anchors.verticalCenter: parent.verticalCenter
                width: 6
                height: 6
                radius: 3
                color: root.stageTheme.accent
            }
            Label {
            text: root.osu ? "osu!" : PresetPolicy.normalizePreset(root.settingsViewModel.visualPreset).toUpperCase()
                font.pixelSize: 11
                font.letterSpacing: 1.6
                font.weight: Font.DemiBold
                color: root.stageTheme.immersiveSecondaryText
            }
        }
        Item { Layout.fillWidth: true }
        Label {
            readonly property string warning: String(root.settingsViewModel.rhythmStartupWarning || "")
            visible: warning.length > 0
            text: warning + " · 设置"
            color: root.stageTheme.immersiveSecondaryText
            font.pixelSize: 11
            Layout.maximumWidth: root.width * 0.45
            elide: Text.ElideRight
        }
    }

    PanelSurface {
        id: contextSpace
        paletteTheme: root.stageTheme
        parent: root.inWorkspace && root.workspaceHost ? root.workspaceHost : root
        objectName: root.inWorkspace ? "workspaceQueuePanel" : "immersiveContextSpace"
        z: 4
        overContent: root.inWorkspace
        readonly property real insetMix: root.inWorkspace ? 0 : blend
        reading: root.displayedKey === "lyrics"
        readonly property real inset: insetMix * Math.min(32, Math.max(8, (root.height - 480) * .1))
        readonly property real targetX: parent.width - width - 10 * insetMix
        readonly property real hiddenX: targetX + 52
        x: hiddenX + (targetX - hiddenX) * root.contextRevealProgress
        y: (root.height - height) / 2
        width: root.panelWidth - 10 * insetMix
        height: root.height - 2 * inset - (root.displayedKey === "visual"
                ? insetMix * Math.max(0, root.height - 2 * inset - 624) : 0)
        visible: !!root.requestedKey || root.contextRevealProgress > 0
        enabled: !!root.requestedKey
        opacity: root.contextRevealProgress
        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 16
            spacing: 10

            RowLayout {
                Layout.fillWidth: true
                readonly property bool detailsView: root.displayedKey === "details" || root.displayedKey === "album"
                visible: !(root.inWorkspace && root.displayedKey === "queue")
                Repeater {
                    model: parent.detailsView ? ["details", "album"] : []
                    AppButton {
                        required property string modelData
                        objectName: "tab-" + modelData
                        theme: root.theme
                        text: modelData === "details" ? "歌曲详情" : "专辑详情"
                        selected: root.displayedKey === modelData
                        onClicked: if (!selected) root.presentationState.togglePlaybackContext(modelData)
                    }
                }
                ColumnLayout {
                    visible: !parent.detailsView
                    spacing: 1
                    Label {
                        text: root.contextTitle(root.displayedKey)
                        color: root.theme.primaryText
                        font.pixelSize: 19
                        font.weight: Font.DemiBold
                    }
                    Label {
                        text: root.contextSubtitle(root.displayedKey)
                        visible: text.length > 0
                        color: root.theme.immersiveSecondaryText
                        font.pixelSize: 11
                    }
                }
                PreferenceSwitch {
                    id: quickSongScope
                    objectName: "quickSongScopeSwitch"
                    visible: root.displayedKey === "visual"
                    theme: root.theme
                    text: "仅当前歌曲"
                    Layout.leftMargin: root.theme.spaceSm
                    Layout.fillWidth: false
                    Layout.preferredWidth: contentItem.implicitWidth + root.theme.spaceSm + indicator.width
                    implicitHeight: 34
                    checked: root.settingsViewModel.songScope === true
                    enabled: checked || root.settingsViewModel.songAppearanceAvailable === true
                    opacity: enabled ? 1 : 0.5
                    Accessible.description: enabled ? "开启后只编辑当前歌曲，关闭后编辑全局外观"
                                                    : "请先播放音乐库中的歌曲"
                    QonicTip { theme: root.theme; message: quickSongScope.Accessible.description }
                    onClicked: root.settingsViewModel.setSongScope(checked)
                }
                Item { Layout.fillWidth: true }
                ImmersiveActionButton {
                    objectName: "closeHomeContext"
                    text: "关闭"
                    theme: root.theme
                    libraryViewModel: root.libraryViewModel
                    implicitWidth: 72
                    implicitHeight: 34
                    Accessible.name: "关闭当前上下文"
                    onClicked: root.inWorkspace ? root.presentationState.back() : root.presentationState.closeImmersiveContext()
                }
            }

            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 1
                color: root.theme.hairline
            }

            Loader {
                id: contextLoader
                Layout.fillWidth: true
                Layout.fillHeight: true
                active: contextSpace.visible
                sourceComponent: root.displayedKey === "visual" ? visualContext
                    : root.displayedKey === "lyrics" ? lyricsContext
                    : root.displayedKey === "queue" ? queueContext
                    : root.displayedKey === "album" ? albumContext
                    : root.displayedKey === "details" ? detailsContext : null
            }
        }
    }

    Component {
        id: lyricsContext
        Item {
            id: lyricsStage
            objectName: "immersiveLyricsStage"
            property alias autoFollowSuspended: lyricBrowser.browsing
            readonly property string owner: root.libraryViewModel.lyricOwner ?? ""
            onOwnerChanged: {
                autoFollowSuspended = false
                Qt.callLater(followCurrentLine)
            }
            readonly property int currentLyricLineIndex: root.libraryViewModel.lyricsSynced
                && lyricsList.count > 0 && (!owner || owner === root.viewModel.currentTrackId)
                ? root.libraryViewModel.currentLyricLineIndex(root.viewModel.positionMs) : -1

            function followCurrentLine() {
                if (!root.libraryViewModel.lyricsSynced
                        || currentLyricLineIndex < 0
                        || lyricBrowser.suspended)
                    return
                lyricsList.positionViewAtIndex(currentLyricLineIndex, ListView.Center)
            }

            onCurrentLyricLineIndexChanged: followCurrentLine()
            Component.onCompleted: Qt.callLater(followCurrentLine)

            ColumnLayout {
                id: lyricContent
                anchors.fill: parent
                anchors.margins: root.theme.spaceLg
                spacing: root.theme.spaceMd

                Label {
                    Layout.fillWidth: true
                    text: root.viewModel.hasTrack ? root.viewModel.trackTitle : "尚未播放歌曲"
                    color: root.libraryViewModel.currentArtworkTextColor
                    font.pixelSize: 20
                    maximumLineCount: 2
                    elide: Text.ElideRight
                    font.weight: Font.DemiBold
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.Wrap
                }
                RowLayout {
                    Layout.fillWidth: true
                    Label {
                        Layout.fillWidth: true
                        text: root.libraryViewModel.lyricsLines.length > 0
                              ? (root.libraryViewModel.lyricsSynced ? "同步歌词" : "歌词")
                              : "暂无歌词"
                        color: root.theme.immersiveSecondaryText
                        font.pixelSize: 18
                        horizontalAlignment: Text.AlignHCenter
                    }
                }
                Label {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    visible: root.libraryViewModel.lyricsLines.length === 0
                    text: "暂无歌词"
                    Binding on text {
                        when: !!root.libraryViewModel.onlineResourceStatus
                        value: root.libraryViewModel.onlineResourceStatus || ""
                    }
                    color: root.theme.immersiveEmptyText
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    wrapMode: Text.Wrap
                    lineHeight: 1.45
                }

                QonicListView {
                    id: lyricsList
                    objectName: "immersiveLyricsList"
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    visible: root.libraryViewModel.lyricsLines.length > 0
                    clip: true
                    spacing: root.theme.spaceXs
                    model: root.libraryViewModel.lyricsLines
                    theme: root.theme
                    bottomMargin: root.libraryViewModel.lyricsSynced ? 44 : 0
                    onManualScrollStarted: lyricsStage.autoFollowSuspended = true

                    delegate: Item {
                        id: lyricRow
                        objectName: currentLine ? "currentLyricRow" : "lyricRow"
                        // Fade partially clipped lines at the two reading edges.
                        // Long, wrapped lines stay readable during manual scroll.
                        opacity: {
                            if (!root.theme.interfaceStyle.active || height > lyricsList.height / 2) return 1
                            const top = y - lyricsList.contentY
                            const room = Math.min(top, lyricsList.height - top - height)
                            return 1 - root.theme.interfaceStyle.amount * Math.min(1, Math.max(0, -room / 14))
                        }
                        required property var modelData
                        required property int index
                        readonly property bool currentLine:
                            index === lyricsStage.currentLyricLineIndex
                        TapHandler {
                            enabled: lyricBrowser.canJump(lyricRow.modelData.timestampMs)
                            acceptedButtons: Qt.LeftButton
                            cursorShape: Qt.PointingHandCursor
                            onDoubleTapped: lyricBrowser.jump(lyricRow.modelData.timestampMs)
                        }
                        width: ListView.view.safeContentWidth
                        height: Math.max(
                            currentLine ? 58 : 42,
                            lyricText.implicitHeight
                                + (currentLine ? root.theme.spaceXl : root.theme.spaceLg)
                        )

                        Rectangle {
                            anchors.fill: parent
                            visible: lyricRow.currentLine
                            radius: root.theme.surfaceRadius
                            color: root.theme.selected
                        }
                        Column {
                            id: lyricText
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            anchors.leftMargin: root.theme.spaceLg
                            anchors.rightMargin: root.theme.spaceLg
                            spacing: 3
                            Label {
                                id: lyricLabel
                                objectName: lyricRow.currentLine
                                    ? "currentLyricLabel" : "lyricLabel"
                                width: parent.width
                                text: lyricRow.modelData.text
                                textFormat: Text.PlainText
                                color: lyricRow.currentLine
                                       ? root.theme.immersivePrimaryText
                                       : root.theme.immersiveSecondaryText
                                font.weight: lyricRow.currentLine ? Font.Bold : Font.Normal
                                font.pixelSize: lyricRow.currentLine ? 20 : 14
                                opacity: lyricRow.currentLine ? 1.0 : 0.82
                                horizontalAlignment: Text.AlignHCenter
                                wrapMode: Text.Wrap
                                lineHeight: 1.45
                            }
                            Repeater {
                                model: lyricRow.modelData.secondaryTexts || []
                                Label {
                                    required property string modelData
                                    width: parent.width
                                    text: modelData
                                    textFormat: Text.PlainText
                                    color: root.theme.immersiveSecondaryText
                                    font.pixelSize: lyricRow.currentLine ? 14 : 12
                                    opacity: lyricRow.currentLine ? .90 : .72
                                    horizontalAlignment: Text.AlignHCenter
                                    wrapMode: Text.Wrap
                                }
                            }
                        }
                    }
                }
            }
            LyricBrowser {
                id: lyricBrowser
                objectName: "panelLyricBrowser"
                text: "回到当前歌词"
                visible: lyricsList.visible
                x: lyricContent.x + lyricsList.x
                y: lyricContent.y + lyricsList.y
                width: lyricsList.safeContentWidth
                height: lyricsList.height
                view: lyricsList
                theme: root.theme
                player: root.viewModel
                timed: root.libraryViewModel.lyricsSynced
                owner: lyricsStage.owner
                targetIndex: Math.max(0, lyricsStage.currentLyricLineIndex)
                reduced: root.presentationState.reducedMotion
                returnSeconds: root.settingsViewModel.lyricReturnSeconds ?? 5
                seekGeneration: root.rhythmAnalysisState.visualSeekGeneration ?? 0
                thumbPressed: lyricsList.ScrollBar.vertical.pressed
                onResumed: Qt.callLater(lyricsStage.followCurrentLine)
            }
        }
    }

    Component {
        id: queueContext
        QueuePanel {
            workspace: root.inWorkspace
            objectName: "homeQueueContext"
            theme: root.theme
            viewModel: root.viewModel
            presentationState: root.presentationState
            desktop: root.desktop
            ecosystem: root.ecosystem
        }
    }

    Component {
        id: visualContext
        ColumnLayout {
            QonicScrollView {
                theme: root.theme
                id: quickScroll
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                contentWidth: availableWidth
                VisualControls {
                    id: quickVisual
                    onSpatialChanged: quickScroll.contentItem.contentY = 0
                    width: quickScroll.availableWidth - 14
                    maximumCorePercent: Math.floor(100 * root.maximumCoreSize / root.baseCoreSize + 0.0001)
                    theme: root.theme
                    settingsViewModel: root.settingsViewModel
                }
            }
            RowLayout {
                Layout.fillWidth: true
                AppButton {
                    Layout.fillWidth: true
                    objectName: "openFullLyrics"
                    text: "完整歌词"
                    theme: root.theme
                    enabled: root.viewModel.hasTrack
                    onClicked: root.presentationState.togglePlaybackContext("lyrics")
                }
                AppButton {
                    Layout.fillWidth: true
                    objectName: "openAppearanceSettings"
                    glyph: "settings"
                    text: "完整设置 · 沉浸外观"
                    theme: root.theme
                    onClicked: root.appearanceRequested(quickVisual.spatial)
                }
            }
        }
    }

    Component {
        id: albumContext
        Item {
            objectName: "homeAlbumContext"

            ColumnLayout {
                anchors.fill: parent
                spacing: root.theme.spaceMd

                RowLayout {
                    Layout.fillWidth: true
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 1
                        Label {
                            Layout.fillWidth: true
                            text: root.viewModel.hasTrack
                                  ? root.viewModel.album : "尚未播放歌曲"
                            color: root.theme.immersivePrimaryText
                            font.pixelSize: root.theme.typeSection
                            font.weight: Font.DemiBold
                            elide: Text.ElideRight
                        }
                        Label {
                            Layout.fillWidth: true
                            text: {
                                const artist = root.libraryViewModel.currentAlbumArtist
                                const year = root.libraryViewModel.currentAlbumYear
                                if (artist.length > 0 && year > 0)
                                    return artist + " · " + year
                                return artist.length > 0 ? artist
                                    : year > 0 ? String(year) : "当前歌曲所属专辑"
                            }
                            color: root.theme.immersiveSecondaryText
                            font.pixelSize: root.theme.typeMetadata
                            elide: Text.ElideRight
                        }
                    }
                    ImmersiveActionButton {
                        text: "播放专辑"
                        theme: root.theme
                        libraryViewModel: root.libraryViewModel
                        implicitWidth: 88
                        implicitHeight: 34
                        enabled: root.libraryViewModel.currentAlbumTracks.length > 0
                        onClicked: root.libraryViewModel.playCurrentAlbum()
                    }
                    ImmersiveActionButton {
                        text: "加入队列"
                        theme: root.theme
                        libraryViewModel: root.libraryViewModel
                        implicitWidth: 88
                        implicitHeight: 34
                        enabled: root.libraryViewModel.currentAlbumTracks.length > 0
                        onClicked: root.libraryViewModel.addCurrentAlbumToQueue()
                    }
                }

                Label {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    visible: root.libraryViewModel.currentAlbumTracks.length === 0
                    text: "音乐库中暂无当前专辑曲目"
                    color: root.theme.immersiveEmptyText
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }

                QonicListView {
                    id: homeAlbumList
                    activeFocusOnTab: true
                    Keys.onPressed: function(event) {
                        if (event.key === Qt.Key_F10 && (event.modifiers & Qt.ShiftModifier) && currentItem) {
                            currentItem.showActions(currentItem)
                            event.accepted = true
                        }
                    }
                    Keys.onReturnPressed: if (currentItem) currentItem.playFromAlbum()
                    objectName: "homeCurrentAlbumTrackList"
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    visible: root.libraryViewModel.currentAlbumTracks.length > 0
                    model: root.libraryViewModel.currentAlbumTracks
                    spacing: root.theme.spaceXs
                    theme: root.theme

                    delegate: LibraryTrackRow {
                        editSource: "immersive_album"
                        required property var modelData
                        required property int index
                        width: homeAlbumList.safeContentWidth
                        theme: root.theme
                        trackId: modelData.trackId
                        artworkUrl: modelData.artworkUrl
                        title: modelData.title
                        artist: modelData.artist
                        album: modelData.album
                        durationMs: modelData.durationMs
                        rowNumber: index + 1
                        current: root.viewModel.currentTrackId === modelData.trackId
                        currentStatus: current ? root.viewModel.currentTrackStatus : ""
                        albumColumnVisible: homeAlbumList.safeContentWidth
                                            >= root.theme.libraryAlbumColumnThreshold
                        durationColumnVisible: homeAlbumList.safeContentWidth
                                               >= root.theme.libraryDurationColumnThreshold
                        function playFromAlbum() {
                            root.libraryViewModel.playVisibleCollectionFrom(
                                root.trackIds(root.libraryViewModel.currentAlbumTracks), modelData.trackId)
                        }
                        function showActions(anchor) {
                            homeAlbumList.currentIndex = index
                            albumMenu.popupAtAnchor(anchor)
                        }
                        onRowDoubleClicked: playFromAlbum()
                        onMoreRequested: function(anchor) { showActions(anchor) }
                        onRowClicked: function(button, x, y) {
                            homeAlbumList.currentIndex = index
                            if (button === Qt.RightButton)
                                albumMenu.popupAtPoint(this, x, y)
                        }
                        QonicMenu {
                            id: albumMenu
                            objectName: "currentAlbumMenu"
                            theme: root.theme
                            onClosed: if (homeAlbumList.visible) homeAlbumList.forceActiveFocus()
                            QonicMenuItem {
                                theme: root.theme
                                glyph: "play"
                                text: "立即播放"
                                onTriggered: playFromAlbum()
                            }
                            QonicMenuItem {
                                theme: root.theme
                                glyph: "next"
                                text: "下一首播放"
                                onTriggered: root.libraryViewModel.playNext(modelData.trackId)
                            }
                            QonicMenuItem {
                                theme: root.theme
                                glyph: "queueAdd"
                                text: "加入播放队列"
                                onTriggered: root.libraryViewModel.addTrackToQueue(modelData.trackId)
                            }
                            QonicMenuItem {
                                theme: root.theme
                                glyph: root.libraryViewModel.favoriteMembership[modelData.trackId] ? "favoriteFilled" : "favorites"
                                text: root.libraryViewModel.favoriteMembership[modelData.trackId] ? "移除收藏" : "加入收藏"
                                onTriggered: root.libraryViewModel.toggleFavorite(modelData.trackId)
                            }
                        }
                    }
                }
            }
        }
    }

    // Keep the native text editor, stepping and key ownership intact.
    component OffsetEditor: SpinBox {
        id: offset
        required property var paletteTheme
        implicitHeight: 38
        palette.button: paletteTheme.selected
        palette.buttonText: paletteTheme.accent
        palette.text: paletteTheme.primaryText
        palette.base: paletteTheme.input
        palette.highlight: paletteTheme.accentFill
        palette.highlightedText: paletteTheme.accentInk
        background: Rectangle {
            radius: offset.paletteTheme.inputRadius
            color: offset.paletteTheme.input
            border.width: offset.activeFocus ? 1 : 0
            border.color: offset.paletteTheme.accent
        }
    }

    Component {
        id: detailsContext
        ColumnLayout {
            function restoreInfo(offset) {
                const view = songDetailsScroll.contentItem
                view.contentY = Math.max(0, Math.min(offset, view.contentHeight - view.height))
            }
            Loader {
                Layout.fillWidth: true
                active: !!root.extension && !!root.extension.detailsUrl
                visible: active
                Component.onCompleted: if (active) setSource(root.extension.detailsUrl,
                    { manager: root.extension, theme: root.theme, player: root.viewModel })
            }
            RowLayout {
                Layout.fillWidth: true
                Repeater {
                    model: ["歌曲资源", "节奏校准", "歌曲信息"]
                    AppButton {
                        required property int index
                        required property string modelData
                        objectName: "detailTab" + index
                        Layout.fillWidth: true
                        theme: root.theme
                        text: modelData
                        selected: root.detailPane === index
                        onClicked: {
                            root.detailPane = index
                            songDetailsScroll.contentItem.contentY = 0
                        }
                    }
                }
                SourceHeart {
                    objectName: "detailNetEaseHeart"
                    editSource: "immersive_details"
                    theme: root.theme
                    trackKey: root.viewModel.currentTrackId || ""
                    Layout.preferredWidth: 24
                    Layout.preferredHeight: 24
                }
            }
            QonicScrollView {
                theme: root.theme
                Layout.fillWidth: true
                Layout.fillHeight: true
                id: songDetailsScroll
                objectName: "homeSongDetailsContext"
                clip: true
                contentWidth: availableWidth
                ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

                readonly property var details: root.viewModel.currentTrackDetails

                ColumnLayout {
                    width: songDetailsScroll.availableWidth - 12
                    spacing: root.detailPane === 1 ? root.theme.spaceSm : root.theme.spaceMd

                    SongResources {
                        visible: root.detailPane === 0
                        library: root.libraryViewModel
                        settings: root.settingsViewModel
                        theme: root.theme
                        onAppearanceRequested: {
                            root.settingsViewModel.setSongScope(true)
                            root.presentationState.openHomeContext("visual")
                        }
                    }
                    RowLayout {
                        visible: root.detailPane === 1
                        Layout.fillWidth: true
                        Label {
                            text: root.viewModel.trackTitle
                            textFormat: Text.PlainText
                            Layout.fillWidth: true
                            elide: Text.ElideRight
                            color: root.theme.primaryText
                            font.weight: Font.DemiBold
                        }
                        AppButton {
                            visible: root.inWorkspace
                            text: "舞台预览"
                            theme: root.theme
                            onClicked: {
                                root.presentationState.openHomeContext("details")
                                root.detailPane = 1
                            }
                        }
                    }
                    // Recreate only the calibration editor on source changes, not
                    // the details page. Scalar bindings avoid rebuilding on clock ticks.
                    Repeater {
                        id: visualCalibrationSessions
                        readonly property int sourceGeneration:
                            Number(root.rhythmAnalysisState.sourceGeneration) || 0
                        readonly property bool calibrationAvailable:
                            root.rhythmAnalysisState.visualCalibrationAvailable === true
                        model: calibrationAvailable ? [sourceGeneration] : []
                        delegate: ColumnLayout {
                            id: visualCalibration
                            visible: root.detailPane === 1
                            objectName: "visualBeatCalibration"
                            Layout.fillWidth: true
                            spacing: root.theme.spaceXs
                            readonly property var rhythm: root.rhythmAnalysisState
                            required property int modelData
                            // Snapshot once per instance; never retarget an old editor.
                            property int editSourceGeneration: -1
                            Component.onCompleted: editSourceGeneration = modelData

                            function apply(rate, parity, phase, av) {
                                if (editSourceGeneration < 0
                                        || editSourceGeneration !== rhythm.sourceGeneration
                                        || rhythm.visualCalibrationAvailable !== true)
                                    return false
                                return rhythm.setVisualCalibration(rate, parity, phase, av,
                                                                   editSourceGeneration)
                            }

                            Label {
                                text: "视觉节拍校准"
                                color: root.theme.accent
                                font.pixelSize: root.theme.typeMetadata
                            }
                            Label {
                                Layout.fillWidth: true
                                text: "按当前音源保存，仅调整画面，不改变播放位置。"
                                color: root.theme.immersiveSecondaryText
                                wrapMode: Text.WordWrap
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                Label {
                                    text: "视觉拍层"
                                    color: root.theme.immersiveSecondaryText
                                }
                                ChoiceField {
                                    theme: root.theme
                                    objectName: "visualBeatRateControl"
                                    Layout.fillWidth: true
                                    model: ["×0.5", "×1", "×2"]
                                    currentIndex: visualCalibration.rhythm.visualRate === .5 ? 0
                                                  : visualCalibration.rhythm.visualRate === 2 ? 2 : 1
                                    onActivated: function(index) {
                                        if (!visualCalibration.apply([.5, 1, 2][index],
                                                visualCalibration.rhythm.visualParity,
                                                visualCalibration.rhythm.beatPhaseOffsetMs,
                                                visualCalibration.rhythm.avSyncOffsetMs))
                                            currentIndex = Qt.binding(function() {
                                                return visualCalibration.rhythm.visualRate === .5 ? 0
                                                       : visualCalibration.rhythm.visualRate === 2 ? 2 : 1
                                            })
                                    }
                                }
                                ChoiceField {
                                    theme: root.theme
                                    objectName: "visualBeatParityControl"
                                    Layout.preferredWidth: 82
                                    model: ["A", "B"]
                                    enabled: visualCalibration.rhythm.visualRate === .5
                                    currentIndex: Number(visualCalibration.rhythm.visualParity) || 0
                                    onActivated: function(index) {
                                        if (!visualCalibration.apply(visualCalibration.rhythm.visualRate, index,
                                                visualCalibration.rhythm.beatPhaseOffsetMs,
                                                visualCalibration.rhythm.avSyncOffsetMs))
                                            currentIndex = Qt.binding(function() {
                                                return Number(visualCalibration.rhythm.visualParity) || 0
                                            })
                                    }
                                }
                            }
                            Label {
                                text: "视觉速度：" + (Number(visualCalibration.rhythm.localBeatInterval) > 0
                                      ? (60 / visualCalibration.rhythm.localBeatInterval).toFixed(1) + " BPM" : "—")
                                color: root.theme.immersiveSecondaryText
                            }
                            Label {
                                text: "节拍相位偏移 (ms)"
                                color: root.theme.immersiveSecondaryText
                            }
                            OffsetEditor {
                                paletteTheme: root.theme
                                objectName: "beatPhaseOffsetControl"
                                Layout.fillWidth: true
                                from: -500
                                to: 500
                                stepSize: 1
                                editable: true
                                value: Number(visualCalibration.rhythm.beatPhaseOffsetMs) || 0
                                onValueModified: {
                                    if (!visualCalibration.apply(visualCalibration.rhythm.visualRate,
                                            visualCalibration.rhythm.visualParity, value,
                                            visualCalibration.rhythm.avSyncOffsetMs))
                                        value = Qt.binding(function() {
                                            return Number(visualCalibration.rhythm.beatPhaseOffsetMs) || 0
                                        })
                                }
                            }
                            Label {
                                text: "音画延迟校准 (ms)"
                                color: root.theme.immersiveSecondaryText
                            }
                            OffsetEditor {
                                paletteTheme: root.theme
                                objectName: "avSyncOffsetControl"
                                Layout.fillWidth: true
                                from: -300
                                to: 300
                                stepSize: 1
                                editable: true
                                value: Number(visualCalibration.rhythm.avSyncOffsetMs) || 0
                                onValueModified: {
                                    if (!visualCalibration.apply(visualCalibration.rhythm.visualRate,
                                            visualCalibration.rhythm.visualParity,
                                            visualCalibration.rhythm.beatPhaseOffsetMs, value))
                                        value = Qt.binding(function() {
                                            return Number(visualCalibration.rhythm.avSyncOffsetMs) || 0
                                        })
                                }
                            }
                            Label {
                                Layout.fillWidth: true
                                text: "两项偏移相加，正值使画面延后。"
                                color: root.theme.immersiveSecondaryText
                                wrapMode: Text.WordWrap
                            }
                            ImmersiveActionButton {
                                objectName: "resetVisualCalibration"
                                text: "恢复默认"
                                theme: root.theme
                                libraryViewModel: root.libraryViewModel
                                Layout.fillWidth: true
                                onClicked: visualCalibration.apply(1, 0, 0, 0)
                            }
                        }
                    }

                    ColumnLayout {
                        Layout.fillWidth: true
                        visible: root.detailPane === 1
                        Label {
                            id: calibrationStatus
                            objectName: "calibrationUnavailable"
                            visible: !visualCalibrationSessions.calibrationAvailable
                            readonly property string engine: String(root.settingsViewModel.rhythmActiveEngine || "")
                            readonly property string status: visible ? String(root.rhythmAnalysisState.cacheStatus || "") : ""
                            readonly property bool failed: status === "failed" || status === "provisional-final-failed"
                            text: {
                                if (songDetailsScroll.details.onlineSource) {
                                    if (root.rhythmAnalysisState.available)
                                        return "本次会话已有节拍时间轴，暂不支持在线校准或导出。"
                                    if (status === "miss-acquiring")
                                        return "正在分析当前录音，仍可查看实时频谱。"
                                    return "当前在线录音暂无整曲节拍时间轴，仍可查看实时频谱。"
                                }
                                if (engine === "inactive")
                                    return (root.settingsViewModel.rhythmStartupWarning || "节奏分析未启用")
                                            + "。仍可播放和查看实时频谱。"
                                if (failed)
                                    return engine === "phase12"
                                           ? "本曲分析失败。若多首歌曲都失败，请检查独立 Python 环境、DBN 依赖和 Final0 模型。"
                                           : "本曲未获得正式分析结果，无法校准或导出。"
                                if (status === "miss-acquiring" || status === "provisional")
                                    return "正在分析当前歌曲，请等待正式结果。"
                                if (engine === "librosa")
                                    return "Librosa 可导出正式分析结果。手动校准需要 Beat This! / DBN。"
                                return "当前没有可校准的正式节拍网格。"
                            }
                            Layout.fillWidth: true
                            wrapMode: Text.Wrap
                            color: root.theme.secondaryText
                        }
                        AppButton {
                            objectName: "configureRhythm"
                            visible: calibrationStatus.visible && (calibrationStatus.failed
                                     || calibrationStatus.engine === "inactive" || calibrationStatus.engine === "librosa")
                            theme: root.theme
                            glyph: "settings"
                            text: "节奏分析设置"
                            Layout.fillWidth: true
                            onClicked: root.rhythmSettingsRequested()
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            AppButton {
                                objectName: "exportRhythm"
                                theme: root.theme
                                text: exportStatus.visible ? "导出 JSON" : "导出分析结果 · JSON"
                                enabled: root.rhythmAnalysisState.canExportAnalysis === true
                                Layout.fillWidth: !exportStatus.visible
                                onClicked: {
                                    exportDialog.generation = root.rhythmAnalysisState.sourceGeneration
                                    exportDialog.open()
                                }
                            }
                            Label {
                                id: exportStatus
                                text: root.rhythmAnalysisState.exportFeedback || ""
                                visible: !!text
                                Layout.fillWidth: true
                                wrapMode: Text.Wrap
                                textFormat: Text.PlainText
                                color: root.theme.accent
                            }
                        }
                        FileDialog {
                            id: exportDialog
                            property int generation
                            title: "将分析结果另存为新文件"
                            fileMode: FileDialog.SaveFile
                            nameFilters: ["JSON (*.json)"]
                            defaultSuffix: "json"
                            options: FileDialog.DontConfirmOverwrite
                            onAccepted: root.rhythmAnalysisState.exportAnalysis(selectedFile, generation)
                        }
                    }
                    Repeater {
                        model: [
                            {
                                "title": "基本信息",
                                "rows": [
                                    {"label": "标题", "value": root.detailText(songDetailsScroll.details.title)},
                                    {"label": "艺术家", "value": root.detailText(songDetailsScroll.details.artist)},
                                    {"label": "专辑", "value": root.detailText(songDetailsScroll.details.album)},
                                    {"label": "专辑艺术家", "value": root.detailText(songDetailsScroll.details.albumArtist)},
                                    {"label": "流派", "value": root.detailText(songDetailsScroll.details.genre)},
                                    {"label": "年份", "value": root.positiveDetail(songDetailsScroll.details.year, "")},
                                    {"label": "音轨号", "value": root.positiveDetail(songDetailsScroll.details.trackNumber, "")},
                                    {"label": "碟片号", "value": root.positiveDetail(songDetailsScroll.details.discNumber, "")},
                                    {"label": "时长", "value": root.formatDuration(songDetailsScroll.details.durationMs)}
                                ]
                            },
                            {
                                "title": "音频信息",
                                "rows": [
                                    {"label": "格式", "value": root.detailText(songDetailsScroll.details.format)},
                                    {"label": "编码", "value": root.detailText(songDetailsScroll.details.codec)},
                                    {"label": "采样率", "value": root.formatSampleRate(songDetailsScroll.details.sampleRateHz)},
                                    {"label": "位深", "value": root.positiveDetail(songDetailsScroll.details.bitDepth, " bit")},
                                    {"label": "比特率", "value": root.formatBitrate(songDetailsScroll.details.bitrateBps)},
                                    {"label": "声道", "value": root.formatChannels(songDetailsScroll.details.channels)}
                                ]
                            },
                            {
                                "title": "节奏分析",
                                "rows": [
                                    {"label": "检测速度", "value": root.rhythmAnalysisState.detectedTempoText},
                                    {"label": "平均速度", "value": root.rhythmAnalysisState.detectedTempoAverageText},
                                    {"label": "节奏状态", "value": root.rhythmAnalysisState.detectedTempoStabilityText},
                                    {"label": "分析引擎", "value": root.detailText(root.rhythmAnalysisState.backendId
                                        || root.settingsViewModel.rhythmRuntimeText)},
                                    {"label": "分析来源", "value": songDetailsScroll.details.onlineSource ? "此来源未开放" : ({
                                        "hit": "正式缓存", "analyzed": "正式分析", "miss-acquiring": "正在分析",
                                        "provisional": "临时分析", "provisional-final-failed": "临时分析（正式分析失败）",
                                        "failed": "分析失败", "none": "尚无分析"
                                    })[root.rhythmAnalysisState.cacheStatus] || root.detailText(root.rhythmAnalysisState.cacheStatus)}
                                ]
                            },
                            {
                                "title": songDetailsScroll.details.onlineSource ? "在线录音" : "文件",
                                "rows": songDetailsScroll.details.onlineSource ? [
                                    {"label": "来源", "value": songDetailsScroll.details.onlineSource},
                                    {"label": "录音版本", "value": songDetailsScroll.details.recordingVersion},
                                    {"label": "整曲节奏", "value": "来源未开放"}
                                ] : [
                                    {"label": "文件大小", "value": root.formatFileSize(songDetailsScroll.details.fileSizeBytes)},
                                    {"label": "文件位置", "value": root.detailText(songDetailsScroll.details.filePath)}
                                ]
                            }
                        ]

                        delegate: ColumnLayout {
                            required property var modelData
                            visible: root.detailPane === (modelData.title === "节奏分析" ? 1 : 2)
                            Layout.fillWidth: true
                            spacing: root.theme.spaceXs

                            Label {
                                Layout.fillWidth: true
                                text: modelData.title
                                color: root.theme.accent
                                font.pixelSize: root.theme.typeMetadata
                                font.weight: Font.DemiBold
                                font.letterSpacing: 1.1
                            }
                            Rectangle {
                                Layout.fillWidth: true
                                Layout.preferredHeight: 1
                                color: "#20ffffff"
                            }
                            Repeater {
                                model: modelData.rows
                                delegate: RowLayout {
                                    required property var modelData
                                    Layout.fillWidth: true
                                    spacing: root.theme.spaceLg
                                    Label {
                                        Layout.preferredWidth: 82
                                        text: modelData.label
                                        color: root.theme.immersiveSecondaryText
                                        font.pixelSize: root.theme.typeMetadata
                                    }
                                    ArtistCredits {
                                        readonly property bool isAlbum: modelData.label === "专辑"
                                        objectName: modelData.label === "艺术家" ? "detailArtist" : isAlbum ? "detailAlbum" : ""
                                        Layout.fillWidth: true
                                        theme: root.theme
                                        names: isAlbum ? "" : modelData.value
                                        album: isAlbum ? modelData.value : ""
                                        albumLink: isAlbum && !!songDetailsScroll.details.hasAlbum
                                        links: modelData.label === "艺术家" ? songDetailsScroll.details.artistLinks || [] : []
                                        maximumLineCount: 20
                                        function visit(credit) {
                                            if (sourceAccount) {
                                                root.resumeInfo = {key: root.viewModel.currentTrackId,
                                                    offset: songDetailsScroll.contentItem.contentY}
                                                if (isAlbum) sourceAccount.trackAlbum(root.viewModel.currentTrackId)
                                                else sourceAccount.trackArtist(root.viewModel.currentTrackId, credit)
                                                if (!sourceAccount.artist.state.active) root.resumeInfo = null
                                            }
                                        }
                                        onChosen: credit => visit(credit)
                                        onAlbumChosen: visit(-1)
                                        baseColor: root.theme.immersivePrimaryText
                                        font.pixelSize: root.theme.typeBody
                                        wrapMode: Text.WrapAnywhere
                                        horizontalAlignment: Text.AlignRight
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    function contextTitle(context) {
        const titles = {
            "visual": "沉浸外观",
            "lyrics": "完整歌词",
            "queue": "当前播放队列",
            "album": "当前专辑",
            "details": "歌曲详情"
        }
        return titles[context] || ""
    }

    function contextSubtitle(context) {
        const subtitles = {
            "lyrics": "滚动查看其他歌词，随时回到当前行",
            "queue": "双击播放，拖动右侧三条横线调整顺序",
            "album": "当前歌曲所属专辑的音乐库数据",
            "details": "歌曲信息、节奏状态与本曲校准"
        }
        return subtitles[context] || ""
    }

}
