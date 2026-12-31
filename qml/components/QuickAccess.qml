import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// These views outlive a search. A clearing edit returns to the same tab and scroll.
ColumnLayout {
    id: root
    required property var theme
    required property var catalog
    required property var artwork
    readonly property var account: catalog.account
    readonly property var info: account.state
    QonicMenu {
        id: editMenu
        theme: root.theme
        property var choice: null
        SourceAddItem {
            objectName: "recentAddToPlaylist"
            editSource: "recent"
            theme: root.theme
            record: editMenu.choice
        }
    }
    readonly property var history: catalog.quickHistory
    readonly property var list: catalog.quickPlaylist
    readonly property var picks: catalog.quickPicks
    readonly property bool shelves: catalog.section === "playlist"
    readonly property bool detail: shelves && !!list.state.active
    readonly property bool signed: !!info.signed
    readonly property bool canRead: signed && !!info.canNavigate
    readonly property bool available: signed && !!info.indexReady
    readonly property bool hasShelves: available && (info.sections || []).some(group => group.count > 0)
    readonly property bool hasPicks: available && !!info.quickTitle
    readonly property bool hasRecent: history.rows.length > 0
    readonly property bool showRecent: !shelves && hasRecent && (!preferPicks || !hasPicks)
    readonly property bool showPicks: !shelves && hasPicks && !showRecent
    property bool preferPicks: false
    spacing: theme.spaceXs

    function focusSearch() {
        return detailPane.item ? detailPane.item.focusSearch() : false
    }

    function sync() {
        history.setVisible(visible && !shelves)
        if (visible && canRead && !available) account.ensureQuickShelves()
        if (visible && canRead && showPicks) account.quickLiked()
    }
    onVisibleChanged: Qt.callLater(sync)
    onShelvesChanged: Qt.callLater(sync)
    onCanReadChanged: if (canRead) Qt.callLater(sync)
    onShowPicksChanged: if (showPicks) Qt.callLater(sync)
    onSignedChanged: if (!signed) preferPicks = false
    Component.onCompleted: Qt.callLater(sync)
    Component.onDestruction: if (history) history.setVisible(false)

    ShelfNavigator {
        visible: root.shelves && root.hasShelves && !root.detail
        account: root.account
        theme: root.theme
        quick: true
        Layout.fillWidth: true
        Layout.fillHeight: true
        onOpened: (section, row, play) => root.account.quickOpen(section, row, play)
    }
    Loader {
        id: detailPane
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.minimumHeight: 0
        active: !!root.list.state.active
        visible: active && root.detail
        sourceComponent: PlaylistPane {
            compact: true
            browser: root.list
            editSource: "quick_playlist"
            catalog: root.catalog
            theme: root.theme
            artwork: root.artwork
            onBack: root.list.close()
        }
    }
    RowLayout {
        Layout.fillWidth: true
        visible: !root.shelves && (root.hasRecent || root.hasPicks)
        AppButton {
            objectName: "quickRecent"
            visible: root.hasRecent
            text: "最近播放"
            selected: root.showRecent
            theme: root.theme
            implicitWidth: 94
            implicitHeight: 30
            quiet: true
            onClicked: root.preferPicks = false
        }
        AppButton {
            objectName: "quickFavorites"
            visible: root.hasPicks
            text: root.info.quickTitle || ""
            selected: root.showPicks
            theme: root.theme
            implicitWidth: 134
            Layout.maximumWidth: Math.max(90, root.width - 106)
            implicitHeight: 30
            quiet: true
            onClicked: root.preferPicks = true
        }
        Item { Layout.fillWidth: true }
    }
    Loader {
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.minimumHeight: 0
        // Recent history may arrive a frame after the panel opens. Keep the
        // pane alive while hidden and let its view detach the delegate model.
        active: !!root.picks.state.active
        visible: active && root.showPicks
        sourceComponent: PlaylistPane {
            compact: true
            standalone: false
            tools: false
            browser: root.picks
            editSource: "quick_picks"
            catalog: root.catalog
            theme: root.theme
            artwork: root.artwork
        }
    }
    QonicListView {
        id: recent
        objectName: "quickRecentList"
        visible: root.showRecent
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.minimumHeight: 0
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        theme: root.theme
        wheelStep: 48
        cacheBuffer: 2 * wheelStep
        reuseItems: true
        model: root.history.rows
        QuickScroll { view: recent; section: "recent" }
        currentIndex: -1
        CoverViewport {
            view: recent
            stride: recent.wheelStep
            onRequested: (first, count) => root.history.window(first, count)
        }
        delegate: ItemDelegate {
            id: row
            required property int index
            required property var modelData
            objectName: "recentSong-" + index
            width: recent.safeContentWidth
            height: recent.wheelStep
            padding: 3
            hoverEnabled: true
            Accessible.name: modelData.title + "，" + modelData.artist
            onClicked: recent.currentIndex = index
            onDoubleClicked: root.history.play(modelData.recordingKey)
            TapHandler {
                acceptedButtons: Qt.RightButton
                onTapped: point => {
                    editMenu.choice = row.modelData
                    editMenu.popupAtPoint(row, point.position.x, point.position.y)
                }
            }
            Keys.onReturnPressed: root.history.play(modelData.recordingKey)
            background: Rectangle {
                radius: root.theme.rowRadius
                color: row.ListView.isCurrentItem ? root.theme.librarySelection
                       : row.hovered ? root.theme.hover : "transparent"
            }
            contentItem: RowLayout {
                spacing: 2
                CatalogResultLine {
                    editSource: "recent"
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    theme: root.theme
                    compact: true
                    columns: false
                    record: row.modelData
                    artwork: root.artwork[row.modelData.previewKey] || ""
                    rowIndex: row.index
                    delegateItem: row
                    onArtistChosen: credit => root.catalog.trackArtist(row.modelData.recordingKey, credit)
                    onAlbumChosen: root.catalog.trackAlbum(row.modelData.recordingKey)
                }
                AppButton {
                    objectName: "quickReplay-" + row.index
                    implicitWidth: 32
                    implicitHeight: 32
                    iconOnly: true
                    glyph: "play"
                    theme: root.theme
                    quiet: true
                    Accessible.name: "播放 " + row.modelData.title
                    onClicked: root.history.play(row.modelData.recordingKey)
                }
            }
        }
    }
    PlaybackStatus {
        visible: root.showRecent
        theme: root.theme
        catalog: root.catalog
        summary: "当前队列 · 最近播放 " + recent.count + " 首"
    }
    ColumnLayout {
        visible: !root.detail && !root.showRecent && !(root.shelves ? root.hasShelves : root.hasPicks)
        Layout.fillWidth: true
        Layout.fillHeight: true
        spacing: root.theme.spaceSm
        Item { Layout.fillHeight: true }
        Label {
            objectName: "quickEmptyMessage"
            Layout.fillWidth: true
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
            textFormat: Text.PlainText
            color: root.theme.secondaryText
            font.pixelSize: root.theme.typeMetadata
            text: !root.signed ? "登录后可在这里浏览自己的歌单"
                : root.info.busy ? "正在读取歌单…" : root.info.message || "还没有可浏览的歌曲"
        }
        AppButton {
            visible: root.canRead && !root.available && !root.info.busy
            Layout.alignment: Qt.AlignHCenter
            text: "重新读取歌单"
            theme: root.theme
            onClicked: root.account.ensureQuickShelves()
        }
        AppButton {
            objectName: "quickPopular"
            visible: !root.info.busy
            Layout.alignment: Qt.AlignHCenter
            text: "浏览热门歌单"
            glyph: "playlists"
            theme: root.theme
            onClicked: root.catalog.quickFeatured()
        }
        Item { Layout.fillHeight: true }
    }
}
