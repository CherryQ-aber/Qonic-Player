import QtQuick
import QtQuick.Controls

ListView {
    id: root
    required property var theme
    signal manualScrollStarted()
    // Opt in for track lists only; preserve touchpad pixel scrolling.
    property real wheelStep: 0
    property Item wheelArea: root
    property real wheelTarget: 0
    function stopWheelAnimation() {
        wheelAnimation.stop()
        wheelTarget = contentY
    }
    NumberAnimation {
        id: wheelAnimation
        target: root
        property: "contentY"
        duration: 140
        easing.type: Easing.OutCubic
    }
    WheelHandler {
        parent: root.wheelArea
        enabled: root.wheelStep > 0
        target: null
        acceptedDevices: PointerDevice.Mouse
        orientation: Qt.Vertical
        onWheel: function(event) {
            if (event.pixelDelta.y !== 0 || event.angleDelta.y === 0) {
                root.stopWheelAnimation()
                event.accepted = false
                return
            }
            root.cancelFlick()
            const current = root.contentY
            const step = root.wheelStep * 3
            const delta = -event.angleDelta.y / 120 * step
            // Carry at most one same-direction unfinished step. Rapid input
            // stays responsive; reversing direction drops the old target.
            const pending = wheelAnimation.running ? root.wheelTarget - current : 0
            const carry = pending * delta > 0
                ? Math.sign(pending) * Math.min(Math.abs(pending), step) : 0
            root.stopWheelAnimation()
            const first = root.originY - root.topMargin
            const last = Math.max(first, root.originY + root.contentHeight + root.bottomMargin - root.height)
            let target = current + carry + delta
            // A custom wheel animation bypasses the native ListView snap on flick end.
            if (root.snapMode === ListView.SnapToItem && Math.abs(event.angleDelta.y) >= 120
                    && target > root.originY && target < last)
                target = root.originY + Math.round((target - root.originY) / root.wheelStep) * root.wheelStep
            root.wheelTarget = Math.max(first, Math.min(last, target))
            root.manualScrollStarted()
            if (root.theme.reduced)
                root.contentY = root.wheelTarget
            else {
                wheelAnimation.from = current
                wheelAnimation.to = root.wheelTarget
                wheelAnimation.start()
            }
            event.accepted = true
        }
    }
    onCountChanged: stopWheelAnimation()
    onModelChanged: stopWheelAnimation()
    onVisibleChanged: if (!visible) stopWheelAnimation()
    onDraggingChanged: if (dragging) stopWheelAnimation()

    // Qt Quick Controls places vertical scrollbars over the Flickable edge.
    // Delegates consume this shared safe width so no page needs a bespoke
    // right-side offset to protect labels, cards, or actions.
    readonly property int scrollBarGutter: theme ? theme.scrollBarGutter : 16
    readonly property real safeContentWidth: Math.max(0, width - scrollBarGutter)

    clip: true
    contentWidth: safeContentWidth
    onMovementStarted: manualScrollStarted()
    ScrollBar.vertical: QonicScrollBar {
        theme: root.theme
        onPressedChanged: {
            if (pressed) {
                root.stopWheelAnimation()
                root.manualScrollStarted()
            }
        }
    }
}
