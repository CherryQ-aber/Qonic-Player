import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// The header and the rows share column geometry. Narrow views stack the metadata.
RowLayout {
    id: line
    required property var theme
    required property bool compact
    required property bool columns
    property var record: null
    property string editSource: "unknown"
    property int rowIndex: -1
    property int offset: 0
    property bool selected: false
    property string artwork: ""
    property bool withActions: false
    property bool mixed: false
    property Item delegateItem: null
    readonly property var viewport: delegateItem ? delegateItem.ListView.view : null
    readonly property real centerY: viewport ? delegateItem.y + delegateItem.height / 2 - viewport.contentY : 0
    readonly property bool inViewport: !viewport || (delegateItem.y + delegateItem.height > viewport.contentY
                                                   && delegateItem.y < viewport.contentY + viewport.height)
    // Software Shapes can escape the viewport clip on partially visible rows.
    readonly property bool showGlyphs: GraphicsInfo.api !== GraphicsInfo.Software || !viewport
                                      || (centerY >= 12 && centerY <= viewport.height - 12)
    property var activityCatalog: typeof externalCatalog !== "undefined" && externalCatalog && externalCatalog.musicSources ? externalCatalog.musicSources.platform : null
    property bool allowCredits: true
    signal artistChosen(int credit)
    signal albumChosen()
    readonly property bool linkedAlbum: !heading && track && allowCredits && !!record.hasAlbum
    signal requested(bool appendOnly)
    readonly property bool heading: !record
    readonly property bool track: heading || record.kind === "track"
    readonly property string accessText: heading || !track ? "" : mark.outcome
            || (!record.checkable ? record.reason || "仅目录" : "")
    readonly property bool accented: mark.accented
    readonly property bool pending: mark.pending
    readonly property bool heartHovered: heart.hovered
    readonly property bool pickingArtist: byline.picking || artistCell.picking
    readonly property int coverSize: compact ? theme.libraryTrackArtworkSize : 40
    spacing: compact ? theme.spaceSm : theme.spaceMd

    component Cell: Label {
        Layout.alignment: Qt.AlignVCenter
        Layout.minimumWidth: 0
        textFormat: Text.PlainText
        elide: Text.ElideRight
        verticalAlignment: Text.AlignVCenter
        color: line.heading ? line.theme.mutedText : line.theme.secondaryText
        font.pixelSize: line.heading ? line.theme.typeMetadata : line.theme.typeControl
    }

    SongIndicator {
        id: mark
        objectName: "catalogIndex-" + line.rowIndex
        theme: line.theme
        catalog: line.activityCatalog
        Layout.preferredWidth: line.compact ? 30 : 40
        Layout.minimumWidth: Layout.preferredWidth
        Layout.preferredHeight: 20
        inViewport: line.inViewport
        showGlyphs: line.showGlyphs
        key: line.heading || !line.track ? "" : line.record.recordingKey || ""
        number: line.heading ? "#" : String((line.record.position ?? (line.offset + line.rowIndex)) + 1)
        font.pixelSize: line.compact && number.length > 3 ? line.theme.typeCaption : line.theme.typeMetadata
    }
    Item {
        Layout.preferredWidth: line.coverSize
        Layout.preferredHeight: line.heading ? 0 : line.coverSize
        Layout.alignment: Qt.AlignVCenter
        CoverTile {
            anchors.fill: parent
            visible: !line.heading
            theme: line.theme
            objectName: "catalogCover-" + line.rowIndex
            showPlaceholder: line.showGlyphs
            source: line.artwork
            decodeSize: 96
        }
    }
    ColumnLayout {
        Layout.fillWidth: true
        Layout.preferredWidth: 0
        Layout.minimumWidth: 0
        Layout.alignment: Qt.AlignVCenter
        spacing: 1
        Cell {
            objectName: "catalogTitle-" + line.rowIndex
            Layout.fillWidth: true
            text: line.heading ? "标题" : line.record.title
            color: line.heading ? line.theme.mutedText
                   : line.accented ? line.theme.accent : line.theme.primaryText
            font.pixelSize: line.heading ? line.theme.typeMetadata
                          : line.compact ? line.theme.typeControl : line.theme.typeBody
            font.weight: line.heading ? Font.Normal : line.accented ? Font.DemiBold : Font.Medium
        }
        ArtistCredits {
            id: byline
            objectName: "catalogSubtitle-" + line.rowIndex
            theme: line.theme
            visible: !line.columns && text.length > 0
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            names: line.heading ? "" : line.record.artist || ""
            links: !line.heading && line.track && !line.columns ? line.record.artistLinks || [] : []
            interactive: line.allowCredits
            album: line.heading ? "" : line.record.album || ""
            albumLink: line.linkedAlbum
            onAlbumChosen: line.albumChosen()
            accented: line.accented
            font.pixelSize: line.compact ? line.theme.typeCaption : line.theme.typeMetadata
            onChosen: credit => line.artistChosen(credit)
        }
    }
    ArtistCredits {
        id: artistCell
        objectName: "catalogArtist-" + line.rowIndex
        theme: line.theme
        visible: line.columns
        Layout.minimumWidth: 0
        Layout.preferredWidth: Math.round(line.width * 0.20)
        names: line.heading ? "歌手" : line.record.artist || "—"
        links: !line.heading && line.columns ? line.record.artistLinks || [] : []
        interactive: line.allowCredits
        font.pixelSize: line.heading ? line.theme.typeMetadata : line.theme.typeControl
        accented: line.accented
        onChosen: credit => line.artistChosen(credit)
    }
    ArtistCredits {
        objectName: "catalogAlbum-" + line.rowIndex
        theme: line.theme
        visible: line.columns
        Layout.minimumWidth: 0
        Layout.preferredWidth: Math.round(line.width * 0.22)
        album: line.heading ? "专辑" : line.record.album || "—"
        albumLink: line.linkedAlbum
        baseColor: line.heading ? line.theme.mutedText : line.theme.secondaryText
        font.pixelSize: line.heading ? line.theme.typeMetadata : line.theme.typeControl
        onAlbumChosen: line.albumChosen()
    }
    Cell {
        objectName: "catalogAccess-" + line.rowIndex
        visible: line.accessText.length > 0
        Layout.preferredWidth: line.compact ? 42 : 62
        text: line.accessText
        font.pixelSize: line.compact ? line.theme.typeCaption : line.theme.typeMetadata
        color: line.theme.mutedText
        horizontalAlignment: Text.AlignRight
    }
    SourceSubscribe {
        objectName: "neSubscribe-" + line.rowIndex
        theme: line.theme
        edits: line.activityCatalog && line.activityCatalog.edits || null
        iconOnly: line.compact || line.width < 680
        available: line.showGlyphs && line.inViewport
        playlistKey: line.record && line.record.kind === "playlist" ? line.record.previewKey || "" : ""
    }
    GridLayout {
        // Stack the heart over the duration in compact rows to keep album links usable.
        columns: line.compact ? 1 : 2
        columnSpacing: line.spacing
        rowSpacing: 0
        Layout.alignment: Qt.AlignVCenter
        SourceHeart {
            id: heart
            editSource: line.editSource
            objectName: "catalogHeart-" + line.rowIndex
            theme: line.theme
            catalog: line.activityCatalog
            trackKey: line.heading || !line.track ? "" : line.record.previewKey || mark.key
            visible: line.heading ? !!catalog && !!catalog.likes : online && !!catalog && !!catalog.likes
            showGlyphs: line.showGlyphs && line.inViewport
            Layout.preferredWidth: line.compact ? 18 : 20
            Layout.preferredHeight: line.heading ? 0 : Layout.preferredWidth
            Layout.alignment: Qt.AlignCenter
        }
        Cell {
            objectName: "catalogDuration-" + line.rowIndex
            Layout.preferredWidth: !line.track ? (line.mixed ? 132 : 88)
                                 : line.compact ? 42 : line.theme.libraryDurationColumnWidth
            readonly property string category: line.track ? "" : line.record.kind === "artist" ? "歌手"
                    : line.record.kind === "album" ? "专辑" : "歌单"
            text: line.heading ? "时长" : line.track ? line.record.duration
                  : (line.mixed || !line.record.count ? category : "")
                    + (line.record.count ? (line.mixed ? " · " : "") + line.record.count + " 首" : "") + "  ›"
            horizontalAlignment: line.compact && heart.online ? Text.AlignHCenter : Text.AlignRight
            font.pixelSize: line.theme.typeMetadata
            color: line.theme.mutedText
        }
    }
    Item {
        visible: line.withActions && line.track
        Layout.preferredWidth: 2 * line.theme.songRowActionWidth + line.theme.songRowActionSpacing
        Layout.preferredHeight: line.heading ? 0 : line.theme.controlHeight
        Loader {
            active: line.withActions && line.track && !line.heading
            visible: line.showGlyphs
            anchors.centerIn: parent
            sourceComponent: SongRowActions {
                theme: line.theme
                namePrefix: "catalogSong"
                rowIndex: line.rowIndex
                title: line.record ? line.record.title : ""
                enabled: !!line.record && !!line.record.checkable
                onRequested: appendOnly => line.requested(appendOnly)
            }
        }
    }
}
