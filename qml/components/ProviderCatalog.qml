import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    required property var catalog
    required property var theme
    property var preferences: null
    readonly property bool active: !!catalog && catalog.enabled
    readonly property var view: catalog ? catalog.state : ({})
    readonly property string editSource: view.artistTabs ? "artist" : view.nested ? "album"
            : view.portal === "recommend" ? "recommend" : view.portal === "featured" ? "featured"
            : compact ? "quick_search" : "catalog_search"
    readonly property var entries: catalog ? catalog.rows : []
    property bool compact: false
    property real sourceWidth: 0
    signal expandRequested()
    property bool personal: false
    readonly property bool inPersonal: personal && !compact
    onInPersonalChanged: if (catalog && catalog.personalVisible) catalog.personalVisible(inPersonal)
    property var sessionArtwork: ({})
    readonly property bool accountAvailable: active && !!catalog.account
    onAccountAvailableChanged: if (!accountAvailable) personal = false
    readonly property var currentList: !active ? null : personal && accountAvailable && !compact
            ? (catalog.account.state.nested ? catalog.personalPlaylist : null)
            : view.playlist ? catalog.playlist : null
    readonly property bool quickDefault: accountAvailable && compact && !!catalog.quickHistory
            && (catalog.section === "playlist" || catalog.section === "track") && !!view.prompt
    readonly property bool quickDetail: quickDefault && catalog.section === "playlist"
            && !!catalog.quickPlaylist.state.active
    readonly property bool searchAvailable: !!currentList || quickDetail || (field.visible && !inPersonal)
    readonly property bool searchFocused: field.activeFocus
    readonly property string searchContext: active ? catalog.sourceId + "/" + view.category + "/" + view.portal + "/" + view.query : ""
    readonly property bool publicSearch: active && catalog.features.mixed && !view.nested && view.portal === "search"
    readonly property bool featured: active && view.portal === "featured" && !view.nested
    readonly property bool showLayouts: active && !compact && !view.nested && !view.needsLogin
                                        && (featured || view.portal === "recommend")
    readonly property bool grid: showLayouts && !!preferences && !!preferences.catalogGrids[view.portal]
    readonly property string resultTitle: view.title || ""
    readonly property string categoryLabel: ({"track":"歌曲", "artist":"歌手", "album":"专辑", "playlist":"歌单"})[view.category] || "歌曲、歌手、专辑或歌单"
    onSearchContextChanged: field.text = view.query || ""
    onCatalogChanged: {
        if (songMenu && songMenu.opened) songMenu.close()
        if (details && details.opened) details.close()
    }

    function openPersonal(section, index) {
        if (!accountAvailable || compact) return
        catalog.cancel()
        if (section && catalog.account.state.signed) {
            if (index >= 0) catalog.account.openShelf(section, index)
            else catalog.account.section(section)
        }
        personal = true
        if (section) catalog.account.ensureShelves()
    }

    function focusSearch() {
        if (!searchAvailable) return false
        if (pane.item) return pane.item.focusSearch()
        if (quickDetail && quick.item) return quick.item.focusSearch()
        field.forceActiveFocus()
        field.selectAll()
        return true
    }

    Connections {
        target: root.catalog
        ignoreUnknownSignals: true
        function onPublicRequested() {
            if (root.compact) return
            if (root.personal && root.catalog.account) root.catalog.account.cancel()
            root.personal = false
        }
        function onRowsChanged() {
            if (songMenu.opened) songMenu.close()
            scrollSettled.stop()
            Qt.callLater(results.restorePosition)
            Qt.callLater(tiles.restorePosition)
        }
    }

    QonicMenu {
        id: songMenu
        objectName: "catalogSongMenu"
        maxContentHeight: 12 * 36
        theme: root.theme
        property int rowIndex: -1
        property string recordingKey: ""
        readonly property var choice: root.view.selection || ({})
        readonly property bool valid: rowIndex >= 0 && rowIndex === root.view.selected
                && !!recordingKey && recordingKey === choice.recordingKey && root.active && !root.inPersonal
        readonly property bool available: valid && !!root.view.online && !!choice.checkable
        function showFor(row, x, y) {
            results.currentIndex = row.index
            results.activate(row.index)
            rowIndex = row.index
            recordingKey = root.view.selection.recordingKey || ""
            if (valid) popupAtPoint(row, x, y)
        }
        QonicMenuItem {
            objectName: "catalogMenuPlay"
            theme: root.theme
            glyph: "play"
            text: "立即播放"
            enabled: songMenu.available
            onTriggered: if (songMenu.available) root.catalog.playSelected(false)
        }
        QonicMenuItem {
            objectName: "catalogMenuAdd"
            theme: root.theme
            glyph: "queueAdd"
            text: "加入播放队列"
            enabled: songMenu.available
            onTriggered: if (songMenu.available) root.catalog.playSelected(true)
        }
        SourceAddItem {
            objectName: "catalogAddToPlaylist"
            editSource: root.editSource
            theme: root.theme
            record: songMenu.valid ? songMenu.choice : null
        }
        QonicMenuItem {
            objectName: "catalogMenuDetails"
            theme: root.theme
            glyph: "info"
            text: "歌曲详情"
            onTriggered: {
                if (!songMenu.valid) return
                details.record = songMenu.choice
                details.open()
            }
        }
        QonicMenuItem {
            objectName: "catalogCheck"
            theme: root.theme
            glyph: "shield"
            text: "检查音源"
            visible: !!root.view.supportsCheck
            enabled: songMenu.valid && !!root.view.canCheck && !root.view.checking
            onTriggered: if (songMenu.valid) root.catalog.checkSelected()
        }
        QonicMenuItem {
            objectName: "catalogMenuAlbum"
            theme: root.theme
            glyph: "albums"
            visible: !!songMenu.choice.hasAlbum
            text: "查看专辑"
            onTriggered: if (songMenu.valid) root.catalog.openRelated(songMenu.rowIndex, "album", 0)
        }
        Repeater {
            model: songMenu.choice.artistLinks || []
            delegate: QonicMenuItem {
                required property int index
                required property string modelData
                objectName: "catalogMenuArtist-" + index
                theme: root.theme
                glyph: "artists"
                text: "查看歌手 · " + modelData
                onTriggered: if (songMenu.valid) root.catalog.openRelated(songMenu.rowIndex, "artist", index)
            }
        }
    }

    CatalogSongDetails {
        id: details
        theme: root.theme
        onArtistChosen: credit => root.catalog.rowArtist(songMenu.rowIndex, songMenu.recordingKey, credit)
        onAlbumChosen: root.catalog.rowAlbum(songMenu.rowIndex, songMenu.recordingKey)
    }
    ColumnLayout {
        anchors.centerIn: parent
        width: Math.min(parent.width - 32, 420)
        visible: !root.active
        spacing: root.theme.spaceLg
        Glyph {
            Layout.alignment: Qt.AlignHCenter
            kind: "albums"
            ink: root.theme.accent
        }
        Label {
            Layout.alignment: Qt.AlignHCenter
            text: root.catalog ? root.catalog.sourceName : ""
            textFormat: Text.PlainText
            Layout.maximumWidth: parent.width
            elide: Text.ElideRight
            color: root.theme.primaryText
            font.pixelSize: root.theme.typeSection
            font.weight: Font.DemiBold
        }
        Label {
            Layout.fillWidth: true
            text: root.catalog && root.catalog.account
                  ? "可搜索歌曲、歌手、专辑和歌单。登录后可查看个人推荐和歌单。搜索词会发送给该来源，关闭来源将停止该来源的播放。"
                  : "请在扩展管理中检查此来源的启用状态。"
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
            color: root.theme.secondaryText
            font.pixelSize: root.theme.typeBody
            lineHeight: 1.4
        }
        Label {
            Layout.alignment: Qt.AlignHCenter
            text: root.view.error || (root.catalog && root.catalog.notices.length
                    ? (root.compact ? "请在完整音乐库阅读条款并启用" : "可在设置中查看服务条款与隐私政策") : "")
            color: root.theme.mutedText
            font.pixelSize: root.theme.typeMetadata
        }
        AppButton {
            objectName: "catalogEnable"
            Layout.alignment: Qt.AlignHCenter
            implicitWidth: 144
            text: root.compact ? "前往音乐库启用" : "本次启用"
            selected: true
            theme: root.theme
            onClicked: root.compact ? root.expandRequested() : root.catalog.setEnabled(true)
        }
    }

    ColumnLayout {
        anchors.fill: parent
        visible: root.active && !root.currentList && (!root.personal || root.compact)
        spacing: root.theme.spaceSm
        RowLayout {
            Layout.fillWidth: true
            visible: !root.compact || !!root.view.nested
            Layout.minimumHeight: root.compact ? 0 : root.theme.controlHeight
            Layout.rightMargin: root.compact ? 0 : root.sourceWidth
            AppButton {
                objectName: "catalogBack"
                glyph: "back"
                iconOnly: true
                quiet: true
                Accessible.name: "返回上一级"

                visible: !!root.view.nested
                text: "返回"
                implicitWidth: 36
                theme: root.theme
                onClicked: root.catalog.back()
            }
            Label {
                Layout.fillWidth: true
                text: root.resultTitle
                textFormat: Text.PlainText
                font.pixelSize: root.theme.typeSection
                font.weight: Font.DemiBold
                color: root.theme.primaryText
                elide: Text.ElideRight
            }
            Repeater {
                model: root.view.artistTabs ? ["歌曲", "专辑"] : []
                delegate: AppButton {
                    required property int index
                    required property string modelData
                    objectName: "catalogArtistTab-" + index
                    text: modelData
                    theme: root.theme
                    implicitWidth: 64
                    quiet: true
                    selected: (index === 1) === (root.view.kind === "album")
                    onClicked: root.catalog.artistTab(index === 1)
                }
            }
        }
        RowLayout {
            visible: root.publicSearch && !root.compact
            Layout.fillWidth: true
            spacing: root.theme.spaceXs
            Repeater {
                model: root.publicSearch ? root.catalog.searchCategories : []
                delegate: AppButton {
                    required property var modelData
                    objectName: "catalogCategory-" + modelData.key
                    theme: root.theme
                    text: modelData.label
                    quiet: true
                    implicitWidth: Math.min(82, Math.max(52, (root.width - 4 * root.theme.spaceXs) / 5))
                    selected: root.view.category === modelData.key
                    onClicked: {
                        if (!selected || field.text.trim() !== root.view.query)
                            root.catalog.searchCategory(modelData.key, field.text)
                    }
                }
            }
            Item { Layout.fillWidth: true }
        }
        RowLayout {
            Layout.fillWidth: true
            visible: !root.view.needsLogin && !root.quickDetail
            AppButton {
                visible: root.featured
                objectName: "catalogFeatured"
                theme: root.theme
                text: "精选歌单"
                quiet: true
                selected: root.view.mode === "featured"
                onClicked: if (!selected) root.catalog.featured("featured", "")
            }
            AppButton {
                visible: root.featured
                objectName: "catalogPopular"
                theme: root.theme
                text: "推荐歌单"
                quiet: true
                selected: root.view.mode === "popular"
                onClicked: if (!selected) root.catalog.featured("popular", "")
            }
            ChoiceField {
                id: categoryPicker
                visible: root.featured && root.view.mode === "featured" && count > 1
                objectName: "catalogMusicCategory"
                theme: root.theme
                implicitHeight: root.theme.controlHeight
                Layout.preferredWidth: Math.max(108, Math.min(216, root.width - 310))
                model: ["全部分类"].concat(root.view.categories || [])
                currentIndex: Math.max(0, model.indexOf(root.view.query))
                Accessible.name: "音乐分类"
                onActivated: index => {
                    const name = index > 0 ? model[index] : ""
                    if (root.view.query !== name) root.catalog.featured("featured", name)
                }
            }
            Item { visible: root.featured; Layout.fillWidth: true }
            LibrarySearchField {
                id: field
                objectName: "catalogSearch"
                visible: root.active && !root.view.nested && root.catalog.features.search
                         && (!root.catalog.features.mixed || root.publicSearch)
                Layout.fillWidth: true
                Layout.minimumWidth: 110
                maximumLength: 96
                theme: root.theme
                placeholderText: "搜索" + (root.publicSearch ? root.categoryLabel : root.resultTitle)
                onAccepted: root.catalog.search(text)
                onTextEdited: if (root.compact && !text.trim() && root.view.query) root.catalog.search("")
            }
            AppButton {
                visible: field.visible
                objectName: "catalogSubmit"
                implicitWidth: root.compact ? 52 : 86
                enabled: !root.publicSearch || field.text.trim().length > 0
                text: "搜索"
                theme: root.theme
                onClicked: root.catalog.search(field.text)
            }
            AppButton {
                objectName: "catalogClear"
                visible: field.visible && !!(field.text || root.view.query)
                text: "清空"
                implicitWidth: 62
                quiet: true
                theme: root.theme
                onClicked: {
                    field.clear()
                    root.catalog.search("")
                }
            }
            Label {
                visible: !!root.view.nested || root.view.portal === "recommend"
                Layout.fillWidth: true
                color: root.theme.secondaryText
                font.pixelSize: root.theme.typeMetadata
                text: root.view.nested ? "仅显示当前可读取的条目" : "为你推荐"
                elide: Text.ElideRight
            }
            AppButton {
                objectName: "catalogRefresh"
                implicitWidth: root.compact ? 52 : 86
                visible: !root.view.prompt
                text: root.view.loading || root.view.checking ? "取消"
                      : root.view.error && !root.entries.length ? "重试" : "刷新"
                theme: root.theme
                onClicked: root.view.loading || root.view.checking ? root.catalog.cancel() : root.catalog.refresh()
            }
            PlaylistViewSwitch {
                visible: root.showLayouts
                namePrefix: "catalog"
                theme: root.theme
                grid: root.grid
                onRequested: useGrid => {
                    if (root.grid) tiles.savePosition()
                    else root.catalog.rememberScroll(results.contentY - results.originY)
                    root.preferences.setCatalogGrid(root.view.portal, useGrid)
                }
            }
        }
        Rectangle {
            objectName: "catalogToolbarDivider"
            Layout.fillWidth: true
            Layout.preferredHeight: 1
            color: root.theme.separator
        }
        Item {
            id: resultArea
            Layout.fillWidth: true
            Layout.fillHeight: true
            readonly property int edge: root.compact ? root.theme.spaceSm : root.theme.spaceMd
            readonly property bool columns: !root.compact && width >= 800 && root.view.category === "track"
            CatalogResultLine {
                activityCatalog: root.catalog
                id: headings
                objectName: "catalogHeadings"
                visible: resultArea.columns && results.count > 0
                x: resultArea.edge
                width: Math.max(0, results.safeContentWidth - resultArea.edge * 2)
                height: visible ? 26 : 0
                theme: root.theme
                compact: root.compact
                columns: resultArea.columns
                withActions: !!root.view.online
                offset: root.view.start || 0
            }
            ColumnLayout {
                visible: !!root.view.needsLogin
                anchors.centerIn: parent
                spacing: root.theme.spaceMd
                Label {
                    text: "登录后查看个性化推荐"
                    color: root.theme.secondaryText
                    font.pixelSize: root.theme.typeBody
                }
                AppButton {
                    Layout.alignment: Qt.AlignHCenter
                    objectName: "catalogRecommendationSignIn"
                    theme: root.theme
                    text: "登录音乐源"
                    onClicked: root.openPersonal("", -1)
                }
            }
            Label {
                objectName: "catalogEmpty"
                anchors.centerIn: parent
                width: parent.width - 16
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                visible: !root.quickDefault && !root.entries.length && !root.view.needsLogin
                text: root.view.loading ? "正在读取目录…" : root.view.error
                      || (root.publicSearch && !root.view.query ? "输入关键词搜索" + root.categoryLabel
                          : root.view.prompt ? "输入艺术家名称开始搜索"
                          : root.view.portal === "recommend" && !root.view.nested ? "当前账号暂时没有可读取的推荐"
                          : root.view.more ? "本页没有可显示的条目，可继续翻页" : "没有可显示的结果")
                font.pixelSize: root.theme.typeBody
                color: root.view.error ? root.theme.error : root.theme.secondaryText
            }
            Loader {
                id: quick
                anchors.fill: parent
                active: root.accountAvailable && !!root.catalog.quickHistory
                visible: root.quickDefault
                sourceComponent: QuickAccess {
                    catalog: root.catalog
                    theme: root.theme
                    artwork: root.sessionArtwork
                }
            }
            CatalogPlaylistGrid {
                id: tiles
                anchors.fill: parent
                visible: root.grid
                theme: root.theme
                artwork: root.sessionArtwork
                selectedIndex: root.view.selected ?? -1
                catalog: root.catalog
                model: root.grid ? root.entries : []
                CoverViewport {
                    view: tiles
                    stride: tiles.cellHeight
                    columns: tiles.columns
                    onRequested: (first, count) => {
                        if (root.catalog && root.catalog.showCoverWindow) root.catalog.showCoverWindow("grid", first, count)
                    }
                }
            }
            QonicListView {
                id: results
                objectName: "catalogList"
                visible: !root.grid && !root.quickDefault
                theme: root.theme
                wheelStep: root.compact ? 48 : 56
                cacheBuffer: 3 * wheelStep
                anchors.fill: parent
                anchors.topMargin: headings.height
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                model: root.grid ? [] : root.entries
                currentIndex: -1
                CoverViewport {
                    view: results
                    stride: results.wheelStep
                    onRequested: (first, count) => {
                        if (root.catalog && root.catalog.showCoverWindow) root.catalog.showCoverWindow("catalog", first, count)
                    }
                }
                function restorePosition() {
                    if (!root.catalog || !visible || !count) return
                    forceLayout()
                    const maxScroll = Math.max(0, contentHeight - height)
                    contentY = originY + Math.min(root.catalog.state.scroll || 0, maxScroll)
                }
                function activate(index) {
                    root.catalog.rememberScroll(contentY - originY)
                    root.catalog.select(index)
                }
                onVisibleChanged: if (visible) Qt.callLater(restorePosition)
                // Wheel animation changes contentY without starting a native flick.
                onManualScrollStarted: scrollSettled.restart()
                Timer {
                    id: scrollSettled
                    interval: 180
                    onTriggered: if (root.catalog && results.visible && results.count)
                        root.catalog.rememberScroll(results.contentY - results.originY)
                }
                onMovementEnded: if (root.catalog && visible && count) root.catalog.rememberScroll(contentY - originY)
                onActiveFocusChanged: if (activeFocus && currentIndex < 0 && count) currentIndex = 0
                Keys.onReturnPressed: activate(currentIndex)
                delegate: ItemDelegate {
                    id: row
                    required property int index
                    required property var modelData
                    objectName: "catalogRow-" + index
                    width: results.safeContentWidth
                    readonly property bool card: modelData.kind === "artist"
                        && (root.view.category === "artist" || (index === 0 && !!root.view.artistCard))
                    height: card ? 76 : results.wheelStep
                    padding: 0
                    leftPadding: resultArea.edge
                    rightPadding: resultArea.edge
                    hoverEnabled: true
                    Accessible.name: modelData.title + " " + modelData.artist
                    Accessible.selected: row.index === root.view.selected
                    QonicTip {
                        theme: root.theme
                        objectName: "catalogRowTip"
                        requested: row.hovered && !row.contentItem.heartHovered && !row.contentItem.pickingArtist
                        readonly property string detail: [row.modelData.artist, row.modelData.album]
                            .map(value => (value || "").trim()).filter(value => value.length).join(" · ")
                        message: (row.modelData.title || "").trim() + (detail ? "\n" + detail : "")
                    }
                    background: Rectangle {
                        radius: root.theme.rowRadius
                        color: row.index === root.view.selected
                               ? root.theme.selectedRowFill(row.hovered, row.pressed, false)
                               : row.hovered ? root.theme.hover : "transparent"
                        readonly property bool menuTarget: root.theme.interfaceStyle.active && songMenu.visible
                                                             && songMenu.valid && songMenu.rowIndex === row.index
                        border.width: menuTarget || row.visualFocus || (results.activeFocus && row.ListView.isCurrentItem) ? 1 : 0
                        border.color: menuTarget ? root.theme.interfaceStyle.menuTarget : root.theme.accent
                        Rectangle {
                            visible: row.index === root.view.selected
                            anchors.verticalCenter: parent.verticalCenter
                            x: 3
                            width: 3
                            height: 22
                            radius: 2
                            color: root.theme.accent
                        }
                    }
                    contentItem: CatalogResultLine {
                        editSource: root.editSource
                        visible: !row.card
                        theme: root.theme
                        compact: root.compact
                        columns: resultArea.columns
                        rowIndex: row.index
                        activityCatalog: root.catalog
                        delegateItem: row
                        onArtistChosen: credit => {
                            root.catalog.rememberScroll(results.contentY - results.originY)
                            root.catalog.rowArtist(row.index, row.modelData.recordingKey, credit)
                        }
                        onAlbumChosen: {
                            root.catalog.rememberScroll(results.contentY - results.originY)
                            root.catalog.rowAlbum(row.index, row.modelData.recordingKey)
                        }
                        withActions: !!root.view.online
                        mixed: root.view.mode === "mixed"
                        onRequested: appendOnly => row.play(appendOnly)
                        record: row.modelData
                        offset: root.view.start || 0
                        selected: row.index === root.view.selected
                        artwork: root.sessionArtwork[row.modelData.recordingKey]
                                 || root.sessionArtwork[row.modelData.previewKey] || ""
                    }
                    Loader {
                        active: row.card
                        anchors.fill: parent
                        anchors.margins: resultArea.edge
                        sourceComponent: ArtistCard {
                            objectName: "catalogArtistCard-" + row.index
                            theme: root.theme
                            profile: row.modelData
                            artwork: root.sessionArtwork[row.modelData.previewKey] || ""
                        }
                    }
                    function play(appendOnly) {
                        if (row.modelData.kind !== "track" || !row.modelData.checkable || !root.view.online) return
                        const key = row.modelData.recordingKey
                        results.currentIndex = row.index
                        results.activate(row.index)
                        if (root.view.selection.recordingKey === key)
                            root.catalog.playSelected(appendOnly)
                    }
                    TapHandler {
                        acceptedButtons: Qt.RightButton
                        enabled: row.modelData.kind === "track"
                        onTapped: point => songMenu.showFor(row, point.position.x, point.position.y)
                    }
                    Keys.onMenuPressed: if (row.modelData.kind === "track") songMenu.showFor(row, width / 2, height / 2)
                    onDoubleClicked: play(false)
                    onClicked: {
                        results.currentIndex = index
                        results.activate(index)
                    }
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            visible: !root.view.prompt && !root.view.needsLogin
            Layout.preferredHeight: root.theme.controlHeight
            PlaybackStatus {
                theme: root.theme
                catalog: root.catalog
                labelName: "catalogPageStatus"
                summary: root.entries.length && root.view.error ? root.view.error + " · 已保留原页"
                    : root.view.checking ? "正在检查音源…" : root.view.checkMessage
                      || ("本页 " + root.entries.length + " 项" + (root.view.partial
                          ? " · " + (root.view.partialMessage || "部分内容暂不可用") : ""))
            }
            CollectionPager {
                theme: root.theme
                page: root.view.page || 1
                total: root.view.pageCount
                busy: !!root.view.loading
                more: !!root.view.more
                personal: false
                onTurn: step => root.catalog.turnPage(step)
            }
        }
    }
    Loader {
        id: pane
        anchors.fill: parent
        active: !!root.currentList
        sourceComponent: PlaylistPane {
            editSource: root.inPersonal ? "personal_playlist" : "playlist"
            theme: root.theme
            catalog: root.catalog
            browser: root.currentList || (root.catalog && root.catalog.playlist)
            artwork: root.sessionArtwork
            compact: root.compact
            sourceWidth: root.compact ? 0 : root.sourceWidth
            onBack: {
                if (!root.inPersonal) root.catalog.back()
                else if (root.catalog.account.state.hasShelfParent) root.catalog.account.back()
                else root.personal = false
            }
        }
    }
    SourcePanel {
        id: accountPanel
        anchors.fill: parent
        active: root.accountAvailable && root.personal && !root.compact && !root.currentList
        panel: root.accountAvailable && root.catalog.musicSources && root.catalog.musicSources.panels.account || null
        initial: () => ({sessionArtwork: Qt.binding(() => root.sessionArtwork),
                         sourceWidth: Qt.binding(() => root.sourceWidth),
                         theme: Qt.binding(() => root.theme), catalog: root.catalog})
        Connections {
            target: accountPanel.item
            function onReturnRequested() {
                if (root.catalog && root.catalog.account) root.catalog.account.cancel()
                root.personal = false
            }
        }
    }
}
