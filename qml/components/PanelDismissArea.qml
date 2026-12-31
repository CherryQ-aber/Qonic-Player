import QtQuick

// Sits over the content lane only. Header entries, the transport and the
// Controls overlay retain their own input and focus handling.
MouseArea {
    id: outside
    objectName: "panelDismissArea"
    required property var navigation
    required property Item leftPanel
    required property Item rightPanel
    required property bool animating
    required property bool popupOpen
    property Item lyricReturn
    signal dismissRequested()

    readonly property string topPanel: navigation.workspaceContext ? "workspace"
        : navigation.currentSurface !== "home" ? ""
        : navigation.leftPanel && (!navigation.activeContext || navigation.preferredSide === "left") ? "left"
        : navigation.activeContext ? "right" : ""
    visible: !!topPanel || animating || repeatClick.running
    acceptedButtons: Qt.AllButtons
    preventStealing: true
    property point origin
    property string pressedPanel: ""

    // An overlay may close on press, before Qt delivers that same press here.
    Timer { id: popupClosed; interval: 0 }
    onPopupOpenChanged: if (!popupOpen) popupClosed.restart()

    // The second press of a double click can arrive after the panel is gone,
    // especially with reduced motion. Shield only the original click position.
    Timer { id: repeatClick; interval: Qt.styleHints.mouseDoubleClickInterval }
    function distance(mouse) {
        return Math.hypot(mouse.x - origin.x, mouse.y - origin.y)
    }

    function inside(panel, mouse) {
        return panel && panel.visible && panel.enabled
            && panel.contains(panel.mapFromItem(outside, mouse.x, mouse.y))
    }

    onPressed: mouse => {
        pressedPanel = ""
        if (repeatClick.running && mouse.button === Qt.LeftButton && distance(mouse) <= Qt.styleHints.mouseDoubleClickDistance)
            return
        // The live Rave preview remains scrollable. Let its visible return
        // button receive this press without dismissing the appearance drawer.
        if (mouse.button === Qt.LeftButton && !popupOpen && !popupClosed.running
                && inside(lyricReturn, mouse)) {
            mouse.accepted = false
            return
        }
        if ((!topPanel && !animating)
                || (navigation.leftPanel && inside(leftPanel, mouse)) || inside(rightPanel, mouse)) {
            mouse.accepted = false
            return
        }
        // A blank press is consumed here even during the closing animation.
        if (mouse.button === Qt.LeftButton && !popupOpen && !popupClosed.running) {
            origin = Qt.point(mouse.x, mouse.y)
            pressedPanel = topPanel
        }
    }
    onPositionChanged: mouse => {
        if (pressedPanel && distance(mouse) >= Qt.styleHints.startDragDistance)
            pressedPanel = ""
    }
    onClicked: mouse => {
        if (pressedPanel && pressedPanel === topPanel && !popupOpen
                && !(navigation.leftPanel && inside(leftPanel, mouse)) && !inside(rightPanel, mouse)) {
            repeatClick.restart()
            dismissRequested()
        }
        pressedPanel = ""
    }
    onCanceled: pressedPanel = ""
}
