pragma ComponentBehavior: Bound
import QtQuick

Item {
    id: core
    objectName: "raveCore"
    required property var theme
    required property var home
    required property var player
    required property var settings
    required property var rhythm
    required property point origin
    required property bool reduced
    readonly property var options: settings.rave
    readonly property bool club: options.raveScene === "club"
    readonly property bool gpu: theme.raveAvailable
    readonly property url paintingUrl: Qt.resolvedUrl(club ? "rave/club.png" : "rave/festival.png")
    readonly property bool splitStill: !gpu && club && width < height * (1672 / 941) * .68
    readonly property int paintingStatus: gpu ? art.status
        : splitStill && flat.status === Image.Ready ? rightStill.status : flat.status
    readonly property bool backgroundReady: (paintingStatus === Image.Ready || paintingStatus === Image.Error)
        && (gpu || still.status === Image.Ready || still.status === Image.Error)
    readonly property real framing: home.raveFraming
    readonly property real centerX: origin.x + home.stageBoundary*.5
    readonly property real centerY: (origin.y + home.stageCenterY)*(1-framing) - topLift*framing
    readonly property real sizeLimit: Math.max(1,home.stageBoundary*.36)
    readonly property real fullRadius: Math.min(sizeLimit, height*(club ? .213 : .238)*options.raveSize/100)
    readonly property real topRadius: Math.min(sizeLimit, height*(club ? .284 : .327)*options.raveSize/100)
    readonly property real radius: fullRadius + (topRadius-fullRadius)*framing
    // Reserve space for the two-line heading, lyrics and return button. The
    // top arc stays stable when lyrics arrive, a beat lands or chrome fades.
    readonly property real arcBottom: Math.max(0, topRadius-origin.y+height*.018)
    readonly property real topLift: Math.min(topRadius*.22,
        Math.max(0, arcBottom + Math.min(490, home.height*.77) - home.height))
    readonly property real lyricTop: Math.max(0, arcBottom - topLift)
    readonly property real light: options.raveLights / 100
    clip: true
    Accessible.role: Accessible.Graphic
    Accessible.name: "Rave · " + (club ? "Club" : "Festival") + (player.hasTrack ? " · " + player.trackTitle : "")

    RaveMotion { id: motion; host: core }
    Rectangle { anchors.fill: parent; color: "#06091b" }
    Image {
        id: art
        objectName: "ravePainting"
        anchors.fill: parent
        asynchronous: true
        retainWhileLoading: true
        visible: false
        source: core.gpu ? core.paintingUrl : ""
    }
    // Match paper() in rave_floor.frag. In a tall Club window each side
    // needs its own stretchable strip of counter between the upper/lower props.
    component StillPainting: BorderImage {
        required property bool rightSide
        asynchronous: true
        retainWhileLoading: true
        source: core.gpu || (rightSide && !core.splitStill) ? "" : core.paintingUrl
        opacity: core.club ? .70 : .76
        x: rightSide ? -core.width*.5 : 0
        height: core.splitStill ? core.height / Math.max(.01,scale) : Math.max(1,sourceSize.height)
        width: core.width / Math.max(.01,scale)
        transformOrigin: Item.TopLeft
        scale: core.splitStill ? core.width / Math.max(1,sourceSize.width*.68)
                               : core.height / Math.max(1,sourceSize.height)
        border.left: Math.round(Math.min(width*.45, sourceSize.width*.305))
        border.right: border.left
        border.top: core.splitStill ? Math.round(sourceSize.height*(rightSide ? .378 : .453)) : 0
        border.bottom: core.splitStill ? Math.round(sourceSize.height*(rightSide ? .513 : .404)) : 0
    }
    Item {
        visible: !core.gpu
        width: core.splitStill ? core.width*.5 : core.width
        height: core.height
        clip: core.splitStill
        StillPainting { id: flat; objectName: "raveStillPainting"; rightSide: false }
    }
    Item {
        visible: core.splitStill
        x: core.width*.5
        width: core.width*.5
        height: core.height
        clip: true
        StillPainting { id: rightStill; rightSide: true }
    }
    Loader {
        id: floorLayer
        anchors.fill: parent
        active: core.gpu && art.status !== Image.Error
        sourceComponent: ShaderEffect {
            objectName: "raveFloor"
            property var painting: art
            property vector4d frame: Qt.vector4d(width, Math.max(1,height), core.centerX, core.centerY)
            property vector4d stage: Qt.vector4d(core.radius, core.club ? 1 : 0, core.framing, motion.azimuth)
            property vector4d lights: Qt.vector4d(motion.seconds, motion.dimmer, core.light,
                                                   motion.fresh ? motion.level : 0)
            property vector4d cue: core.club
                ? Qt.vector4d(motion.flash, motion.stepIndex, Math.min(1,motion.flashAge/motion.cutoff), 0)
                : Qt.vector4d(motion.ambient ? motion.contact : 0, motion.bank,
                              .92*motion.wave, motion.dimmer*Math.pow(1-motion.wave,2))
            property vector4d lead: motion.lamps[motion.pair[0]]
            property vector4d partner: motion.pair.length > 1 ? motion.lamps[motion.pair[1]]
                                                              : Qt.vector4d(-1,0,0,0)
            property real lift: motion.ambient && motion.fresh ? motion.lightLift : 0
            fragmentShader: "../shaders/rave_floor.frag.qsb"
            onStatusChanged: if (status === ShaderEffect.Error) core.theme.raveFailed = true
        }
    }
    Item {
        objectName: "raveGlobe"
        x: core.centerX - width*.5
        y: core.centerY - height*.5
        width: core.radius*2.72
        height: width
        scale: motion.scaleFactor
        Image {
            id: still
            anchors.fill: parent
            asynchronous: true
            visible: !core.gpu
            opacity: core.club ? .82 : 1
            source: core.gpu ? "" : "rave/mirror.png"
        }
        Loader {
            anchors.fill: parent
            active: core.gpu
            sourceComponent: ShaderEffect {
                objectName: "raveMirror"
                property vector4d globe: Qt.vector4d(motion.yaw, core.club ? 1 : 0, motion.contact, core.framing)
                property vector4d lamps: Qt.vector4d(Math.sin(motion.seconds*.75), Math.cos(motion.seconds*.46),
                    Math.sin(motion.seconds*1.4), motion.dimmer*core.light)
                // A shorter glint on the existing flash, including the weaker half-beat reply.
                property real spark: motion.flash*motion.flash*(.72+.48*motion.lightLift)
                fragmentShader: "../shaders/rave_mirror.frag.qsb"
                onStatusChanged: if (status === ShaderEffect.Error) core.theme.raveFailed = true
            }
        }
    }
}
