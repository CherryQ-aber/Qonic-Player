import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: root
    objectName: "libraryTrackRow"
    required property var theme
    required property string trackId
    required property string title
    required property string artist

    property string album: ""
    property string artworkUrl: ""
    property string currentStatus: ""
    property int durationMs: 0
    property int rowNumber: 0
    property bool centerRowNumber: false
    property bool selected: false
    property bool current: false
    property var artistLinks: []
    property bool albumLink: false
    signal artistChosen(int credit)
    signal albumChosen()
    property bool favorite: false
    property string editSource: "library"
    property bool compactDensity: false
    property bool located: false
    property bool menuTarget: false
    property bool keyboardTarget: false
    property bool reorderable: false
    property var reorderGesture: null
    property int reorderIndex: -1
    readonly property int reorderOffset: reorderGesture ? reorderGesture.shift(reorderIndex) : 0
    opacity: reorderGesture && reorderGesture.destination >= 0
             && reorderIndex === reorderGesture.sourceIndex ? 0 : 1
    transform: Translate {
        y: root.reorderGesture ? root.reorderOffset * root.reorderGesture.stride : 0
        Behavior on y {
            enabled: !!root.reorderGesture && root.reorderGesture.moving && !root.theme.reduced
            NumberAnimation { duration: 100; easing.type: Easing.OutCubic }
        }
    }
    property bool albumColumnVisible: false
    property bool durationColumnVisible: false
    readonly property alias reorderHandle: grip
    readonly property bool hovered: rowHover.hovered

    signal rowClicked(int button, real localX, real localY)
    signal rowDoubleClicked()
    signal moreRequested(var anchorItem)

    function formatDuration(milliseconds) {
        if (!isFinite(milliseconds) || milliseconds <= 0)
            return "--:--"
        const totalSeconds = Math.floor(milliseconds / 1000)
        const hours = Math.floor(totalSeconds / 3600)
        const minutes = Math.floor((totalSeconds % 3600) / 60)
        const seconds = totalSeconds % 60
        const twoDigits = function(value) { return value < 10 ? "0" + value : "" + value }
        return hours > 0
            ? hours + ":" + twoDigits(minutes) + ":" + twoDigits(seconds)
            : twoDigits(minutes) + ":" + twoDigits(seconds)
    }

    height: theme.libraryTrackRowHeight
    radius: theme.rowRadius
    color: selected ? theme.selectedRowFill(hovered, rowMouse.pressed, true)
           : theme.glass ? theme.interaction(hovered, rowMouse.pressed, false, false, true)
           : rowMouse.pressed ? theme.pressed : hovered ? theme.hover : "transparent"
    border.width: located || (theme.interfaceStyle.active && (menuTarget || keyboardTarget)) ? 1 : 0
    border.color: menuTarget ? theme.interfaceStyle.choose(theme.accent, theme.interfaceStyle.menuTarget)
                  : keyboardTarget ? theme.interfaceStyle.choose(theme.accent, theme.interfaceStyle.focus) : theme.accent
    Accessible.name: title + "，" + artist

    Rectangle {
        objectName: "libraryTrackCurrentIndicator"
        anchors.left: parent.left
        anchors.leftMargin: root.theme.spaceXs
        anchors.verticalCenter: parent.verticalCenter
        width: 3
        height: 24
        radius: 2
        visible: mark.accented
        color: root.theme.accent
    }

    RowLayout {
        z: 1
        anchors.fill: parent
        anchors.leftMargin: root.theme.spaceMd
        anchors.rightMargin: root.theme.spaceXs
        spacing: root.width < root.theme.libraryTrackStatusThreshold ? root.theme.spaceSm : root.theme.spaceMd

        SongIndicator {
            id: mark
            objectName: "libraryTrackNumber"
            key: root.trackId
            current: root.current
            theme: root.theme
            inViewport: !root.ListView.view || (root.y + root.height > root.ListView.view.contentY
                    && root.y < root.ListView.view.contentY + root.ListView.view.height)
            Layout.preferredWidth: root.theme.libraryTrackNumberWidth
            Layout.preferredHeight: 22
            number: root.rowNumber > 0 ? String(root.rowNumber) : ""
            color: root.theme.mutedText
            font.pixelSize: root.theme.typeMetadata
            horizontalAlignment: root.centerRowNumber ? Text.AlignHCenter : Text.AlignRight
            rightPadding: root.compactDensity && !root.centerRowNumber ? 6 : 0
        }

        CoverTile {
            Layout.preferredWidth: root.theme.libraryTrackArtworkSize
            Layout.preferredHeight: root.theme.libraryTrackArtworkSize
            theme: root.theme
            source: root.artworkUrl
            current: mark.accented
        }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.minimumWidth: root.width < root.theme.libraryTrackStatusThreshold ? 80 : 160
            spacing: 1

            Label {
                objectName: "libraryTrackTitle"
                Layout.fillWidth: true
                text: root.title
                color: mark.accented ? root.theme.accent : root.theme.primaryText
                font.pixelSize: root.compactDensity ? root.theme.typeControl : root.theme.typeBody
                font.weight: mark.accented ? Font.DemiBold : Font.Normal
                elide: Text.ElideRight
            }
            ArtistCredits {
                objectName: "libraryArtist-" + root.rowNumber
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                theme: root.theme
                names: root.artist
                links: root.artistLinks
                accented: mark.accented
                onChosen: credit => root.artistChosen(credit)
                font.pixelSize: root.compactDensity ? root.theme.typeCaption : root.theme.typeMetadata
                elide: Text.ElideRight
            }
        }

        ArtistCredits {
            objectName: "libraryTrackAlbum"
            theme: root.theme
            Layout.preferredWidth: root.theme.libraryAlbumColumnWidth
            visible: root.albumColumnVisible
            album: root.album
            albumLink: root.albumLink
            onAlbumChosen: root.albumChosen()
        }

        Label {
            objectName: "libraryTrackDuration"
            Layout.preferredWidth: root.theme.libraryDurationColumnWidth
            visible: root.durationColumnVisible
            text: root.formatDuration(root.durationMs)
            color: root.theme.mutedText
            font.pixelSize: root.theme.typeMetadata
            horizontalAlignment: Text.AlignRight
        }

        Label {
            Layout.preferredWidth: root.theme.libraryTrackStatusWidth
            visible: root.width >= root.theme.libraryTrackStatusThreshold
            opacity: text.length > 0 ? 1 : 0
            text: mark.pending ? "正在缓冲" : mark.accented ? root.currentStatus : mark.outcome
            color: root.theme.accent
            font.pixelSize: root.theme.typeMetadata
            horizontalAlignment: Text.AlignRight
            elide: Text.ElideRight
        }

        SourceHeart {
            id: neHeart
            editSource: root.editSource
            objectName: "queueHeart-" + root.rowNumber
            theme: root.theme
            trackKey: root.trackId
            Layout.preferredWidth: root.theme.libraryTrackFavoriteSize
            Layout.preferredHeight: root.theme.libraryTrackFavoriteSize
        }
        Glyph {
            Layout.preferredWidth: root.theme.libraryTrackFavoriteSize
            Layout.preferredHeight: root.theme.libraryTrackFavoriteSize
            visible: !neHeart.online && (root.width >= root.theme.libraryTrackStatusThreshold || root.favorite)
            opacity: root.favorite ? 1 : 0
            kind: "favoriteFilled"
            ink: root.theme.accent
        }

        Item {
            id: grip
            objectName: "queueReorderHandle"
            Layout.preferredWidth: root.theme.libraryTrackGripSize
            Layout.fillHeight: true
            visible: root.reorderable
            Accessible.name: "拖动歌曲排序"
            HoverHandler { id: gripHover; cursorShape: Qt.OpenHandCursor }
            Glyph {
                anchors.centerIn: parent
                kind: "drag"
                ink: gripHover.hovered ? root.theme.accent : root.theme.secondaryText
            }
        }

        MoreActionButton {
            id: moreButton
            objectName: "libraryTrackMoreButton"
            theme: root.theme
            Accessible.name: "歌曲操作"
            onClicked: root.moreRequested(moreButton)
        }
    }

    HoverHandler { id: rowHover }

    MouseArea {
        id: rowMouse
        anchors.fill: parent
        anchors.rightMargin: root.reorderable ? root.width - grip.parent.x - grip.x
                                            : root.theme.spaceXs + moreButton.width
        hoverEnabled: true
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        cursorShape: Qt.PointingHandCursor
        onClicked: function(mouse) {
            root.rowClicked(mouse.button, mouse.x, mouse.y)
        }
        onDoubleClicked: root.rowDoubleClicked()
    }
}
