import QtQuick
import "OsuOrbit.js" as Orbit

// Qonic display geometry and ppy/osu motion equations. See docs/osu/LICENCE.
Item {
    id: scene
    objectName: "osuScene"
    required property var host
    readonly property var response: host.visualResponseProjection
    readonly property var rhythm: host.rhythmAnalysisState
    readonly property real diameter: host.coreDiameter
    readonly property bool running: visible && !host.reducedMotion
        && (!Window.window || (Window.window.visible && Window.window.visibility !== Window.Minimized))
        && host.viewModel.playbackState === "正在播放" && !host.viewModel.isSeeking
    readonly property bool orbit: host.effectiveSpectrumStyle === "orbit"
    // Optional intensity override. No beatmap Kiai marker exists in ordinary tracks.
    property bool enhanced: false
    readonly property real tension: 0
    property var dataState: Orbit.state()
    property real velocity: 1
    property real travel: 0
    property real envelope: 0
    property real light: 0
    property real amplitude: 0
    readonly property real peakAmplitude: response.osuChannelPeaks.length === 2
        ? Math.max(response.osuChannelPeaks[0], response.osuChannelPeaks[1]) : response.rmsLevel
    // Upstream 600 logical units / (512 * .94 / 2), not the preview's short bars.
    readonly property real orbitLengthRatio: 600 / (512 * 0.94 / 2)
    property real strength: 0
    readonly property real interval: Math.max(0.05, host.rhythmEventBeatInterval)
    readonly property string epoch: [host.rhythmEventSourceGeneration, host.rhythmEventSeekGeneration,
        host.rhythmEventProjectionGeneration, response.lifecycleGeneration, host.rhythmEventProvisional].join("/")
    readonly property real discScale: host.coreRhythm === false ? 1 : (1 - 0.02 * envelope) * (1 - 0.04 * Math.max(0, amplitude - 0.4))
    readonly property real orbitGain: enhanced ? 0.10 + 0.08 * strength * light : 0.10
    readonly property bool gpuActive: gpu.item !== null && gpu.item.ready
    property real hoverScale: hit.containsMouse && !host.reducedMotion ? 1.1 : 1
    property real pressScale: hit.pressed && !host.reducedMotion ? 0.9 : 1
    Behavior on hoverScale { NumberAnimation { duration: 500; easing.type: Easing.OutElastic } }
    Behavior on pressScale { NumberAnimation { duration: hit.pressed ? 1000 : 500; easing.type: Easing.OutQuad } }

    function reset() {
        dataState = Orbit.state()
        velocity = 1
        envelope = light = amplitude = strength = travel = 0
        bars.requestPaint()
        facets.requestPaint()
    }
    onRunningChanged: reset()
    onEpochChanged: reset()
    onEnhancedChanged: { light = 0; velocity = enhanced ? 2 : 1 }
    onOrbitChanged: { dataState = Orbit.state(); bars.requestPaint() }
    Connections {
        target: scene.host
        function onPrimaryBeatSerialChanged() {
            if (!scene.running || !host.rhythmEventActive) return
            strength = Math.min(1, 0.4 + amplitude)
            envelope = strength
            light = 1
            velocity += strength * (enhanced ? 6 : 3)
        }
    }
    FrameAnimation {
        running: scene.running
        onTriggered: {
                const dt = Math.min(100, frameTime * 1000)
            amplitude += (scene.peakAmplitude - amplitude) * (1 - Math.pow(0.9, dt))
            const remain = rhythm.timeToNextBeat * 1000
            if (host.rhythmEventActive && remain > 0 && remain <= 60)
                envelope = Math.max(envelope, Math.min(1, 0.4 + amplitude) * (1 - Math.pow(remain / 60, 2)))
            else
                envelope = Math.pow(Math.max(0, Math.pow(envelope, 0.2) - dt / (2000 * interval)), 5)
            light = Math.max(0, light - dt / (1000 * interval))
            const target = enhanced ? 2 : 1
            velocity = target + (velocity - target) * Math.pow(0.995, dt)
            travel += velocity * dt / 1000 * (1 + 0.5 * scene.tension)
            facets.requestPaint()
            if (scene.orbit) {
                Orbit.advance(dataState, dt, response.osuLinearSpectrum, enhanced)
                if (gpu.item) gpu.item.refresh()
                if (!gpuActive) bars.requestPaint()
            }
        }
    }

    Accessible.role: Accessible.Button
    Accessible.name: "音乐核心"
    Accessible.onPressAction: host.activated()
    Keys.onReturnPressed: host.activated()
    Keys.onEnterPressed: host.activated()
    Keys.onSpacePressed: host.activated()

    Item {
        anchors.fill: parent
        scale: scene.hoverScale * scene.pressScale
        Loader {
            id: gpu
            anchors.fill: parent
            active: scene.running && scene.orbit && typeof qonicShaderAssetsReady !== "undefined"
                && qonicShaderAssetsReady && GraphicsInfo.api !== GraphicsInfo.Software
            sourceComponent: OsuGpuOrbit { sourceScene: scene }
        }
        Canvas {
            id: bars
            anchors.centerIn: parent
            width: scene.width
            height: width
            visible: scene.orbit && scene.running && !scene.gpuActive
            property real bound: host.maximumSpectrumRadius
            onPaint: {
                const c = getContext("2d")
                c.clearRect(0,0,width,height)
                const s = scene.dataState
                const r = scene.diameter / 2 * scene.discScale
                const reach = Math.min(bound / parent.scale, width / 2) - r
                if (reach <= 0) return
                c.save()
                c.translate(width/2,height/2)
                c.globalCompositeOperation = "lighter"
                c.strokeStyle = "#fff7ff"
                c.globalAlpha = scene.orbitGain
                c.lineWidth = 2 * r * Math.sin(Math.PI / 200)
                // Five batched paths. A 72 degree turn is exactly 40 bins.
                for (let j = 0; j < 200; j += 40) {
                    c.beginPath()
                    for (let i = 0; i < 200; ++i) {
                        if (s.bars[i] < 1/600) continue
                        const k = (i + j) % 200
                        const tip = r + Math.min(reach, r * scene.orbitLengthRatio * s.bars[i])
                        c.moveTo(r * s.x[k], r * s.y[k])
                        c.lineTo(tip * s.x[k], tip * s.y[k])
                    }
                    c.stroke()
                }
                c.restore()
            }
        }
        Rectangle {
            anchors.centerIn: parent
            width: scene.diameter * scene.discScale
            height: width
            radius: width / 2
            visible: scene.host.coreRhythm !== false
            scale: 1.02 + 0.04 * scene.strength * (1 - Math.pow(scene.light, 5))
            color: "#ffb7dc"
            opacity: 0.15 * scene.strength * Math.pow(scene.light, 5)
        }
        Rectangle {
            anchors.centerIn: parent
            width: scene.diameter
            height: width
            scale: scene.discScale
            radius: width / 2
            color: "white"
            Rectangle {
                anchors.centerIn: parent
                width: parent.width * 0.94
                height: width
                radius: width / 2
                gradient: Gradient {
                    GradientStop { position: 0; color: "#fa7bb2" }
                    GradientStop { position: 0.58; color: "#e85193" }
                    GradientStop { position: 1; color: "#d94686" }
                }
                Canvas {
                    id: facets
                    anchors.fill: parent
                    property var particles: {
                        let seed = 7341
                        function random() { seed = (1664525 * seed + 1013904223) >>> 0; return seed / 4294967296 }
                        const pool = []
                        for (let i = 0; i < 58; ++i)
                            pool.push([random()*2-1, random()*2-1, 0.04+random()*0.22,
                                       0.06+random()*0.15, random()*6.283, 0.04+random()*0.22])
                        return pool
                    }
                    onPaint: {
                        const c = getContext("2d")
                        c.clearRect(0,0,width,height)
                        c.save()
                        c.translate(width/2,height/2)
                        c.scale(width/2,height/2)
                        c.beginPath()
                        c.arc(0,0,1,0,Math.PI*2)
                        c.clip()
                        c.fillStyle = "white"
                        for (const p of particles) {
                            const y = 1.25 - (1.25 - p[1] + scene.travel * p[3]) % 2.5
                            c.globalAlpha = p[5] * (1 + 0.65 * scene.tension) * Math.min(1, (1.25 - Math.abs(y)) * 4)
                            c.beginPath()
                            for (let j = 0; j < 3; ++j) {
                                const a = p[4] + j * 2.0944 + scene.travel * 0.07
                                const x1 = p[0] + p[2] * Math.cos(a)
                                const y1 = y + p[2] * Math.sin(a)
                                if (j === 0) c.moveTo(x1,y1)
                                else c.lineTo(x1,y1)
                            }
                            c.closePath()
                            c.fill()
                        }
                        c.restore()
                    }
                }
                Column {
                    anchors.centerIn: parent
                    Text {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: "Qonic"
                        color: "white"
                        font.family: "Segoe UI"
                        font.weight: Font.Black
                        font.pixelSize: scene.diameter * 0.23
                    }
                    Text {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: "PLAYER"
                        color: "white"
                        font.bold: true
                        font.letterSpacing: scene.diameter * 0.018
                        font.pixelSize: scene.diameter * 0.05
                    }
                }
                Rectangle {
                    anchors.fill: parent
                    radius: width / 2
                    color: "white"
                    opacity: scene.enhanced ? 0.2 * scene.strength * scene.light : 0
                }
            }
        }
    }
    MouseArea {
        id: hit
        anchors.centerIn: parent
        width: scene.diameter
        height: width
        hoverEnabled: true
        onClicked: { scene.forceActiveFocus(); host.activated() }
    }
}
