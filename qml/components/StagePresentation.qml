import QtQuick
import QtQuick.Controls

Item {
    id: stage
    objectName: "stagePresentation"
    required property var host
    required property var desktop
    required property var navigation
    required property var guard
    required property var theme
    required property var player
    required property real barTop
    required property real headerBottom
    signal browseRequested()
    required property var prefs
    required property var library
    property var availableStage
    property bool contentSettled: true
    property bool borrowed: false
    readonly property bool bannerFits: contentSettled && availableStage && availableStage.visible
        && availableStage.stageBoundary >= banner.extent * 5
        && availableStage.height > banner.height + 60
    readonly property bool bannerActive: bannerFits && song.running && !blocked && styleChoice === "overlay"
    readonly property bool showSong: prefs.trackStyle === "stage"
    property bool immersive: false
    property bool locked: false
    property bool pressed: false
    property string zone: ""
    property string reveal: "all"
    readonly property bool busy: borrowed || navigation.currentSurface !== "home"
        || navigation.leftPanel || !!navigation.activeContext || !!navigation.workspaceContext
    readonly property bool suspended: borrowed || desktop.miniPlayer || !host.visible || host.visibility === Window.Minimized
    readonly property bool held: pressed || guard.textInputFocused || host.Overlay.overlay.visible
        || (guard.focused instanceof Control && guard.focused.visualFocus)
    readonly property bool all: suspended || busy || reveal === "all"
    readonly property bool topShown: !locked && (all || reveal === "top")
    readonly property bool bottomShown: !locked && (!immersive || all || reveal === "bottom")
    readonly property string phase: immersive
        ? (locked || (!all && !reveal) ? "pure" : "immersiveActive")
        : (topShown ? "normalActive" : "relaxed")

    function wake() {
        if (locked) return
        dwell.stop()
        reveal = "all"
        idle.restart()
    }
    function toggle() {
        if (locked || desktop.miniPlayer) return
        immersive = !immersive
        navigation.presentStage(immersive)
        wake()
    }
    function lock() {
        if (!immersive || desktop.miniPlayer) return
        navigation.clearStage()
        stage.forceActiveFocus()
        dwell.stop()
        idle.stop()
        zone = reveal = ""
        locked = true
        hint.restart()
    }
    function unlock() {
        locked = false
        hint.stop()
        wake()
    }
    function pointer(x, y, deliberate) {
        if (locked || suspended) return
        let next = ""
        if (x >= 0 && y >= 0 && x < width && y < height) {
            if (y <= (topShown ? headerBottom + 10 : 30)) next = "top"
            else if (y >= (bottomShown ? barTop - 10 : height - 38)) next = "bottom"
            else if (x <= (reveal === "left" ? 124 : 28)) next = "left"
            else if (x >= width - (reveal === "right" ? 124 : 28)) next = "right"
        }
        if (zone !== next) {
            zone = next
            dwell.stop()
            if (zone && !busy && !pressed && immersive && reveal !== "all")
                dwell.restart()
        }
        if (!immersive && x >= 0) wake()
        else if (deliberate && !zone && !busy && !pressed && !reveal) wake()
        else if (reveal) idle.restart()
    }
    onHeldChanged: if (!held && !locked) idle.restart()
    onBusyChanged: wake()
    onSuspendedChanged: {
        zone = ""
        wake()
    }
    Component.onCompleted: wake()
    Connections {
        target: stage.desktop
        function onMiniPlayerChanged() {
            if (stage.desktop.miniPlayer && stage.locked) stage.unlock()
        }
        function onPointerActivity(x, y, deliberate) { stage.pointer(x, y, deliberate) }
        function onInteractionChanged(value) { stage.pressed = value }
    }
    Timer {
        id: dwell
        interval: 105
        onTriggered: {
            if (stage.locked || stage.busy || stage.held || !stage.zone) return
            stage.reveal = stage.zone
            idle.restart()
        }
    }
    Timer {
        id: idle
        interval: stage.immersive ? 2600 : 4800
        onTriggered: {
            if (stage.suspended || stage.busy || stage.held || stage.locked) return
            if (stage.zone === "top" || stage.zone === "bottom") {
                if (stage.immersive) stage.reveal = stage.zone
            } else if (stage.immersive && stage.zone) {
                stage.reveal = stage.zone
            } else stage.reveal = ""
        }
    }
    Repeater {
        model: ["left", "right"]
        delegate: AppButton {
            required property string modelData
            readonly property bool isLeft: modelData === "left"
            objectName: "reveal-" + modelData
            theme: stage.theme
            Rectangle {
                z: -2
                anchors.fill: parent
                visible: stage.theme.echoInk || stage.theme.raveOnStage
                radius: stage.theme.buttonRadius
                color: stage.theme.raveOnStage ? "#cb0b1026" : "#ed142221"
            }
            x: isLeft ? 14 : stage.width - width - 14
            anchors.verticalCenter: parent.verticalCenter
            width: 102
            text: isLeft ? "选歌" : "队列"
            glyph: isLeft ? "search" : "playlists"
            enabled: !stage.locked && !stage.busy && !stage.suspended
                     && stage.immersive && stage.reveal === modelData
            opacity: enabled ? 1 : 0
            visible: opacity > 0
            Behavior on opacity { NumberAnimation { duration: stage.navigation.reducedMotion ? 0 : 150 } }
            onClicked: {
                if (isLeft) stage.browseRequested()
                else stage.navigation.openImmersiveContext("queue")
            }
        }
    }
    MouseArea {
        anchors.fill: parent
        visible: stage.locked
        acceptedButtons: Qt.AllButtons
        cursorShape: Qt.BlankCursor
        onClicked: hint.restart()
        onDoubleClicked: function(mouse) { if (mouse.button === Qt.LeftButton) stage.unlock() }
    }
    Timer { id: hint; interval: 3100 }
    Timer { id: song; interval: stage.prefs.hold * 100 + (stage.styleChoice === "overlay" && !stage.navigation.reducedMotion ? 330 : 0) }
    readonly property bool blocked: suspended || locked || prefs.trackStyle === "off"
    readonly property string track: player.currentTrackId
    readonly property string styleChoice: prefs.trackStyle
    property string pending: ""
    function dismiss() {
        pending = ""
        song.stop()
    }
    function announce() {
        if (!pending || pending !== track || blocked || player.playbackState !== "正在播放") return
        pending = ""
        song.restart()
    }
    onBlockedChanged: if (blocked) dismiss()
    onStyleChoiceChanged: dismiss()
    onTrackChanged: {
        dismiss()
        if (!blocked && track) {
            pending = track
            Qt.callLater(announce)
        }
    }
    Connections {
        target: stage.player
        function onPlaybackStateChanged() { Qt.callLater(stage.announce) }
    }
    TrackOverlay {
        id: banner
        parent: stage.availableStage || stage
        // Keep transient feedback in the live stage, between both panel lanes.
        extent: Math.round(Math.max(46, Math.min(76, stage.width*.044, stage.height*.07)))
        x: Math.round(extent*.42)
        y: Math.max(36, Math.round(extent*.63))
        width: Math.min(Math.round(extent*7.65), parent.stageBoundary - 2*x)
        player: stage.player
        library: stage.library
        reduced: stage.navigation.reducedMotion
        showing: stage.bannerActive
        visible: stage.bannerFits && !stage.blocked && opacity > 0 && stage.styleChoice === "overlay"
    }
    Label {
        anchors.horizontalCenter: parent.horizontalCenter
        y: stage.barTop + 8
        width: Math.min(620, stage.width * 0.7)
        horizontalAlignment: Text.AlignHCenter
        elide: Text.ElideRight
        color: stage.theme.echoInk ? "#12211e" : stage.theme.primaryText
        font.pixelSize: 15
        text: stage.locked ? "已锁定    ·    双击或按 Esc 解锁"
                           : stage.player.trackTitle + "    ·    " + stage.player.artist
        visible: !stage.suspended && (stage.locked ? hint.running
                 : stage.showSong && song.running && !stage.bottomShown && !stage.busy)
    }
}
