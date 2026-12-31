pragma ComponentBehavior: Bound
import QtQuick
import "EchoBeach.js" as Tide

Item {
    id: beach
    objectName: "echoBeach"
    required property var motion
    required property var theme
    required property real barTop

    // In daily mode the dock covers the foot of the beach. Pan the shore and
    // its visitor together, leaving the disc, lyrics and transient HUD fixed.
    property real shoreLift: Math.max(0, Math.min(Tide.maxShoreLift, .934 - barTop/Math.max(1, height)))
    Behavior on shoreLift {
        NumberAnimation { duration: 390; easing.type: Easing.InOutCubic }
    }

    // Enter on the still frame. Only EchoMotion advances the clock, including
    // during mute. Pausing, seeking or hiding the stage cannot skip a visit.
    readonly property bool ready: sand.status === Image.Ready && shell.status === Image.Ready
    property real enteredAt: -1
    readonly property real seconds: enteredAt < 0 ? 0 : Math.max(0, motion.ambientSeconds - enteredAt)
    onReadyChanged: if (ready) enteredAt = motion.ambientSeconds

    property real visitStart: 0
    property real nextVisit: 0
    property var trip: Tide.arrive(null)
    property var forecast: null
    readonly property int routeKind: trip.kind
    readonly property real contactAge: trip.touch
    readonly property real visitEnd: visitStart + trip.duration
    readonly property real age: seconds - visitStart
    readonly property bool visiting: ready && age < trip.duration
    onSecondsChanged: {
        if (!ready || age < trip.duration) return
        if (nextVisit <= visitStart) {
            if (!forecast) forecast = Tide.forecast(visitEnd, trip.kind)
            nextVisit = Tide.scan(forecast)
        } else if (seconds >= nextVisit) {
            trip = Tide.arrive(forecast)
            visitStart = nextVisit
            forecast = null
        }
    }

    // Send a rolling window of footfalls, not an entire path each frame.
    // Only the fractional position and speed change between strides.
    readonly property real stride: visiting ? Tide.distance(trip, age) : 0
    readonly property int pivot: Math.floor(stride)
    readonly property real speed: visiting
        ? (Tide.distance(trip, age+.012)-Tide.distance(trip, age-.012))/.024 : 0
    function pose(delta: int): vector4d {
        const p = trip.points[Math.max(0, Math.min(trip.points.length-1, pivot+delta))]
        return Qt.vector4d(p[0], p[1], p[2], p[3])
    }

    Image {
        id: sand
        visible: false
        source: "echo/beach_sand.png"
        asynchronous: true
        cache: false
        onStatusChanged: if (status === Image.Error) beach.theme.echoBeachFailed = true
    }
    Image {
        id: shell
        visible: false
        source: "echo/beach_crab.png"
        mipmap: true
        smooth: true
        asynchronous: true
        cache: false
        onStatusChanged: if (status === Image.Error) beach.theme.echoBeachFailed = true
    }
    ShaderEffect {
        objectName: "echoAtmosphere"
        visible: beach.ready
        anchors.fill: parent
        property var painting: sand
        property vector4d scene: Qt.vector4d(width, height, beach.seconds, beach.shoreLift)
        fragmentShader: "../shaders/echo_beach.frag.qsb"
        onStatusChanged: if (status === ShaderEffect.Error) beach.theme.echoBeachFailed = true
    }
    ShaderEffect {
        objectName: "echoCrabShader"
        // The upper boundary follows the shore. The lower boundary is the
        // physical window edge, including the sand visible through the dock.
        anchors.bottom: parent.bottom
        width: parent.width
        property real shoreLift: beach.shoreLift
        height: parent.height * (.41 + shoreLift)
        visible: beach.visiting
        property var shellTex: shell
        property vector4d visit: Qt.vector4d(width, beach.height,
            visible ? beach.age : 0, Screen.devicePixelRatio)
        property real passStart: beach.visitStart
        property vector4d gait: Qt.vector4d(beach.pivot, beach.stride-beach.pivot, beach.speed, beach.trip.duration)
        property vector4d cues: Qt.vector4d(beach.trip.touch, beach.trip.glance, beach.trip.inspect, beach.trip.tide ? 1 : 0)
        property vector4d past6: beach.pose(-6)
        property vector4d past5: beach.pose(-5)
        property vector4d past4: beach.pose(-4)
        property vector4d past3: beach.pose(-3)
        property vector4d past2: beach.pose(-2)
        property vector4d past1: beach.pose(-1)
        property vector4d here: beach.pose(0)
        property vector4d next1: beach.pose(1)
        property vector4d next2: beach.pose(2)
        property vector4d next3: beach.pose(3)
        fragmentShader: "../shaders/echo_crab.frag.qsb"
        onStatusChanged: if (status === ShaderEffect.Error) beach.theme.echoBeachFailed = true
    }
}
