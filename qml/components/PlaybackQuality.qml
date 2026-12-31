import QtQuick
import QtQuick.Controls

AbstractButton {
    id: qualityButton
    required property var theme
    required property var viewModel
    required property bool compact
    property bool strip: false
    readonly property var inkPalette: compact ? theme : theme.interfaceStyle.dockInk
    required property Item miniInfo
    objectName: "transportArtistQuality"
    readonly property var catalog: typeof externalCatalog !== "undefined" && externalCatalog && externalCatalog.musicSources ? externalCatalog.musicSources.platform : null
    readonly property var online: catalog ? catalog.qualityState : null
    readonly property var levels: online && online.levels || []
    readonly property bool remote: !!(qualityButton.viewModel.currentTrackDetails || {}).onlineSource
    readonly property string quality: remote && online && online.current
        ? online.names[levels.indexOf(online.current)] || "" : ""
    readonly property bool changeable: !!quality && levels.length > 1
                                      && (!online.busy || online.switching)
    readonly property bool switching: !!(remote && online && online.switching && online.busy)
    readonly property string owner: qualityButton.viewModel.currentTrackId || ""
    property string resultText: ""
    onQualityChanged: {
        // A progressive stream can be revoked while the success tip is visible.
        if (quality || !feedbackTimer || !feedbackTimer.running) return
        resultText = remote && online ? online.currentMessage || "" : ""
        if (resultText) {
            feedbackTimer.interval = 5200
            feedbackTimer.restart()
        } else {
            feedbackTimer.stop()
        }
    }
    onSwitchingChanged: if (switching) feedbackTimer.stop()
    onCompactChanged: {
        if (feedbackTimer) feedbackTimer.stop()
        if (qualityMenu && qualityMenu.visible) qualityMenu.close()
    }
    onOwnerChanged: {
        feedbackTimer.stop()
        if (qualityMenu && qualityMenu.visible) qualityMenu.close()
    }
    onChangeableChanged: if (!changeable && qualityMenu && qualityMenu.visible) qualityMenu.close()
    visible: qualityButton.viewModel.hasTrack
    text: remote ? quality || (viewModel.currentTrackDetails.extensionSource ? "扩展" : "在线") : "本地"
    Accessible.name: switching ? "正在切换至" + online.requested : changeable ? "切换音质，当前" + text : text
    focusPolicy: changeable ? Qt.StrongFocus : Qt.NoFocus
    hoverEnabled: true
    implicitHeight: compact ? 22 : 25
    implicitWidth: caption.implicitWidth + (compact ? 12 : 18) + (changeable ? 15 : 0)
    padding: 0
    contentItem: Row {
        leftPadding: qualityButton.compact ? 6 : 9
        spacing: 2
        Label {
            id: caption
            anchors.verticalCenter: parent.verticalCenter
            text: qualityButton.text
            color: qualityButton.remote ? qualityButton.inkPalette.accent : qualityButton.inkPalette.secondaryText
            font.pixelSize: qualityButton.theme.typeMetadata
        }
        Item {
            visible: qualityButton.changeable
            anchors.verticalCenter: parent.verticalCenter
            width: 13
            height: 13
            Glyph {
                anchors.fill: parent
                visible: !qualityButton.switching
                kind: "down"
                ink: qualityButton.inkPalette.accent
            }
            BusyIndicator {
                objectName: "qualitySwitchProgress"
                anchors.fill: parent
                padding: 0
                running: qualityButton.switching
                visible: running
                palette.dark: qualityButton.inkPalette.accent
            }
        }
    }
    background: Rectangle {
        radius: 6
        color: qualityButton.hovered && qualityButton.changeable ? qualityButton.inkPalette.hover : qualityButton.inkPalette.well
        border.width: 1
        border.color: qualityButton.visualFocus ? qualityButton.inkPalette.accent : qualityButton.theme.hairline
    }
    Connections {
        target: qualityButton.catalog
        ignoreUnknownSignals: true
        function onQualityFeedback(message, success) {
            if (!qualityButton.remote) return
            qualityButton.resultText = message
            feedbackTimer.interval = success ? 2000 : 5200
            feedbackTimer.restart()
        }
    }
    Timer { id: feedbackTimer }
    QonicTip {
        objectName: "qualitySwitchFeedback"
        readonly property bool miniResult: qualityButton.compact
        readonly property real badgeX: miniResult ? qualityButton.miniInfo.x + qualityButton.parent.x : 0
        readonly property real leftRoom: badgeX - 15
        readonly property real rightRoom: (host ? host.width : 0) - badgeX - qualityButton.width - 15
        // Keep the active badge clickable during feedback, including the 92 px strip.
        readonly property bool beside: miniResult && (qualityButton.strip || width <= Math.max(leftRoom, rightRoom))
        maximumWidth: qualityButton.strip ? Math.max(leftRoom, rightRoom) : 380
        padding: miniResult ? 6 : 10
        x: beside ? (leftRoom > rightRoom ? -width - 6 : qualityButton.width + 6)
           : (qualityButton.width - width) / 2
        y: beside ? (qualityButton.height - height) / 2
           : above ? -height - 7 : qualityButton.height + 7
        theme: qualityButton.theme
        delay: feedbackTimer.running ? 0 : 480
        requested: (feedbackTimer.running || qualityButton.hovered) && !qualityMenu.visible && qualityButton.remote
        message: feedbackTimer.running ? qualityButton.resultText
                 : qualityButton.switching ? "正在切换至" + qualityButton.online.requested
                 : qualityButton.online ? (qualityButton.online.summary || "在线音源")
                 + (qualityButton.online.currentMessage ? "\n" + qualityButton.online.currentMessage : "") : ""
    }
    onClicked: {
        if (!changeable) return
        feedbackTimer.stop()
        // A floating window has less than one menu of space above or below.
        if (compact) qualityMenu.popupAtPoint(qualityButton, width + 6, (height - qualityMenu.implicitHeight) / 2)
        else qualityMenu.popupAtAnchor(qualityButton)
    }
    QonicMenu {
        id: qualityMenu
        objectName: "transportQualityMenu"
        theme: qualityButton.theme
        alignToLeftEdge: true
        implicitWidth: qualityButton.strip ? 212 : 154
        readonly property int columns: qualityButton.strip ? 2 : 1
        readonly property int rowHeight: qualityButton.strip ? 30 : qualityButton.compact ? 28 : 36
        implicitHeight: Math.ceil(qualityButton.levels.length / columns) * rowHeight + topPadding + bottomPadding
        contentItem: GridView {
            model: qualityMenu.contentModel
            currentIndex: qualityMenu.currentIndex
            cellWidth: width / qualityMenu.columns
            cellHeight: qualityMenu.rowHeight
            implicitHeight: contentHeight
            interactive: false
            clip: true
        }
        Instantiator {
            model: qualityButton.levels
            delegate: QonicMenuItem {
                required property string modelData
                required property int index
                objectName: "quality_" + modelData
                theme: qualityButton.theme
                implicitHeight: qualityMenu.rowHeight
                width: (qualityMenu.width - qualityMenu.leftPadding - qualityMenu.rightPadding) / qualityMenu.columns
                leftPadding: qualityButton.strip ? 8 : theme.spaceMd
                rightPadding: qualityButton.strip ? 6 : theme.spaceLg
                readonly property bool current: qualityButton.online.current === modelData
                text: (qualityButton.online.names[index] || "") + (current ? (qualityButton.strip ? " · 当前" : "    · 当前") : "")
                textColor: current ? qualityButton.theme.accent : qualityButton.theme.primaryText
                onTriggered: {
                    if (qualityButton.changeable && (!current || qualityButton.online.switching))
                        qualityButton.catalog.switchQuality(modelData)
                }
            }
            onObjectAdded: (index, item) => qualityMenu.insertItem(index, item)
            onObjectRemoved: (index, item) => qualityMenu.removeItem(item)
        }
    }
}
