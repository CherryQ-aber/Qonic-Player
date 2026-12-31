import QtQuick

// One bounded fragment pass; one tiny RG data texture. Not a second analyzer.
Item {
    id: gpu
    objectName: "gpuOrbitField"
    required property string preset
    required property var fastLevels
    required property var slowLevels
    required property color accentColor
    required property real rootRadius
    required property real reach
    required property real beatAccent
    required property real stepAngle
    property bool stepEnabled: false
    required property real flowTime
    property real contextFactor: 1
    property bool reducedMotion: false
    property string presentationEpoch: ""
    property bool presentationRunning: true
    property var art: []
    property bool deform: false
    readonly property bool useFlowArt: preset === "flow" && deform && !reducedMotion && presentationRunning
    // Qt may leave status Uncompiled on a cached pipeline. This is selection,
    // not proof of pixels. Both render paths consume exactly this predicate.
    readonly property bool ready: dataCanvas.painted && effect.status !== ShaderEffect.Error
    property var previousFast: []
    property var previousSlow: []
    property var targetFast: []
    property var targetSlow: []
    property real transitionMs: 32
    property int snapshotSerial: 0
    property int textureSerial: 0
    function quantized(values) {
        const result = []
        for (let i=0; i<96; ++i)
            result.push(Math.round(255 * Math.max(0, Math.min(1, Number(values[i]) || 0))) / 255)
        return result
    }
    function currentValues(from, to) {
        const result = []
        for (let i=0; i<96; ++i) {
            const a = from[i] || 0, b = to[i] || 0
            const t = Math.min(1, transitionMs / (b >= a ? 12 : 32))
            result.push(a + (b-a)*t)
        }
        return result
    }
    property bool resetPending: true
    // Canvas owns its input connections and its coalesced paint request.
    // No queued JavaScript callback may outlive the Loader item.
    readonly property int dataCellSize: 4
    readonly property int dataWidth: 96 * dataCellSize
    readonly property int dataHeight: 2 * dataCellSize
    FrameAnimation {
        running: gpu.visible && gpu.ready && gpu.presentationRunning
            && !gpu.reducedMotion && gpu.transitionMs < 32
        onTriggered: gpu.transitionMs = Math.min(32, gpu.transitionMs + frameTime * 1000)
    }
    readonly property color secondaryColor: Qt.hsva(accentColor.hsvHue < 0 ? 0.62
        : (accentColor.hsvHue + 0.17) % 1, Math.max(0.25, accentColor.hsvSaturation*0.86),
        Math.max(0.55, accentColor.hsvValue), 1)
    Canvas {
        id: dataCanvas
        objectName: "spectrumDataCanvas"
        // Replicate each logical texel into an opaque 4x4 cell. At fractional
        // DPR, filtering/resampling at the cell edges cannot mix the centers.
        // 384x8 also maps exactly to 480x10 at 125%.
        width: gpu.dataWidth
        height: gpu.dataHeight
        canvasSize: Qt.size(width, height)
        antialiasing: false
        renderTarget: Canvas.Image
        renderStrategy: Canvas.Immediate
        property bool painted: false
        function updateData() { if (available) requestPaint() }
        function resetData() {
            gpu.resetPending = true
            updateData()
        }
        onAvailableChanged: resetData()
        Component.onCompleted: resetData()
        Connections {
            target: gpu
            function onFastLevelsChanged() { dataCanvas.updateData() }
            function onSlowLevelsChanged() { dataCanvas.updateData() }
            function onArtChanged() { dataCanvas.updateData() }
            function onUseFlowArtChanged() { dataCanvas.updateData() }
            function onPresentationEpochChanged() { dataCanvas.resetData() }
            function onPresentationRunningChanged() { dataCanvas.resetData() }
            function onReducedMotionChanged() { dataCanvas.resetData() }
        }
        onPaint: {
            const ctx = getContext("2d")
            if (!ctx) return
            const f = gpu.quantized(gpu.fastLevels), s = gpu.quantized(gpu.slowLevels)
            const reset = gpu.resetPending || !gpu.targetFast.length
                || gpu.reducedMotion || !gpu.presentationRunning
            const changed = reset || !painted || !f.every((v,i) => v === gpu.targetFast[i])
                || !s.every((v,i) => v === gpu.targetSlow[i])
            if (changed) {
                // Only submitted pairs may become interpolation history.
                gpu.previousFast = reset ? f : gpu.quantized(gpu.currentValues(gpu.previousFast,gpu.targetFast))
                gpu.previousSlow = reset ? s : gpu.quantized(gpu.currentValues(gpu.previousSlow,gpu.targetSlow))
                gpu.targetFast = f
                gpu.targetSlow = s
                gpu.resetPending = false
                ++gpu.snapshotSerial
                gpu.transitionMs = reset ? 32 : 0
            }
            // Paint even on a same-data repaint: a recreated backing image
            // must not retain an empty texture. Source composition is opaque.
            const cell = gpu.dataCellSize
            ctx.globalCompositeOperation = "source-over"
            ctx.fillStyle = "#000000"
            ctx.fillRect(0,0,width,height)
            for (let i=0; i<96; ++i) {
                ctx.fillStyle = Qt.rgba(gpu.previousFast[i],gpu.previousSlow[i],0,1)
                ctx.fillRect(i*cell,0,cell,cell)
                ctx.fillStyle = Qt.rgba(gpu.targetFast[i],gpu.targetSlow[i],gpu.useFlowArt ? (gpu.art[i] || 0) : 0,1)
                ctx.fillRect(i*cell,cell,cell,cell)
            }
            gpu.textureSerial = gpu.snapshotSerial
            painted = true
        }
    }
    ShaderEffectSource {
        id: spectrumTexture
        sourceItem: dataCanvas
        hideSource: true
        visible: false
        textureSize: Qt.size(gpu.dataWidth,gpu.dataHeight)
        smooth: false
        samples: 0
        live: true
    }
    ShaderEffect {
        id: effect
        objectName: "qonicOrbitShader"
        anchors.fill: parent
        fragmentShader: Qt.resolvedUrl("../shaders/orbit_field.frag.qsb")
        property var spectrumData: spectrumTexture
        property color primary: gpu.accentColor
        property color secondary: gpu.secondaryColor
        property real deform: gpu.useFlowArt ? 1 : 0
        property real mode: gpu.preset === "pulse" ? 0 : 1
        property real rootFraction: gpu.rootRadius / Math.max(1, width/2)
        property real reachFraction: gpu.reach / Math.max(1, width/2)
        property real impact: gpu.reducedMotion ? 0 : gpu.beatAccent
        property real angle: gpu.reducedMotion ? 0 : gpu.stepAngle
        property real stepEnabled: gpu.stepEnabled && !gpu.reducedMotion ? 1 : 0
        property real flowTime: gpu.reducedMotion ? 0 : gpu.flowTime
        property real strength: gpu.contextFactor
        property real transitionMs: gpu.transitionMs
        visible: gpu.ready
    }
}
