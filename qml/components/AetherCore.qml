import QtQuick

FilamentCore {
    id: face
    faceKey: "aether"
    // The shared rotation and glow must not pulse with the music.
    response: 0
    glowModulation: 1
    dynamics: FilamentTension { host: face }
    readonly property int pulseSerial: dynamics.serial
    available: theme.aetherAvailable
    onFailed: theme.aetherFailed = true
    duetFirst: "#08dafb"
    duetLast: "#fc29ed"
    rotationPhase: .25
    batchComponent: FilamentBatch {
        id: veil
        host: face
        columns: 195
        dualLight: face.paletteKey === "duet"
        vertexShader: "../shaders/aether.vert.qsb"
        fragmentShader: "../shaders/aether.frag.qsb"
        // A bead has two live columns and two degenerate strip joins.
        // 29 lanes x 277 beads x 8 vertices stays below 16-bit indexing.
        Repeater {
            model: veil.index === 0 ? Math.ceil(face.count/29) : 0
            delegate: FilamentBatch {
                host: face
                objectName: "aetherBeads"+index
                capacity: 29
                columns: 4*277
                // Keep the mesh resident across rests. Rebuilding all GridMesh
                // buffers on the first kick can cost an entire display frame.
                visible: face.dynamics.enabled
                dualLight: veil.dualLight
                vertexShader: veil.vertexShader
                fragmentShader: veil.fragmentShader
                dynamicsGain: Qt.vector4d(veil.dynamicsGain.x,veil.dynamicsGain.y,veil.dynamicsGain.z,1)
            }
        }
    }
}
