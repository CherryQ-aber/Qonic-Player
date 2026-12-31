pragma ComponentBehavior: Bound
import QtQuick
import "EchoStyle.js" as EchoStyle

Item {
    id: core
    objectName: "echoCore"
    required property var theme
    required property var home
    required property var player
    required property var settings
    required property var rhythm
    required property bool reduced
    required property real barTop
    readonly property var options: settings.echo
    readonly property var art: EchoStyle.get(options.echoStyle)
    readonly property bool gpu: theme.echoAvailable
    readonly property bool beach: options.echoStyle === "beach"
    readonly property bool world: EchoStyle.isWorld(options.echoStyle)
    readonly property bool deep: options.echoStyle === "deep"
    readonly property EchoDeep ocean: deepLayer.item as EchoDeep
    readonly property bool study: options.echoStyle === "study"
    readonly property EchoStudy libraryScene: studyLayer.item as EchoStudy
    readonly property alias engravings: plates
    readonly property alias lotusMask: pads
    readonly property EchoWorld landscape: worldLayer.item as EchoWorld
    readonly property EchoBeach coast: beachLayer.item as EchoBeach
    readonly property bool backgroundReady: studyLayer.active ? !!libraryScene && libraryScene.ready
        : deepLayer.active ? !!ocean && ocean.ready : beachLayer.active
        ? !!coast && coast.ready : worldLayer.active ? !!landscape && landscape.ready
        : backing.status === Image.Ready || backing.status === Image.Error
    readonly property real beachSeconds: beach ? (coast ? coast.seconds : 0) : -1
    readonly property real shoreLift: coast && coast.ready ? coast.shoreLift : 0
    readonly property real availableWidth: Math.max(1, width - (home.width - home.stageBoundary))
    // This budget is independent of the lyric switch and the beat envelope.
    readonly property real radius: Math.min(height*.82, availableWidth*.462) * options.echoSize/100
    readonly property real edge: radius * drive.discScale
    readonly property bool hasCover: settings.showCoreArtwork && player.hasTrack
        && home.libraryViewModel.coverOwner === player.currentTrackId
        && home.beatSource.artworkTexture.status === Image.Ready
    clip: true
    Accessible.role: Accessible.Graphic
    Accessible.name: "唱片世界 · " + art.title + (player.hasTrack ? " · " + player.trackTitle : "")

    Rectangle { anchors.fill: parent; color: core.art.paper }
    Image {
        id: backing
        objectName: "echoEnvironment"
        anchors.fill: parent
        visible: (!atmosphere.active || status === Image.Loading) && !(core.coast && core.coast.ready)
                 && !(core.landscape && core.landscape.ready) && !(core.ocean && core.ocean.ready)
                 && !(core.libraryScene && core.libraryScene.ready)
        asynchronous: true
        retainWhileLoading: true
        cache: true
        // Keep both painted margins in view, including on a narrow stage.
        fillMode: Image.Stretch
        // Decode live textures first and retain the last painting during the handoff.
        Binding on source {
            delayed: true
            when: !drive.atmosphere || (!core.beach && !core.deep && !core.study)
                  || (!!core.coast && core.coast.ready) || (!!core.ocean && core.ocean.ready)
                  || (!!core.libraryScene && core.libraryScene.ready)
            value: Qt.resolvedUrl("echo/" + core.art.backing)
            restoreMode: Binding.RestoreNone
        }
    }
    // One small, stationary matte serves the pond reflection and the
    // optional record waves. The painting and matte stretch together.
    Image {
        id: pads
        objectName: "echoLeafMask"
        visible: false
        mipmap: core.gpu
        source: core.options.echoStyle === "lotus" ? "echo/lotus-mask.svg" : ""
        readonly property vector2d uvScale: Qt.vector2d(1672/552, 941/432)
    }
    Loader {
        id: atmosphere
        active: drive.atmosphere && !core.beach && !core.world && !core.deep && !core.study
        anchors.fill: parent
        sourceComponent: ShaderEffect {
            objectName: "echoAtmosphere"
            visible: backing.status === Image.Ready
            property var painting: backing
            property vector4d scene: Qt.vector4d(width, height, drive.ambientSeconds, core.art.lighting)
            fragmentShader: "../shaders/echo_environment.frag.qsb"
            onStatusChanged: if (status === ShaderEffect.Error) core.theme.echoFailed = true
        }
    }
    Loader {
        anchors.fill: parent
        active: atmosphere.active && core.options.echoStyle === "ink" && backing.status === Image.Ready
        sourceComponent: EchoBamboo {
            seconds: drive.ambientSeconds
        }
    }
    Loader {
        id: beachLayer
        anchors.fill: parent
        active: drive.atmosphere && core.beach
        sourceComponent: EchoBeach {
            barTop: core.barTop
            motion: drive
            theme: core.theme
        }
    }
    Loader {
        id: worldLayer
        anchors.fill: parent
        active: core.world && drive.atmosphere && backing.status === Image.Ready
        sourceComponent: EchoWorld {
            host: core
            motion: drive
            background: backing
        }
    }
    Loader {
        id: deepLayer
        anchors.fill: parent
        active: core.deep && drive.atmosphere
        sourceComponent: EchoDeep {
            host: core
            motion: drive
        }
    }
    // The book and the unprinted record label share one botanical atlas.
    Image {
        id: plates
        visible: false
        cache: false
        mipmap: true
        asynchronous: true
        source: core.study && core.gpu && (drive.atmosphere || !core.hasCover) ? "echo/study_plates.png" : ""
        onStatusChanged: if (status === Image.Error) core.theme.echoStudyFailed = true
    }
    Loader {
        id: studyLayer
        anchors.fill: parent
        active: core.study && drive.atmosphere
        sourceComponent: EchoStudy {
            flightLayer: core
            host: core
            motion: drive
        }
    }
    // The sunlit surface is directly behind the translucent navigation bar.
    // Fade the shade out with the bar, including on the static fallback.
    Rectangle {
        visible: core.deep && opacity > 0
        anchors.top: parent.top
        width: parent.width
        height: 104
        opacity: core.deep && core.barTop < core.height-1 ? 1 : 0
        gradient: Gradient {
            GradientStop { position: 0; color: "#ac001326" }
            GradientStop { position: .36; color: "#8a001527" }
            GradientStop { position: 1; color: "#00001527" }
        }
        Behavior on opacity { enabled: !core.reduced; NumberAnimation { duration: 310 } }
    }
    Rectangle { anchors.fill: parent; color: core.art.tint }

    EchoMotion { id: drive; host: core }
    EchoRipples {
        anchors.fill: parent
        host: core
        motion: drive
    }
    // Software draws the waves with native circles. Cover only the
    // foliage at source resolution, without repainting on every beat.
    Loader {
        active: !core.gpu && core.options.echoRipples
                && pads.status === Image.Ready && backing.status === Image.Ready
        anchors.top: parent.top
        anchors.right: parent.right
        width: 552
        height: 432
        transform: Scale {
            origin.x: 552
            xScale: core.width/1672
            yScale: core.height/941
        }
        sourceComponent: Canvas {
            antialiasing: true
            smooth: true
            onPaint: {
                const ctx = getContext("2d")
                ctx.clearRect(0,0,width,height)
                ctx.drawImage(backing,1120,0,552,432,0,0,width,height)
                ctx.globalCompositeOperation = "destination-in"
                ctx.drawImage(pads,0,0,width,height)
                ctx.globalCompositeOperation = "source-over"
            }
        }
    }
    Item {
        id: pressing
        objectName: "echoPressing"
        x: 0
        y: 0
        width: core.radius
        height: width
        transformOrigin: Item.TopLeft
        scale: drive.discScale

        EchoDisc {
            anchors.fill: parent
            host: core
            angle: drive.angle
            daylight: core.libraryScene && core.libraryScene.ready ? core.libraryScene.light
                      : core.ocean && core.ocean.ready ? core.ocean.light
                      : core.landscape && core.landscape.ready ? core.landscape.light : Qt.vector4d(0, 0, 1, 0)
        }
        EchoSpectrum {
            host: core
            motion: drive
        }
    }
}
