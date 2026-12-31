import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: root
    readonly property var sourceAccount: typeof externalCatalog !== "undefined" && externalCatalog && externalCatalog.musicSources ? externalCatalog.musicSources.platform : null
    required property var theme
    readonly property var inkPalette: compact ? theme : theme.interfaceStyle.dockInk
    required property var viewModel
    required property var libraryViewModel
    required property var presentationState
    property bool artworkTransitionActive: false
    property bool compact: false
    property string miniStyle: "card"
    property int miniHeight: 146
    readonly property Item miniControlsSlot: mini.windowSlot
    property var rootWindow: null
    readonly property Item artworkAnchor: artworkFrame
    readonly property real deckAmount: compact ? 0 : theme.interfaceStyle.amount
    readonly property bool atRim: deckAmount >= .5
    readonly property bool slimSeek: theme.interfaceStyle.amount >= .5
    implicitHeight: compact ? miniHeight : theme.playerBarHeight
    radius: theme.playerBarRadius
    readonly property color baseDock: compact ? theme.surface : theme.transportDockSurface
    color: theme.interfaceStyle.fade(compact ? baseDock : theme.mixedColor(baseDock, "#72111b2b", theme.glassMix))
    SoftGlassSurface {
        objectName: "libraryDockMaterial"
        visible: !root.compact
        style: root.theme.interfaceStyle
        layerSpec: style.dock
    }
    FrostLayer {
        bar: true
        paletteTheme: root.theme
        visible: !root.compact
        anchors.topMargin: root.deckAmount * root.theme.interfaceStyle.dock.topInset
        corner: root.radius + (root.theme.interfaceStyle.dock.radius - root.radius) * root.deckAmount
    }
    Rectangle {
        visible: !root.compact && (root.theme.echoInk || root.theme.raveOnStage)
        anchors.fill: parent
        radius: parent.radius
        color: root.theme.raveOnStage ? "#83060a21" : "#d312231e"
        opacity: root.theme.glassMix * (1 - root.deckAmount)
    }
    Rectangle {
        visible: !root.compact && root.theme.glassMix > 0
        opacity: root.theme.glassMix * (1 - root.theme.interfaceStyle.amount)
        anchors.fill: parent
        radius: parent.radius
        gradient: Gradient {
            GradientStop { position: 0; color: root.theme.lightWash(.115) }
            GradientStop { position: 1; color: "transparent" }
        }
    }
    border.width: compact ? 0 : 1
    border.color: compact ? "transparent" : Qt.rgba(
        1, 1, 1, theme.transportDockBorderOpacity * (1 - theme.interfaceStyle.amount))

    function formatTime(milliseconds) {
        if (!isFinite(milliseconds) || milliseconds < 0)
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

    MiniPlayer {
        id: mini
        visible: root.compact
        anchors.fill: parent
        theme: root.theme
        player: root.viewModel
        library: root.libraryViewModel
        host: root.rootWindow
        style: root.miniStyle
        qualityWidth: quality.implicitWidth
        timeHint: root.compact ? progressHome.revealTime : 0
    }

    ColumnLayout {
        id: fullColumn
        visible: !root.compact
        anchors.fill: parent
        anchors.leftMargin: 20
        anchors.rightMargin: 20
        anchors.topMargin: 11
        anchors.bottomMargin: 7
        spacing: 2

        Item {
            id: transportHeader
            objectName: "transportHeader"
            Layout.fillWidth: true
            Layout.preferredHeight: 50
            transform: Translate {
                readonly property real originalCenter: fullColumn.y + transportHeader.y + transportHeader.height / 2
                y: Math.round(root.deckAmount * (root.theme.interfaceStyle.dockCenter - originalCenter))
            }

            Rectangle {
                anchors.centerIn: artworkFrame
                width: artworkFrame.width + 10
                height: width
                radius: width / 2
                color: root.theme.interfaceStyle.disc
                opacity: root.deckAmount * artworkFrame.opacity
                visible: opacity > 0 && GraphicsInfo.api !== GraphicsInfo.Software
            }
            CoverTile {
                id: artworkFrame
                anchors.left: parent.left
                anchors.verticalCenter: parent.verticalCenter
                width: 48
                height: width
                readonly property real tileRadius: Math.min(11, width * .22)
                radius: GraphicsInfo.api === GraphicsInfo.Software ? tileRadius
                       : tileRadius + (width / 2 - tileRadius) * root.deckAmount
                opacity: root.artworkTransitionActive ? 0 : 1
                theme: root.theme
                source: root.libraryViewModel.currentArtworkUrl
                current: viewModel.hasTrack
                AbstractButton {
                    id: coverButton
                    objectName: "transportDetails"
                    anchors.fill: parent
                    visible: !root.compact
                    enabled: root.viewModel.hasTrack
                    hoverEnabled: true
                    Accessible.name: "查看歌曲详情"
                    QonicTip { message: parent.Accessible.name; theme: root.theme; requested: parent.hovered && parent.enabled }
                    background: Rectangle {
                        radius: artworkFrame.radius
                        color: coverButton.hovered ? "#20ffffff" : "transparent"
                        border.color: root.theme.accent
                        border.width: coverButton.visualFocus || coverButton.down ? 2 : 0
                    }
                    onClicked: root.presentationState.togglePlaybackContext("details")
                }
            }

            Column {
                id: trackInformation
                objectName: "trackInformation"
                anchors.left: artworkFrame.right
                anchors.leftMargin: 14
                anchors.verticalCenter: parent.verticalCenter
                width: Math.max(70, playbackModeButton.x - x - 46)
                spacing: 1
                Label {
                    id: trackName
                    width: parent.width
                    text: viewModel.hasTrack ? viewModel.trackTitle : "尚未载入歌曲"
                    color: root.inkPalette.primaryText
                    font.pixelSize: 16
                    textFormat: Text.PlainText
                    font.weight: Font.DemiBold
                    elide: Text.ElideRight
                }
                RowLayout {
                    width: parent.width
                    spacing: 6
                    ArtistCredits {
                        id: artistLine
                        objectName: "transportArtist"
                        baseColor: root.inkPalette.secondaryText
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        theme: root.theme
                        names: viewModel.hasTrack ? viewModel.artist : "添加本地音频开始播放"
                        links: viewModel.hasTrack && viewModel.currentTrackDetails ? viewModel.currentTrackDetails.artistLinks || [] : []
                        onChosen: credit => {
                            if (sourceAccount)
                                sourceAccount.trackArtist(viewModel.currentTrackId, credit)
                        }
                        font.pixelSize: theme.typeMetadata
                        elide: Text.ElideRight
                    }
                }
            }

            SourceHeart {
                id: neHeart
                editSource: root.theme.libraryMode ? "library_player_bar" : "player_bar"
                objectName: "currentNetEaseHeart"
                theme: root.theme
                trackKey: root.viewModel.hasTrack ? root.viewModel.currentTrackId || "" : ""
                anchors.centerIn: localFavorite
                width: 22
                height: 22
                z: 1
            }
            QonicTransportButton {
                id: localFavorite
                objectName: "currentFavoriteButton"
                z: 1
                visible: !root.compact && !(root.viewModel.currentTrackDetails || {}).onlineSource
                anchors.left: trackInformation.right
                anchors.verticalCenter: parent.verticalCenter
                width: 34
                height: 34
                theme: root.theme
                iconKind: root.libraryViewModel.currentTrackFavorite ? "favoriteFilled" : "favorites"
                selected: root.libraryViewModel.currentTrackFavorite
                enabled: viewModel.hasTrack && root.libraryViewModel.currentTrackCanFavorite
                Accessible.name: selected ? "取消收藏" : "收藏当前歌曲"
                QonicTip { message: parent.Accessible.name; theme: root.theme; requested: parent.hovered }
                onClicked: root.libraryViewModel.toggleFavorite(viewModel.currentTrackId)
            }
            Item {
                id: fullTransportGroup
                objectName: "fullTransportGroup"
                anchors.fill: parent
                visible: !root.compact

                QonicTransportButton {
                    id: fullPlayPauseButton
                    objectName: "fullPlayPauseButton"
                    anchors.centerIn: parent
                    iconKind: viewModel.playbackState === "正在播放" ? "pause" : "play"
                    prominent: true
                    enabled: viewModel.hasTrack
                    theme: root.theme
                    Accessible.name: viewModel.playbackState === "正在播放" ? "暂停" : "播放"
                    QonicTip { message: parent.Accessible.name; theme: root.theme; requested: parent.hovered }
                    onClicked: viewModel.togglePlayback()
                }
                QonicTransportButton {
                    id: fullPreviousButton
                    objectName: "fullPreviousButton"
                    anchors.right: fullPlayPauseButton.left
                    anchors.rightMargin: root.theme.spaceXs
                    anchors.verticalCenter: parent.verticalCenter
                    iconKind: "previous"
                    Accessible.name: "上一首"
                    enabled: viewModel.canGoPrevious
                    theme: root.theme
                    QonicTip { message: parent.Accessible.name; theme: root.theme; requested: parent.hovered }
                    onClicked: viewModel.previous()
                }
                QonicTransportButton {
                    id: fullNextButton
                    objectName: "fullNextButton"
                    anchors.left: fullPlayPauseButton.right
                    anchors.leftMargin: root.theme.spaceXs
                    anchors.verticalCenter: parent.verticalCenter
                    iconKind: "next"
                    Accessible.name: "下一首"
                    enabled: viewModel.canGoNext
                    theme: root.theme
                    QonicTip { message: parent.Accessible.name; theme: root.theme; requested: parent.hovered }
                    onClicked: viewModel.next()
                }
                QonicTransportButton {
                    id: fullQueueButton
                    objectName: "openQueueSurfaceButton"
                    anchors.left: fullNextButton.right
                    anchors.leftMargin: 14
                    anchors.verticalCenter: parent.verticalCenter
                    iconKind: "queue"
                    selected: !!root.presentationState.workspaceQueue
                              || root.presentationState.currentSurface === "home"
                              && root.presentationState.activeContext === "queue"
                    Accessible.name: "打开当前播放队列"
                    theme: root.theme
                    QonicTip { message: parent.Accessible.name; theme: root.theme; requested: parent.hovered }
                    onClicked: {
                        if (root.presentationState.currentSurface === "home")
                            root.presentationState.openHomeContext("queue")
                        else
                            root.presentationState.toggleSessionQueue()
                    }
                }
                AppButton {
                    id: lyricsButton
                    objectName: "transportLyrics"
                    inkPalette: root.inkPalette
                    anchors.left: fullQueueButton.right
                    anchors.leftMargin: root.theme.spaceMd
                    anchors.verticalCenter: parent.verticalCenter
                    width: 40
                    text: "词"
                    quiet: true
                    theme: root.theme
                    enabled: root.viewModel.hasTrack
                    readonly property bool home: !!root.rootWindow && root.presentationState.currentSurface === "home"
                    selected: home ? root.rootWindow.showingLyrics : root.presentationState.activeContext === "lyrics"
                              || root.presentationState.workspaceContext === "lyrics"
                    Accessible.name: home && root.rootWindow.echo ? (selected ? "隐藏唱片世界歌词" : "显示唱片世界歌词")
                        : home && root.rootWindow.rave ? (selected ? "隐藏 Rave 歌词" : "显示 Rave 歌词")
                        : home ? (selected ? "返回上一舞台" : "全景歌词") : (selected ? "关闭歌词" : "查看歌词")
                    QonicTip { message: parent.Accessible.name; theme: root.theme; requested: parent.hovered }
                    onClicked: home ? root.rootWindow.toggleLyricStage() : root.presentationState.togglePlaybackContext("lyrics")
                }
                QonicTransportButton {
                    id: saveToPlaylist
                    objectName: "saveToPlaylistButton"
                    anchors.left: lyricsButton.right
                    anchors.leftMargin: root.theme.spaceMd
                    anchors.verticalCenter: parent.verticalCenter
                    theme: root.theme
                    iconKind: "playlistAdd"
                    visible: neHeart.online || !(root.viewModel.currentTrackDetails || {}).onlineSource
                    selected: playlistPicker.visible
                    enabled: viewModel.hasTrack && (neHeart.online || root.libraryViewModel.currentTrackCanFavorite)
                    Accessible.name: neHeart.online ? "添加到来源歌单" : "收藏到本地歌单"
                    QonicTip { message: parent.Accessible.name; theme: root.theme; requested: parent.hovered && !playlistPicker.visible }
                    onClicked: {
                        if (neHeart.online) {
                            if (neHeart.edits) neHeart.edits.openPicker(neHeart.trackKey, viewModel.trackTitle, viewModel.artist, neHeart.editSource)
                        } else playlistPicker.open()
                    }
                    PlaylistPicker {
                        id: playlistPicker
                        theme: root.theme
                        library: root.libraryViewModel
                        trackId: root.viewModel.currentTrackId
                        x: (saveToPlaylist.width - width) / 2
                        y: -height - root.theme.spaceSm
                    }
                }
                QonicTransportButton {
                    id: playbackModeButton
                    objectName: "playbackModeButton"
                    anchors.right: fullPreviousButton.left
                    anchors.rightMargin: root.theme.spaceXs
                    anchors.verticalCenter: parent.verticalCenter
                    iconKind: viewModel.playbackMode === "shuffle"
                              ? "shuffle"
                              : viewModel.playbackMode === "sequential"
                                ? "sequential" : "repeat"
                    badgeText: viewModel.playbackMode === "single_loop" ? "1" : ""
                    Accessible.name: "播放模式：" + viewModel.playbackModeLabel
                    theme: root.theme
                    QonicTip { message: viewModel.playbackModeLabel; theme: root.theme; requested: parent.hovered }
                    onClicked: viewModel.cyclePlaybackMode()
                }
            }

            Row {
                id: miniTransportGroup
                parent: mini.transportSlot
                anchors.centerIn: parent
                visible: root.compact
                spacing: mini.poster ? 14 : mini.strip ? 2 : 5
                MiniTransportButton {
                    objectName: "miniPrevious"
                    implicitWidth: mini.strip ? 32 : 34
                    anchors.verticalCenter: parent.verticalCenter
                    glyph: "previous"
                    theme: root.theme
                    Accessible.name: "上一首"
                    enabled: viewModel.canGoPrevious
                    onClicked: viewModel.previous()
                }
                MiniTransportButton {
                    objectName: "miniPlayPauseButton"
                    implicitWidth: mini.transportSlot.height
                    glyph: viewModel.playbackState === "正在播放" ? "pause" : "play"
                    prominent: true
                    theme: root.theme
                    Accessible.name: viewModel.playbackState === "正在播放" ? "暂停" : "播放"
                    enabled: viewModel.hasTrack
                    onClicked: viewModel.togglePlayback()
                }
                MiniTransportButton {
                    objectName: "miniNext"
                    implicitWidth: mini.strip ? 32 : 34
                    anchors.verticalCenter: parent.verticalCenter
                    glyph: "next"
                    theme: root.theme
                    Accessible.name: "下一首"
                    enabled: viewModel.canGoNext
                    onClicked: viewModel.next()
                }
            }

            // Keep one menu and one quality owner across full and floating mode.
            PlaybackQuality {
                id: quality
                parent: root.compact ? mini.qualitySlot : transportHeader
                miniInfo: mini.info
                strip: root.compact && mini.strip
                anchors.verticalCenter: parent.verticalCenter
                x: root.compact ? 0 : audioStrip.x - width - 10
                viewModel: root.viewModel
                theme: root.theme
                compact: root.compact
            }

            RowLayout {
                id: audioStrip
                visible: !root.compact
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                spacing: 8
                QonicTransportButton {
                    objectName: "muteToggleButton"
                    iconKind: viewModel.muted ? "speakerMuted" : "speaker"
                    theme: root.theme
                    Accessible.name: viewModel.muted ? "已静音；恢复音量" : "当前有声；静音"
                    QonicTip { message: parent.Accessible.name; theme: root.theme; requested: parent.hovered }
                    onClicked: viewModel.toggleMute()
                }
                QonicSlider {
                    id: volumeSlider
                    objectName: "volumeSlider"
                    onPaleBar: root.theme.interfaceStyle.pale
                    Layout.preferredWidth: Math.max(76, Math.min(136, root.width * 0.081))
                    theme: root.theme
                    from: 0
                    to: 1
                    value: viewModel.volume
                    onMoved: viewModel.volume = value
                }
                Label {
                    objectName: "volumePercentageLabel"
                    text: Math.round(viewModel.volume * 100) + "%"
                    color: root.inkPalette.primaryText
                    font.pixelSize: theme.typeMetadata
                    Layout.minimumWidth: 46
                    Layout.preferredWidth: 46
                    Layout.maximumWidth: 46
                    horizontalAlignment: Text.AlignRight
                }
            }
        }

        Item {
            id: progressHome
            property real revealTime: root.slimSeek && seekRail.enabled && (seekRail.hovered || seekRail.pressed) ? 1 : 0
            Behavior on revealTime {
                enabled: root.slimSeek && !root.theme.reduced
                NumberAnimation { duration: root.theme.feedbackMs }
            }
            // Keep the very same Slider, hit height and seek gesture. Fade the
            // rail through the midpoint so it never sweeps over the controls.
            transform: Translate { y: root.atRim ? -progressHome.y - fullColumn.y : 0 }
            opacity: Math.abs(2 * root.deckAmount - 1)
            Layout.fillWidth: true
            Layout.preferredHeight: 22
            RowLayout {
                parent: root.compact ? mini.progressSlot : progressHome
                anchors.fill: parent
                // Align the straight rail with the tangents of the two corners.
                readonly property real inset: root.theme.interfaceStyle.dock.radius
                anchors.leftMargin: root.atRim ? inset - seekRail.leftPadding - fullColumn.anchors.leftMargin : 0
                anchors.rightMargin: root.atRim ? inset - seekRail.rightPadding - fullColumn.anchors.rightMargin : 0
                spacing: 2
                Label {
                    id: elapsed
                    objectName: "elapsedClock"
                    visible: !root.slimSeek
                    text: root.formatTime(viewModel.progressPositionMs)
                    color: theme.secondaryText
                    font.pixelSize: theme.typeMetadata
                    Layout.preferredWidth: root.compact ? Math.max(42, implicitWidth + 4) : 48
                    horizontalAlignment: Text.AlignHCenter
                }
                QonicSlider {
                    id: seekRail
                    objectName: "progressSlider"
                    onPaleBar: !root.compact && root.theme.interfaceStyle.pale
                    edgeTrack: root.slimSeek
                    Layout.fillWidth: true
                    implicitHeight: 22
                    theme: root.theme
                    from: 0
                    to: Math.max(1, viewModel.durationMs)
                    value: viewModel.progressPositionMs
                    enabled: viewModel.canSeek
                    stepSize: 1
                    onPressedChanged: {
                        if (pressed)
                            viewModel.beginSeek()
                        else
                            viewModel.commitSeek(value)
                    }
                    onMoved: viewModel.previewSeek(value)

                    // Follow the real handle, including the existing seek preview.
                    // Keep the time outside the hit area and inside both ends.
                    Loader {
                        active: root.slimSeek && progressHome.revealTime > 0
                        enabled: false
                        opacity: progressHome.revealTime
                        x: Math.round(Math.max(0, Math.min(seekRail.width - width,
                            seekRail.handle.x + (seekRail.handle.width - width) / 2)))
                        y: seekRail.height / 2 - height - (root.compact
                           ? root.theme.interfaceStyle.compactClockGap : root.theme.interfaceStyle.clockGap)
                        sourceComponent: Rectangle {
                            objectName: "seekTimeBubble"
                            implicitWidth: root.compact ? Math.max(94, clock.implicitWidth + 20) : Math.max(108, clock.implicitWidth + 30)
                            implicitHeight: root.compact ? root.theme.interfaceStyle.compactClockHeight : root.theme.interfaceStyle.clockHeight
                            radius: height / 2
                            color: root.theme.interfaceStyle.clockFill
                            Text {
                                id: clock
                                objectName: "seekTimeText"
                                anchors.centerIn: parent
                                text: elapsed.text + " / " + total.text
                                color: root.theme.primaryText
                                font.pixelSize: root.compact ? 12 : root.theme.typeMetadata
                                font.weight: Font.Bold
                            }
                        }
                    }
                }
                Label {
                    id: total
                    objectName: "durationClock"
                    visible: !root.slimSeek
                    text: viewModel.canSeek ? root.formatTime(viewModel.durationMs) : "--:--"
                    color: theme.secondaryText
                    font.pixelSize: theme.typeMetadata
                    Layout.preferredWidth: root.compact ? Math.max(42, implicitWidth + 4) : 50
                    horizontalAlignment: Text.AlignRight
                }
            }
        }
    }
}
