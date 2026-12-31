import QtQuick
import "OsuSideGlowPolicy.js" as Glow

// Adapted from ppy/osu MenuSideFlashes.cs (MIT); see docs/osu/LICENCE.
// Qonic deliberately uses a sparse, soft ambient response for long listening.
Item {
    id: field
    objectName: "osuSideGlows"
    required property var host
    property bool enabledScene: true
    readonly property bool running: !!host && host.coreRhythm !== false && enabledScene && visible && !host.reducedMotion
        && host.viewModel.playbackState === "正在播放" && !host.viewModel.isSeeking
        && (!Window.window || (Window.window.visible && Window.window.visibility !== Window.Minimized))
        && host.rhythmEventActive
    readonly property string epoch: host ? [host.rhythmEventSourceGeneration, host.rhythmEventSeekGeneration,
        host.rhythmEventProjectionGeneration, host.visualResponseProjection.lifecycleGeneration,
        host.rhythmEventProvisional].join("/") : ""
    property int lastPulseBeat: -1
    property int pulseCount: 0
    property real age: 0
    property real leftPeak: 0
    property real rightPeak: 0
    property real releaseMs: 1000
    readonly property real leftLight: Glow.envelope(age, leftPeak, releaseMs)
    readonly property real rightLight: Glow.envelope(age, rightPeak, releaseMs)
    readonly property real glowWidth: width * 0.34
    readonly property real glowHeight: height * 1.5

    function reset() {
        lastPulseBeat = -1
        pulseCount = 0
        age = 0
        leftPeak = rightPeak = 0
    }
    onRunningChanged: reset()
    onEpochChanged: reset()
    Connections {
        target: field.host
        function onPrimaryBeatSerialChanged() {
            if (!field.running) return
            const beat = field.host.rhythmEventBeatIndex
            const enhanced = field.host.osuEnhanced
            const interval = field.host.rhythmEventBeatInterval
            if (!Glow.eligible(beat, field.lastPulseBeat, interval, enhanced)) return
            const peaks = field.host.visualResponseProjection.osuChannelPeaks
            if (peaks.length !== 2) return
            const left = Glow.peak(peaks[0])
            const right = Glow.peak(peaks[1])
            const nextLeft = enhanced && field.pulseCount % 2 !== 0 ? 0 : left
            const nextRight = enhanced && field.pulseCount % 2 === 0 ? 0 : right
            if (nextLeft === 0 && nextRight === 0) return
            field.lastPulseBeat = beat
            field.pulseCount += 1
            field.releaseMs = Math.max(650, Math.min(1500, interval * 2000))
            field.leftPeak = nextLeft
            field.rightPeak = nextRight
            field.age = 0
        }
    }
    FrameAnimation {
        running: field.running && (field.leftPeak > 0 || field.rightPeak > 0)
            && field.age < 200 + field.releaseMs
        onTriggered: field.age = Math.min(200 + field.releaseMs, field.age + Math.max(0, frameTime * 1000))
    }
    // Small cached radial textures, stretched into ellipses. Their geometry
    // never changes at beat rate; only the composite opacity is animated.
    Repeater {
        model: 2
        delegate: Canvas {
            required property int index
            width: 128
            height: 256
            x: index === 0 ? 0 : field.width - field.glowWidth
            y: (field.height - field.glowHeight) / 2
            transform: Scale {
                xScale: field.glowWidth / 128
                yScale: field.glowHeight / 256
            }
            opacity: (index === 0 ? field.leftLight : field.rightLight)
                * (field.host ? field.host.contextFactor : 0)
            onAvailableChanged: if (available) requestPaint()
            onPaint: {
                const c = getContext("2d")
                const cx = index === 0 ? 0 : width
                const g = c.createRadialGradient(cx, height / 2, 0, cx, height / 2, width)
                g.addColorStop(0, Qt.rgba(0.52, 0.68, 0.87, 1))
                g.addColorStop(0.32, Qt.rgba(0.52, 0.68, 0.87, 0.63))
                g.addColorStop(0.68, Qt.rgba(0.52, 0.68, 0.87, 0.19))
                g.addColorStop(1, Qt.rgba(0.52, 0.68, 0.87, 0))
                c.clearRect(0, 0, width, height)
                c.fillStyle = g
                c.fillRect(0, 0, width, height)
            }
        }
    }
}
