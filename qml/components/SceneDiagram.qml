import QtQuick

// One schematic at two sizes, so the small control matches the stage preview.
Item {
    id: diagram
    required property string mode
    required property color ink
    property bool framed: true
    Accessible.ignored: true
    Item {
        width: 72
        height: 40
        anchors.centerIn: parent
        scale: Math.min(diagram.width / width, diagram.height / height)
        Rectangle {
            anchors.fill: parent
            anchors.margins: 1
            visible: diagram.framed
            radius: 6
            border.width: 1.6
            border.color: diagram.ink
            opacity: .43
            color: "transparent"
        }
        Repeater {
            model: ["center", "panorama"].includes(diagram.mode) ? 3 : 0
            Rectangle {
                required property int index
                width: [24, 16, 5][index]
                height: width
                x: (diagram.mode === "panorama" ? 19 : 36) - width / 2
                y: 20 - height / 2
                radius: width / 2
                opacity: index === 1 ? .48 : 1
                color: index === 2 ? diagram.ink : "transparent"
                border.color: diagram.ink
                border.width: index === 2 ? 0 : 2
            }
        }
        // Simple strokes keep the tiny diagrams visible after their tint changes.
        Rectangle {
            visible: diagram.mode === "environment"
            x: 38
            y: 7
            width: 6
            height: width
            radius: 3
            color: "transparent"
            border.width: 2
            border.color: diagram.ink
        }
        Repeater {
            model: ({
                center: [[17,16,17,24],[12,18,12,22],[55,16,55,24],[60,18,60,22]],
                environment: [[5,28,17,15],[17,15,31,25],[31,25,43,17],[43,17,65,28],[13,31,58,31,.6]],
                lyrics: [[24,8,48,8,.55],[18,14,54,14,.55],[14,20,58,20],[21,26,51,26,.55],[26,32,46,32,.55]],
                panorama: [[39,10,56,10,.55],[39,15,61,15,.55],[39,20,65,20],[39,25,58,25,.55],[39,30,52,30,.55]],
                minimal: [[18,17,54,17],[26,24,46,24,.6]],
                spectrum: [27,24,19,13,21,25,18,8,15,20,26,28].map((top,i) => [9 + 5*i,top,9 + 5*i,30])
            })[diagram.mode] || []
            Rectangle {
                required property var modelData
                readonly property real dx: modelData[2] - modelData[0]
                readonly property real dy: modelData[3] - modelData[1]
                x: (modelData[0] + modelData[2] - width) / 2
                y: (modelData[1] + modelData[3] - height) / 2
                width: Math.sqrt(dx * dx + dy * dy) + height
                height: diagram.framed ? 2.6 : 2.1
                radius: height / 2
                rotation: Math.atan2(dy, dx) * 180 / Math.PI
                opacity: modelData[4] || 1
                color: diagram.ink
                antialiasing: true
            }
        }
    }
}
