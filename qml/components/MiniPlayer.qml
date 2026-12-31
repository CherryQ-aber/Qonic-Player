import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// The same window, transport, timeline and quality menu serve all three arrangements.
Item {
    id: root
    required property var theme
    required property var player
    required property var library
    required property var host
    required property string style
    required property real qualityWidth
    readonly property bool poster: style === "cover"
    readonly property bool strip: style === "strip"
    readonly property bool glassCard: !poster && !strip && theme.interfaceStyle.active
    property real timeHint: 0
    readonly property alias windowSlot: tools
    readonly property alias qualitySlot: qualityAnchor
    readonly property alias info: metadata
    readonly property alias progressSlot: progress
    readonly property alias transportSlot: transport
    readonly property color base: theme.mixedColor("#101a26", theme.artworkBackground, .14)
    objectName: "miniSurface"
    onVisibleChanged: if (!visible) volumePopup.close()

    // Bleed under the native rounded outline to avoid a seam at fractional DPI.
    Rectangle {
        objectName: "miniBackground"
        opacity: 1 - root.theme.interfaceStyle.amount
        anchors.fill: parent
        anchors.margins: -1
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: root.poster ? root.base : root.theme.mixedColor("#1f4149", root.theme.artworkSurface, .22) }
            GradientStop { position: 1; color: root.poster ? root.base : root.theme.mixedColor("#161e2b", root.theme.artworkBackground, .14) }
        }
    }
    SoftGlassSurface {
        objectName: "miniDeckGlass"
        visible: !root.poster
        style: root.theme.interfaceStyle
        layerSpec: style.compact
        anchors.margins: 3
    }
    Rectangle {
        anchors.centerIn: cover
        width: cover.width + (root.strip ? 7 : 10)
        height: width
        radius: width / 2
        color: root.theme.interfaceStyle.disc
        opacity: root.theme.interfaceStyle.amount
        visible: !root.poster && opacity > 0 && GraphicsInfo.api !== GraphicsInfo.Software
    }
    CoverTile {
        id: cover
        objectName: "miniCover"
        theme: root.theme
        x: root.poster ? 0 : root.strip ? 15 : 17
        y: root.poster ? 0 : root.strip || root.glassCard ? (root.height - height) / 2 : 15
        width: root.poster ? root.width : root.strip ? 60 : 92
        height: root.poster ? root.height - 100 : width
        readonly property real tileRadius: root.strip ? 10 : 12
        radius: root.poster ? 0 : GraphicsInfo.api === GraphicsInfo.Software ? tileRadius
              : tileRadius + (width / 2 - tileRadius) * root.theme.interfaceStyle.amount
        decodeSize: root.poster ? 620 : 192
        source: root.visible ? root.library.currentArtworkUrl : ""
        current: root.player.hasTrack
        showPlaceholder: !root.poster
    }
    Rectangle {
        visible: root.poster
        anchors.fill: cover
        gradient: Gradient {
            GradientStop { position: 0; color: "#64040c15" }
            GradientStop { position: .35; color: "transparent" }
            GradientStop { position: .55; color: "#30101a26" }
            GradientStop { position: .86; color: Qt.rgba(root.base.r, root.base.g, root.base.b, .93) }
            GradientStop { position: 1; color: root.base }
        }
    }
    Rectangle {
        visible: root.poster && root.theme.interfaceStyle.active
        anchors.top: cover.bottom
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        gradient: Gradient {
            GradientStop { position: 0; color: root.base }
            GradientStop { position: 1; color: "transparent" }
        }
    }
    SoftGlassSurface {
        visible: root.poster
        style: root.theme.interfaceStyle
        layerSpec: style.compact
        anchors.margins: 5
        anchors.topMargin: metadata.y - 12
    }
    Glyph {
        visible: root.poster
        kind: "brand"
        ink: "#ebfffb"
        width: 22
        x: 15
        y: 15
    }
    Glyph {
        visible: root.poster && cover.status !== Image.Ready
        width: 78
        x: (parent.width - width) / 2
        y: 60
        ink: root.theme.accent
        kind: root.player.hasTrack ? "visual" : "albums"
    }

    // Only the artwork and free space receive this gesture. Interactive children sit above it.
    MouseArea {
        objectName: "miniDragArea"
        anchors.fill: parent
        acceptedButtons: Qt.LeftButton
        property point origin
        property bool moving: false
        onPressed: mouse => { origin = Qt.point(mouse.x, mouse.y); moving = false }
        onPositionChanged: mouse => {
            if (pressed && !moving && root.host &&
                    Math.hypot(mouse.x - origin.x, mouse.y - origin.y) >= Qt.styleHints.startDragDistance) {
                moving = true
                root.host.startSystemMove()
            }
        }
        onDoubleClicked: if (root.host) root.host.toggleMaximized()
    }

    Item {
        id: metadata
        objectName: "miniInfo"
        x: root.poster ? 20 : cover.x + cover.width + (root.strip ? 13 : 17)
        y: root.poster ? root.height - 161 : root.strip ? 11 : root.glassCard ? 10 : 14
        width: Math.max(0, (root.strip ? transport.x - 11 : root.width - (root.poster ? 20 : 17)) - x)
        height: root.poster ? 52 : root.strip || root.glassCard ? 45 : 49
        // In narrow layouts let the hint borrow the subtitle line, without
        // shifting the title or showing fragments on either side of the hint.
        readonly property real subtitleOpacity: root.strip || root.poster ? 1 - root.timeHint : 1
        Label {
            id: title
            objectName: "miniTrackName"
            width: root.strip && neHeart.online ? Math.max(0, parent.width - neHeart.width - 5)
                   : root.poster || root.strip ? parent.width : Math.max(0, tools.x - parent.x - 7)
            text: root.player.hasTrack ? root.player.trackTitle : "尚未载入歌曲"
            color: "#f5f8ff"
            font.weight: Font.DemiBold
            font.pixelSize: root.poster ? 20 : root.strip ? 16 : 18
            textFormat: Text.PlainText
            elide: Text.ElideRight
        }
        Label {
            id: artist
            opacity: metadata.subtitleOpacity
            objectName: "miniArtist"
            anchors.verticalCenter: qualityAnchor.verticalCenter
            width: Math.max(0, Math.min(implicitWidth, parent.width - qualityAnchor.width - 7))
            text: root.player.hasTrack ? root.player.artist : "添加本地音频开始播放"
            color: "#c0d1dc"
            font.pixelSize: root.strip ? 12 : 13
            textFormat: Text.PlainText
            elide: Text.ElideRight
        }
        Item {
            id: qualityAnchor
            opacity: metadata.subtitleOpacity
            anchors.bottom: parent.bottom
            x: artist.width + (artist.width > 0 ? 7 : 0)
            height: 22
            width: root.player.hasTrack ? root.qualityWidth : 0
        }
        HoverHandler { id: metaHover }
        QonicTip {
            theme: root.theme
            requested: metaHover.hovered && (title.truncated || artist.truncated)
            message: [title.text, artist.text].filter(Boolean).join("\n")
        }
    }
    Item {
        id: progress
        objectName: "miniProgressArea"
        z: root.theme.interfaceStyle.active ? 1 : 0
        x: root.poster ? 18 : root.strip ? metadata.x : root.glassCard ? metadata.x - 6 : 14
        width: root.strip ? metadata.width : root.width - x - (root.glassCard ? 14 : x)
        height: 22
        y: root.poster ? root.height - 100 : root.strip ? root.height - 33 : root.height - (root.glassCard ? 25 : 29)
    }
    Item {
        id: transport
        x: root.poster ? (root.width - width) / 2 : root.strip ? tools.x - width - 12 : metadata.x - 6
        y: root.poster ? root.height - 66 : root.strip ? 18 : root.glassCard ? 59 : 67
        width: root.poster ? 161 : root.strip ? 112 : 121
        height: root.poster ? 46 : root.strip ? 36 : 40
    }
    SourceHeart {
        id: neHeart
        editSource: "mini_player"
        objectName: "miniNetEaseHeart"
        theme: root.theme
        trackKey: root.player.hasTrack ? root.player.currentTrackId || "" : ""
        x: root.strip ? metadata.x + metadata.width - width : localFavorite.x + (localFavorite.width - width) / 2
        y: root.strip ? metadata.y + (title.height - height) / 2 : localFavorite.y + (localFavorite.height - height) / 2
        width: root.strip ? 16 : 20
        height: width
    }
    MiniTransportButton {
        id: localFavorite
        objectName: "miniFavorite"
        visible: !root.strip && !neHeart.online
        x: root.poster ? 15 : audio.x - width - 9
        anchors.verticalCenter: transport.verticalCenter
        theme: root.theme
        enabled: root.player.hasTrack && root.library.currentTrackCanFavorite
        glyph: root.library.currentTrackFavorite ? "favoriteFilled" : "favorites"
        selected: root.library.currentTrackFavorite
        Accessible.name: root.library.currentTrackFavorite ? "取消收藏" : "收藏当前歌曲"
        onClicked: root.library.toggleFavorite(root.player.currentTrackId)
    }

    MiniTransportButton {
        id: volumeToggle
        objectName: "miniVolumeButton"
        visible: root.poster
        x: parent.width - width - 15
        anchors.verticalCenter: transport.verticalCenter
        theme: root.theme
        glyph: root.player.muted ? "speakerMuted" : "speaker"
        Accessible.name: "调节音量"
        onClicked: volumePopup.visible ? volumePopup.close() : volumePopup.open()
    }
    Popup {
        id: volumePopup
        objectName: "miniVolumePopup"
        x: root.width - width - 14
        y: transport.y - height - 6
        width: 158
        height: 44
        padding: 6
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        background: PopupSurface { paletteTheme: root.theme }
        contentItem: Item { id: volumeHost }
    }
    RowLayout {
        id: audio
        parent: root.poster ? volumeHost : root
        width: root.poster ? volumeHost.width : root.strip ? 98 : 111
        height: root.strip ? 26 : 32
        x: root.poster ? 0 : root.strip ? transport.x + (transport.width - width) / 2 : root.width - width - 13
        y: root.poster ? 0 : root.strip ? root.height - height - 6 : transport.y + (transport.height - height) / 2
        spacing: 1
        MiniTransportButton {
            objectName: "miniMute"
            theme: root.theme
            implicitWidth: root.strip ? 27 : 32
            implicitHeight: parent.height
            glyph: root.player.muted ? "speakerMuted" : "speaker"
            Accessible.name: root.player.muted ? "恢复音量" : "静音"
            onClicked: root.player.toggleMute()
        }
        QonicSlider {
            id: miniVolume
            objectName: "miniVolume"
            Accessible.name: "音量"
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            theme: root.theme
            value: root.player.volume
            onMoved: root.player.volume = value
            QonicTip {
                theme: root.theme
                requested: miniVolume.hovered || miniVolume.pressed
                message: "音量  " + Math.round(miniVolume.value * 100) + "%"
            }
        }
    }
    Rectangle {
        visible: root.strip
        width: 1
        height: parent.height - 26
        x: tools.x - 6
        y: 13
        color: "#24ffffff"
    }
    Rectangle {
        id: tools
        objectName: "miniWindowControls"
        width: root.strip ? 30 : 84
        height: root.strip ? 78 : 28
        x: parent.width - width - (root.strip ? 9 : 12)
        y: root.strip ? 7 : 12
        color: root.poster ? "#80061923" : "transparent"
        radius: 9
    }
}
