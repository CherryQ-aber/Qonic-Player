import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: root
    required property var theme
    property bool reducedMotion: false
    property int timeoutMs: theme ? theme.transientNotificationTimeout : 3200
    property string message: ""
    property string source: ""
    property bool presenting: false
    property bool dismissible: false
    // Full-window shell controls whether this lightweight feedback belongs in
    // the current presentation. Mini never receives the Full overlay.
    property bool enabledForWindow: true

    signal dismissed(string source, string message)
    signal replaced(string source, string message)

    implicitWidth: Math.ceil(measurement.advanceWidth) + 2 * theme.spaceLg
        + 6 + theme.spaceSm + (dismissible ? closeButton.implicitWidth + theme.spaceSm : 0)
    implicitHeight: notificationRow.implicitHeight + theme.spaceLg
    visible: enabledForWindow && (presenting || opacity > 0.01)
    opacity: presenting ? 1 : 0

    function present(notificationSource, notificationMessage, notificationDismissible) {
        const text = String(notificationMessage || "").trim()
        if (text.length === 0) {
            dismiss()
            return
        }
        if (!enabledForWindow) {
            source = notificationSource
            message = text
            dismissible = false
            presenting = true
            dismiss()
            return
        }
        if (presenting && (source !== notificationSource || message !== text))
            replaced(source, message)
        source = notificationSource
        message = text
        dismissible = notificationDismissible === true
        presenting = true
        dismissTimer.restart()
    }

    function dismiss() {
        if (!presenting)
            return
        dismissTimer.stop()
        presenting = false
        dismissed(source, message)
    }

    onEnabledForWindowChanged: {
        if (!enabledForWindow)
            dismiss()
    }

    Behavior on opacity {
        NumberAnimation {
            duration: root.reducedMotion ? 0 : root.theme.microMotionDuration
        }
    }

    Timer {
        id: dismissTimer
        interval: root.timeoutMs
        repeat: false
        onTriggered: root.dismiss()
    }

    PopupSurface {
        objectName: "notificationMaterial"
        anchors.fill: parent
        paletteTheme: root.theme
        radius: Math.min(height / 2, 16)
    }
    TextMetrics {
        id: measurement
        font: caption.font
        text: root.message
    }
    RowLayout {
        id: notificationRow
        anchors.fill: parent
        anchors.leftMargin: root.theme.spaceLg
        anchors.rightMargin: root.theme.spaceLg
        anchors.topMargin: root.theme.spaceSm
        anchors.bottomMargin: root.theme.spaceSm
        spacing: root.theme.spaceSm

        Rectangle {
            Layout.preferredWidth: 6
            Layout.preferredHeight: 6
            radius: width / 2
            color: root.theme.accent
        }

        Label {
            id: caption
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            text: root.message
            textFormat: Text.PlainText
            color: root.theme.primaryText
            font.pixelSize: root.theme.typeControl
            wrapMode: Text.Wrap
            maximumLineCount: 2
            elide: Text.ElideRight
        }

        MiniTransportButton {
            id: closeButton
            visible: root.dismissible
            glyph: "close"
            theme: root.theme
            Accessible.name: "关闭提示"
            onClicked: root.dismiss()
        }
    }
}
