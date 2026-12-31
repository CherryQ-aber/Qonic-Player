import QtQuick
import QtQuick.Controls

GridView {
    id: grid
    required property var theme
    required property var catalog
    required property var artwork
    required property int selectedIndex
    objectName: "catalogPlaylistGrid"
    readonly property real usable: Math.max(1, width - theme.scrollBarGutter)
    readonly property int columns: Math.max(1, Math.floor(usable / 176))
    cellWidth: Math.floor(usable / columns)
    cellHeight: cellWidth + 72
    cacheBuffer: cellHeight
    currentIndex: -1
    clip: true
    boundsBehavior: Flickable.StopAtBounds
    ScrollBar.vertical: QonicScrollBar { theme: grid.theme }

    function restorePosition() {
        if (!visible || !catalog || !count) return
        forceLayout()
        const maximum = Math.max(0, contentHeight - height)
        contentY = originY + Math.min(catalog.state.gridScroll || 0, maximum)
    }
    function savePosition() {
        if (visible && catalog && count) catalog.rememberGridScroll(contentY - originY)
    }
    function activate(row) {
        if (row < 0 || row >= count) return
        savePosition()
        catalog.select(row)
    }
    onMovementEnded: savePosition()
    onVisibleChanged: if (visible) Qt.callLater(restorePosition)
    onActiveFocusChanged: if (activeFocus && currentIndex < 0 && count) currentIndex = 0
    Keys.onReturnPressed: activate(currentIndex)
    Keys.onEnterPressed: activate(currentIndex)

    delegate: ItemDelegate {
        id: card
        required property int index
        required property var modelData
        objectName: "catalogTile-" + index
        width: grid.cellWidth
        height: grid.cellHeight - grid.theme.spaceXs
        padding: grid.theme.spaceSm
        hoverEnabled: true
        readonly property bool chosen: index === grid.selectedIndex
        readonly property string detail: [modelData.count ? modelData.count + " 首" : "", modelData.artist]
                                         .filter(Boolean).join(" · ")
        Accessible.name: modelData.title + (detail ? " · " + detail : "")
        Accessible.selected: chosen
        onClicked: {
            grid.currentIndex = index
            grid.activate(index)
        }
        QonicTip {
            theme: grid.theme
            requested: card.hovered && (title.truncated || subtitle.truncated)
            message: card.Accessible.name
        }
        background: Rectangle {
            radius: grid.theme.rowRadius
            color: card.chosen ? grid.theme.selectedRowFill(card.hovered, card.pressed, false)
                               : card.hovered ? grid.theme.hover : "transparent"
            border.width: card.visualFocus || (grid.activeFocus && card.GridView.isCurrentItem) ? 1 : 0
            border.color: grid.theme.accent
        }
        contentItem: Column {
            spacing: grid.theme.spaceXs
            CoverTile {
                width: parent.width
                height: width
                objectName: "catalogTileCover-" + card.index
                theme: grid.theme
                source: grid.artwork[card.modelData.previewKey] || ""
                decodeSize: 256
                SourceSubscribe {
                    objectName: "neTileSubscribe-" + card.index
                    anchors.right: parent.right
                    anchors.top: parent.top
                    anchors.margins: 6
                    theme: grid.theme
                    edits: grid.catalog.edits || null
                    iconOnly: true
                    playlistKey: card.modelData.previewKey || ""
                    background: Rectangle { radius: 9; color: "#db151e2b" }
                    glyphColor: saved ? grid.theme.accent : "#ffffff"
                }
            }
            Label {
                id: title
                width: parent.width
                // Align the count and author even when only some titles wrap.
                height: 2 * titleMetrics.lineSpacing + topPadding
                FontMetrics { id: titleMetrics; font: title.font }
                topPadding: 3
                text: card.modelData.title
                textFormat: Text.PlainText
                font.pixelSize: grid.theme.typeBody
                font.weight: Font.DemiBold
                color: card.chosen ? grid.theme.accent : grid.theme.primaryText
                wrapMode: Text.Wrap
                maximumLineCount: 2
                elide: Text.ElideRight
            }
            Label {
                id: subtitle
                width: parent.width
                text: card.detail
                textFormat: Text.PlainText
                color: grid.theme.secondaryText
                font.pixelSize: grid.theme.typeMetadata
                elide: Text.ElideRight
            }
        }
    }
}
