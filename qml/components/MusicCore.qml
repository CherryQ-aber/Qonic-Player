import QtQuick
import QtQuick.Controls
import Qt5Compat.GraphicalEffects

Item {
    id: core
    required property var theme
    required property var viewModel
    required property var libraryViewModel
    required property var rhythmAnalysisState
    property string interactionState: "centered"
    property bool showArtwork: true
    property bool coreRhythm: true
    property string appearancePreset: "pulse"
    property Component customFace: null
    property real decorativeSeconds: 0
    readonly property real presentedScale: reactiveBody.scale
    property bool reducedMotion: false
    property real contextFactor: 1.0
    readonly property bool hasArtwork: libraryViewModel.currentArtworkUrl.length > 0
    readonly property bool displayArtwork: !customFace && showArtwork && hasArtwork
    readonly property bool fallbackActive: !displayArtwork
    readonly property int artworkStatus: artworkImage.status
    readonly property alias artworkTexture: artworkImage
    readonly property Item artworkAnchor: artworkFrame
    // Core presentation identity is intentionally independent from the
    // Primary Ripple serial. Rhythm facts remain read-only; this component
    // only schedules its own scale response around the next marker.
    property int coreImpulseSerial: 0
    readonly property bool motionV1Enabled: rhythmAnalysisState.motionV1Enabled === true
    readonly property bool rhythmActive: rhythmAnalysisState.available
        && (rhythmAnalysisState.rhythmActive || rhythmAnalysisState.active)
        && coreRhythm && !reducedMotion
    readonly property bool legacyMotionActive: rhythmActive && !motionV1Enabled
    readonly property int rhythmBeatIndex:
        Number(rhythmAnalysisState.beatIndex)
    readonly property real rhythmTimeToNextBeat: Math.max(
        0,
        Number(rhythmAnalysisState.timeToNextBeat) || 0
    )
    readonly property real rhythmStableBeatInterval: Math.max(
        0,
        Number(rhythmAnalysisState.stableBeatInterval) || 0
    )
    readonly property int rhythmSourceGeneration:
        Number(rhythmAnalysisState.sourceGeneration) || 0
    readonly property bool rhythmProvisional:
        rhythmAnalysisState.provisional === true
    property int preparedBeatIndex: -1
    property int presentedBeatIndex: -1
    property int motionSourceGeneration: -1
    property int observedBeatIndex: -1
    property bool observedProvisional: false
    property bool rhythmWasActive: false
    property real beatContractionScale: 1.0
    property int preCompressionDuration: 0
    property int beatSharpnessDuration: 0
    property int beatRecoveryDuration: theme.musicCoreBeatRecoveryMinimumDuration
    readonly property bool discMotionActive: displayArtwork && viewModel.hasTrack
        && viewModel.playbackState === "正在播放" && !reducedMotion
    property real discRotationSpeed: discMotionActive ? 1 : 0
    property real discAngle: 0

    function recoveryDurationForStableTempo() {
        const intervalMs = rhythmStableBeatInterval * 1000
        const candidate = intervalMs > 0
            ? intervalMs * theme.musicCoreBeatRecoveryIntervalMultiplier
            : theme.musicCoreBeatRecoveryMinimumDuration
        return Math.round(Math.max(
            theme.musicCoreBeatRecoveryMinimumDuration,
            Math.min(theme.musicCoreBeatRecoveryMaximumDuration, candidate)
        ))
    }

    function stopCoreMotionPreservingScale() {
        corePreparedBeatMotion.stop()
        coreLateBeatMotion.stop()
        coreMarkerFallbackMotion.stop()
    }

    function prepareUpcomingBeat() {
        if (!legacyMotionActive || rhythmBeatIndex < -1)
            return
        const upcomingBeatIndex = rhythmBeatIndex + 1
        if (preparedBeatIndex === upcomingBeatIndex
                || presentedBeatIndex >= upcomingBeatIndex)
            return
        const remainingMs = rhythmTimeToNextBeat * 1000
        if (remainingMs <= 0
                || remainingMs > theme.musicCorePreBeatWindowDuration)
            return

        stopCoreMotionPreservingScale()
        preparedBeatIndex = upcomingBeatIndex
        beatRecoveryDuration = recoveryDurationForStableTempo()
        if (remainingMs > theme.musicCoreBeatSharpnessDuration) {
            preCompressionDuration = Math.max(
                1,
                Math.round(remainingMs - theme.musicCoreBeatSharpnessDuration)
            )
            beatSharpnessDuration = theme.musicCoreBeatSharpnessDuration
            corePreparedBeatMotion.restart()
        } else {
            // A late frame may approach the marker directly, but never plays
            // the missing anticipation after the audible Beat.
            beatSharpnessDuration = Math.max(1, Math.round(remainingMs))
            coreLateBeatMotion.restart()
        }
        ++coreImpulseSerial
    }

    function presentMarkerFallback(beatIndex) {
        stopCoreMotionPreservingScale()
        preparedBeatIndex = beatIndex
        presentedBeatIndex = beatIndex
        beatSharpnessDuration = theme.musicCoreBeatFallbackDuration
        beatRecoveryDuration = recoveryDurationForStableTempo()
        coreMarkerFallbackMotion.restart()
        ++coreImpulseSerial
    }

    function settleCoreMotion() {
        stopCoreMotionPreservingScale()
        beatContractionScale = 1.0
        preparedBeatIndex = -1
        presentedBeatIndex = -1
        observedBeatIndex = rhythmBeatIndex
        motionSourceGeneration = rhythmSourceGeneration
        observedProvisional = rhythmProvisional
        rhythmWasActive = false
    }

    function primeCurrentRhythmState() {
        stopCoreMotionPreservingScale()
        beatContractionScale = 1.0
        preparedBeatIndex = -1
        presentedBeatIndex = rhythmBeatIndex
        observedBeatIndex = rhythmBeatIndex
        motionSourceGeneration = rhythmSourceGeneration
        observedProvisional = rhythmProvisional
        rhythmWasActive = true
    }

    function reconcileBeatMarker() {
        if (!legacyMotionActive)
            return
        if (!rhythmWasActive
                || motionSourceGeneration !== rhythmSourceGeneration
                || observedProvisional !== rhythmProvisional) {
            primeCurrentRhythmState()
            return
        }

        const delta = rhythmBeatIndex - observedBeatIndex
        if (delta === 1) {
            if (preparedBeatIndex === rhythmBeatIndex)
                presentedBeatIndex = rhythmBeatIndex
            else
                presentMarkerFallback(rhythmBeatIndex)
        } else if (delta !== 0) {
            // Seek/correction jumps prime the accepted marker and never replay
            // skipped Beats as historical animation.
            primeCurrentRhythmState()
            return
        }
        observedBeatIndex = rhythmBeatIndex
    }

    onLegacyMotionActiveChanged: {
        if (!core.legacyMotionActive)
            core.settleCoreMotion()
        else
            Qt.callLater(core.primeCurrentRhythmState)
    }
    onRhythmBeatIndexChanged: Qt.callLater(core.reconcileBeatMarker)
    onRhythmTimeToNextBeatChanged: Qt.callLater(core.prepareUpcomingBeat)
    onRhythmSourceGenerationChanged: {
        core.settleCoreMotion()
        if (core.legacyMotionActive)
            Qt.callLater(core.primeCurrentRhythmState)
    }
    onRhythmProvisionalChanged: {
        core.settleCoreMotion()
        if (core.legacyMotionActive)
            Qt.callLater(core.primeCurrentRhythmState)
    }
    Component.onCompleted: {
        if (core.legacyMotionActive)
            core.primeCurrentRhythmState()
        else
            core.settleCoreMotion()
    }

    SequentialAnimation {
        id: corePreparedBeatMotion
        NumberAnimation {
            target: core
            property: "beatContractionScale"
            to: core.theme.musicCorePreCompressionScale
            duration: core.preCompressionDuration
            easing.type: Easing.OutCubic
        }
        NumberAnimation {
            target: core
            property: "beatContractionScale"
            to: core.theme.musicCoreBeatImpactScale
            duration: core.beatSharpnessDuration
            easing.type: Easing.OutCubic
        }
        NumberAnimation {
            target: core
            property: "beatContractionScale"
            to: 1.0
            duration: core.beatRecoveryDuration
            easing.type: Easing.OutQuint
        }
    }
    SequentialAnimation {
        id: coreLateBeatMotion
        NumberAnimation {
            target: core
            property: "beatContractionScale"
            to: core.theme.musicCoreBeatImpactScale
            duration: core.beatSharpnessDuration
            easing.type: Easing.OutCubic
        }
        NumberAnimation {
            target: core
            property: "beatContractionScale"
            to: 1.0
            duration: core.beatRecoveryDuration
            easing.type: Easing.OutQuint
        }
    }
    SequentialAnimation {
        id: coreMarkerFallbackMotion
        NumberAnimation {
            target: core
            property: "beatContractionScale"
            to: core.theme.musicCoreBeatImpactScale
            duration: core.beatSharpnessDuration
            easing.type: Easing.OutCubic
        }
        NumberAnimation {
            target: core
            property: "beatContractionScale"
            to: 1.0
            duration: core.beatRecoveryDuration
            easing.type: Easing.OutQuint
        }
    }
    Behavior on discRotationSpeed {
        enabled: !core.reducedMotion
        NumberAnimation {
            duration: core.theme.musicCoreDiscAccelerationDuration
            easing.type: Easing.InOutCubic
        }
    }

    Accessible.name: viewModel.hasTrack
                     ? "音乐核心：" + viewModel.trackTitle
                     : "音乐核心：尚未播放歌曲"
    Accessible.role: Accessible.Graphic

    Item {
        id: reactiveBody
        objectName: "musicCoreReactiveBody"
        x: 0
        y: 0
        width: parent.width
        height: parent.height
        scale: core.motionV1Enabled
            ? (!core.coreRhythm || core.reducedMotion ? 1.0 : Number(core.rhythmAnalysisState.motionV1Scale) || 1.0)
            : (core.rhythmActive ? core.beatContractionScale : 1.0)
        transformOrigin: Item.Center

        Loader {
            objectName: "musicCoreFace"
            width: reactiveBody.width
            height: reactiveBody.height
            active: core.visible && !!core.customFace
            sourceComponent: core.customFace
        }

        Rectangle {
            id: outerEdge
            objectName: "musicCoreArtworkBackground"
            visible: !core.customFace
            anchors.fill: parent
            radius: width / 2
            color: core.libraryViewModel.currentArtworkSurfaceColor
            border.width: 1
            border.color: Qt.rgba(1, 1, 1, 0.18)
            Behavior on border.width {
                NumberAnimation { duration: core.theme.microMotionDuration }
            }
        }

        CorePresetChrome {
            visible: !core.customFace
            anchors.fill: parent
            anchors.margins: 3
            preset: core.appearancePreset
            accentColor: core.libraryViewModel.currentArtworkAccentColor
            surfaceColor: core.libraryViewModel.currentArtworkSurfaceColor
        }

        VisualMaterial {
            objectName: "coreChromeMaterial"
            anchors.fill: parent
            anchors.margins: 3
            visible: !core.customFace && core.appearancePreset !== "flow"
            materialMode: 0
            primaryColor: core.libraryViewModel.currentArtworkAccentColor
            innerFraction: core.appearancePreset === "pulse" ? 0.55
                         : 0.89
            strength: core.appearancePreset === "pulse" ? 0.94 : 0.60
        }

        Item {
            id: artworkFrame
            visible: !core.customFace
            objectName: "immersiveCoreArtwork"
            anchors.fill: parent
            // Keep the circular mask and its backing texture stable on slider drags.
            anchors.margins: core.appearancePreset === "pulse" ? parent.width * 0.22
                            : core.appearancePreset === "flow" ? parent.width * 0.035
                            : core.theme.musicCoreArtworkInset

            Rectangle {
                id: nativeDisc
                objectName: "qonicNativeCoreSurface"
                anchors.fill: parent
                radius: width / 2
                color: core.libraryViewModel.currentArtworkSurfaceColor
                border.width: 1
                border.color: Qt.rgba(1, 1, 1, 0.16)

                // A silent first-run pressing. Keep the normal song artwork and
                // theme fallback unchanged once a real session is available.
                Loader {
                    anchors.fill: parent
                    active: !core.customFace && !core.viewModel.hasTrack && core.appearancePreset !== "osu"
                    sourceComponent: Rectangle {
                        radius: width/2
                        gradient: Gradient {
                            GradientStop { position: 0; color: "#23475a" }
                            GradientStop { position: .43; color: "#122036" }
                            GradientStop { position: 1; color: "#302648" }
                        }
                        Repeater {
                            model: 22
                            Rectangle {
                                required property int index
                                anchors.centerIn: parent
                                width: parent.width*(.43+index*.025)
                                height: width
                                radius: width/2
                                color: "transparent"
                                border.color: index%6 === 0 ? "#426ee7ee" : "#137ddcea"
                            }
                        }
                        Glyph {
                            anchors.centerIn: parent
                            width: parent.width*.19
                            height: width
                            kind: "brand"
                            ink: core.theme.stageAccent
                        }
                    }
                }
                Repeater {
                    model: core.customFace ? 0 : 12
                    delegate: Rectangle {
                        required property int index
                        width: 1
                        height: parent.height * 0.43
                        x: parent.width / 2 - width / 2
                        y: parent.height * 0.07
                        color: core.libraryViewModel.currentArtworkAccentColor
                        opacity: index % 3 === 0 ? 0.16 : 0.07
                        transformOrigin: Item.Bottom
                        rotation: index * 30
                    }
                }

                Rectangle {
                    anchors.centerIn: parent
                    visible: (core.viewModel.hasTrack || core.appearancePreset === "osu")
                    width: parent.width * 0.34
                    height: width
                    radius: width / 2
                    color: Qt.rgba(0.04, 0.055, 0.075, 0.72)
                    border.width: 1
                    border.color: core.libraryViewModel.currentArtworkAccentColor
                }
                Label {
                    objectName: "musicCoreFallbackMark"
                    visible: (core.viewModel.hasTrack || core.appearancePreset === "osu")
                    anchors.centerIn: parent
                    text: "QONIC"
                    color: core.libraryViewModel.currentArtworkTextColor
                    opacity: 0.68
                    font.pixelSize: Math.max(9, parent.width * 0.038)
                    font.weight: Font.DemiBold
                    font.letterSpacing: 1.5
                }
            }

            Image {
                id: artworkImage
                objectName: "musicCoreArtworkImage"
                anchors.fill: parent
                source: core.customFace ? "" : core.libraryViewModel.currentArtworkUrl
                // Preserve local transitions. Never show the previous disc for an incoming session image.
                visible: core.displayArtwork && (cache || status === Image.Ready)
                fillMode: Image.PreserveAspectCrop
                rotation: core.discAngle
                asynchronous: true
                cache: !source.toString().startsWith("image://sessionart/")
                retainWhileLoading: true
                sourceSize.width: core.theme.musicCoreMaxDiameter
                sourceSize.height: core.theme.musicCoreMaxDiameter
                layer.enabled: visible
                layer.effect: OpacityMask {
                    maskSource: Rectangle {
                        id: artworkMask
                        objectName: "musicCoreCircularMask"
                        width: artworkImage.width
                        height: artworkImage.height
                        radius: width / 2
                    }
                    cached: false
                }
            }

            Loader {
                anchors.fill: parent
                active: !core.customFace && core.appearancePreset !== "pulse"
                sourceComponent: Component {
                    Rectangle {
                        radius: width / 2
                        gradient: Gradient {
                            GradientStop { position: 0; color: "#38ffffff" }
                            GradientStop { position: 0.36; color: "#00ffffff" }
                            GradientStop { position: 0.65; color: "#00000000" }
                            GradientStop { position: 1; color: "#66000000" }
                        }
                    }
                }
            }

            VisualMaterial {
                objectName: "coreOpticalMaterial"
                anchors.fill: parent
                visible: core.appearancePreset === "flow"
                materialMode: core.displayArtwork || core.appearancePreset !== "flow" ? 2 : 1
                primaryColor: core.libraryViewModel.currentArtworkAccentColor
                flowTime: core.reducedMotion ? 0 : core.decorativeSeconds
                strength: core.appearancePreset === "flow" ? 1 : 0.65
            }

            FrameAnimation {
                id: discFrameAnimation
                running: core.displayArtwork && !core.reducedMotion
                         && (core.discMotionActive || core.discRotationSpeed > 0.001)
                onTriggered: {
                    core.discAngle = (artworkImage.rotation + frameTime * 360
                                  / (core.theme.musicCoreDiscRotationDuration / 1000)
                                  * core.discRotationSpeed) % 360
                }
            }
        }

        Rectangle {
            id: labelRing
            objectName: "musicCoreLabelRing"
            visible: !core.customFace && core.appearancePreset !== "flow"
            anchors.centerIn: parent
            width: Math.max(core.theme.musicCoreHubMinDiameter,
                            parent.width * core.theme.musicCoreHubRatio
                            * (core.appearancePreset === "pulse" ? 0.78 : 1.0))
            height: width
            radius: width / 2
            color: Qt.rgba(
                core.libraryViewModel.currentArtworkSurfaceColor.r,
                core.libraryViewModel.currentArtworkSurfaceColor.g,
                core.libraryViewModel.currentArtworkSurfaceColor.b,
                0.86
            )
            border.width: 1
            border.color: Qt.rgba(1, 1, 1, 0.22)
            Rectangle {
                visible: core.appearancePreset === "pulse"
                anchors.fill: parent
                anchors.margins: 1
                radius: width / 2
                gradient: Gradient {
                    GradientStop { position: 0.0; color: "#c04a5663" }
                    GradientStop { position: 0.48; color: "#df18222d" }
                    GradientStop { position: 1.0; color: "#d33b4854" }
                }
            }
        }

        Rectangle {
            id: spindle
            objectName: "musicCoreSpindle"
            visible: !core.customFace && core.appearancePreset !== "flow"
            anchors.centerIn: parent
            width: core.theme.musicCoreSpindleDiameter
            height: width
            radius: width / 2
            color: core.libraryViewModel.currentArtworkAccentColor
            border.width: 1
            border.color: Qt.rgba(1, 1, 1, 0.45)
        }
    }

}
