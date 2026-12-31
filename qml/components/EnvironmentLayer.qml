pragma ComponentBehavior: Bound
import QtQuick
import "EnvironmentMotion.js" as Motion

Item {
    id: root
    objectName: "environmentLayer"
    required property var options
    required property var audio
    required property var rhythm
    required property var player
    required property var theme
    required property bool reduced
    required property point origin
    required property bool exposed
    readonly property bool supported: typeof qonicEnvironmentReady !== "undefined"
        && qonicEnvironmentReady && GraphicsInfo.api === GraphicsInfo.Direct3D11 && !failed
    readonly property color light: renderer.item ? renderer.item.primary : theme.stageAccent
    readonly property color first: options.primary || "#52bde6"
    readonly property color second: options.secondary || "#a379ea"
    function safeColor(value) {
        const c = value
        return Qt.hsla(Math.max(0,c.hslHue), Math.min(.88,c.hslSaturation),
                       .28 + .47*c.hslLightness, 1)
    }
    property bool failed: false
    property bool selected: true
    property bool coreRhythm: true
    onCoreRhythmChanged: {
        if (!coreRhythm && renderer.item) renderer.item.releaseMusic()
    }
    readonly property bool dynamic: selected && supported && options.kind !== "static"
    // Use the source palette, never a moving streak or the renderer’s color animation.
    readonly property bool artworkDriven: !dynamic || options.kind === "artwork"
                                          || options.palette === "artwork" || options.palette === "theme"
    readonly property real backdropLuminance: {
        // Tunnel and starfield tint only small highlights over a dark field.
        if (dynamic && (options.kind === "geometry" || options.kind === "starfield")) return 0
        const cover = artworkDriven && theme.artworkPaletteSource ? theme.artworkPaletteSource.artworkLuminance : 0
        if (!dynamic) return cover
        const exposure = Math.min(1, .12 + options.brightness * .012)
        if (options.palette === "custom") {
            const custom = (theme.interfaceStyle.luminance(first) + theme.interfaceStyle.luminance(second)) / 2
            return (options.kind === "artwork" ? .72 * custom + .28 * cover : custom) * exposure
        }
        return cover * exposure
    }
    // Keep the prepared instance while a click-to-enter screen hides the stage.
    property bool keepPrepared: false
    readonly property bool mounted: (visible || keepPrepared) && exposed && dynamic && width > 0 && height > 0
    readonly property bool running: visible && mounted
    readonly property bool field: options.kind === "field"
    readonly property int variant: ({aurora:1, geometry:2, nebula:3, artwork:4, starfield:5})[options.kind] || 0
    readonly property var flightState: Motion.createFlight()
    function strike(serial) {
        const surface = renderer.item
        if (surface && surface.acceptsStrike)
            Motion.strike(flightState, serial, variant === 5, options.response/100)
    }
    onRunningChanged: if (!running && flightState) Motion.release(flightState)
    readonly property var corners: variant === 4 && theme.artworkPaletteSource
                                   ? theme.artworkPaletteSource.artworkCorners : []
    // One sampled field for both the window and the existing glass patches.
    Loader {
        id: renderer
        anchors.fill: parent
        active: root.mounted
        enabled: false
        sourceComponent: ShaderEffect {
            id: surface
            objectName: "environmentShader"
            property var motion: Motion.create()
            readonly property string scope: [root.player.currentTrackId, root.rhythm.sourceGeneration,
                root.rhythm.visualSeekGeneration, root.rhythm.visualProjectionGeneration,
                root.options.kind, root.reduced].join("/")
            readonly property bool travel: motif === 2 || motif === 5
            readonly property bool playing: root.player.hasTrack && root.player.playbackState === "正在播放"
                && !root.player.isSeeking
            readonly property bool moving: root.running && !root.reduced && (!root.player.hasTrack || playing
                || (root.player.preparingPlayback === true && !root.player.isSeeking))
            readonly property bool acceptsStrike: root.coreRhythm && travel && motif === root.variant && moving
                && playing && root.options.response > 0 && root.rhythm.available
                && root.rhythm.rhythmActive && root.rhythm.trackId === root.player.currentTrackId
            readonly property bool provisional: root.rhythm.provisional === true
            onScopeChanged: resetFlight()
            onProvisionalChanged: resetFlight()
            onAcceptsStrikeChanged: if (!acceptsStrike) resetFlight()
            onTravelChanged: {
                if (travel && motion) {
                    // A → travel → A can return to the very same scope. Do not
                    // let old field wave uniforms reappear on that first frame.
                    for (let i=0; i<motion.history.length; ++i)
                        surface["wave"+i] = Qt.vector4d(0,0,0,0)
                    motion.history.length = 0
                    motion.scope = ""
                }
                resetFlight()
            }
            // Decoder starvation can leave a last non-zero frame published.
            property real sampleAge: 1
            Connections {
                enabled: root.coreRhythm && !surface.travel
                target: root.audio
                function onStateChanged() { surface.sampleAge = 0 }
            }
            property real elapsed: 0
            property real ambient: 0
            property real tension: 0
            property int pulses: 0
            property int emitted: 0
            property int frames: 0
            property real fieldMix: root.field ? 1 : 0
            property int motif: -1
            property real veil: 1
            readonly property int requested: root.variant
            onRequestedChanged: {
                if (motif < 0 || root.reduced) finishSwitch()
                else {
                    transition.fromVeil = veil
                    transition.restart()
                }
            }
            function finishSwitch() {
                transition.stop()
                motif = requested
                veil = 1
            }
            // One elapsed clock includes the cost of changing GPU programs.
            // A delayed first frame must not restart the 310 ms return ramp.
            FrameAnimation {
                id: transition
                property real fromVeil: 1
                onTriggered: {
                    if (root.reduced || elapsedTime >= .45) {
                        surface.finishSwitch()
                    } else if (elapsedTime < .14) {
                        surface.veil = fromVeil + (.22-fromVeil)*elapsedTime/.14
                    } else {
                        surface.motif = surface.requested
                        surface.veil = .22 + .78*(elapsedTime-.14)/.31
                    }
                }
            }
            property color nw: root.corners[0] || "#625294"
            property color ne: root.corners[1] || "#67b2ba"
            property color sw: root.corners[2] || "#d48c68"
            property color se: root.corners[3] || "#404f85"
            Behavior on nw { ColorAnimation { duration: root.reduced ? 0 : 720 } }
            Behavior on ne { ColorAnimation { duration: root.reduced ? 0 : 720 } }
            Behavior on sw { ColorAnimation { duration: root.reduced ? 0 : 720 } }
            Behavior on se { ColorAnimation { duration: root.reduced ? 0 : 720 } }
            property real coverMix: root.options.palette === "studio" ? 0.85
                                  : root.options.palette === "artwork" ? 0.58 : 0.28
            Behavior on coverMix { NumberAnimation { duration: root.reduced ? 0 : 500 } }
            property vector4d params: Qt.vector4d(width/Math.max(1,height),ambient,tension,
                0.12 + root.options.brightness*0.012)
            property color primary: root.options.palette === "custom" ? root.safeColor(root.first)
                : root.options.palette === "artwork" ? root.theme.artworkAccent
                : root.options.palette === "theme" ? root.theme.stageAccent
                : root.field ? "#27eada" : ["#65a3c9","#45ffcd","#44a4ff","#51a9ef","#e6ad83","#a2d9ff"][root.variant]
            property color secondary: root.options.palette === "custom" ? root.safeColor(root.second)
                : root.options.palette === "artwork"
                ? root.theme.mixedColor(root.theme.artworkSurface,root.theme.artworkAccent,0.55)
                : root.options.palette === "theme" ? root.theme.artworkSurface
                : root.field ? "#9762ff" : ["#ce879d","#967aff","#746bff","#c46abc","#769bd5","#948afa"][root.variant]
            Behavior on primary { ColorAnimation { duration: root.reduced ? 0 : 600 } }
            Behavior on secondary { ColorAnimation { duration: root.reduced ? 0 : 600 } }
            Behavior on fieldMix { NumberAnimation { duration: root.reduced ? 0 : 460 } }
            property vector4d wave0
            property vector4d wave1
            property vector4d wave2
            property vector4d wave3
            property vector4d wave4
            property vector4d wave5
            property vector4d wave6
            property vector4d wave7
            property vector4d wave8
            property vector4d wave9
            property vector4d wave10
            layer.enabled: true
            layer.smooth: true
            readonly property real scaleFactor: travel
                ? Math.min(1, 1920/Math.max(1,width), 1080/Math.max(1,height))
                : Math.min(0.65, 1200/Math.max(1,width), 800/Math.max(1,height))
            layer.textureSize: Qt.size(Math.max(1,Math.round(width*scaleFactor)),
                                       Math.max(1,Math.round(height*scaleFactor)))
            // A pair of collapsed columns separates strips in the same indexed draw.
            // Background, 122 ribbons, 18 rings, 72 arcs, 540 motes or 6080 stars.
            readonly property int steps: motif === 2 ? 4 + 122*93 + 18*163 + 72*23 + 540*4 - 1
                : motif === 5 ? 4 + (4800+1280)*4 - 1 : 1
            mesh: GridMesh { resolution: Qt.size(surface.steps, 1) }
            property vector4d view: Qt.vector4d(width,height,steps,scaleFactor)
            property vector4d flight
            property vector4d depths
            property vector4d energy
            readonly property bool studio: root.options.palette === "studio"
            onStudioChanged: if (travel && motion) publishFlight()
            vertexShader: travel ? Qt.resolvedUrl("../shaders/travel.vert.qsb") : ""
            fragmentShader: Qt.resolvedUrl(travel ? "../shaders/travel.frag.qsb" : "../shaders/environment.frag.qsb")
            onStatusChanged: if (status === ShaderEffect.Error) Qt.callLater(function() { root.failed = true })
            opacity: 0
            Component.onCompleted: {
                finishSwitch()
                resetFlight()
                opacity = 1
            }
            Behavior on opacity { NumberAnimation { duration: root.reduced ? 0 : 380 } }

            function releaseMusic() {
                // Keep the ambient clock and distance. Only clear music-driven
                // uniforms, including the last frame of a paused scene.
                resetFlight()
                sampleAge = 1
                Motion.releaseField(motion)
                tension = 0
                pulses = 0
                for (let i=0; i<11; ++i)
                    surface["wave"+i] = Qt.vector4d(0,0,0,0)
            }
            function resetFlight() {
                Motion.release(root.flightState)
                if (travel && motion) publishFlight()
            }
            function publishFlight() {
                const s = root.flightState
                // All path angular frequencies are integer multiples of 0.01.
                flight = Qt.vector4d(s.distance % (200*Math.PI), s.stars % 3.8,
                                     (s.seconds*.7) % (2*Math.PI), s.velocity)
                depths = Qt.vector4d(s.distance % .83, Math.floor(s.distance/.83) % 1500,
                                     s.distance % 14, s.distance % 4.8)
                energy = Qt.vector4d(s.age,s.strength,s.pulse,studio ? 1 : 0)
                emitted = motion.serial + s.emitted
                pulses = s.strength > 0 || s.velocity > .001 ? 1 : 0
                tension = 0
            }
            function updateField(dt) {
                if (travel) {
                    if (motif !== root.variant) return
                    Motion.advance(root.flightState, dt, motif === 5, root.options.speed/100)
                    publishFlight()
                    frames++
                    return
                }
                sampleAge = Math.min(1,sampleAge+dt)
                elapsed += dt
                if (elapsed < (root.reduced ? 0.15 : root.field ? 0.015 : 0.032)) return
                const r = root.rhythm, a = root.audio
                Motion.step(motion,elapsed,{
                    scope: scope, field: root.field, events: root.field, reduced: root.reduced,
                    response: root.coreRhythm ? root.options.response/100 : 0,
                    playing: surface.playing,
                    active: sampleAge < 0.35 && a.analysisActive && a.audioSourceGeneration === r.sourceGeneration,
                    low: a.lowFrequencyEnergy, level: a.overallLevel, transient: a.transientStrength,
                    rhythm: r.rhythmActive && r.trackId === root.player.currentTrackId,
                    beat: r.beatIndex, phase: r.beatPhase,
                    x: root.origin.x/width, y: root.origin.y/height
                })
                if (!root.reduced) ambient += elapsed * (0.25 + 0.015 * (root.options.speed ?? 50))
                elapsed = 0
                tension = motion.tension
                const count = motion.history.length
                for (let i=0; i<Math.max(count,pulses); ++i) {
                    const pulse = motion.history[i]
                    surface["wave"+i] = pulse
                        ? Qt.vector4d(pulse.x,pulse.y,motion.time-pulse.born,pulse.power)
                        : Qt.vector4d(0,0,0,0)
                }
                pulses = count
                emitted = motion.serial + root.flightState.emitted
                frames++
            }
            FrameAnimation {
                running: root.running && (surface.travel ? surface.moving
                    : !root.reduced || (root.coreRhythm && root.audio.analysisActive)
                      || surface.tension > 0.001 || surface.pulses > 0)
                onTriggered: surface.updateField(frameTime)
            }
        }
    }
}
