import QtQuick

// Shared layout, analysis frame sampling and GPU batch lifetime.
// Each face supplies its own motion model for the same real signals.
Item {
    id: core
    objectName: faceKey + "Core"
    required property string faceKey
    required property Component batchComponent
    required property bool available
    required property color duetFirst
    required property color duetLast
    property var beatSource: null
    // Either face supplies sample(), advance(), reset() and the packed field.
    required property var dynamics
    property real paletteRate: 1
    property real glowModulation: 1 + .31*levels.w*response
    property bool geometryReady: true
    signal failed()
    required property var theme
    required property var player
    required property var audio
    required property var options
    required property bool reduced
    required property real sceneScale
    required property real radialRoom
    readonly property bool exposed: visible && width > 0 && height > 0 &&
        (!Window.window || (Window.window.visible && Window.window.visibility !== Window.Minimized))
    readonly property bool live: !player.hasTrack ||
        (player.playbackState === "正在播放" && !player.isSeeking)
    readonly property bool audible: live && player.hasTrack && !player.muted && !reduced
    // Resolve settings on change. The frame loop only reads scalar values.
    readonly property int count: options[faceKey+"Count"]
    readonly property real speed: options[faceKey+"Speed"]*.01
    property real response: options[faceKey+"Response"]/55
    readonly property real glow: options[faceKey+"Glow"]*.01
    readonly property real radius: Math.min(width*.50, Math.max(1,radialRoom)*.81)
    readonly property string paletteKey: options[faceKey+"Palette"]
    readonly property bool drifting: paletteKey === "random"
    readonly property bool paired: drifting || ["duet","artwork","custom"].includes(paletteKey)
    readonly property real hue: ({gold:51, mint:166, ice:201, violet:265, rose:345})[paletteKey] ?? 51
    // Interpolate velocity, never the hue itself. Both colours keep flowing
    // across random destinations and across the 0/360 degree seam.
    property real liveHue: 0
    property real rateStart: .04
    property real rateEnd: .04
    property real gapStart: .23
    property real gapEnd: .23
    property real colorProgress: 0
    property real colorDuration: 5
    property real entryTime: 0
    readonly property real blend: colorProgress*colorProgress*(3-2*colorProgress)
    function nextColors(initial) {
        if (initial) liveHue = Math.random()
        rateStart = initial ? .034+.013*Math.random() : rateEnd
        rateEnd = .034+.013*Math.random()
        gapStart = initial ? .23 : gapEnd
        // Limit the separation change so even the trailing hue never stalls.
        gapEnd = Math.min(.34,Math.max(.16,gapStart+.09*(Math.random()-.5)))
        colorDuration = 4.5+1.5*Math.random()
        colorProgress = 0
    }
    onDriftingChanged: {
        entryTime = 0
        if (drifting) nextColors(true)
    }
    property color first: drifting ? Qt.hsla(liveHue,.96,.56,1)
        : paletteKey === "custom" ? options[faceKey+"Primary"]
        : paletteKey === "artwork" ? theme.artworkAccent
        : paired ? duetFirst : Qt.hsla((hue-13)/360,1,.53,1)
    property color last: drifting ? Qt.hsla((liveHue+gapStart+(gapEnd-gapStart)*blend)%1,.97,.61,1)
        : paletteKey === "custom" ? options[faceKey+"Secondary"]
        : paletteKey === "artwork" ? theme.mixedColor(theme.artworkSurface,theme.artworkAccent,.66)
        : paired ? duetLast : Qt.hsla(((hue+13)%360)/360,1,.53,1)
    // Fade into the first pair once. The continuous hue path then takes over.
    Behavior on first { enabled: !core.drifting || core.entryTime < .46; ColorAnimation { duration: core.reduced ? 0 : 460 } }
    Behavior on last { enabled: !core.drifting || core.entryTime < .46; ColorAnimation { duration: core.reduced ? 0 : 460 } }

    property real seconds: 0
    property real rotationPhase: 0
    property real runningGain: live ? 1 : 0
    property real age: 1
    readonly property vector4d zero: Qt.vector4d(0,0,0,0)
    property vector4d levels: zero
    property vector4d channels: zero
    property vector4d bandTarget: zero
    property vector4d stereoTarget: zero
    readonly property bool advancing: animation.running

    // Aggregate only on new analysis frames. The 48 fixed-reference bands keep
    // quiet passages quiet. Older analysis frames retain their original mapping.
    function energy(data, start, end) {
        let sum = 0, peak = 0
        end = Math.min(end,data.length)
        for (let i=start; i<end; ++i) {
            const v = Math.max(0, Math.min(1,Number(data[i]) || 0))
            sum += v*v
            peak = Math.max(peak,v)
        }
        const mean = Math.sqrt(sum/Math.max(1,end-start))
        const e = Math.max(0, .62*mean+.38*peak-.025)
        return e*1.45/(1+.55*e)
    }
    function sample() {
        // A preset change can detach the Loader's old item before callLater runs.
        if (!core || !core.parent || !core.Window.window) return
        const a = audio
        if (!exposed || !available || !audible || !a.spectrumAvailable) return
        const mixed = a.meterAvailable ? a.meterMixed : a.spectrumFastMixed
        const left = a.meterAvailable ? a.meterLeft : a.spectrumFastLeft
        const right = a.meterAvailable ? a.meterRight : a.spectrumFastRight
        if (!mixed.length) return
        const low = energy(mixed,0,15), mid = energy(mixed,15,33), high = energy(mixed,33,48)
        bandTarget = Qt.vector4d(low,mid,high,.45*low+.38*mid+.17*high)
        stereoTarget = Qt.vector4d(energy(left,0,15),energy(right,0,15),
                                   energy(left,15,48),energy(right,15,48))
        dynamics.sample(low,energy(mixed,15,23),energy(mixed,23,33),high)
        age = 0
    }
    function invalidate(coast) {
        age = 1
        bandTarget = stereoTarget = zero
        if (dynamics) dynamics.reset(coast)
    }
    Connections {
        target: core.audio
        enabled: core.exposed && !core.reduced
        function onFrameIndexChanged() { Qt.callLater(core.sample) }
        function onLifecycleGenerationChanged() { core.invalidate(true) }
    }
    onAudibleChanged: if (!audible) age = 1
    onExposedChanged: if (!exposed) {
        invalidate(false)
        levels = channels = zero
    }
    onReducedChanged: if (reduced) {
        invalidate(false)
        runningGain = 0
        levels = zero
        channels = zero
    }
    function smooth(x, target, attack, release) {
        return x+(target-x)*(target>x ? attack : release)
    }
    function approach(v, to, attack, release) {
        return Qt.vector4d(smooth(v.x,to.x,attack,release),smooth(v.y,to.y,attack,release),
                           smooth(v.z,to.z,attack,release),smooth(v.w,to.w,attack,release))
    }
    FrameAnimation {
        id: animation
        running: core.exposed && !core.reduced && core.available &&
                 (core.live || core.runningGain > .001)
        onTriggered: {
            const dt = Math.max(0,Math.min(.05,frameTime))
            core.age = Math.min(1,core.age+Math.max(0,frameTime))
            const input = core.audible && core.age < .22 && core.audio.spectrumAvailable
            const attack = 1-Math.exp(-dt/.062), release = 1-Math.exp(-dt/.178)
            core.runningGain = core.smooth(core.runningGain,core.live ? 1 : 0,1-Math.exp(-dt/.22),release)
            if (!core.live && core.runningGain <= .001) {
                core.runningGain = 0
                core.levels = core.channels = core.zero
                core.dynamics.reset(false)
                return
            }
            core.levels = core.approach(core.levels,input ? core.bandTarget : core.zero,attack,release)
            core.channels = core.approach(core.channels,input ? core.stereoTarget : core.zero,attack,release)
            const delta = dt*core.runningGain
            core.seconds += delta
            if (core.drifting && core.entryTime < .46) {
                core.entryTime += delta
            } else if (core.drifting) {
                core.liveHue = (core.liveHue+delta*core.paletteRate*(core.rateStart
                    +(core.rateEnd-core.rateStart)*core.blend))%1
                core.colorProgress = Math.min(1,core.colorProgress+delta*core.paletteRate/core.colorDuration)
                if (core.colorProgress >= 1) core.nextColors(false)
            }
            core.rotationPhase += delta*core.speed
                *(.57+.16*core.levels.w*core.response)
            // Particle age follows elapsed time even across a missed paint.
            core.dynamics.advance(core.faceKey === "aether" ? Math.max(0,frameTime) : dt,input)
        }
    }

    Item {
        id: field
        anchors.centerIn: parent
        width: core.radius*2.56
        height: width
        readonly property int pixels: Math.min(1536,Math.max(16,Math.round(width*Screen.devicePixelRatio)))
        readonly property real lod: Math.log2(pixels/128)
        layer.enabled: core.available && core.glow > 0
        layer.textureSize: Qt.size(pixels,pixels)
        layer.smooth: true
        layer.mipmap: true
        layer.effect: ShaderEffect {
            objectName: core.faceKey + "Glow"
            property vector4d bloom: Qt.vector4d(field.lod+.15,field.lod+2.15,
                core.glow*core.glowModulation,.90)
            fragmentShader: "../shaders/nexus_glow.frag.qsb"
            onStatusChanged: if (status === ShaderEffect.Error) Qt.callLater(function() {
                if (core) core.failed()
            })
        }
        // Up to 158 strands per mesh keeps both designs within 16-bit indices.
        Repeater {
            model: core.geometryReady && core.available ? (core.count <= 158 ? 1 : 2) : 0
            delegate: core.batchComponent
        }
    }
    // Preserve the theme preference on unsupported backends.
    Rectangle {
        visible: !core.available
        anchors.centerIn: parent
        width: core.radius*2
        height: width
        radius: width/2
        color: "transparent"
        border.width: 2
        border.color: core.first
        Rectangle {
            anchors.fill: parent
            anchors.margins: 5
            radius: width/2
            color: "transparent"
            border.color: core.last
        }
    }
}
