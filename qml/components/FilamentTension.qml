import QtQuick
import "FilamentDynamics.js" as Dust

// Aether reuses the six vec4 slots as recent strikes, newest first.
QtObject {
    id: field
    required property var host
    readonly property var state: Dust.create()
    readonly property vector4d gain: Qt.vector4d(host.options.aetherScatter*.01,
        host.options.aetherDispersion*.01,host.options.aetherReturnMs*.001,0)
    readonly property bool enabled: gain.x > 0 && host.options.aetherParticles > 0
    onEnabledChanged: if (!enabled) reset(false)
    property int serial: 0
    property vector4d wave0
    property vector4d wave1
    property vector4d wave2
    property vector4d wave3
    property vector4d wave4
    property vector4d wave5
    property vector4d modulation
    readonly property Connections markers: Connections {
        target: field.host.beatSource
        function onPrimaryBeatSerialChanged() {
            const h = field.host, source = h.beatSource
            if (field.enabled && source.coreRhythm && source.rhythmEventActive
                    && !source.rhythmEventProvisional && h.audible && h.exposed
                    && h.age < .12 && h.audio.spectrumAvailable)
                Dust.mark(field.state,h.bandTarget.w)
        }
    }
    readonly property bool seeking: host.player.isSeeking === true
    readonly property string track: host.player.currentTrackId || ""
    onSeekingChanged: if (seeking) reset(false)
    onTrackChanged: reset(false)

    function sample(low, body, mid, high) {
        if (!enabled) return
        const a = host.audio
        const bands = a.meterAvailable ? a.meterMixed : a.spectrumFastMixed
        const edge = a.transientEventsEnabled ? a.lowTransient : 0
        const sparkle = high*(1+(a.transientEventsEnabled ? .30*a.highTransient : 0))
        const pan = host.stereoTarget.y-host.stereoTarget.x
        Dust.spectrum(state,a.metadata.timestampSeconds,bands,a.meterAvailable,
                      edge,.35*body+.65*mid,sparkle,pan,host.bandTarget.w)
    }
    function pack(index) {
        const h = state.events[index]
        return h ? Qt.vector4d(h.age,h.power,h.pan,h.mid) : host.zero
    }
    function publish() {
        wave0 = pack(0)
        wave1 = pack(1)
        wave2 = pack(2)
        wave3 = pack(3)
        wave4 = pack(4)
        wave5 = pack(5)
        serial = state.serial
        modulation = Qt.vector4d(state.support,state.curve,state.spark,state.blend)
    }
    function advance(dt, live) {
        if (enabled && Dust.advance(state,gain.z,live,dt)) publish()
    }
    function reset(coast) {
        Dust.reset(state,coast && !seeking && host.player.playbackState === "已暂停")
        publish()
    }
}
