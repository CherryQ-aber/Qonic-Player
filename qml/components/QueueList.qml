import QtQuick

QonicListView {
    id: trackList
    readonly property var sourceAccount: typeof externalCatalog !== "undefined" && externalCatalog && externalCatalog.musicSources ? externalCatalog.musicSources.platform : null
    required property var viewModel
    required property var presentationState
    required property var desktop
    required property var ecosystem
    property bool sessionPanel: false
    readonly property bool reorderAllowed: !viewModel.queueSearchQuery
    property bool restoring: true
    function restorePosition() {
        if (!visible || !viewModel) return
        forceLayout()
        if (count && viewModel.queuePosition) {
            const at = viewModel.queuePosition(objectName)
            contentY = originY + Math.min(at * wheelStep, Math.max(0, contentHeight - height))
        }
        restoring = false
    }
    function rememberPosition() {
        if (restoring || !visible || !count || !viewModel || !viewModel.rememberQueuePosition) return
        const row = Math.max(0, contentY - originY) / wheelStep
        viewModel.rememberQueuePosition(objectName, Math.floor(row), row % 1)
    }
    onContentYChanged: if (!restoring) Qt.callLater(rememberPosition)
    onVisibleChanged: {
        restoring = true
        if (visible) Qt.callLater(restorePosition)
    }
    Component.onCompleted: Qt.callLater(restorePosition)

    CoverViewport {
        view: trackList
        stride: trackList.wheelStep
        onRequested: (first, count) => {
            if (trackList && trackList.viewModel && trackList.viewModel.showQueueWindow)
                trackList.viewModel.showQueueWindow(first, count)
        }
    }

    Text {
        parent: trackList
        anchors.centerIn: parent
        visible: trackList.count === 0 && trackList.viewModel.queueCount > 0
        text: "没有匹配的歌曲"
        color: trackList.theme.secondaryText
    }
    TrackLocateButton {
        objectName: "locateQueueTrackButton"
        parent: trackList
        view: trackList
        theme: trackList.theme
        hasGrip: grab.enabled
        reserveHeart: trackList.visible && trackList.viewModel.queueHasSourceActions === true
        enabled: trackList.viewModel.currentQueueIndex >= 0
        onClicked: {
            const player = trackList.viewModel
            if (player.queueSearchQuery) player.setQueueSearchQuery("")
            trackList.stopWheelAnimation()
            trackList.cancelFlick()
            trackList.forceLayout()
            trackList.currentIndex = player.currentQueueIndex
            trackList.positionViewAtIndex(trackList.currentIndex, ListView.Center)
            trackList.forceActiveFocus()
        }
    }

    TrackReorder {
        id: grab
        objectName: "queueReorderGesture"
        view: trackList
        player: trackList.viewModel
        enabled: trackList.reorderAllowed && trackList.count > 1
        moveItem: (from, to) => trackList.viewModel.moveQueueItem(from, to)
    }

    Keys.onReturnPressed: if (currentItem) viewModel.playQueueIndex(currentItem.modelData.index)
    spacing: trackList.theme.spaceXs
    wheelStep: trackList.theme.libraryTrackRowHeight + spacing
    model: trackList.visible ? (trackList.viewModel.queueRows || trackList.viewModel.filteredQueueItems) : []
    activeFocusOnTab: true
    Keys.onUpPressed: currentIndex = Math.max(0, currentIndex - 1)
    Keys.onDownPressed: currentIndex = Math.min(
        trackList.viewModel.filteredQueueCount - 1, currentIndex + 1)
    Keys.onPressed: function(event) {
        if (event.key === Qt.Key_F10
                && (event.modifiers & Qt.ShiftModifier)
                && currentIndex >= 0) {
            currentItem.openQueueTrackContextMenu(
                "keyboard", 0, 0, currentItem)
            event.accepted = true
        }
    }

    delegate: LibraryTrackRow {
        id: trackRow
        editSource: "queue"
        objectName: "queueLibraryTrackRow"
        required property var modelData
        required property int index
        function openQueueTrackContextMenu(
            placement, localX, localY, anchorItem) {
            const anchor = anchorItem || trackRow
            if (placement === "point")
                queueTrackMenu.popupAtPoint(anchor, localX, localY)
            else
                queueTrackMenu.popupAtAnchor(anchor)
        }
        width: trackList.safeContentWidth
        theme: trackList.theme
        trackId: modelData.trackId
        artworkUrl: modelData.artworkUrl
        function loadCover() {
            // A reorder or panel close can retire this delegate before callLater.
            if (trackList && trackList.visible && modelData && trackList.viewModel
                    && trackList.viewModel.requestQueueCover) {
                artworkUrl = modelData.artworkUrl
                trackList.viewModel.requestQueueCover(modelData.index, modelData.trackId)
            }
        }
        Component.onCompleted: Qt.callLater(loadCover)
        onModelDataChanged: Qt.callLater(loadCover)
        Connections {
            target: trackList.viewModel
            function onQueueCoverReady(key, path, url) {
                if (trackRow.modelData && key === trackRow.modelData.trackId && path === trackRow.modelData.filePath)
                    trackRow.artworkUrl = url
            }
        }
        title: modelData.title
        artist: (modelData.sourceUnavailable ? "来源暂不可用 · " : "") + modelData.artist
        artistLinks: modelData.artistLinks || []
        onArtistChosen: credit => {
            if (sourceAccount)
                sourceAccount.trackArtist(modelData.trackId, credit)
        }
        album: modelData.album
        albumLink: !!modelData.hasAlbum
        onAlbumChosen: {
            if (sourceAccount)
                sourceAccount.trackAlbum(modelData.trackId)
        }
        durationMs: modelData.durationMs
        reorderGesture: grab
        reorderIndex: index
        rowNumber: modelData.index + 1 + reorderOffset
        centerRowNumber: true
        current: trackList.viewModel.currentTrackId === modelData.trackId
        currentStatus: current ? trackList.viewModel.currentTrackStatus : ""
        menuTarget: queueTrackMenu.visible
        keyboardTarget: trackList.activeFocus && ListView.isCurrentItem
        selected: trackList.sessionPanel ? !grab.moving && ListView.isCurrentItem && trackList.activeFocus
                  : trackList.presentationState.selectedItemType === "track"
                  && trackList.presentationState.selectedItemId === modelData.trackId
        reorderable: trackList.reorderAllowed && trackList.count > 1
        albumColumnVisible: trackList.safeContentWidth
                            >= trackList.theme.libraryAlbumColumnThreshold
        durationColumnVisible: trackList.safeContentWidth
                               >= trackList.theme.libraryDurationColumnThreshold
        onRowClicked: function(button, localX, localY) {
            trackList.currentIndex = index
            if (!trackList.sessionPanel)
                trackList.presentationState.setSelectedItem("track", modelData.trackId)
            if (button === Qt.RightButton)
                trackRow.openQueueTrackContextMenu(
                    "point", localX, localY, trackRow)
        }
        onRowDoubleClicked: trackList.viewModel.playQueueIndex(modelData.index)
        onMoreRequested: function(anchorItem) {
            trackRow.openQueueTrackContextMenu(
                "anchor", 0, 0, anchorItem)
        }
        QonicMenu {
            id: queueTrackMenu
            objectName: "queueTrackContextMenu"
            onClosed: if (trackList.visible) trackList.forceActiveFocus()
            theme: trackList.theme
            QonicMenuItem {
                theme: trackList.theme
                glyph: "play"
                text: "立即播放"
                onTriggered: trackList.viewModel.playQueueIndex(modelData.index)
            }
            SourceAddItem {
                objectName: "queueAddToPlaylist"
                editSource: "queue"
                theme: trackList.theme
                record: trackRow.modelData
            }
            QonicMenuSeparator { theme: trackList.theme }
            QonicMenuItem {
                theme: trackList.theme
                glyph: "moveUp"
                text: "上移"
                enabled: trackList.reorderAllowed && modelData.canMoveUp
                onTriggered: trackList.viewModel.moveQueueItem(
                    modelData.index, modelData.index - 1)
            }
            QonicMenuItem {
                theme: trackList.theme
                glyph: "moveDown"
                text: "下移"
                enabled: trackList.reorderAllowed && modelData.canMoveDown
                onTriggered: trackList.viewModel.moveQueueItem(
                    modelData.index, modelData.index + 1)
            }
            QonicMenuSeparator { theme: trackList.theme; visible: locateTrack.visible }
            QonicMenuItem {
                id: locateTrack
                theme: trackList.theme
                visible: !!modelData.filePath
                enabled: visible
                glyph: "folders"
                text: "在资源管理器中显示"
                onTriggered: trackList.desktop.showInExplorer(
                    modelData.filePath)
            }
            QonicMenuSeparator { theme: trackList.theme }
            QonicMenuItem {
                theme: trackList.theme
                glyph: "remove"
                text: "从队列移除"
                onTriggered: trackList.viewModel.removeQueueIndex(modelData.index)
            }
        }
    }
}
