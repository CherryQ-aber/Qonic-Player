import QtQuick

FilamentCore {
    id: face
    faceKey: "nexus"
    dynamics: NexusTension { id: ring; host: face }
    readonly property int pulseSerial: ring.serial
    response: options.nexusResponse*.01
    glowModulation: 1+.16*levels.w*response
    paletteRate: .78
    available: theme.nexusAvailable
    onFailed: theme.nexusFailed = true
    duetFirst: "#35dcff"
    duetLast: "#ed52cf"
    geometryReady: table.status === Image.Ready
    Image {
        id: table
        visible: false
        source: face.available ? "../shaders/nexus_lanes.png" : ""
        smooth: false
        mipmap: false
        onStatusChanged: if (status === Image.Error) face.failed()
    }
    batchComponent: FilamentBatch {
        host: face
        columns: 207
        dualLight: face.paired
        property var lanes: table
        vertexShader: "../shaders/nexus.vert.qsb"
        fragmentShader: "../shaders/nexus.frag.qsb"
    }
}
