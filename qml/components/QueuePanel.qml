import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: root
    required property var theme
    required property var viewModel
    required property var presentationState
    required property var desktop
    required property var ecosystem
    property bool workspace: false
    spacing: 10

    readonly property bool searchFocused: search.activeFocus
    function focusSearch() {
        search.forceActiveFocus()
        search.selectAll()
    }

    RowLayout {
        visible: root.workspace
        Label {
            Layout.fillWidth: true
            text: "当前播放队列  ·  " + root.viewModel.queueCount
            font.weight: Font.DemiBold
            font.pixelSize: 18
            color: root.theme.primaryText
        }
        AppButton {
            objectName: "closeWorkspaceQueue"
            text: "关闭"
            glyph: "close"
            iconOnly: true
            implicitWidth: 36
            quiet: true
            theme: root.theme
            onClicked: root.presentationState.toggleSessionQueue()
        }
    }
    LibrarySearchField {
        id: search
        objectName: "sessionQueueSearch"
        Layout.fillWidth: true
        theme: root.theme
        placeholderText: "搜索队列中的歌曲或艺术家"
        text: root.viewModel.queueSearchQuery || ""
        onTextEdited: root.viewModel.setQueueSearchQuery(text)
        onAccepted: if (list.count) root.viewModel.playFirstQueueResult()
    }
    Label {
        visible: search.text.length > 0 && list.count > 0
        text: "清除搜索后可调整顺序"
        color: root.theme.secondaryText
    }
    Label {
        Layout.fillWidth: true
        Layout.fillHeight: true
        visible: root.viewModel.queueCount === 0
        text: search.text.length ? "没有匹配的歌曲" : "当前播放队列为空"
        color: root.theme.secondaryText
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
    }
    QueueList {
        id: list
        objectName: root.workspace ? "workspaceQueueList" : "homeAuthoritativeQueueList"
        Layout.fillWidth: true
        Layout.fillHeight: true
        visible: root.viewModel.queueCount > 0
        sessionPanel: true
        theme: root.theme
        viewModel: root.viewModel
        presentationState: root.presentationState
        desktop: root.desktop
        ecosystem: root.ecosystem
    }
}
