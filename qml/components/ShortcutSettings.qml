import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: panel
    required property var theme
    required property var shortcuts
    property bool globalMode: false
    readonly property var globalKeys: shortcuts.globalKeys
    readonly property var mapping: globalMode ? globalKeys : shortcuts
    spacing: 12

    RowLayout {
        Layout.fillWidth: true
        SlidingTabs {
            objectName: "shortcutScopeTabs"
            Layout.preferredWidth: 272
            theme: panel.theme
            leftName: "windowShortcutsTab"
            leftText: "窗口快捷键"
            rightName: "globalShortcutsTab"
            rightText: "全局快捷键"
            rightSelected: panel.globalMode
            onRequested: right => panel.globalMode = right
        }
        Item { Layout.fillWidth: true }
        AppButton {
            objectName: "shortcutResetAll"
            theme: panel.theme
            text: "恢复默认"
            implicitWidth: 108
            enabled: panel.mapping.customized
            onClicked: editor.begin(null)
        }
    }
    PreferenceSwitch {
        objectName: "globalShortcutsEnabled"
        theme: panel.theme
        visible: panel.globalMode
        text: "启用全局快捷键"
        checked: panel.globalKeys.enabled
        enabled: panel.globalKeys.available
        onToggled: panel.globalKeys.setEnabled(checked)
    }
    Label {
        Layout.fillWidth: true
        color: panel.theme.secondaryText
        font.pixelSize: panel.theme.typeControl
        text: panel.globalMode
              ? "切换到其他应用、最小化或收起到托盘后仍可控制播放。点击组合键即可修改或清除。"
              : "仅在播放器窗口内生效，打字时不触发播放操作。点击按键即可修改。"
        wrapMode: Text.Wrap
    }
    Label {
        objectName: "globalShortcutStatus"
        Layout.fillWidth: true
        visible: !!text
        color: panel.theme.error
        font.pixelSize: panel.theme.typeControl
        text: panel.globalKeys.status || (panel.globalMode && !panel.globalKeys.available
              ? "当前环境无法注册 Windows 全局快捷键。" : "")
        wrapMode: Text.Wrap
    }
    Repeater {
        model: panel.mapping.sections
        delegate: ColumnLayout {
            id: group
            required property var modelData
            Layout.fillWidth: true
            spacing: 6
            Label {
                Layout.topMargin: 5
                color: panel.theme.accent
                font.pixelSize: panel.theme.typeControl
                font.weight: Font.DemiBold
                text: group.modelData.title
            }
            GridLayout {
                Layout.fillWidth: true
                columns: panel.width >= 590 ? 2 : 1
                uniformCellWidths: true
                columnSpacing: 34
                rowSpacing: 4
                Repeater {
                    model: group.modelData.rows
                    delegate: RowLayout {
                        id: entry
                        required property var modelData
                        Layout.fillWidth: true
                        Layout.preferredWidth: 1
                        Label {
                            Layout.fillWidth: true
                            text: entry.modelData.title
                            color: panel.theme.primaryText
                            font.pixelSize: panel.theme.typeControl
                            elide: Text.ElideRight
                        }
                        AppButton {
                            id: keyButton
                            objectName: (panel.globalMode ? "globalShortcut-" : "shortcut-") + entry.modelData.key
                            theme: panel.theme
                            implicitHeight: 32
                            implicitWidth: panel.globalMode ? 192 : 148
                            text: panel.mapping.bindings[entry.modelData.key] || "未设置"
                            selected: text !== entry.modelData.defaultKey
                            Accessible.name: entry.modelData.title + "，" + text + "，点击修改"
                            onClicked: editor.begin(entry.modelData)
                            background: Rectangle {
                                radius: 8
                                color: keyButton.pressed ? panel.theme.pressed
                                     : keyButton.selected ? panel.theme.selected
                                     : keyButton.hovered ? panel.theme.hover : panel.theme.lightWash(.042)
                                border.color: keyButton.visualFocus || keyButton.hovered ? panel.theme.accent
                                            : panel.theme.hairline
                                border.width: keyButton.visualFocus ? 2 : 1
                            }
                        }
                    }
                }
            }
        }
    }
    Popup {
        id: editor
        objectName: "shortcutDialog"
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: 432
        padding: 22
        modal: true
        focus: true
        closePolicy: Popup.CloseOnEscape
        property var action: null
        property string candidate: ""
        property string warning: ""
        property bool changed: false

        function begin(row) {
            action = row
            candidate = row ? panel.mapping.bindings[row.key] : ""
            warning = ""
            changed = false
            open()
        }
        function choose(value, error) {
            candidate = value
            warning = error || ""
            changed = !warning && candidate !== panel.mapping.bindings[action.key]
            recording.forceActiveFocus()
        }
        function save() {
            const error = action ? panel.mapping.assign(action.key, candidate) : panel.mapping.reset()
            if (error) warning = error
            else close()
        }
        onOpened: {
            panel.globalKeys.setRecording(true)
            if (action) recording.forceActiveFocus()
        }
        onClosed: panel.globalKeys.setRecording(false)
        Component.onDestruction: if (panel.globalKeys) panel.globalKeys.setRecording(false)
        Connections {
            target: panel.globalKeys
            function onCaptured(sequence) {
                if (editor.visible && editor.action)
                    editor.choose(sequence, panel.mapping.check(editor.action.key, sequence))
            }
        }
        background: PopupSurface { paletteTheme: panel.theme }
        contentItem: ColumnLayout {
            spacing: 15
            Label {
                font.pixelSize: 17
                font.weight: Font.DemiBold
                color: panel.theme.primaryText
                text: editor.action ? editor.action.title :
                      panel.globalMode ? "恢复默认全局快捷键？" : "恢复默认窗口快捷键？"
            }
            Rectangle {
                id: recording
                objectName: "shortcutRecording"
                visible: !!editor.action
                Layout.fillWidth: true
                implicitHeight: 64
                radius: panel.theme.buttonRadius
                color: panel.theme.input
                border.color: editor.warning ? panel.theme.error : panel.theme.accent
                activeFocusOnTab: true
                Accessible.role: Accessible.EditableText
                Accessible.name: "按下新的快捷键"
                Accessible.description: keyName.text
                Keys.onShortcutOverride: event => { event.accepted = true }
                Keys.onPressed: event => {
                    if (event.key === Qt.Key_Tab || event.key === Qt.Key_Backtab) return
                    event.accepted = true
                    if (event.isAutoRepeat || !editor.action) return
                    if (event.key === Qt.Key_Escape) { editor.close(); return }
                    if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
                        if (confirm.enabled) editor.save()
                        return
                    }
                    const result = panel.mapping.capture(editor.action.key, event.key, event.modifiers)
                    if (result.sequence || result.error)
                        editor.choose(result.sequence || "", result.error)
                }
                Label {
                    id: keyName
                    objectName: "shortcutValue"
                    anchors.centerIn: parent
                    text: editor.candidate || (editor.warning ? "请重新按键" : "未设置")
                    font.pixelSize: 20
                    font.weight: Font.DemiBold
                    color: panel.theme.primaryText
                }
            }
            Label {
                objectName: "shortcutHelp"
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: editor.warning || (editor.action
                        ? panel.globalMode ? "按 Ctrl 或 Alt 加其他按键，回车保存，Esc 取消。"
                                           : "按下新的按键组合，回车保存，Esc 取消。"
                        : "仅恢复本组的默认按键，已清除的按键也会恢复。")
                color: editor.warning ? panel.theme.error : panel.theme.secondaryText
                font.pixelSize: panel.theme.typeControl
            }
            RowLayout {
                Layout.fillWidth: true
                AppButton {
                    objectName: "shortcutClear"
                    visible: !!editor.action
                    theme: panel.theme
                    text: "清除"
                    implicitWidth: 58
                    quiet: true
                    onClicked: editor.choose("")
                }
                AppButton {
                    objectName: "shortcutDefault"
                    visible: !!editor.action
                    theme: panel.theme
                    text: "恢复默认"
                    quiet: true
                    onClicked: editor.choose(editor.action.defaultKey)
                }
                Item { Layout.fillWidth: true }
                AppButton {
                    objectName: "shortcutCancel"
                    theme: panel.theme
                    text: "取消"
                    onClicked: editor.close()
                }
                AppButton {
                    id: confirm
                    objectName: "shortcutSave"
                    theme: panel.theme
                    text: editor.action ? "保存" : "全部恢复"
                    selected: true
                    enabled: !editor.action || editor.changed
                    onClicked: editor.save()
                }
            }
        }
    }
}
