import QtQuick

MouseArea {
    id: handle
    required property var rootWindow
    required property int edges

    acceptedButtons: Qt.LeftButton
    hoverEnabled: true
    enabled: rootWindow.visibility === Window.Windowed
    cursorShape: {
        const horizontal = (edges & Qt.LeftEdge) || (edges & Qt.RightEdge)
        const vertical = (edges & Qt.TopEdge) || (edges & Qt.BottomEdge)
        if (horizontal && vertical) {
            const forwardDiagonal = ((edges & Qt.LeftEdge) && (edges & Qt.TopEdge))
                                    || ((edges & Qt.RightEdge) && (edges & Qt.BottomEdge))
            return forwardDiagonal ? Qt.SizeFDiagCursor : Qt.SizeBDiagCursor
        }
        return horizontal ? Qt.SizeHorCursor : Qt.SizeVerCursor
    }

    onPressed: function(mouse) {
        if (!rootWindow.startSystemResize(edges))
            mouse.accepted = false
    }
}
