import QtQuick
import Qt5Compat.GraphicalEffects

Rectangle {
    id: tile
    required property var theme
    property url source
    readonly property alias status: cover.status
    property int decodeSize: 110
    property bool current: false
    property bool showPlaceholder: true
    radius: Math.min(11, width * 0.22)
    color: current ? theme.selected : theme.artwork
    Glyph {
        visible: tile.showPlaceholder && cover.status !== Image.Ready
        anchors.centerIn: parent
        width: Math.min(42, parent.width * 0.57)
        height: width
        kind: tile.current ? "visual" : "albums"
        ink: tile.current ? tile.theme.accent : tile.theme.mutedText
    }
    Image {
        id: cover
        objectName: "tileImage"
        anchors.fill: parent
        readonly property var preview: {
            let url = tile.source.toString()
            if (url.startsWith("file:") && typeof localCovers !== "undefined" && localCovers)
                url = localCovers.preview(tile.source, tile.decodeSize) || url
            const nativeFile = !!url && !url.startsWith("image://sessionart/")
                               && !url.startsWith("image://qonicaccount/")
                               && !url.startsWith("image://localcovers/")
            return {url, edge: nativeFile ? tile.decodeSize : -1,
                    asyncRead: nativeFile || url.startsWith("image://localcovers/read/")}
        }
        onPreviewChanged: {
            // A reused row can switch between a file and a private token.
            // Unbind the old URL before changing Qt's cache or decode size.
            const nativeFile = preview.edge >= 0
            if (cache !== nativeFile) source = ""
            cache = nativeFile
            asynchronous = preview.asyncRead
            sourceSize = Qt.size(preview.edge, preview.edge)
            // Only a previously decoded in-memory QImage is read synchronously.
            source = preview.url
        }
        fillMode: Image.PreserveAspectCrop
        clip: GraphicsInfo.api === GraphicsInfo.Software
        visible: status === Image.Ready
        layer.enabled: visible && GraphicsInfo.api !== GraphicsInfo.Software
        layer.effect: OpacityMask {
            maskSource: Rectangle {
                width: tile.width
                height: tile.height
                radius: tile.radius
            }
        }
    }
}
