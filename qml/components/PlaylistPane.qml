import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: root
    required property var theme
    required property var catalog
    required property var browser
    property string editSource: "playlist"
    property var artwork: ({})
    property bool compact: false
    property real sourceWidth: 0
    property bool standalone: true
    property bool tools: true
    property string searchHint: narrow ? "歌单内搜索" : "搜索此歌单中的歌曲、歌手或专辑"
    readonly property var info: browser.state
    readonly property bool narrow: compact || width < 550
    readonly property bool columns: !narrow && width >= 760
    readonly property int edge: narrow ? 4 : theme.spaceMd
    property bool initialized: false
    property var attachedBrowser: null
    signal back()
    spacing: narrow ? 4 : theme.spaceSm

    function focusSearch() {
        filter.forceActiveFocus()
        filter.selectAll()
        return true
    }
    function restoreSearch(query) {
        // Indexing can move the list while the editor still owns an unsent draft.
        if (filter.inputMethodComposing) filter.clear()
        if (filter.text !== query) filter.text = query
        debounce.stop()
    }
    function clearSearch() {
        browser.search("")
        songs.forceActiveFocus()
    }
    function resume() {
        if (!initialized || !browser) return
        if (attachedBrowser && attachedBrowser !== browser) attachedBrowser.setVisible(false)
        attachedBrowser = browser
        browser.setVisible(visible)
        if (visible) {
            restoreSearch(browser.state.query)
            songs.restore(info.scroll, -1)
        } else {
            debounce.stop()
            actions.close()
            details.close()
        }
    }
    onVisibleChanged: resume()
    onBrowserChanged: resume()
    Component.onCompleted: { initialized = true; resume() }
    Component.onDestruction: if (attachedBrowser) attachedBrowser.setVisible(false)
    Connections {
        target: root.browser
        function onBackRequested() { root.back() }
        function onSearchRestored(query) { root.restoreSearch(query) }
        function onReposition(y, index) {
            actions.close()
            details.close()
            songs.restore(y, index)
        }
    }
    SourcePlaylistHeader {
        id: heading
        visible: !root.narrow && root.standalone
        Layout.fillWidth: true
        sourceWidth: root.sourceWidth
        theme: root.theme
        account: root.browser
        coverPaths: [root.browser.playlistImages.cover || root.artwork[root.browser.playlistImages.key] || ""]
        onReturnRequested: root.back()
    }
    RowLayout {
        visible: root.narrow && root.standalone
        Layout.fillWidth: true
        Layout.rightMargin: root.sourceWidth
        spacing: root.theme.spaceXs
        AppButton {
            objectName: "compactPlaylistBack"
            theme: root.theme
            glyph: "back"
            quiet: true
            iconOnly: true
            implicitWidth: implicitHeight
            Accessible.name: "返回歌单列表"
            onClicked: root.back()
        }
        Label {
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            textFormat: Text.PlainText
            text: root.info.title
            elide: Text.ElideRight
            color: root.theme.primaryText
            font.pixelSize: root.theme.typeControl
            font.weight: Font.DemiBold
        }
        SourceSubscribe {
            objectName: "compactPlaylistSubscribe"
            theme: root.theme
            iconOnly: true
            playlistKey: root.info.subscriptionKey || ""
        }
        AppButton {
            objectName: "compactPlaylistPlay"
            theme: root.theme
            glyph: "play"
            iconOnly: true
            implicitWidth: implicitHeight
            Accessible.name: "播放全部"
            enabled: !!root.info.canUseSongs
            onClicked: root.browser.playCollection(false)
            QonicTip { theme: root.theme; message: "播放全部" }
        }
        AppButton {
            theme: root.theme
            glyph: "queueAdd"
            iconOnly: true
            implicitWidth: implicitHeight
            Accessible.name: "全部加入队列"
            enabled: !!root.info.canUseSongs
            onClicked: root.browser.playCollection(true)
            QonicTip { theme: root.theme; message: "全部加入队列" }
        }
    }
    RowLayout {
        visible: root.tools || root.info.error
        Layout.fillWidth: true
        spacing: root.theme.spaceSm
        LibrarySearchField {
            id: filter
            objectName: "playlistSearch"
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            implicitWidth: 0
            theme: root.theme
            maximumLength: 128
            rightPadding: clear.visible ? 36 : 8
            placeholderText: root.searchHint
            onTextEdited: {
                root.browser.cancelLocate()
                if (!inputMethodComposing) debounce.restart()
            }
            onInputMethodComposingChanged: {
                if (inputMethodComposing) {
                    debounce.stop()
                    root.browser.cancelLocate()
                } else if (root.visible && text.trim() !== root.info.query) debounce.restart()
            }
            onAccepted: if (!inputMethodComposing) root.browser.search(text)
            Keys.onShortcutOverride: event => {
                if (event.key === Qt.Key_Escape && (text || root.info.query)) event.accepted = true
            }
            Keys.onEscapePressed: event => {
                if (text || root.info.query) root.clearSearch()
                else event.accepted = false
            }
            Timer {
                id: debounce
                interval: 160
                onTriggered: if (root.visible && !filter.inputMethodComposing) root.browser.search(filter.text)
            }
            AppButton {
                id: clear
                objectName: "clearPlaylistSearch"
                visible: filter.text.length > 0
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                theme: root.theme
                glyph: "close"
                iconOnly: true
                quiet: true
                implicitWidth: 32
                implicitHeight: 32
                Accessible.name: "清空搜索"
                onClicked: root.clearSearch()
            }
        }
        AppButton {
            objectName: "playlistLocate"
            theme: root.theme
            glyph: "locate"
            text: "定位当前歌曲"
            Accessible.name: text
            iconOnly: root.narrow
            implicitWidth: iconOnly ? implicitHeight : 130
            enabled: root.info.size > 0
            onClicked: root.browser.locate()
            QonicTip { theme: root.theme; message: parent.text }
        }
        AppButton {
            visible: root.narrow || !root.standalone
            theme: root.theme
            glyph: "refresh"
            iconOnly: true
            quiet: true
            implicitWidth: implicitHeight
            Accessible.name: "刷新或继续读取"
            onClicked: root.browser.refresh()
        }
    }
    Item {
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.minimumHeight: 0
        clip: true
        CatalogResultLine {
            id: columns
            visible: root.columns && songs.count > 0
            x: root.edge + (root.info.batch ? 30 : 0)
            width: Math.max(0, songs.safeContentWidth - x - root.edge)
            height: visible ? 24 : 0
            theme: root.theme
            compact: false
            columns: true
            withActions: !root.info.batch
        }
        Label {
            visible: !songs.count
            anchors.centerIn: parent
            width: Math.max(0, parent.width - 16)
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
            textFormat: Text.PlainText
            text: root.info.message
            color: root.info.error ? root.theme.error : root.theme.mutedText
        }
        QonicListView {
            id: songs
            objectName: "playlistSongs"
            theme: root.theme
            anchors.fill: parent
            anchors.topMargin: columns.height
            model: root.visible ? root.browser.model : null
            wheelStep: root.narrow ? 48 : 56
            reuseItems: true
            cacheBuffer: wheelStep * 2
            boundsBehavior: Flickable.StopAtBounds
            clip: true
            currentIndex: -1
            property int located: -1
            property bool restoring: false
            property real resumeY: 0
            property int targetRow: -1
            function remember() {
                if (restoring || !count || !visible) return
                const offset = Math.max(0, contentY - originY)
                root.browser.remember(offset, Math.floor(offset / wheelStep))
            }
            function restore(y, target) {
                stopWheelAnimation()
                cancelFlick()
                restoring = true
                resumeY = y
                targetRow = target
                located = -1
                Qt.callLater(applyPosition)
            }
            function applyPosition() {
                if (!visible) { restoring = false; return }
                forceLayout()
                if (count > 0) {
                    if (targetRow >= 0 && targetRow < count) {
                        positionViewAtIndex(targetRow, ListView.Center)
                        located = targetRow
                        flash.restart()
                    } else {
                        const top = resumeY < 0 ? root.info.first * wheelStep : resumeY
                        contentY = originY + Math.min(top, Math.max(0, contentHeight - height))
                    }
                    viewport.schedule()
                }
                restoring = false
                remember()
            }
            Timer { id: flash; interval: 1800; onTriggered: songs.located = -1 }
            onContentYChanged: if (!restoring) Qt.callLater(remember)
            CoverViewport {
                id: viewport
                view: songs
                stride: songs.wheelStep
                onRequested: (first, count) => { if (root.browser) root.browser.window(first, count) }
            }
            Keys.onShortcutOverride: event => {
                if (event.key === Qt.Key_Escape && (root.info.query || root.info.batch)) event.accepted = true
            }
            Keys.onEscapePressed: event => {
                if (root.info.query) root.clearSearch()
                else if (root.info.batch) root.browser.setBatch(false)
                else event.accepted = false
            }
            Keys.onReturnPressed: if (currentItem) currentItem.play(false)
            Keys.onEnterPressed: if (currentItem) currentItem.play(false)
            delegate: ItemDelegate {
                id: row
                required property var record
                required property int index
                objectName: "playlistRow-" + index
                width: songs.safeContentWidth
                height: songs.wheelStep
                padding: 0
                leftPadding: root.edge
                rightPadding: root.edge
                hoverEnabled: true
                readonly property bool chosen: root.info.batch ? root.info.checkedPage.includes(record.position)
                                                               : root.info.selected === record.position
                readonly property bool located: songs.located === index
                readonly property string key: record.recordingKey || ""
                Accessible.name: (record.position + 1) + " " + record.title + " " + record.artist
                Accessible.selected: chosen
                function play(append) {
                    if (!root.info.batch) root.browser.playRow(index, key, append)
                }
                function menu(x, y) {
                    if (root.info.batch) return
                    actions.position = index
                    actions.choice = record
                    actions.popupAtPoint(row, x, y)
                }
                background: Rectangle {
                    radius: root.theme.rowRadius
                    color: row.located ? Qt.alpha(root.theme.accent, .28)
                           : row.chosen ? root.theme.selectedRowFill(row.hovered, row.pressed, false)
                           : row.hovered ? root.theme.hover : "transparent"
                    readonly property bool menuTarget: root.theme.interfaceStyle.active && actions.visible
                                                         && actions.position === row.index && actions.key === row.key
                    border.color: menuTarget ? root.theme.interfaceStyle.menuTarget : root.theme.accent
                    border.width: menuTarget || row.located || (songs.activeFocus && row.ListView.isCurrentItem) ? 1 : 0
                }
                contentItem: Item {
                    Label {
                        visible: root.info.batch
                        anchors.verticalCenter: parent.verticalCenter
                        width: 30
                        text: row.chosen ? "✓" : "○"
                        color: row.chosen ? root.theme.accent : root.theme.mutedText
                    }
                    CatalogResultLine {
                        id: songLine
                        editSource: root.editSource
                        objectName: "playlistLine-" + row.index
                        anchors.fill: parent
                        anchors.leftMargin: root.info.batch ? 30 : 0
                        theme: root.theme
                        record: row.record
                        activityCatalog: root.catalog
                        rowIndex: row.index
                        compact: root.narrow
                        columns: root.columns
                        delegateItem: row
                        withActions: !root.info.batch && root.width >= 320
                        allowCredits: !root.info.batch
                        artwork: root.artwork[row.record.previewKey] || ""
                        onRequested: append => row.play(append)
                        onArtistChosen: credit => {
                            songs.remember()
                            root.browser.artist(row.index, row.key, credit)
                        }
                        onAlbumChosen: {
                            songs.remember()
                            root.browser.album(row.index, row.key)
                        }
                    }
                }
                onClicked: {
                    songs.currentIndex = index
                    root.browser.select(index, key)
                }
                onDoubleClicked: play(false)
                TapHandler {
                    acceptedButtons: Qt.RightButton
                    onTapped: point => row.menu(point.position.x, point.position.y)
                }
                Keys.onMenuPressed: menu(width / 2, height / 2)
                QonicTip {
                    theme: root.theme
                    requested: row.hovered && !songLine.heartHovered && !songLine.pickingArtist
                    message: [row.record.title, row.record.artist, row.record.album].filter(Boolean).join(" · ")
                }
            }
        }
    }
    PlaybackStatus {
        visible: root.narrow
        theme: root.theme
        catalog: root.catalog
        summary: root.info.message
        error: root.info.error
        labelName: "compactPlaylistStatus"
        implicitHeight: 30
    }
    RowLayout {
        Layout.fillWidth: true
        spacing: root.narrow ? 0 : root.theme.spaceSm
        PlaybackStatus {
            visible: !root.narrow
            theme: root.theme
            catalog: root.catalog
            summary: root.info.message
            error: root.info.error
            labelName: "accountPageSummary"
        }
        PlaylistPager {
            visible: root.standalone || root.info.pageCount > 1
            Layout.alignment: Qt.AlignHCenter
            theme: root.theme
            browser: root.browser
            narrow: root.narrow
        }
    }
    QonicMenu {
        id: actions
        objectName: "neSongMenu"
        property int position: -1
        property var choice: ({})
        readonly property string key: choice.recordingKey || ""
        theme: root.theme
        QonicMenuItem {
            theme: root.theme
            glyph: "play"
            text: "立即播放"
            enabled: !!actions.choice.checkable
            onTriggered: root.browser.playRow(actions.position, actions.key, false)
        }
        QonicMenuItem {
            theme: root.theme
            glyph: "queueAdd"
            text: "加入播放队列"
            enabled: !!actions.choice.checkable
            onTriggered: root.browser.playRow(actions.position, actions.key, true)
        }
        SourceAddItem {
            objectName: "playlistAddToPlaylist"
            editSource: root.editSource
            theme: root.theme
            record: actions.choice
        }
        QonicMenuItem {
            objectName: "playlistRemoveSong"
            theme: root.theme
            glyph: "remove"
            text: "从此歌单移除"
            readonly property var edits: root.catalog && root.catalog.edits || null
            visible: !!edits && !!actions.key && edits.revision >= 0 && edits.canRemove(actions.key)
            enabled: visible
            onTriggered: if (visible) edits.requestRemove(actions.key, root.editSource)
        }
        QonicMenuItem {
            objectName: "playlistMenuAlbum"
            theme: root.theme
            glyph: "albums"
            text: "查看专辑"
            visible: !!actions.choice.hasAlbum && !root.info.batch
            onTriggered: {
                songs.remember()
                root.browser.album(actions.position, actions.key)
            }
        }
        QonicMenuItem {
            theme: root.theme
            glyph: "locate"
            visible: !!root.info.query
            text: "在原歌单中定位"
            onTriggered: root.browser.original(actions.position, actions.key)
        }
        QonicMenuItem {
            theme: root.theme
            glyph: "info"
            text: "歌曲详情"
            enabled: !!actions.choice.known
            onTriggered: { details.record = actions.choice; details.open() }
        }
    }
    CatalogSongDetails {
        id: details
        theme: root.theme
        onArtistChosen: credit => root.browser.artist(actions.position, actions.key, credit)
        onAlbumChosen: {
            songs.remember()
            root.browser.album(actions.position, actions.key)
        }
    }
}
