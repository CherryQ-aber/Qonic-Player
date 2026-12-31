import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Popup {
    id: picker
    required property var theme
    required property var library
    required property string trackId
    readonly property var playlists: visible ? library.playlists : []
    readonly property var covers: visible ? library.playlistCovers : ({})
    readonly property string query: search.text.trim().toLowerCase()
    readonly property var matches: query
        ? playlists.filter(entry => entry.name.toLowerCase().includes(query)) : playlists

    width: 310
    // Keep the search box still as matches are filtered.
    height: 2 * padding + 30 + search.implicitHeight + 16
          + 44 * Math.max(2, Math.min(6, playlists.length))
    padding: 12
    modal: true
    dim: false
    focus: true
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    onOpened: search.forceActiveFocus()
    onClosed: search.clear()
    // A track change must never redirect a pending click to the next song.
    onTrackIdChanged: if (visible) close()

    function save(playlistId) {
        if (!visible || !trackId || playlistId < 0) return
        library.addTrackToPlaylist(playlistId, trackId)
        close()
    }

    background: PopupSurface { paletteTheme: picker.theme; radius: 14 }
    contentItem: ColumnLayout {
        spacing: 8
        RowLayout {
            Label {
                Layout.fillWidth: true
                text: "收藏到歌单"
                color: picker.theme.primaryText
                font.weight: Font.DemiBold
            }
            AppButton {
                theme: picker.theme
                glyph: "close"
                iconOnly: true
                quiet: true
                Layout.preferredWidth: 32
                Layout.preferredHeight: 30
                Accessible.name: "关闭"
                onClicked: picker.close()
            }
        }
        LibrarySearchField {
            id: search
            objectName: "playlistPickerSearch"
            Layout.fillWidth: true
            theme: picker.theme
            placeholderText: "搜索或输入新歌单名称"
            Accessible.name: placeholderText
            Keys.onDownPressed: if (choices.count) {
                choices.forceActiveFocus()
                choices.currentIndex = 0
            }
            onAccepted: if (choices.count === 1) picker.save(picker.matches[0].playlistId)
        }
        ListView {
            id: choices
            objectName: "playlistPickerList"
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: count > 0
            model: picker.matches
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: QonicScrollBar { theme: picker.theme }
            Keys.onReturnPressed: if (currentItem) currentItem.click()
            Keys.onEnterPressed: if (currentItem) currentItem.click()
            delegate: ItemDelegate {
                id: entry
                required property var modelData
                objectName: "playlistChoice-" + modelData.playlistId
                width: choices.width - 10
                height: 44
                padding: 6
                hoverEnabled: true
                Accessible.name: modelData.name
                onClicked: picker.save(modelData.playlistId)
                background: Rectangle {
                    radius: 8
                    color: entry.pressed ? picker.theme.pressed
                        : entry.hovered || (choices.activeFocus && entry.ListView.isCurrentItem)
                            ? picker.theme.hover : "transparent"
                }
                contentItem: RowLayout {
                    spacing: 10
                    PlaylistCover {
                        Layout.preferredWidth: 32
                        Layout.preferredHeight: 32
                        theme: picker.theme
                        paths: picker.covers[entry.modelData.playlistId] || []
                        decodeSize: 80
                    }
                    Label {
                        Layout.fillWidth: true
                        text: entry.modelData.name
                        color: picker.theme.primaryText
                        elide: Text.ElideRight
                        QonicTip { message: parent.text; requested: entry.hovered && parent.truncated; theme: picker.theme }
                    }
                }
            }
        }
        Label {
            Layout.fillHeight: true
            verticalAlignment: Text.AlignVCenter
            visible: !choices.count
            text: picker.query ? "没有匹配的歌单" : "输入名称创建第一个歌单"
            color: picker.theme.secondaryText
        }
        AppButton {
            objectName: "playlistPickerCreate"
            visible: !!picker.query && !picker.playlists.some(entry => entry.name.toLowerCase() === picker.query)
            Layout.fillWidth: true
            theme: picker.theme
            glyph: "plus"
            text: "新建并收藏到“" + search.text.trim() + "”"
            onClicked: picker.save(picker.library.createPlaylist(search.text.trim()))
        }
    }
}
