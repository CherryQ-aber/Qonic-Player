import QtQuick
import QtQuick.Controls

ToolTip {
    id: tip
    popupType: Popup.Item
    required property var theme
    property bool requested: parent && parent.hovered
    property var host: parent ? parent.Window.window : null
    // Attached tooltip text also triggers a second popup on Qt help events.
    required property string message
    text: message
    delay: 480
    timeout: 6500
    margins: 9
    padding: 10
    focus: false
    visible: requested && parent && parent.visible && host && host.active && text.length > 0
    property real maximumWidth: 380
    width: Math.min(host ? host.width - 22 : 340, maximumWidth, caption.implicitWidth + 2 * padding + 1)
    // Layout and scrolling may move the target after component creation.
    property bool above: true
    onAboutToShow: above = parent && parent.mapToItem(null, 0, 0).y >= implicitHeight + 16
    y: above || !parent ? -height - 7 : parent.height + 7
    contentItem: Text {
        id: caption
        text: tip.text
        textFormat: Text.PlainText
        wrapMode: Text.WrapAnywhere
        color: tip.theme.primaryText
        font.pixelSize: tip.theme.typeControl
    }
    background: PopupSurface { radius: 9; paletteTheme: tip.theme }
    Connections {
        target: tip.host && tip.host.appPresentationViewModel !== undefined ? tip.host.appPresentationViewModel : null
        ignoreUnknownSignals: true
        function onCurrentSurfaceChanged() { tip.close() }
        function onActiveContextChanged() { tip.close() }
    }
}