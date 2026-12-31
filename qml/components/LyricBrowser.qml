import QtQuick

// The stage and the full lyrics panel keep their own layout and follow animation.
// Browsing moves only the viewport. Only a valid double tap uses the transport.
Item {
    id: browse
    required property ListView view
    required property var player
    required property var theme
    required property bool timed
    required property string owner
    required property int targetIndex
    required property bool reduced
    property int returnSeconds: 5
    property int seekGeneration: 0
    property real focusY: view.height / 2
    property real buttonOffset: -6
    property bool thumbPressed: false
    property alias text: resume.text
    readonly property alias returnButton: resume
    property bool browsing: false
    property bool returning: false
    readonly property bool suspended: browsing || returning
    readonly property bool seeking: player.isSeeking === true
    readonly property bool synced: timed && !!owner && player.hasTrack && owner === player.currentTrackId
    readonly property int seekLimit: synced && !seeking && player.canSeek ? player.durationMs : 0
    readonly property bool scrolling: wheel.active || glide.running || view.moving || thumbPressed
    signal resumed()

    function canJump(stamp) {
        return Number.isFinite(stamp) && stamp >= 0 && stamp < seekLimit
    }
    function jump(stamp) {
        if (!canJump(stamp))
            return
        player.beginSeek()
        if (player.isSeeking)
            player.commitSeek(stamp)
    }
    function stopReturn() {
        dim.stop()
        brighten.stop()
        align.stop()
        view.opacity = 1
        returning = false
    }
    function stopMotion() {
        // A seek or track change must not inherit the old touchpad gesture.
        wheel.ignoreMomentum = wheel.active
        glide.stop()
        view.cancelFlick()
    }
    function reset() {
        if (!suspended && !glide.running && !view.moving && !wheel.active)
            return
        stopMotion()
        browsing = false
        stopReturn()
        resumed()
    }
    onOwnerChanged: reset()
    onSeekingChanged: reset()
    onSeekGenerationChanged: reset()
    onSyncedChanged: reset()
    onVisibleChanged: if (!visible) reset()
    onBrowsingChanged: {
        if (browsing && returning)
            stopReturn()
        if (!synced)
            browsing = false
    }

    function bounded(y) {
        const first = view.originY - view.topMargin
        const last = view.originY + view.contentHeight - view.height + view.bottomMargin
        return Math.max(first, Math.min(y, last))
    }
    WheelHandler {
        id: wheel
        property bool ignoreMomentum: false
        target: null
        blocking: true
        acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
        onWheel: event => {
            event.accepted = true
            if (ignoreMomentum && event.phase === Qt.ScrollMomentum)
                return
            ignoreMomentum = false
            if (browse.seeking || !browse.view.count || !(event.pixelDelta.y || event.angleDelta.y))
                return
            browse.browsing = browse.synced
            browse.view.cancelFlick()
            const here = browse.view.contentY
            const rest = glide.running ? glide.to - here : 0
            glide.stop()
            if (event.pixelDelta.y) {
                // Use the touchpad's own motion, including its inertial tail.
                browse.view.contentY = browse.bounded(here - event.pixelDelta.y)
                return
            }
            const step = Math.min(132, Math.max(54, browse.view.height * .25))
            const delta = -event.angleDelta.y / 120 * step
            const carry = rest * delta > 0 ? Math.sign(rest) * Math.min(Math.abs(rest), step * 2) : 0
            const goal = browse.bounded(here + carry + delta)
            if (browse.reduced)
                browse.view.contentY = goal
            else {
                glide.from = here
                glide.to = goal
                glide.start()
            }
        }
    }
    NumberAnimation {
        id: glide
        target: browse.view
        property: "contentY"
        duration: 155
        easing.type: Easing.OutCubic
    }
    Timer {
        interval: Math.max(1, browse.returnSeconds) * 1000
        running: browse.browsing && !browse.scrolling && browse.returnSeconds > 0
                 && browse.player.playbackState === "正在播放"
        onTriggered: browse.follow()
    }

    function follow() {
        if (!browsing)
            return
        stopMotion()
        returning = true
        browsing = false
        if (reduced || targetIndex < 0 || targetIndex >= view.count) {
            reset()
            return
        }
        if (view.itemAtIndex(targetIndex))
            alignToCurrent()
        else
            dim.start()
    }
    function alignToCurrent() {
        const far = !view.itemAtIndex(targetIndex)
        if (far) {
            // Avoid instantiating the intervening rows in a long document.
            view.positionViewAtIndex(targetIndex, ListView.Center)
            view.forceLayout()
        }
        const row = view.itemAtIndex(targetIndex)
        if (!row) {
            reset()
            return
        }
        const goal = bounded(row.y + row.height / 2 - focusY)
        if (view.opacity < 1)
            brighten.start()
        align.from = far ? bounded(goal + height * .20) : view.contentY
        align.to = goal
        align.start()
    }
    NumberAnimation {
        id: dim
        target: browse.view
        property: "opacity"
        to: 0
        duration: 100
        onFinished: browse.alignToCurrent()
    }
    NumberAnimation {
        id: brighten
        target: browse.view
        property: "opacity"
        to: 1
        duration: 190
    }
    NumberAnimation {
        id: align
        target: browse.view
        property: "contentY"
        duration: 285
        easing.type: Easing.OutCubic
        onFinished: {
            browse.returning = false
            browse.resumed()
        }
    }

    AppButton {
        id: resume
        objectName: "returnToCurrentLyricButton"
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: -browse.buttonOffset
        width: Math.min(154, parent.width)
        height: 34
        theme: browse.theme
        glyph: "locate"
        text: "回到当前歌词"
        Accessible.name: text
        selected: true
        enabled: browse.browsing && browse.synced
        visible: opacity > 0
        opacity: enabled ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: browse.reduced ? 0 : 145 } }
        background: Rectangle {
            readonly property color panel: resume.theme.surface
            readonly property color accent: resume.theme.accent
            radius: height / 2
            color: Qt.rgba(panel.r, panel.g, panel.b, resume.down ? .95 : resume.hovered ? .89 : .75)
            border.width: resume.visualFocus ? 2 : 1
            border.color: Qt.rgba(accent.r, accent.g, accent.b, resume.visualFocus || resume.hovered ? .95 : .43)
        }
        onClicked: browse.follow()
    }
}
