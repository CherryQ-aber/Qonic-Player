pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Shapes

Item {
    id: grove
    objectName: "echoBamboo"
    required property real seconds
    readonly property real unit: Math.min(height / 900, width / 1250)

    // Two blades sweep in from the high branch and one drifts out from
    // behind the record. They cross the page beneath the lyric glyphs.
    Repeater {
        model: [
            { start: .94, drift: .16, bow: .060, period: 11.8, offset: .12, size: .60 },
            { start: .85, drift: .38, bow: -.060, period: 16.1, offset: .40, size: .46 },
            { start: .97, drift: .10, bow: .021, period: 14.3, offset: .56, size: .50 },
            { start: .89, drift: .37, bow: -.090, period: 10.7, offset: .78, size: .54 },
            { start: .96, drift: .17, bow: .033, period: 18.5, offset: .92, size: .34 },
            { start: .43, drift: .17, bow: .064, period: 14.8, offset: .32, size: .51 },
            { start: .51, drift: -.19, bow: .055, period: 12.9, offset: .62, size: .40 },
            { start: .36, drift: .18, bow: .047, period: 10.4, offset: .86, size: .62 }
        ]
        delegate: Item {
            id: leaf
            required property int index
            required property var modelData
            objectName: "echoLeaf-" + index
            readonly property real cycles: grove.seconds/modelData.period + modelData.offset
            readonly property real age: cycles % 1
            readonly property real sway: cycles*16 + index*2.4
            readonly property real startY: index < 5 ? .078 + (1-modelData.start)*.46 : -.06
            readonly property real fall: startY+(1.09-startY)*age + .011*Math.sin(2*sway)
            readonly property real wind: Math.sin(Math.PI*age)*modelData.bow
                + .025*Math.sin(sway) + .016*Math.sin(.69*grove.seconds+index)
            readonly property real across: modelData.start - modelData.drift*age + wind
            readonly property real reach: grove.unit*modelData.size
            // Keep the slender brush stroke visible even at the narrowest tilt.
            readonly property real tilt: .80 - .40*Math.cos(1.36*sway+2*index)
            x: grove.width*across
            y: grove.height*fall
            opacity: Math.min(1,age*14) * (.14+.80*modelData.size)
            rotation: -24+index%3*25 + 32*Math.cos(sway+.28) + 13*Math.sin(sway*.61)
            Shape {
                anchors.centerIn: parent
                width: 100
                height: 26
                preferredRendererType: Shape.CurveRenderer
                transform: Scale {
                    origin.x: 50
                    origin.y: 13
                    xScale: leaf.reach * (leaf.index%2 ? 1 : -1)
                    yScale: leaf.reach * leaf.tilt * (leaf.index%3 ? 1 : -1)
                }
                ShapePath {
                    strokeWidth: -1
                    fillGradient: LinearGradient {
                        x1: 10; y1: 22; x2: 85; y2: 2
                        GradientStop { position: 0; color: "#153c34" }
                        GradientStop { position: .48; color: "#31594b" }
                        GradientStop { position: 1; color: "#90a093" }
                    }
                    PathSvg { path: "M1 24 Q5 21 11 18 C26 6 53 0 99 5 C69 7 47 23 11 20 L1 25 Z" }
                }
                ShapePath {
                    strokeWidth: -1
                    fillColor: "#4ae4ebce"
                    PathSvg { path: "M9 20 Q35 8 84 5 Q40 10 9 20 Z" }
                }
            }
        }
    }
}
