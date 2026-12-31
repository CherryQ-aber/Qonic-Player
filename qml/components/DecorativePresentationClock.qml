import QtQuick

// Frame sampling for decorative motion only. The projected beat clock
// still exclusively owns beat phase, indices, calibration and ripple events.
Item {
    id: clock
    objectName: "decorativePresentationClock"
    property real anchorSeconds: 0
    property bool running: false
    property string epoch: ""
    property real seconds: 0
    property real sinceAnchor: 0
    property real acceptedAnchor: 0
    visible: false
    width: 0
    height: 0

    function reset() {
        acceptedAnchor = Math.max(0, anchorSeconds)
        seconds = acceptedAnchor
        sinceAnchor = 0
    }
    // A child-owned single-shot timer handles binding settlement and is
    // destroyed with this item. Do not queue a context-bound JS closure.
    Timer {
        id: epochSettlement
        interval: 0
        repeat: false
        onTriggered: clock.reset()
    }
    onEpochChanged: {
        reset()
        epochSettlement.restart()
    }
    onRunningChanged: {
        if (running) reset()
    }
    onAnchorSecondsChanged: {
        if (!running) {
            reset()
            return
        }
        if (anchorSeconds >= acceptedAnchor) {
            acceptedAnchor = anchorSeconds
            sinceAnchor = 0
        }
    }
    Component.onCompleted: reset()
    FrameAnimation {
        running: clock.running
        onTriggered: {
            const dt = Math.max(0, Math.min(0.05, frameTime))
            clock.sinceAnchor += dt
            // A stale anchor cannot free-run. Ease small forward correction,
            // never run backwards inside one playback epoch.
            const target = clock.acceptedAnchor + Math.min(0.10, clock.sinceAnchor)
            const error = target - clock.seconds
            clock.seconds += Math.max(0, Math.min(error, dt * 1.35))
        }
    }
}
