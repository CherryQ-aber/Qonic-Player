import QtQuick
import "NexusMotion.js" as Ring

// Nexus owns the common radius. Aether keeps the original local spring field.
QtObject {
    id: ring
    required property var host
    readonly property var state: Ring.create()
    readonly property var controls: Ring.controls(host.options)
    property int serial: 0
    property vector4d wave0
    property vector4d wave1
    property vector4d wave2
    property vector4d wave3
    property vector4d wave4
    property vector4d wave5
    property vector4d modulation
    readonly property vector4d gain: Qt.vector4d(controls.local,controls.detail,
                                                controls.stereo,Ring.thickness(modulation.w))
    readonly property Connections markers: Connections {
        target: ring.host.beatSource
        function onPrimaryBeatSerialChanged() {
            const h = ring.host, source = h.beatSource
            if (source.coreRhythm && source.rhythmEventActive && !source.rhythmEventProvisional
                    && h.audible && h.exposed && h.age < .12 && h.audio.spectrumAvailable)
                Ring.mark(ring.state)
        }
    }

    function sample(low, body, mid, high) {
        const a = host.audio
        const bands = a.meterAvailable ? a.meterMixed : a.spectrumFastMixed
        const edge = a.transientEventsEnabled ? a.lowTransient : 0
        const sparkle = high*(1+(a.transientEventsEnabled ? .24*a.highTransient : 0))
        const pan = host.stereoTarget.y-host.stereoTarget.x
        Ring.spectrum(state,a.metadata.timestampSeconds,bands,a.meterAvailable,edge,mid,sparkle,pan)
    }
    function pack(index) {
        const x = state.output
        return Qt.vector4d(x[index],x[index+1],x[index+2],x[index+3])
    }
    function publish() {
        wave0 = pack(0)
        wave1 = pack(4)
        wave2 = pack(8)
        wave3 = pack(12)
        wave4 = pack(16)
        wave5 = pack(20)
        serial = state.serial
        modulation = Qt.vector4d(host.levels.y,state.curve,state.spark,state.radial)
    }
    function advance(dt, live) {
        if (Ring.step(state,controls,host.seconds,live,dt)) publish()
    }
    function reset(coast) {
        Ring.reset(state,coast)
        publish()
    }
}
