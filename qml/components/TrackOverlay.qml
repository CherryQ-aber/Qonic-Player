import QtQuick

Item {
    id: banner
    objectName: "trackOverlay"
    required property var player
    required property var library
    required property bool reduced
    required property bool showing
    required property int extent
    height: extent
    clip: true
    enabled: false
    opacity: showing ? 1 : 0
    Behavior on opacity { NumberAnimation { duration: banner.reduced ? 110 : 280 } }
    Rectangle { width: Math.round(banner.extent/25); height: parent.height; color: "white" }
    Item {
        width: parent.width
        height: parent.height
        x: banner.showing || banner.reduced ? 0 : -width
        Behavior on x { NumberAnimation { duration: 330; easing.type: Easing.OutCubic } }
        StageCover {
            x: Math.round(banner.extent*.21)
            width: banner.extent
            player: banner.player
            library: banner.library
        }
        Column {
            x: Math.round(banner.extent*1.42)
            width: parent.width-x
            anchors.verticalCenter: parent.verticalCenter
            spacing: Math.round(banner.extent*.05)
            Repeater {
                model: 2
                Text {
                    required property int index
                    width: parent.width
                    textFormat: Text.PlainText
                    text: index ? banner.player.artist : banner.player.trackTitle
                    elide: Text.ElideRight
                    font.pixelSize: index ? Math.max(12, Math.round(banner.extent*.21))
                                          : Math.max(16, Math.round(banner.extent*.316))
                    font.weight: index ? Font.Normal : Font.DemiBold
                    color: index ? "#e4e9f5" : "white"
                    style: Text.Raised
                    styleColor: "#99000000"
                }
            }
        }
    }
}
