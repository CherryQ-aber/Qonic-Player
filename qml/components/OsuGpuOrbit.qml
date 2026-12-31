import QtQuick

Item {
    id: orbit
    required property var sourceScene
    readonly property bool ready: bins.painted && effect.status !== ShaderEffect.Error
    function refresh() { bins.requestPaint() }
    Canvas {
        id: bins
        property bool painted: false
        width: 800
        height: 4
        onPaint: {
            const c = getContext("2d")
            const bars = orbit.sourceScene.dataState.bars
            for (let i = 0; i < 200; ++i) {
                c.fillStyle = Qt.rgba(bars[i],0,0,1)
                c.fillRect(i*4,0,4,4)
            }
            painted = true
        }
    }
    ShaderEffectSource {
        id: texture
        sourceItem: bins
        hideSource: true
        visible: false
        textureSize: Qt.size(800,4)
        smooth: false
    }
    ShaderEffect {
        id: effect
        anchors.fill: parent
        visible: orbit.ready
        fragmentShader: Qt.resolvedUrl("../shaders/osu_orbit.frag.qsb")
        property var levels: texture
        property real radius: orbit.sourceScene.diameter * orbit.sourceScene.discScale / (2 * Math.max(1,width))
        property real limitRadius: Math.min(0.5, orbit.sourceScene.host.maximumSpectrumRadius
            / (Math.max(1,width) * orbit.sourceScene.hoverScale * orbit.sourceScene.pressScale))
        property real gain: orbit.sourceScene.orbitGain
    }
}
