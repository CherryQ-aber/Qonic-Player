pragma ComponentBehavior: Bound
import QtQuick

Item {
    id: disc
    objectName: "echoDisc"
    required property var host
    required property real angle
    required property vector4d daylight
    readonly property var sleeve: host.home.beatSource.artworkTexture
    readonly property real radians: angle * Math.PI/180
    // sourceSize is a square decode request. The actual texture (especially
    // an online session image) can be wide or tall.
    readonly property real aspect: Math.max(1, sleeve.implicitWidth) / Math.max(1, sleeve.implicitHeight)

    Loader {
        active: disc.host.gpu
        width: disc.width * 1.13
        height: width
        sourceComponent: ShaderEffect {
            objectName: "echoDiscShader"
            readonly property bool botanical: disc.host.study && !disc.host.hasCover
                                               && disc.host.engravings.status === Image.Ready
            property var cover: botanical ? disc.host.engravings : disc.sleeve
            property vector4d platter: Qt.vector4d(width, disc.width, disc.host.art.lighting,
                                                  disc.host.hasCover ? 1 : botanical ? -1 : 0)
            property vector4d axis: Qt.vector4d(Math.cos(disc.radians), Math.sin(disc.radians),
                                               Math.min(1,1/disc.aspect), Math.min(1,disc.aspect))
            property color vinyl: disc.host.art.vinyl
            property color reflection: disc.host.art.light
            property color edge: disc.host.art.rim
            property color labelInk: disc.host.art.label
            property vector4d daylight: disc.daylight
            fragmentShader: "../shaders/echo_disc.frag.qsb"
            onStatusChanged: if (status === ShaderEffect.Error) disc.host.theme.echoFailed = true
        }
    }
    Loader {
        active: !disc.host.gpu
        x: -disc.width
        y: x
        width: disc.width * 2
        height: width
        sourceComponent: Rectangle {
            radius: width/2
            color: disc.host.art.vinyl
            border.color: disc.host.art.rim
            border.width: 2
            CoverTile {
                anchors.centerIn: parent
                width: parent.width * .303
                height: width
                radius: width/2
                rotation: disc.angle
                color: disc.host.art.label
                theme: disc.host.theme
                source: disc.host.hasCover ? disc.sleeve.source : ""
                decodeSize: disc.host.theme.musicCoreMaxDiameter
                showPlaceholder: false
            }
            // The software backend cannot apply CoverTile's opacity mask.
            // An annulus hides its square corners without another texture.
            Rectangle {
                visible: GraphicsInfo.api === GraphicsInfo.Software
                anchors.centerIn: parent
                width: parent.width * .435
                height: width
                radius: width/2
                color: "transparent"
                border.color: disc.host.art.vinyl
                border.width: Math.ceil(parent.width * .066)
            }
            Repeater {
                model: 10
                Rectangle {
                    required property int index
                    anchors.centerIn: parent
                    width: parent.width*(.36+.062*index)
                    height: width
                    radius: width/2
                    color: "transparent"
                    border.color: disc.host.art.light
                    opacity: .12
                }
            }
            // The software path keeps a few tonal marks on the rotating vinyl.
            Item {
                anchors.fill: parent
                rotation: disc.angle
                Repeater {
                    model: 16
                    Rectangle {
                        required property int index
                        readonly property real azimuth: index*22.5 + 6*Math.sin(index*1.7)
                        readonly property real orbit: disc.width*(index % 2 ? .74 : .956)
                        x: disc.width + orbit*Math.cos(azimuth*Math.PI/180) - width/2
                        y: disc.width + orbit*Math.sin(azimuth*Math.PI/180) - height/2
                        rotation: azimuth + 90
                        width: disc.width*(.035+.045*(index%3))
                        height: Math.max(1.5, disc.width*.003)
                        radius: height/2
                        color: disc.host.art.rim
                        opacity: .38
                    }
                }
            }
            Rectangle {
                anchors.centerIn: parent
                width: parent.width*.024
                height: width
                radius: width/2
                color: disc.host.art.vinyl
                border.color: disc.host.art.rim
                border.width: 3
            }
        }
    }
}
