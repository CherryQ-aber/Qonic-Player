import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

RowLayout {
    id: root
    required property var theme
    required property var browser
    readonly property var state: browser.state
    property bool narrow: false
    spacing: narrow ? 2 : theme.spaceXs

    component Jump: AppButton {
        required property int targetPage
        theme: root.theme
        quiet: true
        iconOnly: true
        implicitWidth: root.narrow ? 26 : 32
        implicitHeight: 32
        Accessible.name: text
        enabled: targetPage > 0 && targetPage <= root.state.pageCount && targetPage !== root.state.pageNumber
        onClicked: root.browser.jump(targetPage)
        QonicTip { theme: root.theme; message: parent.text }
    }
    Jump { objectName: "playlistFirst"; targetPage: 1; glyph: "previous"; text: "首页" }
    Jump { objectName: "accountPreviousPage"; targetPage: root.state.pageNumber - 1; glyph: "left"; text: "上一页" }
    LibrarySearchField {
        id: field
        objectName: "playlistPageInput"
        theme: root.theme
        showSearchIcon: false
        implicitWidth: root.narrow ? 34 : 46
        implicitHeight: 30
        leftPadding: 2
        rightPadding: 2
        font.pixelSize: root.theme.typeMetadata
        enabled: root.state.pageCount > 0
        Accessible.name: "输入页码后按回车跳转"
        horizontalAlignment: TextInput.AlignHCenter
        inputMethodHints: Qt.ImhDigitsOnly
        maximumLength: 7
        readonly property string page: String(root.state.pageNumber)
        onPageChanged: text = page
        Component.onCompleted: text = page
        onActiveFocusChanged: {
            if (activeFocus) Qt.callLater(selectAll)
            else text = page
        }
        onAccepted: {
            if (/^[0-9]+$/.test(text.trim())) root.browser.jump(Math.max(1, Number(text)))
            text = page
            selectAll()
        }
        Keys.onEscapePressed: { text = page; focus = false }
        QonicTip { theme: root.theme; message: "输入页码后按回车跳转" }
    }
    Label {
        objectName: "accountPageNumber"
        Layout.preferredWidth: root.narrow ? 38 : 48
        text: "/ " + root.state.pageCount
        color: root.theme.secondaryText
        font.pixelSize: root.theme.typeMetadata
    }
    Jump { objectName: "accountNextPage"; targetPage: root.state.pageNumber + 1; glyph: "right"; text: "下一页" }
    Jump { objectName: "playlistLast"; targetPage: root.state.pageCount; glyph: "next"; text: "末页" }
    AppButton {
        id: size
        objectName: "playlistPageSize"
        theme: root.theme
        text: root.state.pageSize + (root.narrow ? " 首" : " 首/页")
        implicitWidth: root.narrow ? 62 : 86
        implicitHeight: 32
        Accessible.name: "每页显示 " + root.state.pageSize + " 首"
        onClicked: choices.popupAtAnchor(size)
        QonicMenu {
            id: choices
            theme: root.theme
            Repeater {
                model: root.state.pageSizes
                delegate: QonicMenuItem {
                    required property int modelData
                    objectName: "playlistSize-" + modelData
                    theme: root.theme
                    text: "每页 " + modelData + " 首"
                    checkable: true
                    checked: root.state.pageSize === modelData
                    onTriggered: root.browser.setPageSize(modelData)
                }
            }
        }
    }
}
