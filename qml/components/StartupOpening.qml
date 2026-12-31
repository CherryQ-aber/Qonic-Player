pragma ComponentBehavior: Bound
import QtQuick

// Stage preparation and manual entry share the same record timeline as preview.
Item {
    id: intro
    objectName: "awakening"
    required property bool exposed
    property bool shaderReady: false
    property bool automatic: true
    property bool prepared: false
    property real progress: 0
    readonly property bool autoEntry: automatic && !preview
    readonly property bool loading: !preview && !prepared && !entering
    property real displayProgress: preview ? ease(.04,1.13,age) : entering ? 1 : progress
    Behavior on displayProgress {
        enabled: !intro.preview
        NumberAnimation { duration: 540; easing.type: Easing.InOutCubic }
    }
    property bool preview: false
    signal finished()
    property real age: 0
    property real release: 0
    property bool entering: false
    readonly property real holdTime: 1.16
    readonly property bool waiting: !entering && age >= holdTime
    readonly property real header: ease(.38, .91, release)
    readonly property real transport: ease(.49, 1, release)
    readonly property real unit: Math.min(width, height)
    focus: true
    Accessible.role: Accessible.Pane
    Accessible.name: preview ? "点击任意位置结束预览" : loading ? "正在准备舞台，点击可跳过"
                      : autoEntry ? "即将进入播放器" : "点击任意位置进入音乐世界"
    Accessible.onPressAction: enter()

    function ease(a, b, t) {
        const u = Math.max(0, Math.min(1, (t-a)/(b-a)))
        return u*u*(3-2*u)
    }
    function enter() {
        if (entering) return
        entering = true
    }

    // The active entrance follows the window. An idle invitation needs only
    // a low-frequency clock. Minimize/restore never accrues hidden time.
    property real elapsed: 0
    property bool failed: false
    readonly property bool accelerated: shaderReady && GraphicsInfo.api === GraphicsInfo.Direct3D11 && !failed
    property double lastTick: 0
    function advance() {
        const now = Date.now()
        const dt = lastTick ? Math.max(0, Math.min(.12, (now-lastTick)/1000)) : 0
        lastTick = now
        elapsed += dt
        if (entering) {
            release = Math.min(1, release+dt/.82)
            if (release >= 1) finished()
        } else {
            age = Math.min(holdTime, elapsed)
            if (autoEntry && prepared && waiting) enter()
        }
    }
    FrameAnimation {
        running: intro.exposed && intro.visible && !intro.waiting
        onRunningChanged: if (running) intro.lastTick = 0
        onTriggered: intro.advance()
    }
    Timer {
        objectName: "awakeningClock"
        running: intro.exposed && intro.visible && intro.waiting
        interval: 33
        repeat: true
        onRunningChanged: if (running) intro.lastTick = Date.now()
        onTriggered: intro.advance()
    }

    RecordOpening {
        anchors.fill: parent
        accelerated: intro.accelerated
        age: intro.elapsed
        release: intro.ease(0,1,intro.release)
        readiness: intro.displayProgress
        onRenderFailed: Qt.callLater(intro.fallback)
    }
    function fallback() { failed = true }

    Text {
        objectName: "awakeningInvitation"
        anchors.horizontalCenter: parent.horizontalCenter
        y: intro.height*.5 + intro.unit*.408 - height/2 + 10*(1-opacity)
        // Keep the invitation's glyph run stable across the readiness change.
        text: intro.preview ? "点击任意位置结束预览" : intro.autoEntry ? "正在准备舞台" : "点击任意位置进入音乐世界"
        visible: intro.preview || (intro.autoEntry ? intro.loading : !intro.loading)
        renderType: intro.accelerated ? Text.CurveRendering : Text.QtRendering
        color: "#afcdd7"
        readonly property int typeSize: Math.min(18, Math.max(14, Math.round(intro.unit*.0186)))
        font.pixelSize: typeSize
        font.weight: Font.Medium
        font.letterSpacing: typeSize*.11
        opacity: intro.ease(.35,.70,intro.age) * (1-intro.ease(0,.25,intro.release))
    }

    MouseArea {
        objectName: "awakeningHitArea"
        anchors.fill: parent
        acceptedButtons: Qt.AllButtons
        cursorShape: Qt.PointingHandCursor
        preventStealing: true
        onClicked: intro.enter()
        onWheel: event => { event.accepted = true }
    }
    Keys.onShortcutOverride: event => {
        if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter ||
                event.key === Qt.Key_Space || event.key === Qt.Key_Escape)
            event.accepted = true
    }
    Keys.onPressed: event => {
        if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter ||
                event.key === Qt.Key_Space || event.key === Qt.Key_Escape) {
            event.accepted = true
            if (!event.isAutoRepeat) intro.enter()
        }
    }
}
