import QtQuick
import "FlowEnergyHistory.js" as FlowHistory

// Native scene-graph primitives; no per-frame raster Canvas or texture upload.
// Fixed stereo positions remain measurements, moving accents are decoration.
Item {
    id: field
    objectName: "presetSpectrumField"
    required property string preset
    required property real coreDiameter
    required property color accentColor
    property real contextFactor: 1.0
    property bool reducedMotion: false
    property bool orbitEnabled: true
    property bool spectrumAvailable: false
    property bool fixedReference: false
    property var fastMixed: []
    property var fastLeft: []
    property var fastRight: []
    property var slowMixed: []
    property var slowLeft: []
    property var slowRight: []
    property bool beatActive: false
    property int beatIndex: -1
    property real beatPhase: 0
    property real attachedRadius: coreDiameter / 2
    property real maximumRadius: Math.min(width, height) / 2 - 2
    property real playbackSeconds: 0
    property string presentationEpoch: ""
    property bool presentationRunning: true
    // Enable temporal smoothing only on surfaces that request it.
    property bool flowHistoryEnabled: false
    readonly property bool flowHistoryRunning: flowHistoryEnabled && preset === "flow"
        && fixedReference && showSpectrum && presentationRunning && !reducedMotion && visible
        && (!Window.window || (Window.window.visible && Window.window.visibility !== Window.Minimized))
    property var flowHistoryState: FlowHistory.state()
    property real flowHistoryRemainder: 0
    property var flowHistoryArt: []
    readonly property var art: flowHistoryRunning ? flowHistoryArt : []
    readonly property bool deform: flowHistoryRunning

    function resetFlowHistory() {
        flowHistoryState = FlowHistory.state()
        flowHistoryRemainder = 0
        flowHistoryArt = []
    }
    onFlowHistoryRunningChanged: resetFlowHistory()
    onPresentationEpochChanged: resetFlowHistory()
    FrameAnimation {
        running: field.flowHistoryRunning
        onTriggered: {
            const next = FlowHistory.advance(field.flowHistoryState, field.flowHistoryRemainder,
                frameTime, field.fastLevels, field.slowLevels)
            if (next.reset) { field.resetFlowHistory(); return }
            field.flowHistoryRemainder = next.remainder
            if (next.art !== null && (field.flowHistoryArt.length !== next.art.length
                    || next.art.some((v, i) => v !== field.flowHistoryArt[i])))
                field.flowHistoryArt = next.art
        }
    }
    readonly property bool gpuAllowed: typeof qonicShaderAssetsReady !== "undefined" && qonicShaderAssetsReady
        && (GraphicsInfo.api === GraphicsInfo.Direct3D11
            || GraphicsInfo.api === GraphicsInfo.Direct3D12
            || GraphicsInfo.api === GraphicsInfo.OpenGL
            || GraphicsInfo.api === GraphicsInfo.Vulkan
            || GraphicsInfo.api === GraphicsInfo.Metal)
    readonly property bool gpuActive: gpuLoader.item !== null && gpuLoader.item.ready
    readonly property bool nativeFallback: !gpuActive

    readonly property int segmentCount: 96
    readonly property real tau: 2 * Math.PI
    readonly property bool showSpectrum: orbitEnabled && spectrumAvailable
    readonly property bool useBars: preset !== "flow"
    readonly property bool useContours: preset !== "pulse"
    readonly property real phase: clamp01(beatPhase)
    readonly property real beatAccent: beatActive && beatIndex >= 0 && !reducedMotion
        ? Math.pow(Math.max(0, 1 - phase / 0.65), 3) : 0
    readonly property real stepAngle: beatActive && beatIndex >= 0 && !reducedMotion
        ? ((beatIndex % 8) + (preset === "pulse" ? 1 - Math.pow(1 - phase, 3) : phase))
          * tau / 8 : 0
    readonly property real rootRadius: Math.max(0, attachedRadius - 0.5)
    readonly property real radialBudget: Math.max(0, maximumRadius - rootRadius - 4)
    readonly property real maxExtension: Math.min(radialBudget * 0.88,
        coreDiameter * (preset === "pulse" ? 0.255 : preset === "flow" ? 0.235 : 0.265))
    // Only Pulse adds a small beat-synchronous extension for now.
    // The other styles keep stable geometry between spectrum snapshots;
    // their shared support accent supplies the beat response.
    readonly property real radialExpansion: preset === "pulse"
        ? Math.min(radialBudget * 0.12, beatAccent * coreDiameter * 0.012) : 0
    readonly property real spectrumReach: maxExtension + radialExpansion
    readonly property real allocationReach: maxExtension + (preset === "pulse"
        ? Math.min(radialBudget * 0.12, coreDiameter * 0.012) : 0)
    readonly property real outerRadius: rootRadius + spectrumReach
    readonly property real stroke: Math.max(1, coreDiameter * 0.006)
    readonly property real motionGain: reducedMotion ? 0.38 : 1
    // Calculate each band only once per source snapshot, not per contour,
    // bar, or rhythm tick. Geometry consumers share these mapped levels.
    readonly property var fastLevels: mappedLevels(fastMixed, fastLeft, fastRight)
    readonly property var slowLevels: mappedLevels(slowMixed, slowLeft, slowRight)

    function mappedLevels(mixed, left, right) {
        const result = []
        for (let i = 0; i < segmentCount; ++i)
            result.push(levelAt(i, mixed, left, right))
        return result
    }

    function clamp01(value) {
        const n = Number(value)
        return Number.isFinite(n) ? Math.min(1, Math.max(0, n)) : 0
    }

    function levelAt(index, mixed, left, right) {
        const half = segmentCount / 2
        const isRight = index < half
        const channel = isRight ? (right.length ? right : mixed) : (left.length ? left : mixed)
        if (!channel.length || !showSpectrum)
            return 0
        const k = isRight ? index : segmentCount - 1 - index
        const position = k * (channel.length - 1) / (half - 1)
        const lo = Math.floor(position)
        const hi = Math.min(channel.length - 1, lo + 1)
        const value = clamp01(channel[lo]) * (1 - (position - lo))
            + clamp01(channel[hi]) * (position - lo)
        // Monotonic, no early hard saturation at 1/1.35 as in the preview.
        return (fixedReference ? value : Math.pow(value, 0.88)) * motionGain
    }
    function ink(lift) {
        const t = clamp01(lift)
        return Qt.rgba(accentColor.r * (1 - t) + t, accentColor.g * (1 - t) + t,
                       accentColor.b * (1 - t) + t, 1)
    }

    Loader {
        id: gpuLoader
        anchors.centerIn: parent
        width: 2 * Math.max(0, Math.min(field.maximumRadius, field.rootRadius + field.allocationReach + 3))
        height: width
        active: field.gpuAllowed && field.showSpectrum && field.radialBudget > 6
        sourceComponent: Component {
            GpuOrbitField {
                preset: field.preset
                art: field.art
                deform: field.deform
                fastLevels: field.fastLevels
                slowLevels: field.slowLevels
                accentColor: field.accentColor
                rootRadius: field.rootRadius
                reach: field.spectrumReach
                beatAccent: field.beatAccent
                stepAngle: field.stepAngle
                stepEnabled: field.beatActive && field.beatIndex >= 0
                flowTime: field.playbackSeconds
                presentationEpoch: field.presentationEpoch
                presentationRunning: field.presentationRunning
                reducedMotion: field.reducedMotion
                contextFactor: field.contextFactor
            }
        }
    }
    // The common CoreSupportRim supplies the independent near-field pulse.

    // 48 samples per channel. Native transformed rectangles replace Canvas
    // paths; no whole-field pixel repaint is required when values change.
    Repeater {
        model: field.nativeFallback && field.orbitEnabled ? field.segmentCount : 0
        delegate: Item {
            id: band
            required property int index
            anchors.fill: parent
            visible: field.showSpectrum && field.radialBudget > 0
            readonly property real angle: (index + 0.5) * 360 / field.segmentCount
            readonly property real fast: field.fastLevels[index] || 0
            readonly property real slow: field.slowLevels[index] || 0
            readonly property real length: field.spectrumReach
                * (field.preset === "pulse" ? 0.82 * fast + 0.18 * slow : fast)
            readonly property real slowLength: field.spectrumReach * slow
                * (field.preset === "pulse" ? 0.87 : 0.76)
            readonly property real detail: Math.max(0, fast - slow)
            Item {
                anchors.fill: parent
                rotation: band.angle
                Rectangle {
                    anchors.horizontalCenter: parent.horizontalCenter
                    y: parent.height / 2 - field.rootRadius - height
                    height: band.slowLength
                    width: field.useBars ? field.stroke * (field.preset === "pulse" ? 2.15 : 2.0)
                                         : Math.max(field.stroke, field.rootRadius * field.tau / field.segmentCount * 1.06)
                    radius: field.useBars ? width / 2 : 0
                    color: field.ink(0.04)
                    opacity: field.contextFactor * (field.preset === "pulse"
                        ? 0.08 + 0.25 * band.slow : field.useBars ? 0.20 : 0.12)
                    visible: height > 0.1
                }
                Rectangle {
                    anchors.horizontalCenter: parent.horizontalCenter
                    y: parent.height / 2 - field.rootRadius - height
                    height: band.length
                    width: field.stroke * (field.preset === "pulse" ? 1.12 : 0.96)
                    radius: width / 2
                    color: field.ink(0.12 + 0.42 * band.detail)
                    opacity: field.contextFactor * (field.preset === "pulse"
                        ? 0.25 + 0.64 * Math.sqrt(band.fast) : 0.48 + 0.44 * band.fast)
                    visible: field.useBars && height > 0.1
                }
            }
        }
    }

    // Polyline-like contour made of short overlapping native line segments.
    // Continuous decorative contour closes both seams. Measured bars still
    // retain independent stereo bins; only the visual edge interpolates.
    component Contour: Item {
        id: contour
        required property bool slowTrace
        property real thickness: field.stroke
        property real extent: 1
        property real opacityGain: 1
        property real tintLift: 0.3
        Repeater {
            model: field.nativeFallback && field.orbitEnabled && field.useContours
                ? field.segmentCount : 0
            delegate: Rectangle {
                id: segment
                required property int index
                readonly property real a: -Math.PI / 2 + (index + 0.5) * field.tau / field.segmentCount
                readonly property real b: a + field.tau / field.segmentCount
                readonly property var levels: contour.slowTrace ? field.slowLevels : field.fastLevels
                readonly property real first: levels[index] || 0
                readonly property real second: levels[(index + 1) % field.segmentCount] || 0
                readonly property real r1: field.rootRadius + field.spectrumReach * (field.deform
                    ? Math.min(1, contour.extent * first + 0.20 * (field.art[index] || 0))
                    : contour.extent * first)
                readonly property real r2: field.rootRadius + field.spectrumReach * (field.deform
                    ? Math.min(1, contour.extent * second + 0.20 * (field.art[(index + 1) % field.segmentCount] || 0))
                    : contour.extent * second)
                readonly property real x1: Math.cos(a) * r1
                readonly property real y1: Math.sin(a) * r1
                readonly property real x2: Math.cos(b) * r2
                readonly property real y2: Math.sin(b) * r2
                width: Math.sqrt((x2 - x1) * (x2 - x1) + (y2 - y1) * (y2 - y1)) + contour.thickness * 0.65
                height: contour.thickness
                radius: height / 2
                x: contour.width / 2 + (x1 + x2) / 2 - width / 2
                y: contour.height / 2 + (y1 + y2) / 2 - height / 2
                rotation: Math.atan2(y2 - y1, x2 - x1) * 180 / Math.PI
                color: field.ink(contour.tintLift + (field.art[index] || 0) * 0.85)
                opacity: field.contextFactor * contour.opacityGain
                visible: field.showSpectrum && field.radialBudget > 0
                         && (Math.max(first, second) > 0.005)
            }
        }
    }
    Contour {
        anchors.fill: parent
        slowTrace: true
        extent: 0.76
        thickness: field.stroke * 1.9
        opacityGain: 0.26
        tintLift: 0.12
    }
    Contour {
        anchors.fill: parent
        slowTrace: false
        extent: 1.0
        thickness: field.stroke * 1.10
        opacityGain: 0.91
        tintLift: 0.38
    }

    // A small tapered arc follows the projected beat phase. The arc rides
    // within the outer frequency field, not on a detached orbit.
    component FlowArc: Item {
        id: flowArc
        property real direction: 1
        readonly property real arcRadius: field.rootRadius + Math.min(
            field.spectrumReach * 0.16, field.stroke * 2.2)
        readonly property real sweep: field.preset === "pulse" ? 18 : field.preset === "flow" ? 42 : 30
        rotation: direction * field.stepAngle * 180 / Math.PI
        visible: field.showSpectrum && field.beatActive && !field.reducedMotion
                 && field.beatIndex >= 0 && field.radialBudget > 6
        Repeater {
            model: field.nativeFallback && flowArc.visible ? 12 : 0
            delegate: Rectangle {
                required property int index
                readonly property real fraction: (index + 1) / 12
                readonly property real a: -Math.PI / 2 - flowArc.direction * (1 - fraction) * flowArc.sweep * Math.PI / 180
                width: Math.max(1, flowArc.arcRadius * flowArc.sweep * Math.PI / 180 / 12 + 0.5)
                height: field.stroke * (0.6 + 0.6 * fraction)
                radius: height / 2
                x: flowArc.width / 2 + Math.cos(a) * flowArc.arcRadius - width / 2
                y: flowArc.height / 2 + Math.sin(a) * flowArc.arcRadius - height / 2
                rotation: a * 180 / Math.PI + 90
                color: field.ink(0.45 + fraction * 0.40)
                opacity: field.contextFactor * fraction * (0.45 + 0.5 * field.beatAccent)
            }
        }
    }
    FlowArc { anchors.fill: parent }
}
