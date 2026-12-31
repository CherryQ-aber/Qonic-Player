import QtQuick

Row {
    id: root
    required property var theme
    required property string title
    required property string namePrefix
    required property int rowIndex
    property bool keepInputFocus: false
    signal requested(bool appendOnly)

    spacing: theme.songRowActionSpacing
    AppButton {
        objectName: root.namePrefix + "Play-" + root.rowIndex
        theme: root.theme
        implicitWidth: root.theme.songRowActionWidth
        quiet: true
        iconOnly: true
        glyph: "play"
        focusPolicy: root.keepInputFocus ? Qt.NoFocus : Qt.StrongFocus
        Accessible.name: "播放 " + root.title
        QonicTip { theme: root.theme; message: parent.Accessible.name }
        Keys.onReturnPressed: click()
        Keys.onEnterPressed: click()
        onClicked: root.requested(false)
    }
    AppButton {
        objectName: root.namePrefix + "Add-" + root.rowIndex
        theme: root.theme
        implicitWidth: root.theme.songRowActionWidth
        quiet: true
        iconOnly: true
        glyph: "plus"
        focusPolicy: root.keepInputFocus ? Qt.NoFocus : Qt.StrongFocus
        Accessible.name: "加入播放队列 " + root.title
        QonicTip { theme: root.theme; message: parent.Accessible.name }
        Keys.onReturnPressed: click()
        Keys.onEnterPressed: click()
        onClicked: root.requested(true)
    }
}
