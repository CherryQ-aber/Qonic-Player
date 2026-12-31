import QtQuick
import QtQuick.Shapes

// Static identifiers, independent of the live spectrum and beat clock.
Item {
    id: emblem
    required property string preset
    required property color ink
    implicitWidth: 40
    implicitHeight: 40
    Rectangle {
        visible: emblem.preset !== "nexus" && emblem.preset !== "aether"
                 && emblem.preset !== "echo" && emblem.preset !== "rave"
        anchors.centerIn: parent
        width: emblem.preset === "osu" ? 29 : 23
        height: width
        radius: width / 2
        color: Qt.rgba(emblem.ink.r,emblem.ink.g,emblem.ink.b,0.16)
        border.color: emblem.ink
        border.width: emblem.preset === "osu" ? 3 : 1
    }
    Shape {
        anchors.centerIn: parent
        width: 40
        height: 40
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            strokeColor: emblem.ink
            fillColor: "transparent"
            strokeWidth: 1.65
            capStyle: ShapePath.RoundCap
            PathSvg {
                path: emblem.preset === "pulse"
                    ? "M1 20H12L16 14L21 27L25 17L28 20H39M4 13Q8 4 18 3M36 27Q32 36 22 37"
                    : emblem.preset === "flow"
                    ? "M1 18C14 2 24 34 39 17M1 24C14 8 24 40 39 23M10 6Q23 -2 34 10"
                    : emblem.preset === "osu"
                    ? "M12 16L18 23L22 13L27 21L30 17M4 9L7 6M33 34L36 31"
                    : emblem.preset === "rave"
                    ? "M17 6A14 14 0 1 1 16.99 6M17 6C6 9 6 31 17 34C28 31 28 9 17 6M17 6V34"
                      + "M3 20H31M5 13Q17 16 29 13M5 27Q17 24 29 27M32 2Q32 8 38 8Q32 8 32 14Q32 8 26 8Q32 8 32 2"
                    : emblem.preset === "echo"
                    ? "M4 4H22A18 18 0 0 1 4 22ZM13 4A9 9 0 0 1 4 13M28 4A24 24 0 0 1 4 28M35 4A31 31 0 0 1 4 35"
                    : emblem.preset === "aether"
                    ? "M20 3A17 17 0 1 1 19.99 3Z"
                      + "M19 3C4 9 32 29 17 36M24 4C14 11 42 28 21 37"
                      + "M5 13C-2 22 30 34 36 24M4 19C11 12 31 27 36 19"
                    : "M20 3C42 3 43 37 20 37C-3 37 -2 3 20 3Z"
                      + "M6 27C9 45 46 23 32 10C18 -3 1 10 6 27Z"
                      + "M8 8C17 2 38 28 31 32C22 38 1 14 8 8Z"
            }
        }
    }
}
