import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// All transient feedback shares this single line. Paging never reflows.
Item {
    id: root
    required property var theme
    required property var catalog
    property string summary: ""
    property string labelName: ""
    property bool error: false
    readonly property var state: catalog && catalog.state || ({})
    readonly property string live: state.playbackMessage || ""
    readonly property bool busy: !!state.resolving
    implicitWidth: 0
    implicitHeight: theme.controlHeight
    Layout.minimumWidth: 0
    Layout.fillWidth: true
    Layout.preferredHeight: implicitHeight
    Label {
        id: statusLabel
        objectName: root.labelName
        anchors.left: parent.left
        anchors.right: cancel.visible ? cancel.left : parent.right
        anchors.rightMargin: cancel.visible ? root.theme.spaceXs : 0
        anchors.verticalCenter: parent.verticalCenter
        text: root.live || root.summary
        font.pixelSize: root.theme.typeMetadata
        color: root.live ? root.theme.primaryText : root.error ? root.theme.error : root.theme.mutedText
        textFormat: Text.PlainText
        elide: Text.ElideRight
        maximumLineCount: 1
        HoverHandler { id: hover }
        QonicTip {
            theme: root.theme
            requested: hover.hovered && (statusLabel.truncated || statusLabel.text.includes("\n"))
            message: statusLabel.text
        }
    }
    AppButton {
        id: cancel
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        objectName: "cancelListBuffering"
        visible: root.busy
        theme: root.theme
        text: "取消缓冲"
        iconOnly: root.width < 220
        glyph: "close"
        implicitWidth: iconOnly ? 30 : 100
        implicitHeight: 30
        quiet: true
        Accessible.name: text
        QonicTip { theme: root.theme; message: parent.text }
        onClicked: root.catalog.cancelPlaybackRequest()
    }
}
