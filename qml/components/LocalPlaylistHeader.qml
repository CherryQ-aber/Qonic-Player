import QtQuick
import QtQuick.Layouts

PlaylistHeader {
    id: root
    objectName: "localPlaylistHeader"
    required property var library
    required property var tracks
    required property bool favorites
    readonly property int playlistId: favorites ? -1 : library.activePlaylistId
    readonly property bool orderDirty: playlistId >= 0 && library.playlistOrderDirty === true
    readonly property bool narrow: width < (orderDirty ? 660 : 470)
    readonly property bool showPlayback: !orderDirty || width >= 540
    signal renameRequested()

    backButton.objectName: "playlistBackButton"
    coverTile.objectName: "localPlaylistCover"
    titleLabel.objectName: "librarySectionTitle"
    countLabel.objectName: "librarySectionCount"
    backLabel: favorites ? "" : "返回歌单列表"
    title: !visible ? "" : favorites ? "我喜欢的音乐" : library.activePlaylistName
    countText: tracks.length + " 首"
    coverPaths: {
        // Read the visible order, including unsaved moves, without querying every playlist.
        const paths = []
        if (!visible) return paths
        for (const track of tracks) {
            const path = track.artworkUrl
            if (path && !paths.includes(path)) paths.push(path)
            if (paths.length === 8) break
        }
        return paths
    }
    onVisibleChanged: if (!visible) actions.close()
    onPlaylistIdChanged: actions.close()

    RowLayout {
        Layout.fillWidth: true
        spacing: root.narrow ? root.theme.spaceSm : root.theme.spaceMd
        PlaylistPlayButton {
            id: playAll
            objectName: "localPlayAll"
            theme: root.theme
            enabled: root.tracks.length > 0
            visible: root.showPlayback
            onClicked: root.favorites ? root.library.playFavorites() : root.library.playPlaylist(root.playlistId)
        }
        AppButton {
            id: appendAll
            objectName: "addPlaylistToQueueButton"
            text: "全部加入播放队列"
            glyph: "queueAdd"
            iconOnly: root.narrow
            implicitWidth: iconOnly ? implicitHeight : 156
            enabled: root.tracks.length > 0
            visible: root.showPlayback
            Accessible.name: text
            theme: root.theme
            onClicked: root.favorites ? root.library.addFavoritesToQueue()
                                      : root.library.addPlaylistToQueue(root.playlistId)
            QonicTip { theme: root.theme; message: parent.iconOnly ? parent.text : "" }
        }
        AppButton {
            id: more
            objectName: "localPlaylistMore"
            theme: root.theme
            glyph: "more"
            iconOnly: true
            visible: !root.favorites
            implicitWidth: implicitHeight
            Accessible.name: "更多歌单操作"
            onClicked: actions.popupAtAnchor(more)
            QonicMenu {
                id: actions
                theme: root.theme
                alignToLeftEdge: true
                QonicMenuItem {
                    visible: !root.showPlayback
                    theme: root.theme
                    text: playAll.text
                    glyph: playAll.glyph
                    onTriggered: root.library.playPlaylist(root.playlistId)
                }
                QonicMenuItem {
                    visible: !root.showPlayback
                    theme: root.theme
                    text: appendAll.text
                    glyph: appendAll.glyph
                    onTriggered: root.library.addPlaylistToQueue(root.playlistId)
                }
                QonicMenuItem {
                    objectName: "renameLocalPlaylist"
                    theme: root.theme
                    text: "重命名歌单"
                    glyph: "rename"
                    onTriggered: root.renameRequested()
                }
            }
        }
        Item { Layout.fillWidth: true }
        AppButton {
            objectName: "discardPlaylistOrder"
            theme: root.theme
            visible: root.orderDirty
            implicitWidth: 60
            quiet: true
            text: "还原"
            Accessible.name: "还原歌单到上次保存的顺序"
            onClicked: root.library.discardPlaylistOrder()
        }
        AppButton {
            id: saveOrder
            enabled: !root.library.playlistOrderConflict
            opacity: enabled ? 1 : .5
            objectName: "savePlaylistOrder"
            theme: root.theme
            visible: root.orderDirty
            implicitWidth: root.narrow ? 80 : 96
            text: "保存"
            glyph: "check"
            textColor: "white"
            Accessible.name: "保存歌单顺序"
            background: Rectangle {
                radius: root.theme.buttonRadius
                color: saveOrder.down ? "#bd3043" : saveOrder.hovered ? "#f55763" : "#e94252"
                border.width: saveOrder.visualFocus ? 2 : 0
                border.color: "white"
            }
            onClicked: root.library.savePlaylistOrder()
        }
    }
}
