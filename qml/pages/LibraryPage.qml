import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import QtQuick.Window
import "../components"

Item {
    id: root
    property var preferences: null
    property var guardLeave: action => action()
    required property var theme
    required property var viewModel
    required property var presentationState
    required property var libraryViewModel
    required property var ecosystemViewModel
    required property var desktopViewModel
    property bool compact: false
    property Item quickSourceSlot: null
    property var catalogRoot: null
    readonly property var sources: catalogRoot && catalogRoot.musicSources || null
    readonly property var catalogHost: sources ? sources.platform : null
    readonly property var sourceRows: sources ? sources.entries : []
    readonly property var catalog: sources ? sources.current : catalogHost
    readonly property var sourceRow: sourceRows.find(row => catalog && row.id === catalog.sourceId) || sourceRows[0] || null
    readonly property bool multiple: sourceRows.length > 1
    readonly property bool portals: !!catalog && !!catalog.features.mixed
    Connections {
        target: root.sources
        function onReturnLocal() {
            root.quickExternal = false
            root.externalSelected = false
            sourceMenu.close()
        }
    }
    onCatalogChanged: {
        if (!catalog) return
        fullSection = catalog.navigation.some(row => row.key === catalog.section)
                      ? catalog.section : catalog.features.mixed ? "search" : "track"
        catalog.setVisible(catalogVisible)
        if (catalogVisible) Qt.callLater(syncCatalog)
    }
    property bool externalSelected: false
    property bool quickExternal: false
    // The account adapter can open a linked artist from the transport or queue
    // while a different source is selected in the library.
    readonly property var artist: catalogHost && catalogHost.artist || null
    readonly property bool artistOpen: catalog === catalogHost && !!artist && !!artist.state.active && !compact && catalogVisible
    property var artistOrigin: null
    function leaveArtist() {
        artistOrigin = null
        if (artist && artist.state.active) artist.dismiss()
    }
    Connections {
        target: root.artist
        function onAbandoned() { root.artistOrigin = null }
        function onRequested() {
            if (!root.artistOrigin) {
                root.artistOrigin = {surface: root.presentationState.currentSurface,
                    context: root.presentationState.workspaceContext, external: root.externalSelected,
                    source: root.catalog && root.catalog.sourceId}
                if (root.sources) root.sources.select(root.catalogHost.sourceId)
            }
            if (root.presentationState.workspaceContext) root.presentationState.back()
            root.externalSelected = true
            root.presentationState.openSurface("library")
        }
        function onReturned() {
            const origin = root.artistOrigin
            root.artistOrigin = null
            if (!origin) return
            root.externalSelected = origin.external && (!origin.source || root.sources.select(origin.source))
            if (origin.surface === "home") root.presentationState.back()
            else if (origin.surface !== "library") root.presentationState.openSurface(origin.surface)
            if (origin.context) root.presentationState.togglePlaybackContext(origin.context)
        }
    }
    property string fullSection: portals ? "search" : "track"
    readonly property bool quickOpen: compact && presentationState.leftPanel
    readonly property bool sourceVisible: sourceRows.length > 0 && (quickOpen ||
        (fullSidebarVisible && presentationState.currentSurface === "library"))
    readonly property bool catalogVisible: !!catalog && sourceVisible && (compact ? quickExternal : externalSelected)
    readonly property string quickSection: effectiveLocation === "playlists" && catalog && catalog.features.playlists
                                           ? "playlist" : "track"
    function syncCatalog() {
        if (!catalog || !catalogVisible || !catalog.enabled || artistOpen) return
        if (compact) {
            catalog.resumeSection(quickSection)
        } else if (catalog.section !== fullSection) {
            catalog.resumeSection(fullSection)
        }
    }
    onCatalogVisibleChanged: {
        if (catalog) catalog.setVisible(catalogVisible)
        if (!catalogVisible && catalogPanel.activeFocus) root.forceActiveFocus()
        if (catalogVisible) Qt.callLater(syncCatalog)
    }
    Connections {
        target: root.catalog
        ignoreUnknownSignals: true
        function onChanged() {
            if (root.catalogVisible && root.catalog.enabled && root.compact
                    && root.catalog.section !== root.quickSection) Qt.callLater(root.syncCatalog)
            if (root.catalogVisible && root.catalog.enabled && !root.compact
                    && (!root.portals || ["search", "recommend", "featured"].includes(root.catalog.section)))
                root.fullSection = root.catalog.section
        }
    }
    onQuickSectionChanged: if (compact && catalogVisible) Qt.callLater(syncCatalog)
    onCompactChanged: if (catalogVisible) Qt.callLater(syncCatalog)
    function selectSource(online, key = "") {
        if (online && multiple && !key) {
            sourceMenu.popupAtAnchor(sourceSwitch)
            return
        }
        if (online === catalogVisible && (!online || !key || (catalog && key === catalog.sourceId))) return
        guardLeave(() => {
            leaveArtist()
            if (!sourceSwitch.optionFocused) root.forceActiveFocus()
            if (online && (!sources || !sources.select(key || (sourceRow && sourceRow.id) || ""))) return
            if (compact) quickExternal = online
            else externalSelected = online
        })
    }
    readonly property bool showAccount: catalogVisible && !compact && catalogPanel.accountAvailable
    function openPersonal(section = "", index = -1) {
        if (!showAccount) return
        leaveArtist()
        catalogPanel.openPersonal(section, index)
    }
    function expandOnline() {
        externalSelected = true
        fullSection = quickSection
        presentationState.openSurface("library")
    }
    function takeSearch(online, text, category, selected, first, key, anchor, detail) {
        leaveArtist()
        if (presentationState.workspaceContext) presentationState.back()
        externalSelected = online
        if (online) fullSection = portals ? "search" : category
        presentationState.openSurface("library")
        if (online) {
            catalogPanel.personal = false
            catalog.openLookup(text, category, selected, first, detail)
        } else {
            presentationState.setNavigationLocation("player")
            libraryViewModel.openLookup(text)
            librarySearchField.text = text
            Qt.callLater(() => libraryContent.revealSearch(key, anchor))
        }
    }
    Connections {
        target: root.catalogHost
        ignoreUnknownSignals: true
        function onArtistSearchRequested(name) {
            root.guardLeave(() => {
                if (root.sources && root.sources.select(root.catalogHost.sourceId))
                    root.takeSearch(true, name, "artist", -1, 0, "", "", false)
            })
        }
    }
    function backOnline() {
        if (!catalogVisible) return false
        if (artistOpen) {
            artist.back()
            return true
        }
        if (compact && catalogPanel.quickDetail) {
            catalog.quickPlaylist.close()
        } else if (catalogPanel.inPersonal) {
            if (catalog.account.state.hasShelfParent) { catalog.account.back(); return true }
            catalog.account.cancel()
            catalogPanel.personal = false
        } else if (catalog.state.nested) {
            catalog.back()
        } else return false
        return true
    }
    property bool fullSidebarVisible: !compact && presentationState.currentSurface === "library"
    readonly property string effectiveLocation:
        presentationState.currentSurface === "queue" ? "queue"
        : presentationState.currentSurface === "playlist" ? "playlists"
        : presentationState.currentSurface === "album" ? "albums"
        : presentationState.currentSurface === "artist" ? "artists"
        : presentationState.navigationLocation

    readonly property bool playlistDetail: !catalogVisible && effectiveLocation === "playlists"
                                           && libraryViewModel.activePlaylistId >= 0
    readonly property bool searchAvailable: artistOpen ? !!artistLayer.item && artistLayer.item.canSearch
                                            : catalogVisible ? catalogPanel.searchAvailable
                                            : librarySearchField.visible || queueSearchField.visible
                                            || libraryContent.playlistFilter.visible
    readonly property bool searchFocused: catalogVisible ? catalogPanel.searchFocused
                                          : librarySearchField.activeFocus || queueSearchField.activeFocus
                                          || libraryContent.playlistFilter.activeFocus
    function focusSearch() {
        if (artistOpen) return artistLayer.item && artistLayer.item.focusSearch()
        if (catalogVisible) return catalogPanel.focusSearch()
        const field = effectiveLocation === "queue" ? queueSearchField
                    : effectiveLocation === "playlists" ? libraryContent.playlistFilter : librarySearchField
        if (field.visible && field.enabled) {
            field.forceActiveFocus()
            field.selectAll()
            return true
        }
        return false
    }

    function pageTitle(location) {
        const titles = {
            "player": "歌曲",
            "queue": "播放队列",
            "albums": "专辑",
            "artists": "艺术家",
            "playlists": "歌单列表",
            "folders": "文件夹",
            "favorites": "我喜欢的音乐",
            "recent": "最近播放"
        }
        return titles[location] || "歌曲"
    }

    function supportsSessionTracks(location) {
        return location === "queue"
    }

    function pageCountText(location) {
        if (root.playlistDetail || root.presentationState.libraryDetailActive)
            return libraryContent.trackModel.length + " 首"
        if (location === "queue")
            return root.viewModel.queueCount + " 首"
        if (location === "albums")
            return libraryContent.groupModel.length + " 张专辑"
        if (location === "artists")
            return libraryContent.groupModel.length + " 位艺术家"
        if (location === "folders")
            return libraryContent.groupModel.length + " 个文件夹"
        if (location === "playlists")
            return root.libraryViewModel.playlists.length + " 个歌单"
        if (location === "favorites")
            return libraryContent.trackModel.length + " 首"
        if (location === "recent")
            return libraryContent.trackModel.length + " 首"
        return libraryContent.trackModel.length + " 首"
    }

    function closeCollectionDetail() {
        root.libraryViewModel.clearGroupFilter()
        root.presentationState.closeLibraryDetail()
    }

    function addAudio(urls) {
        if (root.compact || root.presentationState.currentSurface === "library")
            root.libraryViewModel.importFiles(urls)
        else
            root.viewModel.importFiles(urls)
    }

    FileDialog {
        id: mediaDialog
        title: "添加本地音频"
        fileMode: FileDialog.OpenFiles
        nameFilters: [
            "音频文件 (*.aac *.flac *.m4a *.mp3 *.ogg *.opus *.wav *.wma)",
            "所有文件 (*)"
        ]
        onAccepted: root.addAudio(selectedFiles)
    }

    AddSource { id: folderDialog; library: root.libraryViewModel; theme: root.theme }

    DropArea {
        enabled: !root.catalogVisible
        anchors.fill: parent
        onEntered: function(drag) { drag.accepted = drag.hasUrls }
        onDropped: function(drop) {
            if (drop.hasUrls)
                root.addAudio(drop.urls)
        }
    }

    LibrarySidebarHandle {
        id: sidebarHandle
        theme: root.theme
        preferences: root.preferences
        availableWidth: root.width
        visible: sidebar.visible && !root.compact
        x: sidebar.x + sidebar.width
        width: root.theme.libraryRegionSpacing
        height: root.height
        z: 1
    }

    RowLayout {
        anchors.fill: parent
        spacing: root.theme.libraryRegionSpacing

        LibrarySidebar {
            id: sidebar
            objectName: "librarySidebar"
            catalog: root.catalog
            external: root.catalogVisible
            personal: catalogPanel.personal
            onPersonalRequested: (section, row) => root.openPersonal(section, row)
            onSectionRequested: section => { root.leaveArtist(); root.fullSection = section }
            guardLeave: root.guardLeave
            visible: root.fullSidebarVisible
            Layout.preferredWidth: visible ? sidebarHandle.sidebarWidth : 0
            Layout.fillHeight: true
            theme: root.theme
            presentationState: root.presentationState
            libraryViewModel: root.libraryViewModel
            onAddAudioRequested: mediaDialog.open()
            onAddFolderRequested: folderDialog.choose()
        }

        Item {
            id: contentPanel
            objectName: "libraryContentPanel"
            Layout.fillWidth: true
            Layout.fillHeight: true

            SlidingTabs {
                id: sourceSwitch
                // Keep a visible parent through both directions of the source animation.
                parent: root.compact && root.quickSourceSlot ? root.quickSourceSlot : contentPanel
                objectName: "librarySourceSwitch"
                visible: root.sourceVisible
                theme: root.theme
                leftText: "本地"
                leftName: "catalogLocal"
                rightText: root.multiple && !root.catalogVisible ? "音乐源"
                           : root.sourceRow ? root.sourceRow.name + (root.sourceRow.available ? "" : " · 暂不可用") : ""
                rightName: root.multiple ? "catalogSources"
                           : root.sourceRow && root.sourceRow.managed ? "catalogNetEase" : "catalogSource"
                implicitWidth: !root.compact && root.sourceRow && !root.sourceRow.managed
                               ? Math.min(280, contentPanel.width * .42) : 184
                rightDropdown: root.multiple
                rightEnabled: root.multiple || !!root.catalog
                rightHint: root.sourceRow && !root.sourceRow.managed
                           ? root.sourceRow.name + " · " + root.sourceRow.id : ""
                rightColor: root.sourceRow && root.sourceRow.managed ? "#df1e2b" : root.theme.accentFill
                rightInk: root.sourceRow && root.sourceRow.managed ? "#ffffff" : root.theme.accentInk
                rightSelected: root.catalogVisible
                anchors.top: root.compact ? undefined : parent.top
                anchors.topMargin: root.compact ? 0 : root.theme.libraryContentInset
                anchors.verticalCenter: root.compact ? parent.verticalCenter : undefined
                anchors.right: parent.right
                anchors.rightMargin: root.compact ? 0 : root.theme.libraryContentInset
                z: 2
                onRequested: online => root.selectSource(online)
            }
            MusicSourceMenu {
                id: sourceMenu
                objectName: "librarySourceMenu"
                theme: root.theme
                entries: root.sourceRows
                onChosen: key => root.selectSource(true, key)
            }

            ProviderCatalog {
                id: catalogPanel
                preferences: root.preferences
                onActiveChanged: if (active && root.catalogVisible) Qt.callLater(root.syncCatalog)
                compact: root.compact
                sourceWidth: sourceSwitch.width + root.theme.spaceSm
                onExpandRequested: root.expandOnline()
                sessionArtwork: root.viewModel ? root.viewModel.sessionArtwork || ({}) : ({})
                anchors.fill: parent
                anchors.margins: root.theme.libraryContentInset
                anchors.topMargin: root.compact ? 0 : root.theme.libraryContentInset
                visible: root.catalogVisible && !root.artistOpen
                theme: root.theme
                catalog: root.catalog
            }
            Loader {
                id: artistLayer
                anchors.fill: parent
                anchors.margins: root.theme.libraryContentInset
                active: root.artistOpen
                sourceComponent: ArtistPane {
                    theme: root.theme
                    catalog: root.catalog
                    artwork: catalogPanel.sessionArtwork
                    sourceWidth: sourceSwitch.width + root.theme.spaceSm
                }
            }

            ColumnLayout {
                visible: !root.catalogVisible
                anchors.fill: parent
                anchors.margins: root.theme.libraryContentInset
                anchors.topMargin: root.compact ? 0 : root.theme.libraryContentInset
                spacing: root.theme.spaceSm

                RowLayout {
                    visible: !libraryContent.playlistPage
                    Layout.fillWidth: true
                    Layout.minimumHeight: localSourceSlot.visible ? root.theme.controlHeight : 0
                    AppButton {
                        readonly property bool queue: root.effectiveLocation === "queue"
                        objectName: queue ? "queueSurfaceBackButton" : "libraryDetailBackButton"
                        visible: queue || libraryContent.collectionDetailActive
                        text: "返回"
                        glyph: "back"
                        iconOnly: true
                        implicitWidth: implicitHeight
                        quiet: true
                        theme: root.theme
                        Accessible.name: queue ? "返回上一页"
                                         : "返回" + root.pageTitle(root.effectiveLocation) + "列表"
                        QonicTip { message: parent.Accessible.name; theme: root.theme }
                        onClicked: {
                            if (queue) root.presentationState.returnFromContextSurface()
                            else root.closeCollectionDetail()
                        }
                    }
                    Label {
                        objectName: "librarySectionTitle"
                        Layout.maximumWidth: root.compact ? root.width - 48 : root.width * 0.35
                        elide: Text.ElideRight
                        visible: !root.compact
                        Layout.alignment: Qt.AlignBaseline
                        textFormat: Text.PlainText
                        text: libraryContent.collectionDetailActive
                              ? root.pageTitle(root.effectiveLocation)
                                + " / " + root.presentationState.libraryDetailTitle
                              : root.pageTitle(root.effectiveLocation)
                        color: root.theme.primaryText
                        font.pixelSize: root.theme.typeSection
                        font.weight: Font.DemiBold
                    }
                    Label {
                        objectName: "librarySectionCount"
                        visible: !root.compact
                        Layout.alignment: Qt.AlignBaseline
                        text: root.pageCountText(root.effectiveLocation)
                        color: root.theme.secondaryText
                        font.pixelSize: root.theme.typeMetadata
                    }
                    Item { Layout.fillWidth: true }
                    SafetyButton {
                        library: root.libraryViewModel
                        objectName: "librarySafetyButton"
                        visible: !root.compact && root.effectiveLocation === "player"
                                 && !!root.libraryViewModel.libraryMode
                        Layout.preferredWidth: 112
                        theme: root.theme
                        onClicked: libraryContent.openSafety()
                    }
                    LibrarySearchField {
                        id: queueSearchField
                        text: root.viewModel.queueSearchQuery || ""
                        objectName: "queueSearchField"
                        Layout.preferredWidth: root.theme.librarySearchWidth
                        visible: root.supportsSessionTracks(root.effectiveLocation)
                        placeholderText: "搜索歌曲或艺术家"
                        theme: root.theme
                        onTextEdited: root.viewModel.setQueueSearchQuery(text)
                    }
                    AppButton {
                        objectName: "clearQueueButton"
                        visible: root.effectiveLocation === "queue"
                        text: "清空队列"
                        quiet: true
                        theme: root.theme
                        enabled: root.viewModel.queueCount > 0
                        onClicked: root.viewModel.clearQueue()
                    }
                    LibrarySearchField {
                        id: librarySearchField
                        objectName: "librarySearchField"
                        Layout.fillWidth: root.compact
                        Layout.preferredWidth: root.compact ? 160 : root.theme.librarySearchWidth
                        Layout.minimumWidth: root.compact ? 90 : 160
                        visible: root.effectiveLocation === "player"
                        placeholderText: "搜索音乐库"
                        theme: root.theme
                        property string fullText: ""
                        property string quickText: ""
                        property bool quick: root.compact
                        onQuickChanged: text = quick ? quickText : fullText
                        onTextChanged: {
                            if (quick) {
                                quickText = text
                                if (root.libraryViewModel.setQuickSearch) root.libraryViewModel.setQuickSearch(text)
                            } else {
                                fullText = text
                                root.libraryViewModel.setSearchQuery(text)
                            }
                        }
                        rightPadding: quick && text.length ? 36 : 10
                        AppButton {
                            objectName: "quickClearLocal"
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            visible: root.compact && !!librarySearchField.text
                            theme: root.theme
                            Accessible.name: "清空搜索"
                            implicitWidth: 32
                            implicitHeight: 32
                            quiet: true
                            iconOnly: true
                            glyph: "close"
                            onClicked: librarySearchField.clear()
                        }
                    }
                    Item {
                        id: localSourceSlot
                        visible: !root.compact && root.sourceVisible && !root.catalogVisible
                        Layout.preferredWidth: sourceSwitch.implicitWidth
                        Layout.preferredHeight: sourceSwitch.implicitHeight
                        Layout.alignment: Qt.AlignTop
                    }
                }

                LocalPlaylistHeader {
                    Layout.fillWidth: true
                    visible: libraryContent.playlistPage
                    theme: root.theme
                    library: root.libraryViewModel
                    tracks: visible ? libraryContent.trackModel : []
                    favorites: root.effectiveLocation === "favorites"
                    sourceWidth: !root.compact && root.sourceVisible ? sourceSwitch.width + root.theme.spaceSm : 0
                    onReturnRequested: root.guardLeave(() => root.libraryViewModel.clearPlaylistSelection())
                    onRenameRequested: libraryContent.renamePlaylist()
                }

                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: errorRow.implicitHeight + 20
                    visible: root.viewModel.hasPlaybackError
                    radius: root.theme.inputRadius
                    color: root.theme.errorSurface
                    RowLayout {
                        id: errorRow
                        anchors.fill: parent
                        anchors.margins: 10
                        Label {
                            Layout.fillWidth: true
                            text: root.viewModel.lastErrorMessage
                            textFormat: Text.PlainText
                            color: root.theme.error
                            wrapMode: Text.WrapAtWordBoundaryOrAnywhere
                        }
                        AppButton {
                            objectName: "dismissLibraryError"
                            theme: root.theme
                            quiet: true
                            visible: root.viewModel.canDismissPlaybackError
                            text: "关闭提示"
                            onClicked: root.viewModel.dismissPlaybackError()
                        }
                    }
                }

                LibraryContent {
                    id: libraryContent
                    quickQuery: librarySearchField.quickText.trim()
                    preferences: root.preferences
                    objectName: "libraryContent"
                    compact: root.compact
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    visible: !root.supportsSessionTracks(root.effectiveLocation)
                    theme: root.theme
                    libraryViewModel: root.libraryViewModel
                    playerViewModel: root.viewModel
                    presentationState: root.presentationState
                    ecosystemViewModel: root.ecosystemViewModel
                    desktopViewModel: root.desktopViewModel
                    location: root.effectiveLocation
                }

                Item {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    visible: root.supportsSessionTracks(root.effectiveLocation)
                             && root.viewModel.queueCount === 0

                    ColumnLayout {
                        anchors.centerIn: parent
                        spacing: root.theme.spaceMd
                        Label {
                            Layout.alignment: Qt.AlignHCenter
                            text: "还没有歌曲"
                            color: root.theme.primaryText
                            font.pixelSize: root.theme.typeApplication
                        }
                        Label {
                            Layout.alignment: Qt.AlignHCenter
                            text: "添加本地音频后即可开始播放"
                            color: root.theme.secondaryText
                        }
                        AppButton {
                            Layout.alignment: Qt.AlignHCenter
                            text: "选择音频文件"
                            theme: root.theme
                            onClicked: mediaDialog.open()
                        }
                    }
                }

                QueueList {
                    objectName: "queueTrackList"
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    visible: root.supportsSessionTracks(root.effectiveLocation)
                             && root.viewModel.queueCount > 0
                    theme: root.theme
                    viewModel: root.viewModel
                    presentationState: root.presentationState
                    desktop: root.desktopViewModel
                    ecosystem: root.ecosystemViewModel
                }
            }
        }
    }
}
