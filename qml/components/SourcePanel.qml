import QtQuick

// The registry supplies components compiled from a verified in-memory release.
// Construct required properties together, including when switching activations.
Item {
    id: container
    property Component panel: null
    required property var initial
    property bool active: true
    property bool popup: false
    property var item: null
    property bool ready: false
    implicitHeight: item && !popup ? item.implicitHeight : 0
    implicitWidth: item && !popup ? item.implicitWidth : 0

    function refresh() {
        if (!ready) return
        if (item) {
            if (popup) item.close()
            item.destroy()
            item = null
        }
        if (active && panel) {
            item = panel.createObject(container, initial())
            if (item && !popup) item.anchors.fill = container
        }
    }
    Component.onCompleted: { ready = true; refresh() }
    onPanelChanged: refresh()
    onActiveChanged: refresh()
}
