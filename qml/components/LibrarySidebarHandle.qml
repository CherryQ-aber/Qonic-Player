import QtQuick

MouseArea {
    id: handle
    objectName: "librarySidebarHandle"
    required property var theme
    required property var preferences
    required property real availableWidth

    // Keep the old local layout until the user picks a width. A small window
    // only constrains the displayed value, never the user's saved choice.
    readonly property int minimum: theme.librarySidebarMinWidth
    readonly property int automatic: Math.round(Math.max(minimum, Math.min(
        theme.librarySidebarMaxWidth, availableWidth * theme.librarySidebarWidthRatio)))
    readonly property int maximum: Math.max(automatic, Math.min(
        preferences ? preferences.librarySidebarLimit : automatic, Math.floor(availableWidth - width - 752)))
    readonly property int saved: preferences ? preferences.librarySidebarWidth : 0
    readonly property int sidebarWidth: bounded(draft || saved || automatic)
    property int draft: 0
    property real startX: 0
    property int startWidth: 0

    function bounded(value) {
        return Math.max(minimum, Math.min(maximum, Math.round(value)))
    }
    function commit(value) {
        if (preferences && value !== saved)
            preferences.setLibrarySidebarWidth(value)
        draft = 0
    }
    function nudge(step) {
        const next = bounded(sidebarWidth + step)
        if (next !== sidebarWidth) commit(next)
    }

    enabled: visible && !!preferences
    hoverEnabled: true
    preventStealing: true
    cursorShape: Qt.SizeHorCursor
    activeFocusOnTab: true
    Accessible.role: Accessible.Splitter
    Accessible.name: "音乐库侧栏宽度"
    Accessible.description: "左右键调整，回车恢复默认宽度"
    Accessible.onIncreaseAction: nudge(8)
    Accessible.onDecreaseAction: nudge(-8)
    Keys.onPressed: event => {
        if (event.modifiers !== Qt.NoModifier) return
        if (event.key === Qt.Key_Left) nudge(-8)
        else if (event.key === Qt.Key_Right) nudge(8)
        else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) commit(0)
        else return
        event.accepted = true
    }
    onPressed: mouse => {
        startX = mapToItem(null, mouse.x, mouse.y).x
        startWidth = sidebarWidth
        draft = 0
    }
    onPositionChanged: mouse => {
        if (!pressed) return
        // The hit area follows the sidebar. Measure motion in window coordinates.
        const delta = mapToItem(null, mouse.x, mouse.y).x - startX
        if (draft || Math.abs(delta) >= 2) draft = bounded(startWidth + delta)
    }
    onReleased: {
        if (draft && draft !== startWidth) commit(draft)
        else draft = 0
    }
    onDoubleClicked: commit(0)
    onCanceled: draft = 0
    onEnabledChanged: if (!enabled) draft = 0

    Rectangle {
        anchors.centerIn: parent
        width: 3
        height: handle.pressed ? 56 : 36
        radius: 1.5
        color: handle.pressed || handle.activeFocus || handle.containsMouse
               ? handle.theme.accent : handle.theme.separator
        QonicTip {
            theme: handle.theme
            requested: handle.containsMouse && !handle.pressed
            message: "拖动调整侧栏宽度，双击恢复默认"
        }
    }
}
