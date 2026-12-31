pragma ComponentBehavior: Bound
import QtQuick

Item {
    id: meter
    objectName: "echoSpectrum"
    required property var host
    required property var motion
    readonly property var audio: motion.audio
    readonly property real baseRadius: host.radius * 1.014
    // Leave the lyric column clear even at 110% record size and 160% gain.
    readonly property real headroom: Math.max(0, host.availableWidth*.537 - baseRadius)
    readonly property real reach: Math.min(host.radius*.086, headroom/1.6) * host.options.echoHeight/100
        * (host.reduced ? host.theme.reducedMotionSpectrumFactor : 1)
    readonly property int count: 2*Math.max(48, Math.min(96, Math.floor(host.radius*Math.PI/15)))
    readonly property bool showing: host.options.echoSpectrum && motion.fresh
    property var channels: []
    width: baseRadius + reach + 6
    height: width
    visible: showing && channels.length === 96

    function level(channel, fallback, index) {
        const sample = channel.length === 48 ? channel[index] : fallback[index]
        return Number.isFinite(sample) ? Math.max(0, Math.min(1, sample)) : 0
    }
    function sample() {
        if (!showing) return
        const fixed = audio.meterAvailable
        const mixed = fixed ? audio.meterMixed : audio.spectrumFastMixed
        const left = fixed ? audio.meterLeft : audio.spectrumFastLeft
        const right = fixed ? audio.meterRight : audio.spectrumFastRight
        const data = []
        for (let i = 0; i < 48; ++i) {
            data.push(level(left, mixed, i), level(right, mixed, i))
        }
        channels = data
    }
    onShowingChanged: if (!showing) channels = []
    Connections {
        target: meter.motion
        function onFrameReady() { meter.sample() }
    }
    Loader {
        active: meter.host.gpu && meter.host.options.echoSpectrum
        anchors.fill: parent
        sourceComponent: Item {
            // Same cell-centre sampling convention as GpuOrbitField. Upload one
            // tiny data row on PCM changes; there is no raster canvas per bar.
            Canvas {
                id: row
                width: 48*4
                height: 4
                antialiasing: false
                renderTarget: Canvas.Image
                renderStrategy: Canvas.Immediate
                onAvailableChanged: if (available) requestPaint()
                Connections {
                    target: meter
                    function onChannelsChanged() { if (row.available) row.requestPaint() }
                }
                onPaint: {
                    const ctx = getContext("2d")
                    if (!ctx) return
                    const values = meter.channels
                    for (let i = 0; i < 48; ++i) {
                        ctx.fillStyle = Qt.rgba(values[i*2] || 0, values[i*2+1] || 0, 0, 1)
                        ctx.fillRect(i*4, 0, 4, 4)
                    }
                }
            }
            ShaderEffectSource {
                id: textureRow
                sourceItem: row
                hideSource: true
                visible: false
                textureSize: Qt.size(192,4)
                smooth: false
                samples: 0
            }
            ShaderEffect {
                objectName: "echoSpectrumShader"
                anchors.fill: parent
                property var channels: textureRow
                property vector4d arc: Qt.vector4d(width, meter.baseRadius, meter.reach, meter.count)
                property color ink: meter.host.art.spectrum
                property real luminous: meter.host.art.lighting === 2 ? 1 : 0
                fragmentShader: "../shaders/echo_spectrum.frag.qsb"
                onStatusChanged: if (status === ShaderEffect.Error) meter.host.theme.echoFailed = true
            }
        }
    }
    Repeater {
        model: meter.host.gpu || !meter.visible ? 0 : 96
        Rectangle {
            required property int index
            readonly property real angle: (index+.5)*Math.PI/192
            readonly property real value: meter.channels[index < 48 ? (47-index)*2 : (index-48)*2+1] || 0
            x: Math.cos(angle)*meter.baseRadius
            y: Math.sin(angle)*meter.baseRadius - height/2
            transformOrigin: Item.Left
            rotation: angle*180/Math.PI
            width: meter.reach*value*value
            height: Math.max(1, meter.baseRadius*.005)
            color: meter.host.art.spectrum
            opacity: .72
        }
    }
}
