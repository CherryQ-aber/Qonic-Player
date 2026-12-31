import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: row
    required property var entry
    required property var theme
    required property var section
    required property color tint
    property bool expanded: false
    required property var selectedSet
    signal mark(string key)
    signal action(string kind, var record)
    readonly property var first: entry.sources[0]
    readonly property bool pair: entry.kind === "pair"
    readonly property bool member: entry.kind === "member"
    readonly property bool diagnostic: entry.kind === "diagnostic"
    spacing: 7
    RowLayout {
        AppButton {
            objectName: row.pair ? "" : "markSong-" + row.entry.key
            visible: !row.pair && !row.member && !row.diagnostic
            implicitWidth: 56
            implicitHeight: 30
            theme: row.theme
            selected: row.selectedSet.has(row.entry.key)
            text: selected ? "已选" : "选择"
            Accessible.checkable: true
            Accessible.checked: selected
            onClicked: row.mark(row.entry.key)
        }
        Glyph { kind: row.section.icon; ink: row.tint }
        Label {
            visible: !!row.entry.kept
            text: "已保留占位"
            color: "#ffad54"
        }
        Label {
            Layout.fillWidth: true
            text: row.diagnostic ? row.first.name : (row.member ? row.entry.groupName : row.first.title)
                  + "   ·   " + row.first.artist
            font.pixelSize: 16
            font.weight: Font.DemiBold
            color: row.theme.primaryText
            textFormat: Text.PlainText
            elide: Text.ElideRight
            QonicTip { message: parent.text; theme: row.theme; requested: titleHover.hovered && parent.truncated }
            HoverHandler { id: titleHover }
        }
        Label { text: row.member ? row.first.role : row.section.label; color: row.tint }
    }
    Repeater {
        model: row.entry.sources
        RowLayout {
            id: source
            required property var modelData
            required property int index
            Layout.fillWidth: true
            spacing: 8
            CheckBox {
                id: pick
                visible: row.pair
                objectName: row.pair ? "markSong-" + source.modelData.key : ""
                Layout.preferredWidth: 48
                Layout.preferredHeight: 40
                Layout.alignment: Qt.AlignTop
                checked: row.selectedSet.has(source.modelData.key)
                text: source.index ? "B" : "A"
                Accessible.name: "选择 " + text + " " + source.modelData.path
                hoverEnabled: true
                padding: 0
                indicator: Rectangle {
                    x: 3
                    anchors.verticalCenter: parent.verticalCenter
                    width: 18
                    height: 18
                    radius: 5
                    color: pick.checked ? row.theme.accentFill : row.theme.input
                    border.color: pick.visualFocus || pick.hovered || pick.checked
                                  ? row.theme.accent : row.theme.secondaryText
                    border.width: pick.visualFocus || pick.hovered ? 2 : 1
                    Glyph {
                        anchors.centerIn: parent
                        visible: pick.checked
                        kind: "check"
                        ink: row.theme.accentInk
                        width: 15
                        height: 15
                    }
                }
                contentItem: Label {
                    text: pick.text
                    leftPadding: 30
                    verticalAlignment: Text.AlignVCenter
                    color: row.theme.accent
                    font.bold: true
                }
                onClicked: row.mark(source.modelData.key)
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 4
                RowLayout {
                    Label {
                        Layout.fillWidth: true
                        text: (row.pair && source.index && source.modelData.title !== row.first.title
                               ? source.modelData.title + "  ·  " : "") + source.modelData.name
                        textFormat: Text.PlainText
                        elide: Text.ElideMiddle
                        color: row.theme.primaryText
                    }
                    Label {
                        visible: !row.diagnostic
                        text: [source.modelData.format, source.modelData.duration].join("  ·  ")
                        color: source.index && (row.first.format !== source.modelData.format ||
                                row.first.duration !== source.modelData.duration) ? row.theme.accent : row.theme.secondaryText
                    }
                    Label {
                        visible: !row.diagnostic && (row.member || row.pair)
                        text: [row.member ? "" : source.modelData.role, source.modelData.state].filter(Boolean).join(" · ")
                        color: source.modelData.state === "可用" ? row.theme.accent : row.theme.secondaryText
                    }
                }
                Label {
                    Layout.fillWidth: true
                    visible: !row.expanded
                    text: source.modelData.path
                    textFormat: Text.PlainText
                    elide: Text.ElideMiddle
                    color: row.theme.secondaryText
                    font.pixelSize: 12
                }
                TextEdit {
                    Layout.fillWidth: true
                    visible: row.expanded
                    readOnly: true
                    selectByMouse: true
                    wrapMode: TextEdit.WrapAnywhere
                    textFormat: TextEdit.PlainText
                    color: row.theme.primaryText
                    text: source.modelData.path
                    Accessible.name: "完整路径"
                }
                RowLayout {
                    visible: row.expanded
                    Label {
                        Layout.fillWidth: true
                        text: source.modelData.specs || ""
                        color: source.index && row.first.specs !== source.modelData.specs ? row.theme.accent : row.theme.secondaryText
                    }
                    AppButton {
                        text: "复制路径"
                        theme: row.theme
                        onClicked: {
                            pathCopy.selectAll()
                            pathCopy.copy()
                            text = "已复制"
                        }
                        TextInput { id: pathCopy; visible: false; text: source.modelData.path }
                    }
                }
            }
        }
    }
    RowLayout {
        AppButton {
            text: row.expanded ? "收起" : "文件详情"
            theme: row.theme
            quiet: true
            glyph: "down"
            implicitWidth: 96
            onClicked: row.expanded = !row.expanded
        }
        Item { Layout.fillWidth: true }
        Repeater {
            model: row.pair ? [["independent","保持独立"],["merge","归并音源"]]
                : row.member ? (row.entry.preferred || row.first.state !== "可用"
                   ? [["split","解除整组归并"]] : [["split","解除整组归并"],["default","设为默认音源"]])
                : row.entry.category === "changed" ? [["accept","确认当前文件"]]
                : ["offline","missing"].includes(row.entry.category) ? [
                    row.entry.kept ? ["unkeep","取消保留"] : ["keep","保留占位"], ["locate","重新定位"]] : []
            AppButton {
                required property var modelData
                objectName: modelData[0] === "merge" ? "mergePair-" + row.entry.key : ""
                theme: row.theme
                implicitWidth: 116
                text: modelData[1]
                onClicked: row.action(modelData[0], row.entry)
            }
        }
        AppButton {
            visible: !row.pair && !row.diagnostic
            theme: row.theme
            text: "加入黑名单"
            iconOnly: true
            glyph: "missing"
            implicitWidth: 36
            quiet: true
            Accessible.name: "移除并加入黑名单"
            QonicTip { message: parent.Accessible.name; theme: row.theme }
            onClicked: row.action("block", row.entry)
        }
    }
    Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: row.theme.border }
}
