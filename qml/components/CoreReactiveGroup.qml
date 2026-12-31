import QtQuick
import "VisualPresetPolicy.js" as PresetPolicy

Item {
    id: group
    required property var theme
    required property var viewModel
    required property var libraryViewModel
    required property var visualResponseProjection
    required property var rhythmAnalysisState
    required property var settingsViewModel
    property string interactionState: "centered"
    property bool reducedMotion: false
    property real coreDiameter: 280
    property real maximumRippleRadius: 430
    property color accentColor: "white"
    property real contextFactor: 1.0
    readonly property bool coreRhythm: PresetPolicy.rhythmEnabled(settingsViewModel)
    readonly property string visualPreset: PresetPolicy.normalizePreset(settingsViewModel.visualPreset)
    property string effectiveSpectrumStyle: PresetPolicy.effectiveSpectrumStyle(
        visualPreset, settingsViewModel.spectrumStyle)
    property real maximumSpectrumRadius: Math.max(0, Math.min(width, height) / 2 - 2)
    // The disc moves within a fixed support. Root geometry must not
    // shrink and expand with every disc tick.
    readonly property real attachedCoreRadius: coreDiameter * musicCore.presentedScale / 2
    readonly property real supportRadius: coreDiameter * 0.516
    readonly property real supportPhase: Math.max(0, Math.min(1,
        Number(rhythmAnalysisState.beatPhase) || 0))
    readonly property real supportAccent: coreRhythm && rhythmEventActive
        && rhythmAnalysisState.motionV1Enabled === true && !reducedMotion
        ? Math.pow(Math.max(0, 1 - supportPhase / 0.65), 3) : 0
    readonly property bool osu: visualPreset === "osu"
    readonly property bool separateCore: visualPreset === "echo" || visualPreset === "rave"
    // Echo shares the cover and beat markers, but owns its record motion.
    readonly property Item artworkTexture: musicCore.artworkTexture
    readonly property bool filaments: effectiveSpectrumStyle === "filaments"
    readonly property bool osuEnhanced: osu && cookie.item !== null && cookie.item.enhanced
    readonly property bool fixedOrbitMeter: !osu
        && visualResponseProjection.meterDynamicsAvailable === true
    readonly property int rhythmEventSourceGeneration:
        Number(rhythmAnalysisState.sourceGeneration) || 0
    readonly property int rhythmEventSeekGeneration:
        rhythmAnalysisState.motionV1Enabled === true
        ? Number(rhythmAnalysisState.visualSeekGeneration) || 0 : 0
    readonly property int rhythmEventProjectionGeneration:
        rhythmAnalysisState.motionV1Enabled === true
        ? Number(rhythmAnalysisState.visualProjectionGeneration) || 0 : 0
    readonly property int rhythmEventBeatIndex:
        Number(rhythmAnalysisState.beatIndex)
    readonly property bool rhythmEventActive: rhythmAnalysisState.available
        && (rhythmAnalysisState.rhythmActive || rhythmAnalysisState.active)
        && rhythmEventBeatIndex >= 0 && !reducedMotion
    readonly property real rhythmEventBeatInterval: Math.max(
        0,
        Number(rhythmAnalysisState.stableBeatInterval)
            || Number(rhythmAnalysisState.beatInterval) || 0
    )
    readonly property bool rhythmEventProvisional:
        rhythmAnalysisState.provisional === true
    property int primaryBeatSerial: 0
    property int presentedBeatIndex: -1
    property int presentedSourceGeneration: -1
    property int presentedProjectionGeneration: -1
    property bool presentedProvisional: false
    property bool rhythmWasActive: false

    function forceCoreFocus() {
        if (osu) { if (cookie.item) cookie.item.forceActiveFocus() }
        else musicCore.forceActiveFocus()
    }

    function resetPrimaryBeatPresentation() {
        presentedSourceGeneration = rhythmEventSourceGeneration
        presentedProjectionGeneration = rhythmEventProjectionGeneration
        presentedProvisional = rhythmEventProvisional
        presentedBeatIndex = -1
        rhythmWasActive = false
    }

    function reconcilePrimaryBeatPresentation() {
        if (presentedSourceGeneration !== rhythmEventSourceGeneration
                || presentedProvisional !== rhythmEventProvisional
                || presentedProjectionGeneration !== rhythmEventProjectionGeneration)
            resetPrimaryBeatPresentation()
        if (!rhythmEventActive) {
            presentedBeatIndex = rhythmEventBeatIndex
            rhythmWasActive = false
            return
        }
        if (!rhythmWasActive) {
            // Acquisition, Seek completion, and Resume prime the current
            // marker without fabricating a late or historical ripple.
            presentedBeatIndex = rhythmEventBeatIndex
            rhythmWasActive = true
            return
        }
        if (rhythmEventBeatIndex > presentedBeatIndex) {
            presentedBeatIndex = rhythmEventBeatIndex
            ++primaryBeatSerial
        }
    }

    onRhythmEventSourceGenerationChanged: {
        resetPrimaryBeatPresentation()
        Qt.callLater(reconcilePrimaryBeatPresentation)
    }
    onRhythmEventBeatIndexChanged:
        Qt.callLater(reconcilePrimaryBeatPresentation)
    onRhythmEventProvisionalChanged: {
        resetPrimaryBeatPresentation()
        Qt.callLater(reconcilePrimaryBeatPresentation)
    }
    onRhythmEventProjectionGenerationChanged: {
        resetPrimaryBeatPresentation()
        primaryRippleField.reset()
        Qt.callLater(reconcilePrimaryBeatPresentation)
    }
    onRhythmEventSeekGenerationChanged: {
        resetPrimaryBeatPresentation()
        Qt.callLater(reconcilePrimaryBeatPresentation)
    }
    onRhythmEventActiveChanged: {
        if (!rhythmEventActive)
            rhythmWasActive = false
        Qt.callLater(reconcilePrimaryBeatPresentation)
    }
    Component.onCompleted: reconcilePrimaryBeatPresentation()

    DecorativePresentationClock {
        id: decorativeClock
        anchorSeconds: group.rhythmAnalysisState.available
            && group.rhythmAnalysisState.motionV1Enabled === true
            && Number.isFinite(Number(group.rhythmAnalysisState.visualPositionSeconds))
            ? Number(group.rhythmAnalysisState.visualPositionSeconds)
            : Math.max(0, Number(group.viewModel.positionMs) || 0) / 1000
        running: group.visible && group.visualPreset === "flow"
            && !group.reducedMotion && group.viewModel.playbackState === "正在播放"
            && group.viewModel.isSeeking !== true
        epoch: group.rhythmEventSourceGeneration + ":" + group.rhythmEventSeekGeneration
            + ":" + group.rhythmEventProjectionGeneration
            + ":" + group.rhythmAnalysisState.available
            + ":" + group.rhythmEventActive
            + ":" + (group.viewModel.isSeeking === true)
    }

    CoreRippleField {
        id: primaryRippleField
        objectName: "primaryRippleField"
        anchors.fill: parent
        fieldRole: "primary"
        originX: width / 2
        originY: height / 2
        baseDiameter: group.coreDiameter
        maximumRadius: group.maximumRippleRadius
        visible: group.coreRhythm && !group.osu && !group.filaments
        analysisActive: visible && group.rhythmEventActive
        pulseSerial: group.primaryBeatSerial
        pulseStrength: 1.0
        beatIntervalSeconds: group.rhythmEventBeatInterval
        reducedMotion: group.reducedMotion
        contextFactor: group.contextFactor
        accentColor: group.accentColor
        theme: group.theme
    }

    // Keep the contact highlight while the disc is compressed, even as the beat fades.
    readonly property real contactLight: coreRhythm && rhythmEventActive && !osu
        && rhythmAnalysisState.motionV1Enabled === true
        ? support.compression * contextFactor : 0

    CoreSupportRim {
        id: support
        visible: !group.osu && !group.filaments
        anchors.centerIn: parent
        width: group.supportRadius * 2
        height: width
        outerRadius: group.supportRadius
        discRadius: group.attachedCoreRadius
        phaseAccent: group.supportAccent
        reducedMotion: group.reducedMotion
        contextFactor: group.contextFactor
        accentColor: Qt.tint(group.accentColor, Qt.rgba(1, 1, 1, 0.30 * group.contactLight))
    }

    VisualMaterial {
        objectName: "coreSupportGlowMaterial"
        anchors.centerIn: parent
        width: 2 * Math.max(0, Math.min(group.maximumSpectrumRadius, group.supportRadius * 1.15))
        height: width
        visible: !group.osu && !group.filaments && width > 2 * group.supportRadius + 4
        materialMode: 3
        primaryColor: support.accentColor
        rimFraction: group.supportRadius / Math.max(1, width / 2)
        impact: Math.max(group.supportAccent, 0.82 * group.contactLight)
        contactGlow: group.contactLight
        strength: group.contextFactor * (group.visualPreset === "flow" ? 0.68 : 0.88)
                  * (1 + 0.24 * group.contactLight)
    }

    // Preserve the spectrum gain when the surrounding light recedes behind a panel.
    Loader {
        anchors.fill: parent
        active: !group.osu && !group.filaments && !group.separateCore
        sourceComponent: Component {
            PresetSpectrumField {
                preset: group.visualPreset
                flowHistoryEnabled: group.visualPreset === "flow"
                coreDiameter: group.coreDiameter
                accentColor: group.accentColor
                reducedMotion: group.reducedMotion
                orbitEnabled: group.effectiveSpectrumStyle === "orbit"
                attachedRadius: group.supportRadius
                maximumRadius: group.maximumSpectrumRadius
                spectrumAvailable: group.visualResponseProjection.spectrumAvailable
                fixedReference: group.fixedOrbitMeter
                fastMixed: group.fixedOrbitMeter ? group.visualResponseProjection.meterMixed : group.visualResponseProjection.spectrumFastMixed
                fastLeft: group.fixedOrbitMeter ? group.visualResponseProjection.meterLeft : group.visualResponseProjection.spectrumFastLeft
                fastRight: group.fixedOrbitMeter ? group.visualResponseProjection.meterRight : group.visualResponseProjection.spectrumFastRight
                slowMixed: group.fixedOrbitMeter ? group.visualResponseProjection.meterSlowMixed : group.visualResponseProjection.spectrumSlowMixed
                slowLeft: group.fixedOrbitMeter ? group.visualResponseProjection.meterSlowLeft : group.visualResponseProjection.spectrumSlowLeft
                slowRight: group.fixedOrbitMeter ? group.visualResponseProjection.meterSlowRight : group.visualResponseProjection.spectrumSlowRight
                // Sample the projected playback clock, never a second BPM clock.
                beatActive: group.rhythmEventActive
                    && group.rhythmAnalysisState.motionV1Enabled === true
                beatIndex: group.rhythmEventBeatIndex
                beatPhase: Number(group.rhythmAnalysisState.beatPhase) || 0
                playbackSeconds: decorativeClock.seconds
                presentationEpoch: group.rhythmEventSourceGeneration + ":" + group.rhythmEventSeekGeneration
                    + ":" + group.visualResponseProjection.lifecycleGeneration
                    + ":" + group.fixedOrbitMeter
                presentationRunning: group.viewModel.playbackState === "正在播放"
                    && group.viewModel.isSeeking !== true
            }
        }
    }

    Loader {
        anchors.fill: parent
        id: cookie
        active: group.osu
        sourceComponent: OsuScene { host: group }
    }

    // Both faces share the stage layout and the marker clock, with their own
    // instance of the wave field instead of the disc transform.
    Component {
        id: aetherFace
        AetherCore {
            theme: group.theme
            player: group.viewModel
            audio: group.visualResponseProjection
            options: group.settingsViewModel.aether
            beatSource: group
            reduced: group.reducedMotion
            sceneScale: group.scale
            radialRoom: group.maximumSpectrumRadius
        }
    }
    Component {
        id: nexusFace
        NexusCore {
            theme: group.theme
            player: group.viewModel
            audio: group.visualResponseProjection
            options: group.settingsViewModel.nexus
            beatSource: group
            reduced: group.reducedMotion
            sceneScale: group.scale
            radialRoom: group.maximumSpectrumRadius
        }
    }

    MusicCore {
        visible: !group.osu
        id: musicCore
        objectName: "immersiveMusicCore"
        anchors.centerIn: parent
        width: group.coreDiameter
        height: width
        theme: group.theme
        viewModel: group.viewModel
        libraryViewModel: group.libraryViewModel
        rhythmAnalysisState: group.rhythmAnalysisState
        interactionState: group.interactionState
        showArtwork: group.settingsViewModel.showCoreArtwork && !group.separateCore
        // Gate both Motion v1 and the legacy contraction at their common input.
        coreRhythm: group.coreRhythm && !group.filaments && !group.separateCore
        appearancePreset: group.visualPreset
        customFace: group.visualPreset === "nexus" ? nexusFace
                  : group.visualPreset === "aether" ? aetherFace : null
        decorativeSeconds: decorativeClock.seconds
        reducedMotion: group.reducedMotion || group.osu
        contextFactor: group.contextFactor
    }
}
