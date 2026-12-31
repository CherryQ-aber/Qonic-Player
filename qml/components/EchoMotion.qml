import QtQuick
import "EchoWaves.js" as Waves

Item {
    id: motion
    objectName: "echoMotion"
    required property var host
    readonly property var player: host.player
    readonly property var audio: host.home.response
    readonly property var rhythm: host.rhythm
    readonly property var beats: host.home.beatSource
    readonly property var options: host.options
    readonly property var waves: Waves.create()
    readonly property bool playing: host.visible && player.hasTrack && !player.isSeeking
                                    && player.playbackState === "正在播放"
    // Only the scenery continues through a handoff. The disc, meter and beat
    // effects keep their original playback and analysis requirements.
    readonly property bool drifting: atmosphere && (playing ||
        (player.preparingPlayback === true && !player.isSeeking))
    readonly property bool live: playing && !player.muted && audio.spectrumAvailable
    readonly property bool timeline: rhythm.available && !rhythm.provisional && rhythm.trackId === player.currentTrackId
                                  && rhythm.sourceGeneration === audio.metadata.sourceGeneration
    readonly property string stream: [player.currentTrackId, audio.lifecycleGeneration,
                                      audio.metadata.sourceGeneration].join("/")
    readonly property string epoch: [rhythm.sourceGeneration, rhythm.visualSeekGeneration,
                                     rhythm.visualProjectionGeneration, timeline].join("/")
    readonly property bool reactive: live && timeline && beats.rhythmEventActive && options.echoCoreRhythm === true && !host.reduced
    readonly property bool fresh: live && sampleAge < .22
    readonly property bool impactEnabled: reactive && options.echoImpactEnabled && options.echoImpact > 0
    readonly property bool emitWaves: reactive && options.echoRipples && options.echoIntensity > 0
    property real sampleAge: 1
    property bool framePending: false
    signal frameReady()
    property real contact: 0
    property int lastMarker: -1
    property int serial: 0
    property int frontCount: 0
    property int revision: 0
    property real angle: 0
    property real ambientSeconds: 0
    readonly property bool atmosphere: host.gpu === true && options.echoAmbient === true && !host.reduced
                                       && (options.echoStyle !== "beach" || host.theme.echoBeachAvailable)
                                       && (!host.world || host.theme.echoWorldAvailable)
                                       && (options.echoStyle !== "deep" || host.theme.echoDeepAvailable)
                                       && (options.echoStyle !== "study" || host.theme.echoStudyAvailable)
    property real velocity: playing && !host.reduced ? options.echoRotation / 100 : 0
    // The large pressing uses the classic Core's shallow contact and single recovery.
    readonly property real discScale: impactEnabled && fresh
        ? 1 - (1-host.theme.musicCoreBeatImpactScale)*contact*options.echoImpact/100 : 1

    Behavior on velocity {
        id: spin
        enabled: !motion.host.reduced
        // Capture the reason as the target changes. Loading the next song
        // must not shorten a coast already in progress.
        property bool coasting: false
        onTargetValueChanged: coasting = targetValue === 0 && motion.player.playbackState === "已停止"
        NumberAnimation {
            duration: spin.coasting ? 3000 : motion.host.theme.musicCoreDiscAccelerationDuration
            easing.type: spin.coasting ? Easing.InOutSine : Easing.InOutCubic
        }
    }
    NumberAnimation {
        id: recovery
        target: motion
        property: "contact"
        to: 0
        easing.type: Easing.OutQuint
    }

    function clearWaves() {
        if (!waves) return
        Waves.clear(waves)
        frontCount = 0
        revision++
    }
    function settle() {
        recovery.stop()
        contact = 0
    }
    function resetBeat() {
        if (!beats) return
        lastMarker = beats.rhythmEventBeatIndex
        settle()
        clearWaves()
    }
    function reset() {
        sampleAge = 1
        framePending = false
        resetBeat()
    }
    onStreamChanged: reset()
    onEpochChanged: resetBeat()
    onReactiveChanged: resetBeat()
    onLiveChanged: reset()
    onImpactEnabledChanged: if (!impactEnabled) settle()
    onEmitWavesChanged: if (!emitWaves) clearWaves()

    function marker() {
        const i = beats.rhythmEventBeatIndex
        const advanced = i === lastMarker + 1
        lastMarker = i
        if (!advanced || !reactive || !fresh || (!impactEnabled && !emitWaves)) return
        // Select the same beats after a seek or switch. Existing fronts keep travelling.
        if (options.echoHalfSpeed && i % 2 !== 0) return
        const interval = rhythm.stableBeatInterval || rhythm.localBeatInterval
        if (!Number.isFinite(interval) || interval <= 0) return
        serial++
        if (impactEnabled) {
            const theme = host.theme
            recovery.stop()
            contact = 1
            recovery.duration = Math.round(Math.max(theme.musicCoreBeatRecoveryMinimumDuration,
                Math.min(theme.musicCoreBeatRecoveryMaximumDuration,
                         interval*1000*theme.musicCoreBeatRecoveryIntervalMultiplier)))
            recovery.start()
        }
        // PCM colours a confirmed beat. It can never create one.
        if (!emitWaves) return
        const bassLevel = .55*audio.bassEnergy + .45*audio.subEnergy
        const accent = .26 + .36*bassLevel + .21*audio.rmsLevel + .34*audio.lowTransient
        if (Waves.launch(waves, host.radius*discScale, Math.min(1, accent)))
            frontCount = waves.fronts.length
    }
    function sample() {
        if (!live) return
        const bands = audio.meterAvailable ? audio.meterMixed : audio.spectrumFastMixed
        const stamp = audio.metadata.timestampSeconds
        if (bands.length !== 48 || !Number.isFinite(stamp) || stamp < 0) {
            reset()
            return
        }
        for (let i = 0; i < bands.length; ++i) {
            if (!Number.isFinite(bands[i])) {
                reset()
                return
            }
        }
        if (!fresh) lastMarker = beats.rhythmEventBeatIndex
        sampleAge = 0
        frameReady()
    }
    Connections {
        target: motion.beats
        function onPrimaryBeatSerialChanged() { motion.marker() }
    }
    Connections {
        target: motion.audio
        function onFrameIndexChanged() { motion.framePending = true }
    }
    Component.onCompleted: reset()

    FrameAnimation {
        running: motion.host.visible && (motion.live || motion.velocity > .001 || motion.drifting)
        onTriggered: {
            const dt = Math.max(0, frameTime)
            if (motion.drifting)
                motion.ambientSeconds += Math.min(.1, dt)
            if (motion.velocity > 0 && !motion.host.reduced)
                motion.angle = (motion.angle + Math.min(.1, dt) * motion.velocity * 360000
                                / motion.host.theme.musicCoreDiscRotationDuration) % 360
            if (motion.sampleAge < .22) {
                motion.sampleAge += dt
                if (motion.sampleAge >= .22) motion.reset()
            }
            // Consume a coherent PCM frame once. The scene owns this callback,
            // so unloading Echo also cancels any pending meter publication.
            if (motion.framePending) {
                motion.framePending = false
                motion.sample()
            }
            if (motion.frontCount > 0) {
                Waves.advance(motion.waves, dt, motion.options.echoSpeed / 100,
                              Math.hypot(motion.host.width, motion.host.height))
                motion.frontCount = motion.waves.fronts.length
                motion.revision++
            }
        }
    }
}
