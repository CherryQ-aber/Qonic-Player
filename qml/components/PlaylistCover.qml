import QtQuick

CoverTile {
    required property var paths
    property int candidate: 0
    color: theme.well
    source: paths[candidate] || ""
    onPathsChanged: candidate = 0
    onStatusChanged: if (status === Image.Error) Qt.callLater(tryNext)
    function tryNext() {
        if (status === Image.Error && candidate + 1 < paths.length) ++candidate
    }
}
