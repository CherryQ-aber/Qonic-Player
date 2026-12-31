import QtQuick

Item {
    id: motion
    objectName: "raveMotion"
    required property var host
    readonly property var player: host.player
    readonly property var rhythm: host.rhythm
    readonly property var audio: host.home.response
    readonly property var beats: host.home.beatSource
    readonly property var options: host.options
    readonly property bool enabledScene: host.visible && host.gpu && !host.reduced
    readonly property bool playing: enabledScene && player.hasTrack && !player.isSeeking
                                    && player.playbackState === "正在播放"
    readonly property bool travelling: playing || (enabledScene && !player.isSeeking
                                        && player.preparingPlayback === true)
    readonly property bool ambient: enabledScene && options.raveAmbient && options.raveLights > 0
    readonly property bool live: playing && !player.muted && audio.spectrumAvailable && beats.coreRhythm
    readonly property bool timeline: rhythm.available && !rhythm.provisional
                                   && rhythm.trackId === player.currentTrackId
                                   && rhythm.sourceGeneration === audio.metadata.sourceGeneration
    readonly property bool reactive: live && timeline && beats.rhythmEventActive
    readonly property string stream: [player.currentTrackId, audio.lifecycleGeneration,
                                       audio.metadata.sourceGeneration].join("/")
    readonly property string epoch: [rhythm.sourceGeneration, rhythm.visualSeekGeneration,
                                      rhythm.visualProjectionGeneration, timeline].join("/")
    readonly property bool club: host.club
    onClubChanged: {
        // Ease in the new rig without rewinding the spindle or the song.
        entrance = 0
        resetBeat()
    }
    property real yaw: 1.37
    property real seconds: 0
    property real azimuth: 0
    property real entrance: 0
    readonly property real dimmer: ambient ? entrance*entrance*(3-2*entrance) : 0
    property real sampleAge: 1
    property bool pending: false
    property real level: 0
    property real lightStamp: -1
    property real lightAge: 0
    property real recentPower: 0
    property real referencePower: 0
    property real lightLift: 0
    property int lastMarker: -1
    property int serial: 0
    property int stepIndex: 0
    readonly property int bank: [0,3,1,2,3,0,2,1][stepIndex % 8]
    // Club · Midnight. Source x on the 960-wide reference, edge, opposite x and hue.
    readonly property var lamps: [
        Qt.vector4d(211/960,0,.83,0), Qt.vector4d(312/960,0,.40,1),
        Qt.vector4d(650/960,0,.59,0), Qt.vector4d(855/960,0,.18,1),
        Qt.vector4d(77/960,1,.75,1), Qt.vector4d(282/960,1,.68,0),
        Qt.vector4d(644/960,1,.46,1), Qt.vector4d(853/960,1,.29,0)
    ]
    readonly property var order: [[0,6],[2],[5],[3],[4,2],[1],[7],[0],
                                  [3,5],[6],[1],[4],[2,7],[0],[6],[3]]
    property int singleBeats: -1
    property int replyLamp: -1
    readonly property bool secondFlash: replyLamp >= 0 && elapsed >= .5
    readonly property var pair: secondFlash ? [replyLamp] : order[stepIndex]
    readonly property real flashAge: secondFlash ? elapsed-.5 : elapsed
    readonly property real cutoff: replyLamp >= 0 ? (secondFlash ? .40 : .45)
                                 : stepIndex % 4 === 0 ? .85 : stepIndex % 2 === 0 ? .76 : .68
    readonly property real flash: {
        if (!club || !ambient || !fresh || !reactive || flashAge >= cutoff) return 0
        // Ease both ends to zero slope. Leave a dark gap before the next lamp.
        const attack = replyLamp >= 0 ? .10 : .13
        const x = flashAge < attack ? flashAge / attack : (cutoff - flashAge) / (cutoff - attack)
        const envelope = x*x*(3-2*x)
        return envelope * (secondFlash ? .55 : stepIndex % 4 === 0 ? .93 : stepIndex % 2 === 0 ? .83 : .73)
    }
    property real elapsed: 1
    property real interval: .5
    property real wave: 1
    readonly property bool fresh: live && sampleAge < .22
    readonly property real contact: {
        if (!fresh || !reactive || elapsed >= 1) return 0
        if (elapsed < .105) return Math.sin(elapsed / .105 * Math.PI / 2)
        const release = (elapsed - .105) / .895
        return Math.exp(-4.3*release)*Math.cos(3.8*release)*(1-release)
    }
    readonly property real scaleFactor: 1 - contact*(club ? .034 : .052)*options.raveImpact/100

    function resetBeat() {
        if (beats) lastMarker = beats.rhythmEventBeatIndex
        elapsed = 1
        wave = 1
        stepIndex = 0
        singleBeats = -1
        replyLamp = -1
    }
    function reset() {
        resetBeat()
        resetLights()
        sampleAge = 1
        level = 0
        pending = false
    }
    onStreamChanged: reset()
    onEpochChanged: reset()
    onLiveChanged: reset()
    onReactiveChanged: resetBeat()
    onAmbientChanged: if (!ambient) { entrance = 0; wave = 1; replyLamp = -1; resetLights() }
    onEnabledSceneChanged: if (!enabledScene) { entrance = 0; reset() }
    Component.onCompleted: reset()

    // Make decisions only on real markers. A reply uses the same elapsed
    // clock, so it cannot start another impact or survive a seek or pause.
    function clubLights(index) {
        const slot = index % 4
        const last = replyLamp >= 0 ? replyLamp : order[stepIndex][0]
        replyLamp = -1
        if (slot === 0) {
            const previous = stepIndex - stepIndex % 4
            const choices = [0,4,8,12].filter(k => k !== previous && !order[k].includes(last))
            stepIndex = choices[Math.floor(Math.random()*choices.length)]
        } else {
            stepIndex = stepIndex - stepIndex % 4 + slot
        }
        if (singleBeats < 0) singleBeats = 3 + Math.floor(Math.random()*3)
        if (singleBeats > 0) {
            singleBeats--
            return
        }
        // Keep the two-lamp accents intact and leave at least 150 ms between flashes.
        if (slot === 0 || interval < .30) return
        const first = lamps[order[stepIndex][0]]
        const next = slot === 3 ? -1 : order[stepIndex+1][0]
        const choices = [0,1,2,3,4,5,6,7].filter(k => k !== next && lamps[k].y !== first.y
                                                && lamps[k].w !== first.w)
        replyLamp = choices[Math.floor(Math.random()*choices.length)]
        singleBeats = 4 + Math.floor(Math.random()*6)
    }
    function marker() {
        const i = beats.rhythmEventBeatIndex
        const next = lastMarker + 1 === i
        lastMarker = i
        if (!next || !reactive || !fresh) return
        const gap = rhythm.stableBeatInterval || rhythm.localBeatInterval
        if (!Number.isFinite(gap) || gap <= 0) return
        interval = Math.max(.22,Math.min(1.2,gap))
        // Anchor the light sequence to the same confirmed beat as the impact.
        if (club && ambient) clubLights(i)
        else stepIndex = i % 16
        elapsed = 0
        serial++
        if (!host.club && ambient && i % 2 === 0) wave = 0
    }
    function resetLights() {
        lightStamp = -1
        lightAge = recentPower = referencePower = lightLift = 0
    }
    function ramp(low, high, value) {
        const x = Math.min(1, Math.max(0, (value-low)/(high-low)))
        return x*x*(3-2*x)
    }
    // A continuous lighting response, independent of the confirmed beat clock.
    // Compare a short envelope to this track's recent history in audio seconds.
    function sampleLights(stamp, power) {
        if (!Number.isFinite(power)) { resetLights(); return }
        const dt = stamp - lightStamp
        if (lightStamp < 0 || dt < 0 || dt > .25) {
            resetLights()
            lightStamp = stamp
            recentPower = referencePower = power
            return
        }
        if (dt === 0) return
        lightStamp = stamp
        // Learn the opening from audible frames so leading silence cannot
        // make the first ordinary passage look like a sudden rise.
        if (lightAge < 2) {
            if (power < .015) return
            lightAge += dt
            referencePower += (power-referencePower)*dt/lightAge
            recentPower = referencePower
            return
        }
        // Limit a single loud kick's contribution without capping a sustained rise.
        const change = Math.min(power-recentPower, .11+.45*referencePower)
        recentPower += change*(1-Math.exp(-dt/.72))
        // Keep the contrast across a long passage, but adapt quickly to a break.
        const memory = recentPower > referencePower ? 45 : 4
        referencePower += (recentPower-referencePower)*(1-Math.exp(-dt/memory))
        const rise = ramp(.065, .26, (recentPower-referencePower)/(.045+referencePower))
        const body = .58*ramp(.17,.42,recentPower)
        const target = body + rise*(ramp(.055,.23,recentPower)-body)
        lightLift += (target-lightLift)*(1-Math.exp(-dt/(target > lightLift ? .48 : 1.12)))
    }
    function sample() {
        const stamp = audio.metadata.timestampSeconds
        if (!Number.isFinite(stamp) || stamp < 0 || !live) {
            reset()
            return
        }
        if (!fresh) lastMarker = beats.rhythmEventBeatIndex
        sampleAge = 0
        // Level colours the light, never starts a hit.
        const power = audio.rmsLevel*.48 + audio.bassEnergy*.42 + audio.subEnergy*.29
        level += .23*((Number.isFinite(power) ? Math.min(1,Math.max(0,power)) : 0) - level)
        if (ambient) sampleLights(stamp, Math.min(1, power + .22*audio.midEnergy + .28*audio.highEnergy))
    }
    Connections {
        target: motion.beats
        function onPrimaryBeatSerialChanged() { motion.marker() }
    }
    Connections {
        target: motion.audio
        function onFrameIndexChanged() { if (motion.live) motion.pending = true }
    }
    function advance(frameTime) {
        if (!enabledScene) return
        const dt = Math.min(.1, Math.max(0,frameTime))
        if (travelling) {
            const speed = club ? .163 : .34
            const step = speed*dt*options.raveRotation/100
            yaw = (yaw + step) % (Math.PI*2)
            if (ambient) {
                seconds += dt*(club ? .65 : 1.14)
                azimuth = (azimuth + step*.51) % (Math.PI*2)
                entrance = Math.min(1,entrance + dt/(club ? 3.2 : 2.1))
            }
        } else {
            entrance = Math.max(0,entrance - dt*1.5)
        }
        if (sampleAge < .22) {
            sampleAge += frameTime
            if (sampleAge >= .22) { resetBeat(); resetLights() }
        }
        if (pending) {
            pending = false
            sample()
        }
        if (elapsed < 1) elapsed = Math.min(1,elapsed+dt/interval)
        if (wave < 1) wave = Math.min(1,wave+dt/(interval*2))
    }
    FrameAnimation {
        running: motion.enabledScene && (motion.entrance > 0 || (motion.travelling
                 && (motion.ambient || motion.live || motion.options.raveRotation > 0)))
        onTriggered: motion.advance(frameTime)
    }
}
