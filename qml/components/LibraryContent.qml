import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    required property var theme
    required property var libraryViewModel
    required property var playerViewModel
    required property var presentationState
    required property var ecosystemViewModel
    required property var desktopViewModel
    required property string location
    property bool compact: false
    property string quickQuery: ""
    property string quickChoice: ""
    readonly property bool quickSongs: compact && location === "player"
    readonly property bool quickDefault: quickSongs && !quickQuery
    readonly property var recents: quickDefault ? libraryViewModel.recentTracks || [] : []
    readonly property var liked: quickDefault ? libraryViewModel.favorites || [] : []
    readonly property string quickTab: !quickDefault ? "" :
            quickChoice === "all" ? "all" : quickChoice === "liked" && liked.length ? "liked"
            : recents.length ? "recent" : liked.length ? "liked" : "all"
    readonly property bool playlistDetail: location === "playlists" && libraryViewModel.activePlaylistId >= 0
    readonly property bool playlistPage: playlistDetail || location === "favorites"
    readonly property var drafts: libraryViewModel.playlistDrafts || ({})
    readonly property bool conflict: playlistDetail && libraryViewModel.playlistOrderConflict === true

    function openSafety() { safety.openReview() }
    function renamePlaylist() {
        if (playlistDetail) nameDialog.edit(libraryViewModel.activePlaylistId, libraryViewModel.activePlaylistName)
    }
    readonly property alias playlistFilter: playlistSearch
    property var preferences: null
    readonly property bool collection: location === "playlists" && libraryViewModel.activePlaylistId < 0
    readonly property bool grid: !!preferences && preferences.playlistGrid
    // Selection survives filtering and view switches, independently of entering a playlist.
    readonly property string highlightedPlaylist: presentationState.selectedItemType === "playlist"
                                                   ? presentationState.selectedItemId : ""
    readonly property var covers: collection ? libraryViewModel.playlistCovers : ({})
    readonly property var results: {
        if (!collection) return []
        const query = playlistSearch.text.trim().toLowerCase()
        const items = libraryViewModel.playlists
        return query ? items.filter(item => item.name.toLowerCase().includes(query)) : items
    }
    readonly property var favoriteMembership: libraryViewModel.favoriteMembership
    property int favoriteViewportEpoch: 0
    property var favoriteViewport: null

    readonly property bool collectionDetailActive:
        presentationState.libraryDetailActive
        && presentationState.navigationLocation === location

    readonly property bool isTrackLocation: location === "player"
                                                  || location === "favorites"
                                                  || location === "recent"
                                                  || root.collectionDetailActive
                                                  || (location === "playlists"
                                                      && libraryViewModel.activePlaylistId >= 0)
    readonly property bool isGroupLocation: location === "albums"
                                                  || location === "artists"
                                                  || location === "folders"
    readonly property var trackModel: !root.isTrackLocation ? [] : root.quickSongs
                                      ? (!visible ? [] : quickTab === "recent" ? recents : quickTab === "liked" ? liked
                                         : libraryViewModel.quickTracks || libraryViewModel.tracks)
                                      : root.collectionDetailActive
                                      ? libraryViewModel.tracks
                                      : location === "favorites"
                                      ? libraryViewModel.favorites
                                      : location === "recent"
                                        ? libraryViewModel.recentTracks
                                        : location === "playlists"
                                          ? libraryViewModel.playlistTracks
                                          : libraryViewModel.tracks
    readonly property var groupModel: !root.isGroupLocation ? []
                                      : location === "albums"
                                      ? libraryViewModel.albums
                                      : location === "artists"
                                        ? libraryViewModel.artists
                                        : libraryViewModel.folders
    readonly property string groupType: location === "albums" ? "album"
                                           : location === "artists" ? "artist" : "folder"

    FolderPlaylists {
        id: folderPlaylists
        theme: root.theme
        library: root.libraryViewModel
    }
    QonicMenu {
        id: folderMenu
        theme: root.theme
        property string path: ""
        QonicMenuItem {
            objectName: "folderPlaylistMenuItem"
            theme: root.theme
            text: "从此文件夹创建歌单"
            onTriggered: folderPlaylists.start(folderMenu.path)
        }
    }
    ConfirmRemoval {
        id: confirmRemoval
        theme: root.theme
        onConfirmed: function(kind, key) {
            if (kind === "playlist")
                root.libraryViewModel.deletePlaylist(key)
            else if (kind === "folder")
                root.libraryViewModel.removeFolder(key)
        }
    }

    function openGroup(group) {
        root.libraryViewModel.setGroupFilter(root.groupType, group.key)
        root.presentationState.openLibraryDetail(
            root.location, root.groupType, group.key, group.name)
    }

    function openTrackContextMenu(
        trackId, anchorItem, playlistIndex, placement, localX, localY) {
        keyboardTrackMenu.trackId = trackId
        keyboardTrackMenu.playlistIndex = playlistIndex === undefined ? -1 : playlistIndex
        keyboardTrackMenu.inPlaylist = root.location === "playlists"
        if (placement === "point")
            keyboardTrackMenu.popupAtPoint(anchorItem, localX, localY)
        else
            keyboardTrackMenu.popupAtAnchor(anchorItem)
    }

    property string locateFeedback: ""
    property string locatedTrackId: ""
    Timer {
        id: locateTimer
        interval: 1100
        onTriggered: { root.locateFeedback = ""; root.locatedTrackId = "" }
    }
    // Only Favorites changes membership on a favorite toggle. Save its logical
    // first visible row; ordinary songs and playlists keep their model intact.
    Connections {
        target: root.libraryViewModel
        function onFavoriteAboutToChange(trackId) {
            root.favoriteViewportEpoch++
            root.favoriteViewport = null
            if (root.location !== "favorites" || !trackList.visible)
                return
            trackList.stopWheelAnimation()
            trackList.cancelFlick()
            const rows = root.trackModel
            const first = trackList.indexAt(2, trackList.contentY + 2)
            if (first < 0 || first >= rows.length)
                return
            const next = first + 1 < rows.length ? rows[first + 1].trackId : ""
            const prev = first > 0 ? rows[first - 1].trackId : ""
            const item = trackList.itemAtIndex(first)
            root.favoriteViewport = { id: rows[first].trackId, next: next, prev: prev,
                offset: item ? trackList.contentY - item.y : 0 }
        }
        function onFavoritesChanged() {
            const anchor = root.favoriteViewport
            root.favoriteViewport = null
            if (!anchor)
                return
            const epoch = root.favoriteViewportEpoch
            Qt.callLater(function() {
                if (epoch !== root.favoriteViewportEpoch || root.location !== "favorites" || !trackList.visible)
                    return
                const rows = root.trackModel
                let index = -1
                for (const id of [anchor.id, anchor.next, anchor.prev]) {
                    index = rows.findIndex(function(row) { return row.trackId === id })
                    if (index >= 0) break
                }
                if (index < 0) return
                trackList.forceLayout()
                trackList.positionViewAtIndex(index, ListView.Beginning)
                const item = trackList.itemAtIndex(index)
                if (item)
                    trackList.contentY = Math.max(trackList.originY, Math.min(
                        trackList.originY + Math.max(0, trackList.contentHeight - trackList.height),
                        item.y + anchor.offset))
            })
        }
    }
    onLocationChanged: favoriteViewportEpoch++

    function revealSearch(selected, anchor) {
        trackList.forceLayout()
        const index = root.trackModel.findIndex(row => row.trackId === (selected || anchor))
        if (index < 0) {
            trackList.positionViewAtBeginning()
            return
        }
        if (selected) {
            trackList.currentIndex = index
            root.presentationState.setSelectedItem("track", selected)
        }
        trackList.positionViewAtIndex(index, selected ? ListView.Center : ListView.Beginning)
    }
    function locateCurrentTrack() {
        root.favoriteViewportEpoch++
        trackList.stopWheelAnimation()
        trackList.cancelFlick()
        const id = root.playerViewModel.currentTrackId
        const rows = root.trackModel
        root.locatedTrackId = ""
        for (let i = 0; i < rows.length; ++i) {
            if (rows[i].trackId === id) {
                trackList.forceLayout()
                trackList.positionViewAtIndex(i, ListView.Center)
                root.locateFeedback = ""
                root.locatedTrackId = id
                locateTimer.restart()
                return true
            }
        }
        root.locateFeedback = "当前播放歌曲不在此列表中"
        locateTimer.restart()
        return false
    }

    function visibleTrackIds() {
        const trackIds = []
        for (let index = 0; index < root.trackModel.length; ++index)
            trackIds.push(root.trackModel[index].trackId)
        return trackIds
    }

    function playVisibleTrack(trackId) {
        return root.libraryViewModel.playVisibleCollectionFrom(
            root.visibleTrackIds(), trackId)
    }

    SongFilePicker { id: songPicker; library: root.libraryViewModel }
    PlaylistPicker {
        id: allPlaylists
        parent: Overlay.overlay
        anchors.centerIn: parent
        theme: root.theme
        library: root.libraryViewModel
        trackId: keyboardTrackMenu.trackId
    }
    QonicMenu {
        id: keyboardTrackMenu
        // Keep the submenu short. Creating thousands of hidden MenuItems
        // blocks startup and each playlist update, even on the folders page.
        property var quickTargets: []
        property bool hasMoreTargets: false
        onAboutToShow: {
            const targets = root.libraryViewModel.playlists
            quickTargets = targets.slice(0, 12)
            hasMoreTargets = targets.length > quickTargets.length
        }
        objectName: "libraryTrackContextMenu"
        theme: root.theme
        property string trackId: ""
        property int playlistIndex: -1
        property bool inPlaylist: false
        QonicMenuItem { theme: root.theme; glyph: "play"; text: "立即播放"; onTriggered: root.playVisibleTrack(keyboardTrackMenu.trackId) }
        QonicMenuItem { theme: root.theme; glyph: "queueAdd"; text: "加入播放队列"; onTriggered: root.libraryViewModel.addTrackToQueue(keyboardTrackMenu.trackId) }
        QonicMenuItem { theme: root.theme; glyph: "next"; text: "下一首播放"; onTriggered: root.libraryViewModel.playNext(keyboardTrackMenu.trackId) }
        QonicMenuSeparator { theme: root.theme }
        QonicMenuItem { theme: root.theme; glyph: root.favoriteMembership[keyboardTrackMenu.trackId] ? "favoriteFilled" : "favorites"; text: root.favoriteMembership[keyboardTrackMenu.trackId] ? "移除收藏" : "加入收藏"; onTriggered: root.libraryViewModel.toggleFavorite(keyboardTrackMenu.trackId) }
        QonicMenuItem { theme: root.theme; glyph: "folders"; text: "在资源管理器中显示"; onTriggered: root.desktopViewModel.showInExplorer(root.libraryViewModel.trackPath(keyboardTrackMenu.trackId)) }
        QonicMenu {
            objectName: "addToPlaylistSubMenu"
            theme: root.theme
            submenuMode: true
            glyph: "playlistAdd"
            title: "加入歌单"
            enabled: keyboardTrackMenu.quickTargets.length > 0
            QonicMenuItem {
                objectName: "searchAllPlaylists"
                visible: keyboardTrackMenu.hasMoreTargets
                theme: root.theme
                glyph: "search"
                text: "搜索全部歌单…"
                onTriggered: allPlaylists.open()
            }
            Repeater {
                model: keyboardTrackMenu.quickTargets
                delegate: QonicMenuItem {
                    required property var modelData
                    theme: root.theme
                    glyph: "playlists"
                    text: modelData.name
                    onTriggered: root.libraryViewModel.addTrackToPlaylist(modelData.playlistId, keyboardTrackMenu.trackId)
                }
            }
        }
        QonicMenu {
            objectName: "songFileMenu"
            theme: root.theme
            submenuMode: true
            glyph: "albums"
            title: "歌曲资源"
            property var links: ({})
            id: linksMenu
            onAboutToShow: links = root.libraryViewModel.fileLinks(keyboardTrackMenu.trackId)
            QonicMenuItem {
                theme: root.theme
                glyph: "lyrics"
                text: linksMenu.links.lyrics ? "更换歌词文件…" : "指定歌词文件…"
                onTriggered: songPicker.choose(keyboardTrackMenu.trackId, "lyrics")
            }
            QonicMenuItem {
                theme: root.theme
                glyph: "cover"
                text: linksMenu.links.cover ? "更换封面图片…" : "指定封面图片…"
                onTriggered: songPicker.choose(keyboardTrackMenu.trackId, "cover")
            }
            QonicMenuItem {
                theme: root.theme
                visible: !!linksMenu.links.lyrics
                glyph: "changed"
                text: "恢复自动歌词"
                onTriggered: root.libraryViewModel.setSongFile(keyboardTrackMenu.trackId, "lyrics", "")
            }
            QonicMenuItem {
                theme: root.theme
                visible: !!linksMenu.links.cover
                glyph: "changed"
                text: "恢复自动封面"
                onTriggered: root.libraryViewModel.setSongFile(keyboardTrackMenu.trackId, "cover", "")
            }
        }
        QonicMenuSeparator { theme: root.theme; visible: keyboardTrackMenu.inPlaylist }
        QonicMenuItem {
            theme: root.theme
            visible: keyboardTrackMenu.inPlaylist
            glyph: "remove"
            text: "从歌单移除"
            onTriggered: root.libraryViewModel.removeTrackFromPlaylist(root.libraryViewModel.activePlaylistId, keyboardTrackMenu.trackId)
        }
        QonicMenuItem {
            theme: root.theme
            visible: keyboardTrackMenu.inPlaylist
            enabled: !root.conflict && keyboardTrackMenu.playlistIndex > 0
            glyph: "moveUp"
            text: "在歌单中上移"
            onTriggered: root.libraryViewModel.movePlaylistTrack(root.libraryViewModel.activePlaylistId, keyboardTrackMenu.playlistIndex, keyboardTrackMenu.playlistIndex - 1)
        }
        QonicMenuItem {
            theme: root.theme
            visible: keyboardTrackMenu.inPlaylist
            enabled: !root.conflict && keyboardTrackMenu.playlistIndex >= 0 && keyboardTrackMenu.playlistIndex + 1 < root.trackModel.length
            glyph: "moveDown"
            text: "在歌单中下移"
            onTriggered: root.libraryViewModel.movePlaylistTrack(root.libraryViewModel.activePlaylistId, keyboardTrackMenu.playlistIndex, keyboardTrackMenu.playlistIndex + 1)
        }
        QonicMenuSeparator { theme: root.theme }
        QonicMenuItem {
            objectName: "blockLibrarySong"
            theme: root.theme
            glyph: "libraryRemove"
            text: "从音乐库移除…"
            textColor: "#ffad54"
            enabled: !root.libraryViewModel.isScanning
            onTriggered: songRemoval.ask("block", [keyboardTrackMenu.trackId])
        }
        QonicMenuItem {
            objectName: "deleteLibrarySong"
            theme: root.theme
            glyph: "trash"
            text: "删除歌曲及本地文件…"
            textColor: "#ff6974"
            enabled: !root.libraryViewModel.isScanning
            onTriggered: songRemoval.ask("delete", [keyboardTrackMenu.trackId])
        }
    }
    SongRemoval { id: songRemoval; library: root.libraryViewModel; theme: root.theme }

    // A floating control belongs to the list viewport, not the search header.
    TrackLocateButton {
        objectName: "locateCurrentTrackButton"
        view: trackList
        theme: root.theme
        hasGrip: playlistGrab.enabled
        enabled: root.playerViewModel.hasTrack
        onClicked: root.locateCurrentTrack()
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: root.theme.spaceSm
        LibrarySafety {
            id: safety
            toolbar: true
            library: !root.compact && root.location === "player" ? root.libraryViewModel : null
            theme: root.theme
        }
        RowLayout {
            visible: root.quickDefault
            Layout.fillWidth: true
            spacing: 4
            Repeater {
                model: [{key:"recent", title:"最近播放"}, {key:"liked", title:"我喜欢的"}, {key:"all", title:"本地歌曲"}]
                delegate: AppButton {
                    required property var modelData
                    objectName: "quickLocal-" + modelData.key
                    theme: root.theme
                    visible: modelData.key === "all" || (modelData.key === "liked" ? root.liked.length > 0 : root.recents.length > 0)
                    text: modelData.title
                    selected: modelData.key === root.quickTab
                    quiet: true
                    implicitHeight: 30
                    implicitWidth: 88
                    onClicked: root.quickChoice = modelData.key
                }
            }
            Item { Layout.fillWidth: true }
        }

        RowLayout {
            Layout.fillWidth: true
            visible: !root.compact && root.libraryViewModel.groupFilterName.length > 0
                     && root.location === "player"
            Label {
                Layout.fillWidth: true
                text: "当前筛选：" + root.libraryViewModel.groupFilterName
                color: root.theme.secondaryText
            }
            AppButton {
                text: "清除筛选"
                quiet: true
                theme: root.theme
                onClicked: root.libraryViewModel.clearGroupFilter()
            }
        }

        Label {
            Layout.fillWidth: true
            visible: root.conflict
            wrapMode: Text.Wrap
            text: "歌单顺序已在其他位置更改。当前显示保留的草稿，点「还原」放弃草稿并加载最新顺序。"
            color: root.theme.error
            font.pixelSize: root.theme.typeMetadata
        }
        Label {
            Layout.fillWidth: true
            visible: root.locateFeedback.length > 0
            text: root.locateFeedback
            color: root.theme.secondaryText
            font.pixelSize: root.theme.typeMetadata
        }
        LibraryTrackHeader {
            visible: root.playlistPage
            Layout.fillWidth: true
            Layout.rightMargin: trackList.scrollBarGutter
            Layout.preferredHeight: 26
            theme: root.theme
            reorderable: playlistGrab.enabled
        }
        Rectangle {
            visible: root.playlistPage
            Layout.fillWidth: true
            Layout.preferredHeight: 1
            color: root.theme.separator
        }
        QonicListView {
            id: trackList
            objectName: root.location === "playlists" ? "playlistTrackList" : "libraryTrackList"
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: root.isTrackLocation && root.trackModel.length > 0
            model: root.trackModel
            QuickScroll { view: trackList; section: root.quickTab }
            TrackReorder {
                id: playlistGrab
                objectName: "playlistReorderGesture"
                view: trackList
                player: root.playerViewModel
                enabled: root.playlistDetail && !root.conflict && trackList.count > 1
                moveItem: (from, to) => root.libraryViewModel.movePlaylistTrack(
                    root.libraryViewModel.activePlaylistId, from, to)
            }
            spacing: 2
            wheelStep: root.theme.libraryTrackRowHeight + spacing
            onManualScrollStarted: root.favoriteViewportEpoch++
            theme: root.theme
            activeFocusOnTab: true
            Keys.onUpPressed: {
                currentIndex = Math.max(0, currentIndex - 1)
                if (currentIndex >= 0)
                    root.presentationState.setSelectedItem("track", root.trackModel[currentIndex].trackId)
            }
            Keys.onDownPressed: {
                currentIndex = Math.min(root.trackModel.length - 1, currentIndex + 1)
                if (currentIndex >= 0)
                    root.presentationState.setSelectedItem("track", root.trackModel[currentIndex].trackId)
            }
            Keys.onReturnPressed: {
                if (currentIndex >= 0)
                    root.playVisibleTrack(root.trackModel[currentIndex].trackId)
            }
            Keys.onEnterPressed: {
                if (currentIndex >= 0)
                    root.playVisibleTrack(root.trackModel[currentIndex].trackId)
            }
            Keys.onPressed: function(event) {
                if (event.key === Qt.Key_F10 && (event.modifiers & Qt.ShiftModifier)
                        && currentIndex >= 0) {
                    root.openTrackContextMenu(
                        root.trackModel[currentIndex].trackId,
                        currentItem,
                        currentIndex,
                        "keyboard",
                        0,
                        0)
                    event.accepted = true
                }
            }

            delegate: LibraryTrackRow {
                id: trackRow
                objectName: "libraryTrackRowDelegate"
                required property var modelData
                required property int index
                readonly property int rowIndex: index
                width: trackList.safeContentWidth
                reorderable: playlistGrab.enabled
                reorderGesture: reorderable ? playlistGrab : null
                reorderIndex: index
                theme: root.theme
                trackId: modelData.trackId
                title: (modelData.availability ? "[" + modelData.availability + "] " : "") + modelData.title
                artist: modelData.artist
                album: modelData.album
                durationMs: modelData.durationMs
                artworkUrl: modelData.artworkUrl
                favorite: root.favoriteMembership[modelData.trackId] === true
                compactDensity: root.compact
                located: root.locatedTrackId === modelData.trackId
                menuTarget: keyboardTrackMenu.visible && keyboardTrackMenu.trackId === trackId
                keyboardTarget: trackList.activeFocus && ListView.isCurrentItem
                rowNumber: trackRow.rowIndex + 1 + reorderOffset
                centerRowNumber: true
                selected: root.presentationState.selectedItemType === "track"
                          && root.presentationState.selectedItemId === modelData.trackId
                current: root.playerViewModel.currentTrackId === modelData.trackId
                currentStatus: current ? root.playerViewModel.currentTrackStatus : ""
                albumColumnVisible: trackRow.width
                                    >= root.theme.libraryAlbumColumnThreshold
                durationColumnVisible: trackRow.width
                                       >= root.theme.libraryDurationColumnThreshold
                onRowClicked: function(button, localX, localY) {
                    root.presentationState.setSelectedItem("track", modelData.trackId)
                    if (button === Qt.RightButton)
                        root.openTrackContextMenu(
                            modelData.trackId,
                            trackRow,
                            trackRow.rowIndex,
                            "point",
                            localX,
                            localY)
                }
                onRowDoubleClicked: root.playVisibleTrack(modelData.trackId)
                onMoreRequested: function(anchorItem) {
                    root.openTrackContextMenu(
                        modelData.trackId,
                        anchorItem,
                        trackRow.rowIndex,
                        "anchor",
                        0,
                        0)
                }
            }
        }

        RowLayout {
            visible: !root.compact && root.location === "folders" && !root.collectionDetailActive
            Layout.fillWidth: true
            Label {
                Layout.fillWidth: true
                text: "可从已入库的子文件夹分别创建歌单"
                elide: Text.ElideRight
                color: root.theme.secondaryText
                font.pixelSize: root.theme.typeCaption
            }
            AppButton {
                objectName: "folderPlaylistBatch"
                Layout.preferredWidth: 148
                text: "批量创建歌单"
                glyph: "playlistAdd"
                theme: root.theme
                onClicked: folderPlaylists.start("")
            }
        }
        QonicListView {
            id: groupList
            objectName: "libraryGroupList"
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: root.isGroupLocation
                     && !root.collectionDetailActive
                     && root.groupModel.length > 0
            model: root.groupModel
            spacing: root.theme.spaceXs
            theme: root.theme
            delegate: Rectangle {
                id: groupRow
                required property var modelData
                width: groupList.safeContentWidth
                height: root.theme.libraryGroupRowHeight
                radius: root.theme.rowRadius
                readonly property bool selected: root.presentationState.selectedItemType === root.groupType
                                                 && root.presentationState.selectedItemId === modelData.key
                color: selected ? root.theme.selectedRowFill(groupMouse.containsMouse, groupMouse.pressed, false)
                       : groupMouse.pressed ? root.theme.pressed
                         : groupMouse.containsMouse ? root.theme.hover : "transparent"
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: root.theme.spaceMd
                    anchors.rightMargin: root.theme.spaceSm
                    Item {
                        id: groupMainContent
                        Layout.fillWidth: true
                        Layout.fillHeight: true

                        RowLayout {
                            anchors.fill: parent
                            spacing: root.theme.spaceSm
                            CoverTile {
                                visible: root.location === "albums"
                                Layout.preferredWidth: 38
                                Layout.preferredHeight: 38
                                theme: root.theme
                                source: modelData.artworkUrl || ""
                            }
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 1
                                Label { Layout.fillWidth: true; text: modelData.name; color: root.theme.primaryText; elide: Text.ElideMiddle }
                                Label {
                                    visible: root.location === "albums" && (modelData.albumArtist || modelData.year)
                                    Layout.fillWidth: true
                                    text: [modelData.albumArtist, modelData.year > 0 ? modelData.year : ""].filter(function(value) { return value }).join(" · ")
                                    color: root.theme.secondaryText
                                    font.pixelSize: root.theme.typeCaption
                                    elide: Text.ElideRight
                                }
                                Label {
                                    visible: root.location === "folders"
                                    Layout.fillWidth: true
                                    text: modelData.key || ""
                                    color: root.theme.mutedText
                                    font.pixelSize: root.theme.typeCaption
                                    elide: Text.ElideMiddle
                                }
                            }
                        }
                        MouseArea {
                            id: groupMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            acceptedButtons: root.location === "folders" ? Qt.LeftButton | Qt.RightButton : Qt.LeftButton
                            onClicked: mouse => {
                                root.presentationState.setSelectedItem(root.groupType, modelData.key)
                                if (mouse.button === Qt.RightButton) {
                                    folderMenu.path = modelData.key
                                    folderMenu.popupAtPoint(groupMouse, mouse.x, mouse.y)
                                }
                            }
                            onDoubleClicked: mouse => { if (mouse.button === Qt.LeftButton) root.openGroup(modelData) }
                        }
                    }
                    AppButton {
                        objectName: "groupOpenButton"
                        Layout.preferredWidth: root.theme.groupOpenActionWidth
                        Layout.minimumWidth: root.theme.groupOpenActionWidth
                        text: "打开"
                        quiet: true
                        theme: root.theme
                        onClicked: root.openGroup(modelData)
                    }
                    AppButton {
                        visible: root.location !== "folders"
                        Layout.preferredWidth: visible ? root.theme.groupPlayActionWidth : 0
                        Layout.minimumWidth: visible ? root.theme.groupPlayActionWidth : 0
                        text: "播放"
                        quiet: true
                        theme: root.theme
                        onClicked: root.libraryViewModel.playGroup(root.groupType, modelData.key)
                    }
                    AppButton {
                        visible: root.location !== "folders"
                        Layout.preferredWidth: visible ? root.theme.groupQueueActionWidth : 0
                        Layout.minimumWidth: visible ? root.theme.groupQueueActionWidth : 0
                        text: "加入队列"
                        quiet: true
                        theme: root.theme
                        onClicked: root.libraryViewModel.addGroupToQueue(root.groupType, modelData.key)
                    }
                    Label {
                        objectName: "groupTrackCountCell"
                        Layout.preferredWidth: root.theme.groupCountColumnWidth
                        Layout.minimumWidth: root.theme.groupCountColumnWidth
                        text: modelData.trackCount + " 首"
                        color: root.theme.secondaryText
                        horizontalAlignment: Text.AlignHCenter
                    }
                    AppButton {
                        objectName: "folderPlaylistSingle"
                        visible: root.location === "folders"
                        Layout.preferredWidth: visible ? 40 : 0
                        text: "从此文件夹创建歌单"
                        glyph: "playlistAdd"
                        iconOnly: true
                        quiet: true
                        Accessible.name: text
                        theme: root.theme
                        QonicTip { theme: root.theme; message: parent.text }
                        onClicked: folderPlaylists.start(modelData.key)
                    }
                    AppButton {
                        objectName: "folderRemoveSourceButton"
                        destructive: true
                        visible: root.location === "folders"
                        Layout.preferredWidth: visible ? root.theme.groupRemoveActionWidth : 0
                        Layout.minimumWidth: visible ? root.theme.groupRemoveActionWidth : 0
                        text: "移除来源"
                        quiet: true
                        theme: root.theme
                        onClicked: confirmRemoval.ask("folder", modelData.key, root.libraryViewModel.sourceImpact(modelData.key, true))
                    }
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            visible: root.collection
            LibrarySearchField {
                id: playlistSearch
                objectName: "playlistSearch"
                property bool quick: root.compact
                property string quickText: ""
                property string fullText: ""
                onQuickChanged: text = quick ? quickText : fullText
                onTextChanged: { if (quick) quickText = text; else fullText = text }
                Layout.fillWidth: true
                Layout.minimumWidth: 60
                placeholderText: "搜索歌单"
                theme: root.theme
            }
            AppButton {
                objectName: "newPlaylistButton"
                text: "新建歌单"
                glyph: "plus"
                theme: root.theme
                Layout.preferredWidth: 100
                onClicked: nameDialog.edit(-1, "")
            }
            PlaylistViewSwitch {
                namePrefix: "playlist"
                theme: root.theme
                grid: root.grid
                onRequested: useGrid => { if (root.preferences) root.preferences.setPlaylistGrid(useGrid) }
            }
        }
        Popup {
            id: nameDialog
            property int targetId: -1
            readonly property bool renaming: targetId >= 0
            readonly property bool validTarget: root.visible && (renaming
                ? root.playlistDetail && targetId === root.libraryViewModel.activePlaylistId : root.collection)
            function edit(playlistId, name) {
                targetId = playlistId
                playlistName.text = name
                open()
            }
            onValidTargetChanged: if (!validTarget && visible) close()
            parent: Overlay.overlay
            anchors.centerIn: parent
            width: 362
            modal: true
            focus: true
            padding: 20
            onOpened: {
                playlistName.forceActiveFocus()
                if (renaming) playlistName.selectAll()
            }
            background: PopupSurface { paletteTheme: root.theme; radius: 14 }
            contentItem: ColumnLayout {
                spacing: 12
                Label { text: nameDialog.renaming ? "重命名歌单" : "新建歌单"; color: root.theme.primaryText; font.pixelSize: 18 }
                LibrarySearchField {
                    id: playlistName
                    objectName: "localPlaylistNameField"
                    showSearchIcon: false
                    Layout.fillWidth: true
                    placeholderText: "歌单名称"
                    theme: root.theme
                    onAccepted: if (save.enabled) save.click()
                }
                AppButton {
                    objectName: "newPlaylistFromFolders"
                    visible: !nameDialog.renaming
                    text: "从文件夹创建歌单"
                    glyph: "folders"
                    Layout.fillWidth: true
                    theme: root.theme
                    onClicked: {
                        nameDialog.close()
                        folderPlaylists.start("")
                    }
                }
                RowLayout {
                    Item { Layout.fillWidth: true }
                    AppButton { text: "取消"; theme: root.theme; onClicked: nameDialog.close() }
                    AppButton {
                        id: save
                        objectName: "saveLocalPlaylistName"
                        text: nameDialog.renaming ? "重命名" : "创建歌单"
                        enabled: nameDialog.validTarget && playlistName.text.trim().length > 0
                                 && (!nameDialog.renaming || playlistName.text.trim() !== root.libraryViewModel.activePlaylistName)
                        theme: root.theme
                        onClicked: {
                            const ok = nameDialog.renaming
                                ? root.libraryViewModel.renamePlaylist(nameDialog.targetId, playlistName.text)
                                : root.libraryViewModel.createPlaylist(playlistName.text) >= 0
                            if (ok) nameDialog.close()
                        }
                    }
                }
            }
        }

        GridView {
            id: tiles
            objectName: "playlistGrid"
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: root.collection && root.grid && count > 0
            clip: true
            readonly property int columns: root.compact ? 2 : Math.max(1, Math.floor((width - 16) / 176))
            cellWidth: Math.floor((width - 16) / columns)
            cellHeight: cellWidth + 68
            model: root.grid ? root.results : []
            QuickScroll { view: tiles; section: root.compact && !playlistSearch.text.trim() ? "grid" : "" }
            ScrollBar.vertical: QonicScrollBar { theme: root.theme }
            delegate: Column {
                id: tile
                objectName: "playlistTile"
                required property var modelData
                readonly property bool selected: root.highlightedPlaylist === String(modelData.playlistId)
                width: tiles.cellWidth - 14
                spacing: 5
                AppButton {
                    objectName: "openPlaylistTile"
                    theme: root.theme
                    width: tile.width
                    height: width
                    padding: 0
                    Accessible.name: "打开歌单 " + tile.modelData.name
                    selected: tile.selected
                    onClicked: {
                        root.presentationState.setSelectedItem("playlist", String(tile.modelData.playlistId))
                        root.libraryViewModel.selectPlaylist(tile.modelData.playlistId)
                    }
                    contentItem: PlaylistCover {
                        theme: root.theme
                        objectName: "playlistGridCover"
                        paths: root.covers[tile.modelData.playlistId] || []
                        decodeSize: root.compact ? 280 : 480
                        Rectangle {
                            anchors.fill: parent
                            visible: tile.selected
                            radius: parent.radius
                            color: "transparent"
                            border.color: root.theme.accent
                            border.width: 2
                        }
                    }
                }
                Label {
                    width: parent.width
                    text: (root.drafts[tile.modelData.playlistId] ? "• 未保存  " : "") + tile.modelData.name
                    QonicTip { message: parent.text; theme: root.theme; requested: tileHover.hovered && parent.truncated }
                    HoverHandler { id: tileHover }
                    elide: Text.ElideRight
                    color: tile.selected ? root.theme.accent : root.theme.primaryText
                    font.weight: Font.DemiBold
                }
                RowLayout {
                    width: parent.width
                    spacing: 2
                    Label {
                        Layout.fillWidth: true
                        color: root.theme.secondaryText
                        text: tile.modelData.trackCount + " 首"
                    }
                    AppButton {
                        objectName: "playPlaylistTile"
                        text: "播放"
                        iconOnly: true
                        glyph: "play"
                        Accessible.name: "播放歌单"
                        QonicTip { message: parent.Accessible.name; theme: root.theme; requested: parent.hovered }
                        Layout.preferredWidth: root.compact ? 34 : 50
                        quiet: true
                        enabled: tile.modelData.trackCount > 0
                        theme: root.theme
                        onClicked: root.libraryViewModel.playPlaylist(tile.modelData.playlistId)
                    }
                    AppButton {
                        text: "删除"
                        iconOnly: true
                        glyph: "trash"
                        Accessible.name: "删除歌单"
                        QonicTip { message: parent.Accessible.name; theme: root.theme; requested: parent.hovered }
                        Layout.preferredWidth: root.compact ? 34 : 50
                        quiet: true

                        theme: root.theme
                        onClicked: confirmRemoval.ask("playlist", tile.modelData.playlistId,
                            "删除歌单“" + tile.modelData.name + "”？源文件不会删除。")
                    }
                }
            }
        }

        QonicListView {
            id: playlistList
            objectName: "libraryPlaylistList"
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: root.collection && !root.grid && count > 0
            model: root.grid ? [] : root.results
            QuickScroll { view: playlistList; section: root.compact && !playlistSearch.text.trim() ? "list" : "" }
            spacing: root.theme.spaceXs
            theme: root.theme
            delegate: Rectangle {
                id: playlistRow
                objectName: "playlistRow"
                required property var modelData
                width: playlistList.safeContentWidth
                height: root.theme.libraryGroupRowHeight
                radius: root.theme.rowRadius
                readonly property bool selected: root.highlightedPlaylist === String(modelData.playlistId)
                color: selected ? root.theme.selectedRowFill(playlistMouse.containsMouse, playlistMouse.pressed, false)
                       : playlistMouse.pressed ? root.theme.pressed
                         : playlistMouse.containsMouse ? root.theme.hover : "transparent"
                Accessible.role: Accessible.ListItem
                Accessible.name: modelData.name
                Accessible.selectable: true
                Accessible.selected: selected
                Rectangle {
                    objectName: "playlistSelectionMark"
                    visible: playlistRow.selected
                    anchors.left: parent.left
                    anchors.leftMargin: root.theme.spaceXs
                    anchors.verticalCenter: parent.verticalCenter
                    width: 3
                    height: 22
                    radius: 2
                    color: root.theme.accent
                }
                RowLayout {
                    id: playlistRowContent
                    objectName: "playlistRowContent"
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.leftMargin: root.theme.spaceMd
                    anchors.rightMargin: root.theme.spaceMd
                    height: root.theme.controlHeight
                    PlaylistCover {
                        theme: root.theme
                        objectName: "playlistRowCover"
                        Layout.preferredWidth: 36
                        Layout.preferredHeight: 36
                        paths: root.covers[playlistRow.modelData.playlistId] || []
                        decodeSize: 80
                    }
                    Label {
                        objectName: "playlistNameLabel"
                        QonicTip { message: parent.text; theme: root.theme; requested: nameHover.hovered && parent.truncated }
                        HoverHandler { id: nameHover }
                        Layout.fillWidth: true
                        Layout.preferredHeight: playlistRowContent.height
                        Layout.alignment: Qt.AlignVCenter
                        text: (root.drafts[playlistRow.modelData.playlistId] ? "• 未保存  " : "") + modelData.name
                        color: playlistRow.selected ? root.theme.accent : root.theme.primaryText
                        font.weight: playlistRow.selected ? Font.DemiBold : Font.Normal
                        font.pixelSize: root.compact ? root.theme.typeControl : root.theme.typeBody
                        verticalAlignment: Text.AlignVCenter
                        elide: Text.ElideRight
                    }
                    Label {
                        objectName: "playlistTrackCountLabel"
                        Layout.preferredHeight: playlistRowContent.height
                        Layout.alignment: Qt.AlignVCenter
                        text: modelData.trackCount + " 首"
                        color: root.theme.secondaryText
                        font.pixelSize: root.theme.typeMetadata
                        verticalAlignment: Text.AlignVCenter
                    }
                    AppButton {
                        id: playlistPlay
                        objectName: "playlistPlayButton"
                        Layout.preferredWidth: 44
                        enabled: modelData.trackCount > 0
                        Layout.preferredHeight: playlistRowContent.height
                        Layout.alignment: Qt.AlignVCenter
                        text: "播放"
                        iconOnly: true
                        glyph: "play"
                        Accessible.name: "播放歌单"
                        QonicTip { message: parent.Accessible.name; theme: root.theme; requested: parent.hovered }
                        quiet: true
                        theme: root.theme
                        onClicked: root.libraryViewModel.playPlaylist(modelData.playlistId)
                    }
                    AppButton {
                        objectName: "playlistDeleteButton"
                        visible: !root.compact
                        Layout.preferredHeight: playlistRowContent.height
                        Layout.alignment: Qt.AlignVCenter
                        text: "删除"
                        iconOnly: true
                        glyph: "trash"
                        Accessible.name: "删除歌单"
                        QonicTip { message: parent.Accessible.name; theme: root.theme; requested: parent.hovered }
                        quiet: true
                        theme: root.theme
                        onClicked: confirmRemoval.ask("playlist", modelData.playlistId,
                                                       "删除歌单“" + modelData.name + "”及其 " + modelData.trackCount + " 条记录？源文件不会删除。")
                    }
                }
                MouseArea {
                    id: playlistMouse
                    anchors.fill: parent
                    anchors.rightMargin: parent.width - playlistRowContent.x - playlistPlay.x
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: {
                        root.presentationState.setSelectedItem("playlist", String(modelData.playlistId))
                        if (root.compact)
                            root.libraryViewModel.selectPlaylist(modelData.playlistId)
                    }
                    onDoubleClicked: root.libraryViewModel.selectPlaylist(modelData.playlistId)
                }
            }
        }

        Label {
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: (root.isTrackLocation && root.trackModel.length === 0)
                     || (root.isGroupLocation
                         && !root.collectionDetailActive
                         && root.groupModel.length === 0)
                     || (root.collection && root.results.length === 0)
            text: root.collection && playlistSearch.text.trim() ? "没有匹配的歌单"
                  : root.location === "player" && (root.compact ? root.quickQuery : root.libraryViewModel.searchQuery)
                  ? "没有匹配的歌曲，试试其他关键词"
                  : root.location === "player"
                  ? (root.compact ? "请在音乐库添加本地歌曲" : "音乐库为空，请先添加音乐文件夹")
                  : "这里还没有内容"
            color: root.theme.secondaryText
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            wrapMode: Text.Wrap
        }
    }
}
