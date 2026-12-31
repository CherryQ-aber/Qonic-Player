import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Popup {
    id: popup
    objectName: "globalResultsPopup"
    required property var theme
    required property var field
    required property var library
    required property var catalog
    required property var player
    signal dismissed()
    signal libraryRequested(bool online, string text, string section, int selected, int first,
                            string key, string anchor, bool detail)
    parent: field
    popupType: Popup.Item
    modal: false
    focus: false
    closePolicy: Popup.CloseOnPressOutsideParent | Popup.CloseOnEscape
    padding: 12
    margins: 12
    x: Math.round((field.width - width) / 2)
    y: field.height + 9
    width: Math.min(528, field.Window.width - 24)
    property real bottomLimit: field.Window.height
    height: Math.min(field.Window.height - 112, 24 + body.implicitHeight,
                     Math.max(144, bottomLimit - field.mapToItem(null, 0, y).y))
    background: PanelSurface {
        objectName: "globalSearchMaterial"
        overContent: true
        paletteTheme: popup.theme
    }
    enter: Transition {
        NumberAnimation { property: "opacity"; from: 0; to: 1; duration: popup.theme.feedbackMs }
    }

    readonly property bool remote: field.online
    QonicMenu {
        id: editMenu
        theme: popup.theme
        property var choice: null
        SourceAddItem {
            objectName: "globalAddToPlaylist"
            editSource: "global_search"
            theme: popup.theme
            record: editMenu.choice
        }
    }
    readonly property var provider: remote ? catalog : library
    readonly property bool needsEnable: remote && (!catalog || !catalog.enabled)
    readonly property var state: provider && provider.lookupResults || ({})
    readonly property var rows: state.rows || []
    property string query: ""
    property string category: "track"
    property bool returning: false
    property int returnDepth: 0
    property real savedScroll: 0
    property string feedback: ""
    // A delayed online failure belongs to the audition that started it, not the next query.
    property int auditionIntent: -1
    readonly property var playback: remote && catalog ? catalog.qualityState : null
    readonly property string auditionMessage: playback && playback.intent === auditionIntent
        ? playback.message || "" : ""
    readonly property string deliveryNote: playback && playback.intent === auditionIntent
        ? playback.deliveryNote || "" : ""
    readonly property bool pending: debounce.running || !!state.loading
    // ListView can auto-select row zero as its model arrives. A search submission
    // must never start playback before the user actually picks a result.
    property int currentIndex: -1
    readonly property bool hasSelection: popup.currentIndex >= 0 && popup.currentIndex < rows.length
    readonly property int rowHeight: 45
    readonly property bool paged: !!state.more || state.page > 0

    function hit(scenePos) {
        const p = background.mapFromItem(null, scenePos.x, scenePos.y)
        return background.contains(p)
    }
    function reset() {
        debounce.stop()
        if (provider && provider.cancelLookup) provider.cancelLookup()
        query = ""
        auditionIntent = -1
        feedback = ""
        popup.currentIndex = -1
    }
    function dismiss() {
        returning = false
        close()
        dismissed()
    }
    function inLibrary(detail = false) {
        const text = field.text.trim()
        if (!text || !provider) return
        if (needsEnable) { submit(); return }
        const first = Math.max(0, Math.floor((results.contentY - results.originY) / rowHeight))
        const selected = hasSelection && text === state.query ? currentIndex : -1
        const key = !remote && selected >= 0 ? rows[selected].trackId : ""
        const anchor = !remote && first < rows.length && text === state.query ? rows[first].trackId : ""
        libraryRequested(remote, text, remote ? category : "track", selected, first, key, anchor, detail)
        dismiss()
    }
    function openRelated(index, credit, albumKey) {
        if (!remote || !catalog || pending) return
        if (!catalog.artist) {
            popup.currentIndex = index
            const song = rows[index].kind === "track"
            const origin = catalog
            inLibrary(true)
            if (song && origin && origin.state.selected === index)
                origin.openRelated(index, albumKey ? "album" : "artist", credit)
            return
        }
        popup.currentIndex = index
        savedScroll = results.contentY - results.originY
        returnDepth = catalog.artist.state.depth || 0
        returning = true
        if (albumKey) catalog.lookupAlbum(index, albumKey)
        else catalog.lookupArtist(index, credit)
        if (!catalog.artist.state.active) { dismiss(); return }
        if (catalog.artist.state.depth <= returnDepth) returning = false
        close()
    }
    Connections {
        target: popup.catalog && popup.catalog.artist || null
        function onAbandoned() {
            if (popup.returning) { popup.returning = false; popup.reset() }
        }
        function onPopped(depth) {
            if (popup.returning && popup.returnDepth === depth) popup.restoreArtistSearch()
        }
        function onReturned() { popup.restoreArtistSearch() }
    }
    function restoreArtistSearch() {
        if (!popup.returning) return
        popup.returning = false
        if (!popup.state.query || popup.state.query !== popup.query) return
        popup.open()
        popup.field.forceActiveFocus()
        Qt.callLater(() => { results.contentY = results.originY + popup.savedScroll })
    }
    function search(page) {
        debounce.stop()
        auditionIntent = -1
        feedback = ""
        popup.currentIndex = -1
        if (!needsEnable && query && provider) {
            if (remote && catalog.lookupCategory) catalog.lookupCategory(query, page, category)
            else provider.lookupTracks(query, page)
        }
    }
    function submit() {
        returning = false
        const value = field.text.trim()
        if (!value || !provider) { close(); return }
        query = value
        if (!visible) open()
        field.forceActiveFocus()
        search(0)
    }
    function edited() {
        if (returning) { returning = false; reset() }
        if (remote || !field.text.trim()) { close(); return }
        // A local edit is debounced. Remote searches only run on explicit submission.
        reset()
        query = field.text.trim()
        if (!visible) open()
        debounce.restart()
    }
    function move(delta) {
        if (!rows.length) return
        const old = popup.currentIndex
        popup.currentIndex = old < 0 ? (delta < 0 ? rows.length - 1 : 0)
            : Math.min(rows.length - 1, Math.max(0, old + delta))
        results.positionViewAtIndex(popup.currentIndex, ListView.Contain)
    }
    function activate(index, append) {
        if (!visible || pending || index < 0 || index >= rows.length) return
        const row = rows[index]
        if (remote && row.kind !== "track") {
            popup.currentIndex = index
            if (row.kind === "artist") openRelated(index, -1)
            else inLibrary(true)
            return
        }
        auditionIntent = -1
        const previousIntent = playback ? playback.intent : -1
        popup.currentIndex = index
        if (remote && !row.checkable) {
            feedback = row.reason || "当前录音不可播放"
            return
        }
        const ok = remote ? catalog.playLookup(index, append)
                 : append ? library.addTrackToQueue(row.trackId)
                 : library.playVisibleCollectionFrom(rows.map(r => r.trackId), row.trackId)
        if (remote && !append && playback && previousIntent !== playback.intent)
            auditionIntent = playback.intent
        // Auditioning another song must keep the query, page and scroll offset.
        feedback = ok ? (append ? "已加入队列" : "")
                      : (append ? "未重复加入或当前不可用" : "当前歌曲无法播放")
        field.forceActiveFocus()
    }
    function asTrack(row) {
        if (remote) return row
        const seconds = Math.floor((row.durationMs || 0) / 1000)
        const duration = seconds > 0 ? Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0") : "—"
        return {kind: "track", recordingKey: row.trackId, title: row.title, artist: row.artist, album: row.album, duration: duration,
                checkable: !row.availability, reason: row.availability}
    }
    onCurrentIndexChanged: {
        // A rejected audition must not look like a failure of the new selection.
        auditionIntent = -1
        feedback = ""
    }
    onClosed: if (!returning) reset()
    onRowsChanged: {
        if (!results) return
        popup.currentIndex = -1
        results.positionViewAtBeginning()
    }
    Timer { id: debounce; interval: 100; onTriggered: popup.search(0) }

    contentItem: ColumnLayout {
        id: body
        objectName: "globalResults"
        spacing: 6
        RowLayout {
            Layout.fillWidth: true
            Layout.leftMargin: 8
            Label {
                text: popup.remote && popup.catalog ? popup.catalog.sourceName : "本地音乐库"
                textFormat: Text.PlainText
                Layout.maximumWidth: popup.width * .34
                elide: Text.ElideRight
                color: popup.theme.primaryText
                font.pixelSize: popup.theme.typeBody
                font.weight: Font.DemiBold
            }
            Label {
                Layout.fillWidth: true
                objectName: "globalSearchStatus"
                textFormat: Text.PlainText
                text: popup.auditionMessage || popup.deliveryNote || popup.feedback || (popup.pending ? "正在搜索…" : popup.rows.length
                    ? (popup.paged ? "第 " + (popup.state.page + 1) + " 页 · " : "") + popup.rows.length
                      + (popup.remote && popup.category !== "track" ? " 项" : " 首") : "")
                elide: Text.ElideRight
                color: popup.auditionMessage && !popup.playback.busy ? popup.theme.error
                     : popup.feedback ? popup.theme.accent : popup.theme.secondaryText
                font.pixelSize: popup.theme.typeMetadata
                HoverHandler { id: auditionHover }
                QonicTip {
                    theme: popup.theme
                    requested: auditionHover.hovered && parent.truncated
                    message: parent.text
                }
            }
            AppButton {
                objectName: "cancelGlobalBuffering"
                implicitHeight: 30
                visible: !!(popup.playback && popup.playback.busy && popup.playback.intent === popup.auditionIntent)
                theme: popup.theme
                text: "取消缓冲"
                onClicked: popup.catalog.cancelPlaybackRequest()
            }
            AppButton {
                objectName: "closeGlobalResults"
                theme: popup.theme
                glyph: "close"
                quiet: true
                iconOnly: true
                implicitWidth: 30
                implicitHeight: 30
                Accessible.name: "关闭搜索结果"
                onClicked: popup.dismiss()
            }
        }
        Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: popup.theme.hairline }
        RowLayout {
            visible: popup.remote && !popup.needsEnable
            Layout.fillWidth: true
            spacing: 4
            Repeater {
                model: popup.remote && popup.catalog ? popup.catalog.searchCategories : []
                delegate: AppButton {
                    required property var modelData
                    objectName: "lookupCategory-" + modelData.key
                    theme: popup.theme
                    focusPolicy: Qt.NoFocus
                    text: modelData.label
                    quiet: true
                    selected: popup.category === modelData.key
                    implicitWidth: Math.min(64, (popup.width - 48) / 5)
                    implicitHeight: 28
                    onClicked: {
                        if (selected) return
                        popup.category = modelData.key
                        popup.search(0)
                    }
                }
            }
            Item { Layout.fillWidth: true }
        }
        Label {
            objectName: "globalSearchMessage"
            visible: !popup.rows.length
            Layout.fillWidth: true
            Layout.margins: 10
            wrapMode: Text.Wrap
            horizontalAlignment: Text.AlignHCenter
            font.pixelSize: popup.theme.typeControl
            color: popup.state.error ? popup.theme.error : popup.theme.secondaryText
            textFormat: Text.PlainText
            text: popup.needsEnable ? "本次启用后，提交的搜索词将发送给 " + field.sourceName + "。"
                  : popup.pending ? "正在搜索…" : popup.state.error || "没有匹配的结果"
        }
        RowLayout {
            visible: popup.needsEnable
            Layout.alignment: Qt.AlignHCenter
            Repeater {
                model: popup.needsEnable && popup.catalog ? popup.catalog.notices : []
                AppButton {
                    required property int index
                    required property string modelData
                    theme: popup.theme
                    text: modelData
                    quiet: true
                    onClicked: popup.catalog.openNotice(index)
                }
            }
            AppButton {
                objectName: "globalEnable"
                theme: popup.theme
                text: "启用并搜索"
                implicitWidth: 112
                selected: true
                onClicked: {
                    if (popup.catalog && popup.catalog.enableForLookup()) popup.submit()
                    else popup.feedback = "当前来源不可用"
                }
            }
        }
        ListView {
            id: results
            objectName: "globalResultList"
            visible: count > 0
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(Math.min(count, 8) * popup.rowHeight, popup.field.Window.height - 240)
            model: popup.rows
            clip: true
            currentIndex: popup.currentIndex
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: QonicScrollBar { theme: popup.theme }
            CoverViewport {
                view: results
                active: popup.visible && popup.remote
                stride: popup.rowHeight
                onRequested: (first, count) => {
                    if (popup.catalog && popup.catalog.showCoverWindow)
                        popup.catalog.showCoverWindow("lookup", first, count)
                }
            }
            delegate: ItemDelegate {
                id: row
                required property var modelData
                required property int index
                readonly property bool selected: popup.currentIndex === index
                readonly property bool inViewport: y + height > results.contentY && y < results.contentY + results.height
                readonly property bool playable: !popup.remote || !!modelData.checkable
                objectName: "globalResult-" + index
                width: results.width - 10
                height: popup.rowHeight
                padding: 0
                leftPadding: 8
                rightPadding: 4
                hoverEnabled: true
                focusPolicy: Qt.NoFocus
                Accessible.name: modelData.title + "，" + modelData.artist
                Accessible.selected: selected
                onClicked: { popup.currentIndex = index; popup.field.forceActiveFocus() }
                onDoubleClicked: popup.activate(index, false)
                TapHandler {
                    acceptedButtons: Qt.RightButton
                    enabled: popup.remote && row.modelData.kind === "track"
                    onTapped: point => {
                        // This popup had no window when the nested menu was constructed.
                        editMenu.parent = row.Overlay.overlay
                        editMenu.choice = row.modelData
                        editMenu.popupAtPoint(row, point.position.x, point.position.y)
                    }
                }
                background: Rectangle {
                    radius: popup.theme.rowRadius
                    color: row.selected ? popup.theme.selectedRowFill(row.hovered, row.pressed, true)
                           : popup.theme.glass ? popup.theme.interaction(row.hovered, row.pressed, false, false, true)
                           : row.hovered ? popup.theme.hover : "transparent"
                }
                contentItem: RowLayout {
                    spacing: 3
                    visible: row.inViewport
                    CatalogResultLine {
                        editSource: "global_search"
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        Layout.preferredWidth: 0
                        Layout.preferredHeight: 44
                        theme: popup.theme
                        rowIndex: row.index
                        activityCatalog: popup.catalog
                        delegateItem: row
                        onArtistChosen: credit => popup.openRelated(row.index, credit)
                        onAlbumChosen: popup.openRelated(row.index, -1, row.modelData.recordingKey)
                        record: popup.asTrack(row.modelData)
                        compact: true
                        columns: false
                        selected: row.selected
                        artwork: popup.remote ? (popup.player.sessionArtwork || ({}))[row.modelData.previewKey] || ""
                                              : row.modelData.artworkUrl || ""
                    }
                    SongRowActions {
                        visible: !popup.remote || (row.modelData.kind === "track" && !!popup.catalog
                                 && popup.catalog.features.playback)
                        theme: popup.theme
                        namePrefix: "global"
                        rowIndex: row.index
                        title: row.modelData.title
                        keepInputFocus: true
                        enabled: row.playable
                        onRequested: appendOnly => popup.activate(row.index, appendOnly)
                    }
                }
            }
        }
        RowLayout {
            objectName: "globalSearchFooter"
            visible: popup.rows.length > 0 || popup.paged
            Layout.fillWidth: true
            Layout.leftMargin: 8
            Label {
                Layout.fillWidth: true
                text: "↑ ↓ 选择    回车" + (popup.remote && popup.category !== "track" ? "打开" : "播放") + "    Esc 关闭"
                color: popup.theme.secondaryText
                font.pixelSize: popup.theme.typeMetadata
            }
            AppButton {
                objectName: "globalPrev"
                visible: popup.paged
                enabled: popup.state.page > 0 && !popup.pending
                theme: popup.theme
                implicitHeight: 28
                implicitWidth: 65
                text: "上一页"
                quiet: true
                onClicked: { popup.field.forceActiveFocus(); popup.search(popup.state.page - 1) }
            }
            AppButton {
                objectName: "globalNext"
                visible: popup.paged
                enabled: !!popup.state.more && !popup.pending
                theme: popup.theme
                implicitHeight: 28
                implicitWidth: 65
                text: "下一页"
                quiet: true
                onClicked: { popup.field.forceActiveFocus(); popup.search(popup.state.page + 1) }
            }
        }
        AppButton {
            objectName: "globalOpenLibrary"
            visible: !!popup.query && !popup.needsEnable
            Layout.fillWidth: true
            theme: popup.theme
            implicitHeight: 32
            text: "在音乐库中查看全部结果    Ctrl + Enter"
            glyph: "library"
            focusPolicy: Qt.NoFocus
            onClicked: popup.inLibrary()
        }
    }
}
