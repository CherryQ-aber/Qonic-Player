import QtQuick

// Remember default-list positions separately from their temporary search results.
QtObject {
    id: root
    required property var view
    required property string section
    property real stride: 1
    readonly property string key: view && view.visible && section ? section : ""
    property var offsets: ({})
    property bool restoring: false
    function save() {
        if (!restoring && key && view.count && view.height > 0) {
            const y = Math.max(0, view.contentY - view.originY + view.topMargin)
            offsets[key] = stride > 1 ? Math.round(y / stride) : y
        }
    }
    function schedule() {
        restoring = true
        Qt.callLater(restore)
    }
    function restore() {
        if (key && view.count && view.height > 0) {
            view.forceLayout()
            view.contentY = view.originY - view.topMargin
                    + Math.min((offsets[key] || 0) * stride, Math.max(0, view.contentHeight + view.topMargin - view.height))
        }
        restoring = false
    }
    onKeyChanged: schedule()
    onStrideChanged: schedule()
    property Connections changes: Connections {
        target: root.view
        function onContentYChanged() { if (!root.restoring) Qt.callLater(root.save) }
        function onModelChanged() { if (root.key) root.schedule() }
        function onTopMarginChanged() { if (root.key) root.schedule() }
    }
}
