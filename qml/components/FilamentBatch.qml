import QtQuick

// Both vertex programs consume the same compact field and uniform layout.
ShaderEffect {
    id: batch
    required property int index
    required property var host
    required property int columns
    required property bool dualLight
    objectName: host.faceKey + "Batch" + index
    property int capacity: 158
    readonly property int firstLane: index * capacity
    readonly property int steps: Math.min(capacity,host.count-firstLane)*columns-1
    anchors.fill: parent
    mesh: GridMesh { resolution: Qt.size(Math.max(1,batch.steps),1) }
    property vector4d viewport: Qt.vector4d(width,steps,firstLane,
        1/Math.max(.25,Screen.devicePixelRatio*host.sceneScale))
    property vector4d clockData: Qt.vector4d(host.seconds,host.rotationPhase,dualLight ? 1 : 0,host.radius)
    property vector4d form: Qt.vector4d(host.options[host.faceKey+"Thickness"]*.01,
        host.options[host.faceKey+"Separation"]*.01,host.options[host.faceKey+"Inner"]*.01,
        host.options[host.faceKey+"Wave"]*.01)
    property vector4d gains: Qt.vector4d(host.options[host.faceKey+"Particles"]/75,host.glow,
        host.response,host.count)
    property vector4d bands: host.levels
    property vector4d stereo: host.channels
    property color firstColor: host.first
    property color lastColor: host.last
    property vector4d wave0: host.dynamics.wave0
    property vector4d wave1: host.dynamics.wave1
    property vector4d wave2: host.dynamics.wave2
    property vector4d wave3: host.dynamics.wave3
    property vector4d wave4: host.dynamics.wave4
    property vector4d wave5: host.dynamics.wave5
    property vector4d modulation: host.dynamics.modulation
    property vector4d dynamicsGain: host.dynamics.gain
    onStatusChanged: if (status === ShaderEffect.Error) Qt.callLater(function() {
        if (batch && batch.host) batch.host.failed()
    })
}
