import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    required property var theme
    required property var catalog
    required property var artwork
    required property real sourceWidth
    readonly property var artist: catalog.artist
    readonly property var info: artist.state
    readonly property bool songs: ["hot", "all"].includes(info.tab)
    readonly property bool canSearch: songs || !!info.nested
    function focusSearch() { return info.nested ? album.focusSearch() : songs && works.focusSearch() }

    ColumnLayout {
        visible: !root.info.nested
        anchors.fill: parent
        spacing: root.theme.spaceSm
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 94
            radius: root.theme.rowRadius
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0; color: Qt.alpha(root.theme.accent, .135) }
                GradientStop { position: 1; color: Qt.alpha(root.theme.accent, .015) }
            }
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 4
                anchors.rightMargin: root.sourceWidth + 8
                AppButton {
                    theme: root.theme
                    objectName: "artistBack"
                    glyph: "back"
                    iconOnly: true
                    quiet: true
                    implicitWidth: implicitHeight
                    Accessible.name: "返回上一级"
                    onClicked: root.artist.back()
                }
                ArtistCard {
                    objectName: "artistProfile"
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    theme: root.theme
                    large: true
                    profile: root.info
                    artwork: root.artwork[root.info.previewKey] || ""
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: root.theme.spaceXs
            Repeater {
                model: [{key:"hot", label:"热门歌曲"}, {key:"all", label:"全部歌曲"},
                        {key:"albums", label:"专辑"}, {key:"bio", label:"简介"}]
                delegate: AppButton {
                    required property var modelData
                    readonly property string section: modelData.key
                    objectName: "artistSection-" + section
                    visible: section === "hot" || (section === "all" && !!root.info.hasAll)
                        || (section === "albums" && !!root.info.hasAlbums) || (section === "bio" && !!root.info.bio)
                    theme: root.theme
                    implicitWidth: section === "albums" || section === "bio" ? 55 : 82
                    text: section === "all" && root.info.limited ? "可读作品" : modelData.label
                    quiet: true
                    selected: root.info.tab === section
                    onClicked: root.artist.tab(section)
                }
            }
            Item { Layout.fillWidth: true }
            AppButton {
                objectName: "artistPlayAll"
                visible: root.songs
                theme: root.theme
                glyph: "play"
                text: root.info.tab === "hot" ? "播放热门" : root.info.limited ? "播放所列" : "播放全部"
                enabled: root.artist.songs.state.canUseSongs
                implicitWidth: 110
                onClicked: root.artist.songs.playCollection(false)
            }
            AppButton {
                objectName: "artistQueue"
                visible: root.songs
                theme: root.theme
                glyph: "queueAdd"
                text: "加入队列"
                enabled: root.artist.songs.state.canUseSongs
                iconOnly: root.width < 680
                implicitWidth: iconOnly ? 36 : 108
                Accessible.name: "将当前作品列表加入队列"
                onClicked: root.artist.songs.playCollection(true)
            }
            AppButton {
                visible: !!root.info.error
                enabled: !root.info.busy
                theme: root.theme
                glyph: "refresh"
                iconOnly: true
                implicitWidth: 36
                Accessible.name: "重试读取歌手资料"
                QonicTip { theme: root.theme; message: root.info.error || "" }
                onClicked: root.artist.turn(0)
            }
        }
        PlaylistPane {
            id: works
            editSource: "artist"
            visible: root.songs
            Layout.fillWidth: true
            Layout.fillHeight: true
            theme: root.theme
            catalog: root.catalog
            browser: root.artist.songs
            artwork: root.artwork
            standalone: false
            searchHint: root.info.tab === "hot" ? "搜索热门歌曲" : "搜索歌手作品"
        }
        ScrollView {
            visible: root.info.tab === "bio"
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            contentWidth: availableWidth
            Label {
                objectName: "artistBio"
                width: parent.width
                padding: 12
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                text: root.info.bio || ""
                lineHeight: 1.5
                color: root.theme.secondaryText
                font.pixelSize: root.theme.typeBody
            }
        }
        CatalogPlaylistGrid {
            id: grid
            visible: root.info.tab === "albums"
            Layout.fillWidth: true
            Layout.fillHeight: true
            theme: root.theme
            catalog: root.artist
            artwork: root.artwork
            selectedIndex: root.info.selected ?? -1
            model: root.artist.albums
            CoverViewport {
                view: grid
                stride: grid.cellHeight
                columns: grid.columns
                onRequested: (first, count) => { if (root.artist) root.artist.window(first, count) }
            }
            Connections {
                target: root.artist
                function onAlbumsChanged() { Qt.callLater(grid.restorePosition) }
            }
        }
        RowLayout {
            visible: grid.visible
            Layout.fillWidth: true
            PlaybackStatus {
                theme: root.theme
                catalog: root.catalog
                summary: root.info.busy ? "正在读取专辑…" : root.info.error || "本页 " + grid.count + " 张专辑"
            }
            CollectionPager {
                theme: root.theme
                page: root.info.page || 1
                total: null
                busy: !!root.info.busy
                more: !!root.info.more
                personal: false
                onTurn: step => root.artist.turn(step)
            }
        }
    }
    PlaylistPane {
        id: album
        editSource: "album"
        anchors.fill: parent
        visible: !!root.info.nested
        theme: root.theme
        browser: root.artist.album
        catalog: root.catalog
        artwork: root.artwork
        sourceWidth: root.sourceWidth
        searchHint: "搜索专辑内的歌曲"
        onBack: root.artist.back()
    }
}
