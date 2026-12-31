import QtQuick

Rectangle {
    id: root
    required property var theme
    required property bool grid
    required property string namePrefix
    signal requested(bool useGrid)

    radius: theme.buttonRadius
    color: theme.well
    implicitWidth: 84
    implicitHeight: theme.controlHeight
    Row {
        Repeater {
            model: ["网格", "列表"]
            AppButton {
                required property int index
                required property string modelData
                objectName: root.namePrefix + (index === 0 ? "GridButton" : "ListButton")
                width: 42
                text: modelData
                glyph: index === 0 ? "grid" : "list"
                iconOnly: true
                Accessible.name: text
                Accessible.checkable: true
                Accessible.checked: selected
                QonicTip { message: parent.text + "视图"; theme: root.theme; requested: parent.hovered }
                theme: root.theme
                selected: root.grid === (index === 0)
                quiet: !selected
                onClicked: if (!selected) root.requested(index === 0)
            }
        }
    }
}
