pragma ComponentBehavior: Bound
import QtQuick

Item {
    id: record
    objectName: "awakeningRecord"
    required property bool accelerated
    required property real age
    required property real release
    required property real readiness
    signal renderFailed()
    readonly property real unit: Math.min(width,height)
    readonly property real arrival: ease(.12,.64,age)
    function ease(a, b, x) {
        const u = Math.min(1, Math.max(0, (x-a)/(b-a)))
        return u*u*(3-2*u)
    }

    Loader {
        active: record.accelerated
        anchors.fill: parent
        sourceComponent: ShaderEffect {
            objectName: "awakeningRecordShader"
            property vector4d scene: Qt.vector4d(width, height, record.age, record.release)
            property vector2d arcState: Qt.vector2d(record.readiness, 1/Math.max(1,record.unit*Screen.devicePixelRatio))
            fragmentShader: "../shaders/awakening_record.frag.qsb"
            onStatusChanged: if (status === ShaderEffect.Error) record.renderFailed()
        }
    }
    // Draw the static grooves once on software renderers. Only the foreground
    // progress arc needs to repaint as resources arrive.
    Loader {
        active: !record.accelerated
        anchors.fill: parent
        sourceComponent: Rectangle {
            objectName: "awakeningRecordFallback"
            color: "#030912"
            opacity: 1-record.ease(.03,.85,record.release)
            Item {
                anchors.centerIn: parent
                width: 720
                height: width
                scale: record.unit/720*(1+.65*record.release)
                Canvas {
                    anchors.fill: parent
                    onPaint: {
                        const ctx = getContext("2d")
                        ctx.reset()
                        const shade = ctx.createRadialGradient(360,360,0,360,360,360)
                        shade.addColorStop(0,"#0a2430")
                        shade.addColorStop(.38,"#081423")
                        shade.addColorStop(.50,"#103e4c")
                        shade.addColorStop(.74,"#091627")
                        shade.addColorStop(1,"#030912")
                        ctx.fillStyle = shade
                        ctx.fillRect(0,0,720,720)
                        for (let i=0; i<44; ++i) {
                            ctx.beginPath()
                            ctx.arc(360,360,167+i*4,0,2*Math.PI)
                            ctx.strokeStyle = Qt.rgba(.40,.82,.96,.16*(1-i/44))
                            ctx.stroke()
                        }
                    }
                }
                Canvas {
                    anchors.centerIn: parent
                    width: 360
                    height: 360
                    readonly property real fraction: Math.round(record.readiness*60)/60
                    onFractionChanged: requestPaint()
                    onPaint: {
                        const ctx = getContext("2d")
                        ctx.reset()
                        ctx.clearRect(0,0,width,height)
                        ctx.beginPath()
                        ctx.arc(180,180,176,-Math.PI/2,(2*fraction-.5)*Math.PI)
                        ctx.lineWidth = 1.5
                        ctx.strokeStyle = "#75edde"
                        ctx.stroke()
                    }
                }
            }
        }
    }
    Item {
        objectName: "awakeningRecordBrand"
        width: record.unit*.32
        height: record.unit*.205
        anchors.centerIn: parent
        opacity: record.arrival*(1-record.ease(.01,.42,record.release))
        scale: .9+.1*record.ease(0,.71,record.age)+.12*record.release
        Image {
            objectName: "awakeningRecordLogo"
            width: record.unit*.128
            height: width
            anchors.horizontalCenter: parent.horizontalCenter
            source: "awakening-mark.svg"
            sourceSize: Qt.size(Math.ceil(width*2),Math.ceil(height*2))
            smooth: true
        }
        Text {
            objectName: "awakeningRecordName"
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            text: "Qonic"
            color: "#e8fcfb"
            font.family: "Segoe UI"
            font.weight: Font.DemiBold
            font.pixelSize: Math.round(record.unit*.049)
            font.letterSpacing: .000735*record.unit
        }
    }
}
