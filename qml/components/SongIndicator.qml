import QtQuick

// One fixed slot for number, pending selection, actual output and pause.
Text {
    id: mark
    required property var theme
    property var player: typeof playerViewModel !== "undefined" ? playerViewModel : null
    property var catalog: typeof externalCatalog !== "undefined" ? externalCatalog : null
    property string key: ""
    property string number: ""
    property bool inViewport: true
    property bool showGlyphs: true
    property bool current: !!key && !!player && player.currentTrackId === key
    readonly property var status: catalog && catalog.activity || ({})
    readonly property string transport: player && player.playbackState || ""
    readonly property bool pending: !!key && (status.waiting === key || status.starting === key
        || (current && ["正在加载", "正在缓冲"].includes(transport)))
    readonly property bool sounding: current && !pending && transport === "正在播放"
    readonly property bool paused: current && !pending && transport === "已暂停"
    readonly property bool accented: sounding || paused
    readonly property string outcome: key && !pending && !accented && status.outcomes && status.outcomes[key] || ""
    readonly property bool animate: visible && inViewport && !theme.reduced
    text: pending || accented ? "" : number
    color: theme.mutedText
    textFormat: Text.PlainText
    font.pixelSize: theme.typeMetadata
    horizontalAlignment: Text.AlignHCenter
    verticalAlignment: Text.AlignVCenter
    Accessible.name: pending ? "正在缓冲" : sounding ? "正在播放" : paused ? "已暂停" : number

    Loader {
        anchors.centerIn: parent
        active: mark.pending || mark.accented
        visible: mark.showGlyphs
        sourceComponent: mark.pending ? spinner : mark.paused ? pause : bars
    }
    Component {
        id: pause
        Glyph { width: 16; height: 16; kind: "pause"; ink: mark.theme.accent }
    }
    Component {
        id: bars
        Item {
            width: 15
            height: 16
            Repeater {
                model: 3
                Rectangle {
                    required property int index
                    width: 3
                    x: index * 6
                    height: 7 + [3, 8, 0][index]
                    anchors.bottom: parent.bottom
                    radius: 1.5
                    color: mark.theme.accent
                    SequentialAnimation on height {
                        running: mark.animate
                        loops: Animation.Infinite
                        NumberAnimation { to: 4; duration: 210 + index * 71; easing.type: Easing.InOutSine }
                        NumberAnimation { to: 15; duration: 275 + index * 43; easing.type: Easing.InOutSine }
                    }
                }
            }
        }
    }
    Component {
        id: spinner
        Item {
            width: 16
            height: 16
            Repeater {
                model: 8
                Rectangle {
                    required property int index
                    x: 6.5 + 6.5 * Math.cos(index * Math.PI / 4)
                    y: 6.5 + 6.5 * Math.sin(index * Math.PI / 4)
                    width: 3
                    height: 3
                    radius: 1.5
                    color: mark.theme.accent
                    opacity: (index + 1) / 8
                }
            }
            RotationAnimator on rotation {
                running: mark.animate
                from: 0
                to: 360
                duration: 1600
                loops: Animation.Infinite
            }
        }
    }
}
