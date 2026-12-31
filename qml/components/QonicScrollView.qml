import QtQuick
import QtQuick.Controls

ScrollView {
    id: view
    required property var theme

    ScrollBar.vertical: QonicScrollBar {
        theme: view.theme
        parent: view
        x: view.mirrored ? 0 : view.width - width
        y: view.topPadding
        height: view.availableHeight
    }
}
