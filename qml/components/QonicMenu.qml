import QtQuick
import QtQuick.Controls

Menu {
    id: control
    popupType: Popup.Item
    required property var theme
    property string glyph: ""
    property bool submenuMode: false
    property bool alignToLeftEdge: false
    property real maxContentHeight: 0

    Component.onCompleted: {
        if (!control.submenuMode)
            control.parent = Overlay.overlay
    }

    implicitWidth: theme.contextMenuWidth
    margins: theme.spaceSm
    topPadding: theme.spaceXs
    bottomPadding: theme.spaceXs
    leftPadding: theme.spaceXs
    rightPadding: theme.spaceXs

    function boundedX(value) {
        const host = control.parent
        const menuWidth = Math.max(control.implicitWidth, control.width)
        return Math.max(
            control.margins,
            Math.min(value, host.width - menuWidth - control.margins)
        )
    }

    function boundedY(value) {
        const host = control.parent
        const contentHeight = control.contentItem
                ? control.contentItem.implicitHeight : 0
        const menuHeight = Math.max(
            control.implicitHeight,
            contentHeight + control.topPadding + control.bottomPadding
        )
        return Math.max(
            control.margins,
            Math.min(value, host.height - menuHeight - control.margins)
        )
    }

    function popupAtPoint(sourceItem, localX, localY) {
        if (!sourceItem || !control.parent)
            return false
        const point = sourceItem.mapToItem(control.parent, localX, localY)
        control.popup(control.boundedX(point.x), control.boundedY(point.y))
        return true
    }

    function popupAtAnchor(sourceItem) {
        if (!sourceItem || !control.parent)
            return false
        const topLeft = sourceItem.mapToItem(control.parent, 0, 0)
        const menuWidth = Math.max(control.implicitWidth, control.width)
        const contentHeight = control.contentItem
                ? control.contentItem.implicitHeight : 0
        const menuHeight = Math.max(
            control.implicitHeight,
            contentHeight + control.topPadding + control.bottomPadding
        )
        const belowY = topLeft.y + sourceItem.height
        const aboveY = topLeft.y - menuHeight
        const preferredY = belowY + menuHeight + control.margins <= control.parent.height
                ? belowY : aboveY
        control.popup(
            control.boundedX(control.alignToLeftEdge ? topLeft.x : topLeft.x + sourceItem.width - menuWidth),
            control.boundedY(preferredY)
        )
        return true
    }

    enter: Transition {
        NumberAnimation { property: "opacity"; from: 0; to: 1; duration: control.theme.feedbackMs }
    }
    delegate: QonicMenuItem { theme: control.theme }

    contentItem: ListView {
        implicitHeight: control.maxContentHeight > 0 ? Math.min(contentHeight, control.maxContentHeight) : contentHeight
        model: control.contentModel
        currentIndex: control.currentIndex
        interactive: contentHeight > height
        boundsBehavior: control.maxContentHeight > 0 ? Flickable.StopAtBounds : Flickable.DragAndOvershootBounds
        ScrollBar.vertical: QonicScrollBar { theme: control.theme }
        clip: true
    }

    background: PopupSurface { paletteTheme: control.theme }
}
