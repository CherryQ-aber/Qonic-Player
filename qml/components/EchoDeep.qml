pragma ComponentBehavior: Bound
import QtQuick
import "EchoDive.js" as Dive

Item {
    id: ocean
    objectName: "echoDeep"
    required property var host
    required property var motion
    readonly property bool ready: water.status === Image.Ready && skin.status === Image.Ready
                                && veil.status === Image.Ready
    readonly property real aspect: Math.max(1,width)/Math.max(1,height)
    property real enteredAt: -1
    readonly property real seconds: enteredAt < 0 ? 0 : Math.max(0, motion.ambientSeconds-enteredAt)
    onReadyChanged: if (ready) enteredAt = motion.ambientSeconds
    readonly property vector4d light: Qt.vector4d(seconds, aspect, host.radius/Math.max(1,height), 1)
    // Only the light falloff follows the text. Opening a drawer never moves an animal.
    property real readingEdge: host.settings.echoLyricsVisible
                              ? .55*host.availableWidth/Math.max(1,width) : 1.5
    Behavior on readingEdge { NumberAnimation { duration: 420; easing.type: Easing.InOutCubic } }
    property real floorY: Math.min(.95,Math.max(.76,host.barTop/Math.max(1,height)))
    Behavior on floorY { NumberAnimation { duration: 390; easing.type: Easing.InOutCubic } }
    readonly property vector4d view: Qt.vector4d(width,height,seconds,readingEdge)

    component Material: Image {
        visible: false
        cache: false
        asynchronous: true
        onStatusChanged: if (status === Image.Error) ocean.host.theme.echoDeepFailed = true
    }
    Material { id: water; source: "echo/deep_water.png" }
    Material { id: skin; source: "echo/deep_whale.png"; mipmap: true }
    Material { id: veil; source: "echo/deep_jelly.png"; mipmap: true; sourceSize.width: 620 }

    component Pass: ShaderEffect {
        anchors.fill: parent
        visible: ocean.ready
        property vector4d scene: ocean.view
        onStatusChanged: if (status === ShaderEffect.Error) ocean.host.theme.echoDeepFailed = true
    }
    Pass {
        objectName: "echoAtmosphere"
        property var painting: water
        property vector4d shadow: Qt.vector4d(ocean.whale.x,ocean.whale.y,
                ocean.visiting ? ocean.whale.size*Math.cos(ocean.whale.yaw) : 0,ocean.whale.pitch)
        // Release into the current once. The bubbles no longer follow the whale.
        readonly property var vent: Dive.vent(ocean.route,ocean.aspect,ocean.floorY)
        property vector4d breath: Qt.vector4d(vent.x,vent.y,
                (ocean.progress-ocean.route.release)*ocean.route.duration,ocean.route.stroke)
        fragmentShader: "../shaders/echo_deep.frag.qsb"
    }

    // One grid carries the entire school behind the whale and near bells.
    // Collapsed separator rows disconnect each fish without a separate item.
    property var school: Dive.school(null)
    property real schoolStart: 0
    readonly property real passage: (seconds-schoolStart)/school.duration
    Pass {
        objectName: "echoSchool"
        visible: ocean.ready && ocean.passage < 1
        mesh: GridMesh { resolution: Qt.size(14,6*ocean.school.count-1) }
        property vector4d shoal: Qt.vector4d(Dive.leader(ocean.passage),ocean.school.band,
                ocean.school.seed,ocean.school.count)
        vertexShader: "../shaders/echo_school.vert.qsb"
        fragmentShader: "../shaders/echo_school.frag.qsb"
    }

    property var route: Dive.crossing(true)
    property real start: 0
    readonly property real progress: route.initial + (seconds-start)/route.duration
    readonly property bool visiting: ready && progress < 1
    readonly property var whale: Dive.pose(route,Math.min(1,progress),aspect,floorY)
    onSecondsChanged: {
        if (seconds-schoolStart >= school.duration + school.gap) {
            school = Dive.school(school)
            schoolStart = seconds
        }
        if (seconds-start >= (1-route.initial)*route.duration + route.gap) {
            start = seconds
            route = Dive.crossing(false)
        }
    }

    // Far flipper, curved trunk and near flipper share the same shoulder pivot.
    // Each mesh has its own depth and texture coordinates on the joint atlas.
    Repeater {
        model: 3
        Pass {
            required property int index
            objectName: ["echoFarFin","echoWhale","echoNearFin"][index]
            visible: ocean.visiting
            mesh: GridMesh { resolution: index === 1 ? Qt.size(112,28) : Qt.size(36,12) }
            property var skinMap: skin
            property real part: index-1
            property vector4d pose: Qt.vector4d(ocean.whale.x,ocean.whale.y,ocean.whale.size,ocean.whale.pitch)
            property vector4d swim: Qt.vector4d(ocean.whale.stroke,ocean.whale.roll,ocean.whale.yaw,ocean.whale.depth)
            vertexShader: "../shaders/echo_whale.vert.qsb"
            fragmentShader: "../shaders/echo_whale.frag.qsb"
        }
    }

    // Position, bell diameter and tilt. Small distant jellies take longer
    // to pass the lens. Only their local mesh is shaded, with no extra target.
    readonly property var jellies: [
        [.943,.138,.335,-.51], [.882,.452,.174,-.58], [.956,1.11,.210,-.32],
        [.053,.868,.073,.44], [.108,.934,.044,.21], [.15,1.25,.102,.36]
    ]
    Repeater {
        model: ocean.jellies
        Pass {
            required property var modelData
            required property int index
            objectName: "echoJelly" + index
            mesh: GridMesh { resolution: Qt.size(20,42) }
            property var tissue: veil
            property real seed: index
            property vector4d drift: Qt.vector4d(modelData[0],modelData[1],modelData[2],modelData[3])
            vertexShader: "../shaders/echo_jelly.vert.qsb"
            fragmentShader: "../shaders/echo_jelly.frag.qsb"
        }
    }
}
