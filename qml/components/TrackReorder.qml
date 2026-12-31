import QtQuick

// The viewport owns the grab: scrolling can recycle the original delegate.
MouseArea {
    id: grab
    required property var view
    required property var player
    required property var moveItem
    readonly property int stride: view.theme.libraryTrackRowHeight + view.spacing
    parent: grab.view
    z: 4
    width: grab.view.safeContentWidth
    height: grab.view.height
    preventStealing: true
    cursorShape: pressed ? Qt.ClosedHandCursor : Qt.ArrowCursor
    property int sourceIndex: -1
    property real startY: 0
    property real offsetY: 0
    property bool moving: false
    property var song: ({})
    readonly property bool inside: mouseX >= 0 && mouseX < width && mouseY >= 0 && mouseY < height
    readonly property int destination: moving && inside
        ? Math.max(0, Math.min(grab.view.count - 1, Math.floor(
            (grab.view.contentY - grab.view.originY + mouseY + grab.view.spacing / 2) / grab.stride)))
        : -1

    function reset() {
        moving = false
        sourceIndex = -1
        song = ({})
        if (activeFocus && visible) grab.view.forceActiveFocus()
    }
    function shift(i) {
        if (destination < 0) return 0
        if (sourceIndex < i && i <= destination) return -1
        if (destination <= i && i < sourceIndex) return 1
        return 0
    }
    onPressed: mouse => {
        const row = grab.view.itemAt(mouse.x, mouse.y + grab.view.contentY)
        if (!row || !row.reorderHandle.contains(row.reorderHandle.mapFromItem(grab, mouse.x, mouse.y))) {
            mouse.accepted = false
            return
        }
        grab.view.stopWheelAnimation()
        grab.view.cancelFlick()
        forceActiveFocus()
        sourceIndex = row.index
        startY = mouse.y
        offsetY = mouse.y + grab.view.contentY - row.y
        song = {trackId: row.trackId, title: row.title, artist: row.artist,
                artworkUrl: row.artworkUrl, album: row.album, durationMs: row.durationMs,
                favorite: row.favorite, compact: row.compactDensity, centerRowNumber: row.centerRowNumber}
    }
    onPositionChanged: mouse => {
        if (sourceIndex >= 0 && Math.abs(mouse.y - startY) >= Qt.styleHints.startDragDistance)
            moving = true
    }
    onCanceled: reset()
    onReleased: {
        const from = sourceIndex
        const to = destination
        const offset = grab.view.contentY - grab.view.originY
        reset()
        if (from < 0 || to < 0 || from === to || !enabled) return
        // Publish only once. The view model replaces its list on structural edits.
        if (moveItem(from, to)) {
            grab.view.forceLayout()
            grab.view.currentIndex = to
            grab.view.contentY = grab.view.originY + offset
            grab.view.positionViewAtIndex(to, ListView.Contain)
        }
    }
    Connections {
        target: grab.view
        function onModelChanged() { grab.reset() }
    }
    onEnabledChanged: if (!enabled) reset()
    onVisibleChanged: if (!visible) grab.reset()
    Keys.onShortcutOverride: event => {
        if (grab.sourceIndex >= 0 && event.key === Qt.Key_Escape) event.accepted = true
    }
    Keys.onEscapePressed: event => {
        event.accepted = grab.sourceIndex >= 0
        if (event.accepted) grab.reset()
    }
    Timer {
        readonly property real edge: Math.min(grab.stride, grab.height / 4)
        readonly property real speed: grab.mouseY < edge ? (grab.mouseY - edge) / edge
            : grab.mouseY > grab.height - edge ? (grab.mouseY - grab.height + edge) / edge : 0
        running: grab.moving && grab.inside && speed !== 0
        interval: 16
        repeat: true
        onTriggered: {
            const top = grab.view.originY
            const end = top + Math.max(0, grab.view.contentHeight - grab.view.height)
            grab.view.contentY = Math.max(top, Math.min(end, grab.view.contentY + speed * 12))
        }
    }
    Loader {
        objectName: grab.objectName + "Preview"
        parent: grab.view
        z: 3
        enabled: false
        active: grab.destination >= 0
        width: grab.view.safeContentWidth
        y: Math.max(0, Math.min(grab.height - height, grab.mouseY - grab.offsetY))
        sourceComponent: LibraryTrackRow {
            theme: grab.view.theme
            trackId: grab.song.trackId
            title: grab.song.title
            artist: grab.song.artist
            artworkUrl: grab.song.artworkUrl
            album: grab.song.album
            durationMs: grab.song.durationMs
            favorite: grab.song.favorite
            compactDensity: grab.song.compact
            rowNumber: grab.destination + 1
            centerRowNumber: grab.song.centerRowNumber
            current: grab.player.currentTrackId === trackId
            currentStatus: current ? grab.player.currentTrackStatus : ""
            albumColumnVisible: width >= theme.libraryAlbumColumnThreshold
            durationColumnVisible: width >= theme.libraryDurationColumnThreshold
            color: theme.surface
            located: true
            reorderable: true
        }
    }
}
