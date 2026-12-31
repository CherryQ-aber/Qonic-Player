import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

RowLayout {
    id: root
    required property var theme
    required property int page
    required property var total
    required property bool busy
    required property bool more
    required property bool personal
    signal turn(int step)

    AppButton {
        objectName: root.personal ? "accountPreviousPage" : "catalogPrev"
        text: "上一页"
        glyph: "left"
        iconOnly: true
        implicitWidth: implicitHeight
        Accessible.name: text
        QonicTip { theme: root.theme; message: parent.text }
        theme: root.theme
        enabled: root.page > 1 && !root.busy
        onClicked: root.turn(-1)
    }
    Label {
        objectName: root.personal ? "accountPageNumber" : "catalogPageNumber"
        Layout.minimumWidth: 62
        text: root.total == null ? "第 " + root.page + " 页" : (root.total ? root.page : 0) + " / " + root.total
        Accessible.name: root.total == null ? text : root.total ? "第 " + root.page + " 页，共 " + root.total + " 页" : "没有条目"
        font.pixelSize: root.theme.typeControl
        horizontalAlignment: Text.AlignHCenter
        color: root.theme.primaryText
    }
    AppButton {
        objectName: root.personal ? "accountNextPage" : "catalogNext"
        text: "下一页"
        glyph: "right"
        iconOnly: true
        implicitWidth: implicitHeight
        Accessible.name: text
        QonicTip { theme: root.theme; message: parent.text }
        theme: root.theme
        enabled: root.more && !root.busy
        onClicked: root.turn(1)
    }
}
