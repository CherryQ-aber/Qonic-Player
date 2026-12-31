import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Match LibraryTrackRow's columns even with no delegates, or while the list is scrolled.
Item {
    id: root
    objectName: "localSongHeader"
    required property var theme
    required property bool reorderable
    readonly property bool wide: width >= theme.libraryTrackStatusThreshold

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: root.theme.spaceMd
        anchors.rightMargin: root.theme.spaceXs
        spacing: root.wide ? root.theme.spaceMd : root.theme.spaceSm

        Label {
            objectName: "localNumberHeader"
            text: "#"
            Layout.preferredWidth: root.theme.libraryTrackNumberWidth
            horizontalAlignment: Text.AlignHCenter
            color: root.theme.mutedText
            font.pixelSize: root.theme.typeMetadata
        }
        Item { Layout.preferredWidth: root.theme.libraryTrackArtworkSize }
        Label {
            objectName: "localTitleHeader"
            text: "标题"
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            color: root.theme.mutedText
            font.pixelSize: root.theme.typeMetadata
        }
        Label {
            objectName: "localAlbumHeader"
            text: "专辑"
            visible: root.width >= root.theme.libraryAlbumColumnThreshold
            Layout.preferredWidth: root.theme.libraryAlbumColumnWidth
            color: root.theme.mutedText
            font.pixelSize: root.theme.typeMetadata
        }
        Label {
            objectName: "localDurationHeader"
            text: "时长"
            visible: root.width >= root.theme.libraryDurationColumnThreshold
            Layout.preferredWidth: root.theme.libraryDurationColumnWidth
            horizontalAlignment: Text.AlignRight
            color: root.theme.mutedText
            font.pixelSize: root.theme.typeMetadata
        }
        Item { visible: root.wide; Layout.preferredWidth: root.theme.libraryTrackStatusWidth }
        Item { visible: root.wide; Layout.preferredWidth: root.theme.libraryTrackFavoriteSize }
        Item { visible: root.reorderable; Layout.preferredWidth: root.theme.libraryTrackGripSize }
        Item { Layout.preferredWidth: root.theme.libraryTrackMoreSize }
    }
}
