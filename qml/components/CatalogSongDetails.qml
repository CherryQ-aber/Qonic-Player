import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Popup {
    id: detail
    required property var theme
    property var record: ({})
    signal artistChosen(int credit)
    signal albumChosen()
    objectName: "catalogSongDetails"
    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(420, Math.max(0, parent ? parent.width - 32 : 0))
    padding: 20
    modal: true
    focus: true
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    background: PanelSurface { paletteTheme: detail.theme; overContent: true }
    contentItem: ColumnLayout {
        spacing: detail.theme.spaceMd
        RowLayout {
            Layout.fillWidth: true
            Label {
                Layout.fillWidth: true
                text: "歌曲详情"
                color: detail.theme.mutedText
                font.pixelSize: detail.theme.typeMetadata
            }
            SourceHeart {
                id: detailHeart
                editSource: "song_details"
                objectName: "catalogDetailHeart"
                theme: detail.theme
                trackKey: detail.record.previewKey || detail.record.recordingKey || ""
            }
            AppButton {
                objectName: "detailAddToPlaylist"
                visible: detailHeart.online && !!detailHeart.edits
                quiet: true
                iconOnly: true
                theme: detail.theme
                glyph: "playlistAdd"
                Accessible.name: "添加到来源歌单"
                implicitWidth: implicitHeight
                QonicTip { theme: detail.theme; message: parent.Accessible.name }
                onClicked: {
                    detailHeart.edits.openPicker(detailHeart.trackKey, detail.record.title, detail.record.artist || "", detailHeart.editSource)
                    detail.close()
                }
            }
            AppButton {
                quiet: true
                iconOnly: true
                Accessible.name: "关闭歌曲详情"
                implicitWidth: implicitHeight
                theme: detail.theme
                glyph: "close"
                onClicked: detail.close()
            }
        }
        Label {
            Layout.fillWidth: true
            text: detail.record.title || ""
            font.pixelSize: detail.theme.typeSection
            font.weight: Font.DemiBold
            color: detail.theme.primaryText
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            maximumLineCount: 4
            elide: Text.ElideRight
        }
        ArtistCredits {
            Layout.fillWidth: true
            theme: detail.theme
            names: detail.record.artist || ""
            links: detail.record.artistLinks || []
            maximumLineCount: 5
            wrapMode: Text.Wrap
            font.pixelSize: detail.theme.typeControl
            onChosen: credit => { detail.close(); detail.artistChosen(credit) }
        }
        ArtistCredits {
            objectName: "catalogDetailAlbum"
            theme: detail.theme
            Layout.fillWidth: true
            album: detail.record.album || ""
            albumLink: !!detail.record.hasAlbum
            readonly property string metadata: [detail.record.duration || "",
                   detail.record.position >= 0 ? "歌单第 " + (detail.record.position + 1) + " 首" : ""].filter(Boolean).join("  ·  ")
            suffix: (album && metadata ? "  ·  " : "") + metadata
            onAlbumChosen: { detail.close(); detail.albumChosen() }
            wrapMode: Text.Wrap
            maximumLineCount: 3
            elide: Text.ElideRight
        }
    }
}
