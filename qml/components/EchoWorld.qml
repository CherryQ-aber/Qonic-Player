pragma ComponentBehavior: Bound
import QtQuick
import "EchoJourney.js" as Route

Item {
    id: world
    objectName: "echoWorld"
    required property var host
    required property var motion
    required property Image background
    readonly property string kind: host.art.visitor || ""
    readonly property bool ready: !kind || coat.status === Image.Ready
    readonly property real aspect: Math.max(1,width)/Math.max(1,height)
    readonly property real radius: host.radius/Math.max(1,height)
    // Use the same clock as the other scenes. Only rotate the light with
    // the train, never with the record label or the beat timeline.
    property real enteredAt: 0
    readonly property real seconds: ready ? Math.max(0, motion.ambientSeconds-enteredAt) : 0
    readonly property real cycle: seconds % 43
    readonly property real sky: kind ? 1 : 1-Route.ease(22,24.5,cycle)+Route.ease(30,32.5,cycle)
    readonly property vector4d light: Qt.vector4d(seconds, .5+.5*Math.sin(.94*seconds+.4*Math.sin(.41*seconds)),
                                                sky, 1)
    property real floorY: Math.min(1, Math.max(.73, host.barTop/Math.max(1,height)))
    Behavior on floorY { NumberAnimation { duration: 390; easing.type: Easing.InOutCubic } }
    property var path: null
    property real start: 0
    readonly property real age: seconds-start
    readonly property bool visiting: ready && !!path && age >= 0 && age < path.duration
    readonly property int steps: Math.max(18, Math.min(72, 2*Math.round(aspect/.104)))
    function enter() {
        enteredAt = motion.ambientSeconds
        path = kind ? Route.trip(kind, true) : null
        start = path ? -path.initial : 0
    }
    onReadyChanged: if (ready) enter()
    onKindChanged: enter()
    Component.onCompleted: enter()
    onSecondsChanged: {
        // age can still be bound to the previous frame during this signal.
        if (path && seconds >= start+path.duration+path.gap) {
            path = Route.trip(kind, false)
            start = seconds
        }
    }

    // Load one material for the active encounter. The other landscapes
    // hold neither textures nor independent frame callbacks.
    Image {
        id: coat
        visible: false
        source: world.kind ? Qt.resolvedUrl("echo/" + world.kind + ".png") : ""
        sourceSize.height: 920
        asynchronous: true
        cache: false
        mipmap: true
        onStatusChanged: if (status === Image.Error) world.host.theme.echoWorldFailed = true
    }
    readonly property var paw: kind === "paw" && visiting
        ? Route.paw(path,age,aspect,floorY,radius) : null
    // Use the exact projected positions of both fish for the wake in the
    // water and the refraction on their scales. No extra render target.
    readonly property var carp: kind === "koi" && visiting
        ? Route.koi(path,age,aspect,floorY,radius,false) : null
    readonly property var companion: carp && path?.companion
        ? Route.koi(path,age,aspect,floorY,radius,true) : null
    function pose(fish): vector4d {
        return fish ? Qt.vector4d(fish.x,fish.y,fish.angle,fish.size) : Qt.vector4d(0,0,0,0)
    }
    ShaderEffect {
        objectName: "echoAtmosphere"
        anchors.fill: parent
        visible: world.ready
        property var painting: world.background
        property var foliage: world.host.lotusMask
        property vector2d maskScale: world.host.lotusMask.uvScale
        property vector4d scene: Qt.vector4d(world.aspect, world.floorY, world.host.art.lighting, world.radius)
        property vector4d daylight: world.light
        property vector4d swimmerA: world.pose(world.carp)
        property vector4d swimmerB: world.pose(world.companion)
        property vector4d strokes: Qt.vector4d(world.carp?.phase ?? 0, world.carp?.alpha ?? 0,
                                              world.companion?.phase ?? 0, world.companion?.alpha ?? 0)
        property vector4d sun: world.paw ? Qt.vector4d(world.paw.spotX,world.paw.spotY,world.paw.glow,0)
                                        : Qt.vector4d(0,0,0,0)
        fragmentShader: "../shaders/echo_world.frag.qsb"
        onStatusChanged: if (status === ShaderEffect.Error) world.host.theme.echoWorldFailed = true
    }

    readonly property bool returning: !!path && path.back > 0 && age >= path.back
    readonly property var fox: kind === "fox" && visiting
        ? Route.fox(path,age,aspect,floorY,steps) : null

    readonly property real windAge: path ? Math.min(18,Math.max(0,age-path.duration)) : 18
    // Each pad is fixed in snow from contact until wind fills it in.
    // On a return trip the same path is walked in reverse.
    Repeater {
        model: world.kind === "fox" && world.ready && world.path ? world.steps+1 : 0
        ShaderEffect {
            required property int index
            readonly property real along: index/world.steps
            readonly property real side: (index%2 ? -1 : 1)
            readonly property real depth: Route.snowY(world.path,along,world.floorY)
            readonly property real stride: world.width/world.steps
            readonly property bool facingLeft: world.path.mirrored !== world.returning
            readonly property bool passed: !!world.fox && (facingLeft
                ? world.fox.x/world.aspect-.85/world.steps <= along
                : world.fox.x/world.aspect+.85/world.steps >= along)
            readonly property real since: world.windAge
            visible: (world.returning || passed || since > 0) && since < 18
            width: stride*.58
            height: width
            x: world.width*along-width/2
            y: world.height*depth+side*stride*.247-height/2
            rotation: (world.path.mirrored !== (world.returning && (passed || since > 0)) ? 180 : 0)
                + Math.atan2(Route.snowY(world.path,along+.01,world.floorY)
                - Route.snowY(world.path,along-.01,world.floorY),.02*world.aspect)*180/Math.PI
            opacity: (.71+.14*Math.sin(index*27)) * (1-Route.ease(1+4*along,14+4*along,since))
            fragmentShader: "../shaders/echo_print.frag.qsb"
            onStatusChanged: if (status === ShaderEffect.Error) world.host.theme.echoWorldFailed = true
        }
    }

    // A delegate can receive its final binding update while its pose is
    // being released. Keep that intermediate frame transparent.
    readonly property var atRest: ({x: 0, y: 0, size: 0, angle: 0, phase: 0, effort: 0,
                                    look: 0, bend: 0, alpha: 0, lift: 0})
    Repeater {
        model: world.companion ? 2 : world.fox || world.paw || world.carp ? 1 : 0
        ShaderEffect {
            id: visitor
            required property int index
            objectName: index === 0 ? "echoVisitor" : "echoCompanion"
            readonly property var body: world.fox || world.paw
                || (index === 1 ? world.companion : world.carp) || world.atRest
            readonly property real unit: body.size*world.height
            width: unit*(world.kind === "paw" ? 1.32 : 1.76)
            height: width
            x: world.height*body.x-width/2
            y: world.height*body.y-height/2
            visible: body.alpha > .001 && x < world.width && x+width > 0 && y < world.height
            opacity: body.alpha
            property var fur: coat
            property vector4d rig: Qt.vector4d(Math.cos(body.angle),Math.sin(body.angle),
                                               world.host.art.lighting,width/Math.max(1,unit))
            property vector4d gait: Qt.vector4d(body.phase,body.effort,body.look,body.bend)
            property vector4d air: Qt.vector4d(world.age,body.lift,body.alpha,world.seconds)
            property vector4d swimmer: Qt.vector4d(body.x,body.y,body.size,world.aspect)
            fragmentShader: "../shaders/echo_life.frag.qsb"
            onStatusChanged: if (status === ShaderEffect.Error) world.host.theme.echoWorldFailed = true
        }
    }
}
