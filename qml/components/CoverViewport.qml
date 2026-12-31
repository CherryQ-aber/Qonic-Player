import QtQuick

// Fixed-pitch list and grid viewports report logical rows, never delegate lifetimes.
QtObject {
    id: root
    required property var view
    required property real stride
    property int columns: 1
    property bool active: true
    signal requested(int first, int count)

    readonly property bool showing: active && !!view && view.visible && view.count > 0
                                    && view.height > 0 && stride > 0 && columns > 0
    readonly property real offset: showing ? Math.max(-view.topMargin, view.contentY - view.originY) : 0
    readonly property int firstRow: showing ? Math.max(0, Math.floor(offset / stride)) * columns : 0
    readonly property int endRow: showing ? Math.min(view.count,
                                            Math.ceil((offset + view.height) / stride) * columns) : 0
    property bool published: false

    function schedule() { Qt.callLater(publish) }
    function publish() {
        const live = showing && endRow > firstRow
        if (live || published)
            requested(live ? firstRow : 0, live ? endRow - firstRow : 0)
        published = live
    }
    onFirstRowChanged: schedule()
    onEndRowChanged: schedule()
    property Connections changes: Connections {
        target: root.view
        function onModelChanged() { root.schedule() }
        function onCountChanged() { root.schedule() }
    }
    // Changing page or filter can reset an existing QAbstractListModel
    // without replacing it or changing the number of rows.
    property Connections modelChanges: Connections {
        target: root.view && root.view.model && root.view.model.modelReset ? root.view.model : null
        function onModelReset() { root.schedule() }
        function onRowsMoved() { root.schedule() }
        function onLayoutChanged() { root.schedule() }
    }
    Component.onCompleted: schedule()
    Component.onDestruction: if (published) requested(0, 0)
}
