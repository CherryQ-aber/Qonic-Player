import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// One viewport for the full sidebar. The open category stays above its rows.
Item {
    id: root
    readonly property var sourceAccount: typeof externalCatalog !== "undefined" && externalCatalog && externalCatalog.musicSources ? externalCatalog.musicSources.platform : null
    required property var theme
    required property var account
    property Component navigation
    property bool personal: false
    property bool quick: false
    property string expanded: "created"
    readonly property var info: account && account.state || ({})
    readonly property bool signed: !!info.signed
    readonly property var lists: account && signed ? account.sidebarLists : ({})
    readonly property var pictures: account && signed ? account.playlistImages.sections || ({}) : ({})
    readonly property var playing: account && signed && info.indexReady && account.playingShelf
            && typeof playerViewModel !== "undefined" && playerViewModel
            && ["正在播放", "已暂停"].includes(playerViewModel.playbackState)
            ? account.playingShelf(playerViewModel.currentTrackId) : ({})
    readonly property string prefix: quick ? "quick" : "personal"
    readonly property string owner: quick ? "quick" : "side"
    readonly property var groups: {
        const rows = [
            {key: "liked", title: "我喜欢的音乐", icon: "favorites"},
            {key: "created", title: "创建的歌单", icon: "playlists"}
        ]
        if (lists.other && lists.other.length)
            rows.push({key: "other", title: "其他歌单", icon: "library"})
        rows.push({key: "saved", title: "收藏的歌单", icon: "playlistAdd"})
        return rows
    }
    readonly property var titles: lists[expanded] || []
    readonly property string section: titles.length && !(expanded === "liked" && titles.length === 1) ? expanded : ""
    readonly property var covers: pictures[section] || ({})
    readonly property int step: quick ? 44 : height > 480 ? 41 : 35
    readonly property int gap: 3
    readonly property int menuHeight: menu.item ? menu.height + theme.spaceXs : 0
    // Keep headings together when folded. A short list takes only its row height,
    // while a long one leaves the next heading within reach at the bottom.
    readonly property int openIndex: section ? groups.findIndex(g => g.key === section) : groups.length - 1
    readonly property int scrollingHeadings: quick || !openIndex ? 0 : 1
    readonly property real leading: menuHeight + scrollingHeadings * step
    readonly property real revealed: section ? Math.max(0, Math.min(leading, list.originY - list.contentY)) : leading
    readonly property real afterRows: Math.min(list.available, leading + list.contentHeight) + gap
    signal opened(string section, int row, bool play)
    clip: true

    component SourceIndicator: SongIndicator {
        theme: root.theme
        // Only mark the actual source. Pending requests belong to song rows.
        catalog: null
        key: visible && player ? player.currentTrackId : ""
        Layout.preferredWidth: 16
        Layout.preferredHeight: 16
        Layout.alignment: Qt.AlignVCenter
    }

    function toggle(key) {
        if (!info.indexReady) {
            expanded = key
            account.ensureQuickShelves()
        } else if ((lists[key] || []).length) {
            expanded = expanded === key ? "" : key
        }
    }
    onSignedChanged: if (account && !signed) {
        expanded = "created"
        positions.offsets = ({})
    }

    Loader {
        id: menu
        z: 1
        width: root.width
        y: root.revealed - root.leading
        active: !!root.navigation && !!root.account
        sourceComponent: root.navigation
    }

    Repeater {
        model: root.groups
        delegate: Button {
            id: heading
            z: 1
            required property var modelData
            required property int index
            readonly property string section: modelData.key
            readonly property var titles: root.lists[section] || []
            readonly property var covers: root.pictures[section] || ({})
            readonly property bool single: section === "liked" && titles.length === 1
            readonly property bool showing: root.section === section
            // A heading follows expansion. Only a direct playlist follows the open detail.
            readonly property bool current: single ? root.personal && root.signed && root.info.section === section
                                                   : showing
            readonly property bool sourcePlaying: root.playing.section === section && !showing
            readonly property bool dense: createButton.visible && width < (sourcePlaying ? 196 : 174)
            readonly property bool showGlyphs: GraphicsInfo.api !== GraphicsInfo.Software || y + height / 2 >= 10
            readonly property bool showLikedCover: root.quick && visible && single
            onShowLikedCoverChanged: if (root.account && root.account.shelfWindow && section === "liked")
                root.account.shelfWindow("quick", "liked", 0, showLikedCover ? 1 : 0)
            objectName: root.prefix + "Section-" + section
            width: root.width
            height: root.step - root.gap
            y: (index - root.scrollingHeadings) * root.step
               + (index <= root.openIndex ? root.revealed : root.afterRows)
            visible: y + height > 0
            implicitWidth: 0
            verticalPadding: root.quick ? 4 : 2
            leftPadding: 6
            rightPadding: 3
            hoverEnabled: true
            text: heading.modelData.title
            Accessible.name: text + (heading.single ? "" : " " + heading.titles.length)
            Accessible.description: (heading.sourcePlaying ? "当前播放来源，" : "")
                                    + (heading.single ? "打开歌单" : heading.showing ? "折叠" : "展开")
            background: Rectangle {
                radius: root.theme.rowRadius
                color: heading.showing ? Qt.alpha(root.theme.accent, heading.hovered ? .14 : .08)
                       : heading.current ? root.theme.interfaceStyle.choose(root.theme.librarySelection, root.theme.interfaceStyle.selection)
                       : heading.hovered ? root.theme.hover : "transparent"
                border.width: heading.visualFocus ? 1 : 0
                border.color: root.theme.accent
            }
            contentItem: RowLayout {
                spacing: heading.dense ? 1 : 4
                Glyph {
                    visible: heading.showGlyphs && (!root.quick || !heading.single)
                             && !(heading.dense && (heading.sourcePlaying || heading.width < 142))
                    Layout.preferredWidth: heading.dense ? 16 : 20
                    Layout.preferredHeight: 18
                    kind: heading.modelData.icon
                    ink: heading.current ? root.theme.accent : root.theme.secondaryText
                }
                CoverTile {
                    objectName: heading.objectName + "-cover"
                    visible: root.quick && heading.single
                    Layout.preferredWidth: 32
                    Layout.preferredHeight: 32
                    theme: root.theme
                    source: heading.covers[0] || ""
                    decodeSize: 80
                    radius: 6
                }
                Label {
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    text: heading.text
                    elide: Text.ElideRight
                    font.pixelSize: heading.dense && heading.width < 156 ? root.theme.typeMetadata : root.theme.typeControl
                    font.weight: heading.current ? Font.DemiBold : Font.Normal
                    color: heading.current ? root.theme.accent : root.theme.secondaryText
                }
                SourceIndicator {
                    objectName: heading.objectName + "-playing"
                    visible: heading.sourcePlaying && heading.showGlyphs
                    Layout.rightMargin: heading.single && !root.quick ? root.theme.spaceMd - heading.rightPadding : 0
                }
                AppButton {
                    id: createButton
                    objectName: root.prefix + "CreatePlaylist"
                    readonly property var editor: sourceAccount && sourceAccount.edits || null
                    visible: heading.section === "created" && root.signed && !!editor && heading.showGlyphs
                    implicitWidth: heading.dense ? 24 : 26
                    implicitHeight: 26
                    theme: root.theme
                    quiet: true
                    iconOnly: true
                    glyph: "plus"
                    Accessible.name: "新建个人歌单"
                    onClicked: editor.startCreate("")
                    QonicTip { theme: root.theme; message: parent.Accessible.name }
                }
                Label {
                    visible: !!root.info.indexReady && !heading.single
                    text: String(heading.titles.length)
                    color: root.theme.mutedText
                    font.pixelSize: root.theme.typeCaption
                }
                Glyph {
                    visible: heading.showGlyphs && !heading.single && heading.titles.length > 0
                    Layout.preferredWidth: 13
                    Layout.preferredHeight: 13
                    kind: "down"
                    rotation: heading.showing ? 0 : -90
                    ink: heading.showing ? root.theme.accent : root.theme.secondaryText
                }
                AppButton {
                    visible: root.quick && heading.single
                    implicitWidth: 32
                    implicitHeight: 32
                    theme: root.theme
                    quiet: true
                    iconOnly: true
                    glyph: "play"
                    Accessible.name: "播放我喜欢的音乐"
                    onClicked: root.opened(heading.section, 0, true)
                }
            }
            onClicked: {
                if (!root.signed || single) root.opened(section, single ? 0 : -1, false)
                else root.toggle(section)
            }
        }
    }

    // Let the wheel work over the headings as well as over the playlist rows.
    Item { id: wheelSurface; anchors.fill: parent; z: 2 }
    QonicListView {
        id: list
        objectName: root.prefix + "List-" + root.section
        readonly property int available: Math.max(0, root.height - (root.groups.length - root.scrollingHeadings) * root.step)
        // Fit whole rows between the fixed quick-panel buttons, including the 40px cover.
        readonly property int slots: Math.max(1, Math.min(Math.floor(available / 46), Math.round(available / 52)))
        readonly property int pitch: root.quick ? Math.max(46, Math.min(58, Math.floor(available / slots))) : 44
        y: (root.openIndex + 1 - root.scrollingHeadings) * root.step
        width: root.width
        height: root.quick ? Math.min(available, slots * pitch - spacing) : available
        topMargin: root.leading
        visible: !!root.section
        theme: root.theme
        wheelArea: wheelSurface
        wheelStep: visible ? pitch : 0
        ScrollBar.vertical.policy: ScrollBar.AlwaysOff
        contentWidth: width
        reuseItems: true
        boundsBehavior: Flickable.StopAtBounds
        snapMode: ListView.SnapToItem
        model: root.section ? root.titles : []
        spacing: 2
        cacheBuffer: pitch * 2
        currentIndex: -1
        QuickScroll { id: positions; view: list; section: root.section; stride: root.quick ? list.pitch : 1 }
        CoverViewport {
            view: list
            stride: list.pitch
            property string publishedSection: ""
            property var recipient: null
            onRequested: (first, count) => {
                if (recipient && (!count || publishedSection !== root.section || recipient !== root.account))
                    recipient.shelfWindow(root.owner, publishedSection, 0, 0)
                recipient = count && root.section && root.account && root.account.shelfWindow ? root.account : null
                publishedSection = root.section
                if (recipient) recipient.shelfWindow(root.owner, publishedSection, first, count)
            }
        }
        delegate: ItemDelegate {
            id: shelf
            required property int index
            required property string modelData
            objectName: root.prefix + "Shelf-" + root.section + "-" + index
            width: list.width
            height: list.pitch - list.spacing
            padding: root.quick ? Math.min(4, (height - 40) / 2) : 4
            hoverEnabled: true
            readonly property bool selected: root.personal && root.info.section === root.section
                                              && root.info.nested && root.info.shelfIndex === index
            readonly property bool playing: root.playing.section === root.section && root.playing.index === index
            readonly property real centerY: y + height / 2 - list.contentY
            readonly property bool showGlyphs: GraphicsInfo.api !== GraphicsInfo.Software
                    || (centerY >= 12 && centerY <= list.height - 12)
            Accessible.name: modelData
            Accessible.description: playing ? "当前播放来源" : ""
            Accessible.selected: selected
            contentItem: RowLayout {
                spacing: 6
                CoverTile {
                    objectName: shelf.objectName + "-cover"
                    Layout.preferredWidth: root.quick ? 40 : 32
                    Layout.preferredHeight: root.quick ? 40 : 32
                    theme: root.theme
                    showPlaceholder: shelf.showGlyphs
                    source: root.covers[shelf.index] || ""
                    decodeSize: 96
                    radius: 6
                }
                Label {
                    id: title
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    text: shelf.modelData
                    textFormat: Text.PlainText
                    color: shelf.selected ? root.theme.accent : root.theme.primaryText
                    font.pixelSize: root.theme.typeControl
                    elide: Text.ElideRight
                }
                SourceIndicator {
                    objectName: shelf.objectName + "-playing"
                    visible: shelf.playing && shelf.showGlyphs
                    inViewport: shelf.centerY >= 0 && shelf.centerY <= list.height
                    Layout.rightMargin: root.quick ? 0 : root.theme.spaceMd - shelf.rightPadding
                }
                AppButton {
                    objectName: shelf.objectName + "-play"
                    visible: root.quick && shelf.showGlyphs
                    implicitWidth: 32
                    theme: root.theme
                    quiet: true
                    iconOnly: true
                    glyph: "play"
                    Accessible.name: "播放 " + shelf.modelData
                    onClicked: root.opened(root.section, shelf.index, true)
                }
            }
            background: Rectangle {
                radius: root.theme.rowRadius
                color: shelf.selected ? root.theme.interfaceStyle.choose(root.theme.librarySelection, root.theme.interfaceStyle.selection) : shelf.hovered ? root.theme.hover : "transparent"
                border.width: shelf.visualFocus ? 1 : 0
                border.color: root.theme.accent
            }
            onClicked: root.opened(root.section, index, false)
            Keys.onReturnPressed: click()
            Keys.onEnterPressed: click()
            QonicTip { theme: root.theme; message: shelf.modelData; requested: shelf.hovered && title.truncated }
        }
    }
}
