pragma ComponentBehavior: Bound
import QtQuick
import "EchoFolio.js" as Folio

Item {
    id: room
    objectName: "echoStudy"
    required property var host
    required property var motion
    property Item flightLayer: room
    readonly property bool ready: desk.status === Image.Ready && stock.status === Image.Ready
                                  && insect.status === Image.Ready
                                  && host.engravings.status === Image.Ready
    property real enteredAt: -1
    onReadyChanged: if (ready) enteredAt = motion.ambientSeconds
    readonly property real seconds: enteredAt < 0 ? 0 : Math.max(0, motion.ambientSeconds-enteredAt)
    readonly property real aspect: Math.max(1,width)/Math.max(1,height)
    property real reading: host.settings.echoLyricsVisible ? 1 : 0
    Behavior on reading { NumberAnimation { duration: 1210; easing.type: Easing.InOutSine } }
    property real floorY: Math.min(1,Math.max(.78,host.barTop/Math.max(1,height)))
    Behavior on floorY { NumberAnimation { duration: 440; easing.type: Easing.InOutCubic } }

    property var visit: Folio.visit(null,0)
    onSecondsChanged: if (seconds >= visit.end) visit = Folio.visit(visit,seconds)
    readonly property var book: Folio.spread(visit,seconds)
    readonly property bool turning: book.turn > 0 && book.turn < 1
    readonly property var butterfly: Folio.pose(visit,seconds,aspect,floorY,reading)
    readonly property real breeze: .54*Math.sin(.69*seconds)+.31*Math.sin(1.28*seconds)+.15*Math.sin(2.35*seconds)
    readonly property vector4d light: Qt.vector4d(seconds,breeze,1,0)
    readonly property vector4d view: Qt.vector4d(width,height,seconds,reading)

    component Material: Image {
        visible: false
        asynchronous: true
        cache: false
        onStatusChanged: if (status === Image.Error) room.host.theme.echoStudyFailed = true
    }
    Material { id: desk; source: "echo/study_desk.png" }
    // Only the linen, fibre and bookmark strip is needed by the book meshes.
    Material { id: stock; source: "echo/study_stock.png"; sourceClipRect: Qt.rect(300,580,1372,361) }
    Material { id: insect; source: "echo/study_butterfly.png"; mipmap: true; sourceSize.width: 768 }

    component Layer: ShaderEffect {
        anchors.fill: parent
        visible: room.ready
        property vector4d scene: room.view
        onStatusChanged: if (status === ShaderEffect.Error) room.host.theme.echoStudyFailed = true
    }
    Layer {
        objectName: "echoAtmosphere"
        property var painting: desk
        fragmentShader: "../shaders/echo_study.frag.qsb"
    }

    // Draw the curled reverse last so the turned corner covers its recto.
    // The two sides and their cast shadow share one physical sheet.
    Repeater {
        model: 6
        Layer {
            id: surface
            required property int index
            objectName: ["echoBinding","echoVerso","echoRecto","echoPageShadow",
                         "echoTurningPage","echoPageBack"][index]
            visible: room.ready && (index<3 || room.turning)
            mesh: GridMesh { resolution: surface.index===0 ? Qt.size(1,1) : Qt.size(96,48) }
            cullMode: index===4 ? ShaderEffect.BackFaceCulling
                      : index===5 ? ShaderEffect.FrontFaceCulling : ShaderEffect.NoCulling
            property var painting: stock
            property var plates: room.host.engravings
            property vector4d leaf: Qt.vector4d(room.book.index,room.book.turn,index-1,room.breeze)
            vertexShader: "../shaders/echo_page.vert.qsb"
            fragmentShader: "../shaders/echo_page.frag.qsb"
        }
    }
    // Fly over the record, still below the lyrics and transport. The
    // embedded scene can also render alone when capturing its still.
    Repeater {
        parent: room.flightLayer
        model: 2
        Layer {
            required property int index
            objectName: index ? "echoButterfly" : "echoButterflyShadow"
            z: index+1
            visible: room.ready && !room.butterfly.hidden
            mesh: GridMesh { resolution: Qt.size(80,52) }
            property var specimen: insect
            property vector4d pose: Qt.vector4d(room.butterfly.x,room.butterfly.y,
                                               room.butterfly.z,room.butterfly.yaw)
            property vector4d wings: Qt.vector4d(room.butterfly.fold,room.butterfly.lag,
                                                 room.butterfly.pitch,room.butterfly.span)
            property real bank: room.butterfly.bank
            property real shadowPass: index === 0 ? 1 : 0
            vertexShader: "../shaders/echo_butterfly.vert.qsb"
            fragmentShader: "../shaders/echo_butterfly.frag.qsb"
        }
    }
}
