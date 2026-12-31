pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls

Popup {
    id: menu
    objectName: "qonicMainMenu"
    required property var theme
    required property var desktop
    required property QonicBrandButton trigger
    signal chosen(string destination, int revision)
    signal returned(bool keyboard)
    property bool expanded: false
    property real progress: 0
    property bool keyboard: false
    property int currentIndex: -1
    property string pending: ""
    property int pendingRevision: -1
    readonly property var extensionHost: trigger.navigation
    property bool deferred: false
    readonly property bool holdingBuiltin: video.down || extensions.down || shortcuts.down || settings.down || about.down
    readonly property bool unavailable: deferred || extensionHost.busy || extensionHost.scenePending || extensionHost.sceneActive
    onHoldingBuiltinChanged: if (!holdingBuiltin && deferred) Qt.callLater(syncCommands)
    readonly property var entries: {
        const items = []
        for (let i = 0; i < generated.count; i++) {
            const item = generated.itemAt(i)
            if (item) items.push(item)
        }
        return items.concat(video.enabled ? [video] : [], [extensions, shortcuts, settings, about])
    }
    ListModel { id: commands }
    function syncCommands() {
        const next = trigger.navigation.menus
        if (commands.count !== next.length || next.some((item, i) => commands.get(i).route !== item.route)) {
            // Keep pressed built-ins in place. A released command must reach
            // invoke with its original revision, even during the exit animation.
            if (visible && (holdingBuiltin || pending.startsWith("command/"))) {
                deferred = true
                return
            }
            const selection = currentIndex - commands.count
            if (expanded && selection < 0 && currentIndex >= 0)
                cancel()
            commands.clear()
            for (const item of next) commands.append(item)
            if (expanded && keyboard && selection >= 0) select(commands.count + selection)
        } else {
            for (let i = 0; i < next.length; i++) commands.set(i, next[i])
        }
        deferred = false
    }
    Component.onCompleted: syncCommands()
    Connections {
        target: menu.trigger.navigation
        function onMenusChanged() { menu.syncCommands() }
        function onBusyChanged() {
            if (!menu.expanded || !menu.unavailable) return
            if (menu.currentIndex >= 0 && menu.currentIndex < commands.count)
                menu.select(menu.keyboard ? menu.nextEnabled(-1, 1) : -1)
        }
    }

    // The transparent input surface owns a whole press/release, including
    // during reversal. Only the small floating panel samples the material.
    parent: Overlay.overlay
    popupType: Popup.Item
    width: parent ? parent.width : 0
    height: parent ? parent.height : 0
    modal: true
    dim: false
    focus: true
    padding: 0
    background: null
    closePolicy: Popup.NoAutoClose

    function toggle(fromKeyboard) {
        if (pending || !trigger.enabled || !trigger.visible) return
        if (expanded) {
            dismiss()
            return
        }
        keyboard = fromKeyboard
        const point = trigger.mapToItem(parent, 0, trigger.height)
        panel.x = Math.max(8, Math.min(point.x, width - panel.width - 8))
        panel.originY = Math.min(point.y + 8, height - panel.height - 8)
        expanded = true
        open()
        scroll.contentY = 0
        select(keyboard ? nextEnabled(-1, 1) : -1)
        animate()
    }

    function nextEnabled(index, step) {
        const count = entries.length
        if (index < 0 && step < 0) index = count
        for (let i = 0; i < count; ++i) {
            index = (index + step + count) % count
            if (entries[index].enabled) return index
        }
        return -1
    }

    function select(index) {
        const row = entries[index]
        currentIndex = row && row.enabled ? index : -1
        if (currentIndex < 0) {
            input.forceActiveFocus(Qt.OtherFocusReason)
            return
        }
        if (keyboard && index < commands.count) {
            if (row.y < scroll.contentY) scroll.contentY = row.y
            if (row.y + row.height > scroll.contentY + scroll.height)
                scroll.contentY = row.y + row.height - scroll.height
        }
        row.forceActiveFocus(keyboard ? Qt.TabFocusReason : Qt.MouseFocusReason)
    }

    function dismiss(destination = "", revision = extensionHost.commandRevision) {
        if (!expanded) return
        pending = destination
        pendingRevision = revision
        expanded = false
        animate()
    }

    function animate() {
        transition.stop()
        const end = expanded ? 1 : 0
        if (theme.reduced || progress === end) {
            progress = end
            finish()
            return
        }
        transition.to = end
        transition.duration = expanded ? 185 : 140
        transition.easing.type = expanded ? Easing.OutCubic : Easing.InQuad
        transition.start()
    }

    function finish() {
        if (expanded) return
        const destination = pending
        const revision = pendingRevision
        const restoreKeyboard = keyboard
        close()
        if (destination) chosen(destination, revision)
        else returned(restoreKeyboard)
    }

    // A change of owner cancels any queued navigation and animation.
    function cancel() {
        if (visible) close()
    }
    onClosed: {
        transition.stop()
        progress = 0
        currentIndex = -1
        pending = ""
        expanded = false
        if (deferred) Qt.callLater(syncCommands)
    }
    onActiveFocusChanged: if (!activeFocus && visible) Qt.callLater(checkOwner)
    function checkOwner() { if (visible && !activeFocus) cancel() }
    Connections {
        target: menu.theme
        function onReducedChanged() { if (menu.theme.reduced && transition.running) menu.animate() }
    }
    // A row moving under a stationary pointer emits hover changes. Only a
    // real mouse move observed by the window may take over keyboard selection.
    Connections {
        target: menu.visible && menu.keyboard ? menu.desktop : null
        function onPointerActivity(x, y, deliberate) {
            if (deliberate || !menu.expanded) return
            menu.keyboard = false
            menu.select(menu.entries.findIndex((row, i) => row.enabled
                && (i >= commands.count || scroll.contains(scroll.mapFromItem(null, x, y)))
                && row.contains(row.mapFromItem(null, x, y))))
        }
    }
    NumberAnimation {
        id: transition
        target: menu
        property: "progress"
        onFinished: menu.finish()
    }

    component Entry: ItemDelegate {
        id: entry
        required property string glyph
        required property string destination
        property color ink: menu.theme.secondaryText
        property int pressedRevision: -1
        readonly property int positionIndex: menu.entries.indexOf(entry)
        width: parent.width
        height: 40
        padding: 0
        hoverEnabled: true
        focusPolicy: Qt.NoFocus
        highlighted: positionIndex >= 0 && menu.currentIndex === positionIndex
        opacity: enabled ? 1 : .55
        Accessible.role: Accessible.MenuItem
        Accessible.name: text
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        onHoveredChanged: {
            if (!menu.expanded || menu.keyboard) return
            if (hovered) menu.select(positionIndex)
            else if (highlighted) menu.select(-1)
        }
        onPressed: pressedRevision = menu.extensionHost.commandRevision
        onClicked: if (enabled) menu.dismiss(destination, pressedRevision < 0 ? menu.extensionHost.commandRevision : pressedRevision)
        background: Rectangle {
            radius: menu.theme.controlRadius
            color: entry.down ? menu.theme.lightWash(.21)
                 : entry.highlighted ? menu.theme.lightWash(.135) : "transparent"
            border.width: menu.keyboard && entry.highlighted ? 1 : 0
            border.color: menu.theme.accent
        }
        contentItem: Item {
            Glyph {
                x: menu.theme.spaceMd
                anchors.verticalCenter: parent.verticalCenter
                kind: entry.glyph
                ink: entry.ink
                width: 18
                height: width
            }
            Label {
                x: 42
                width: parent.width - 72
                elide: Text.ElideRight
                textFormat: Text.PlainText
                anchors.verticalCenter: parent.verticalCenter
                text: entry.text
                color: menu.theme.primaryText
                font.pixelSize: menu.theme.typeControl
            }
        }
    }

    contentItem: FocusScope {
        id: input
        focus: true
        Keys.onPressed: event => {
            const key = event.key
            const tab = key === Qt.Key_Tab || key === Qt.Key_Backtab
            if (key === Qt.Key_Escape) {
                menu.dismiss()
            } else if (key === Qt.Key_Up || key === Qt.Key_Down || tab) {
                const up = key === Qt.Key_Up || key === Qt.Key_Backtab || (tab && (event.modifiers & Qt.ShiftModifier))
                menu.keyboard = true
                menu.select(menu.nextEnabled(menu.currentIndex, up ? -1 : 1))
            } else if ([Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space].includes(key)) {
                if (!event.isAutoRepeat && menu.currentIndex >= 0 && menu.entries[menu.currentIndex].enabled)
                    menu.dismiss(menu.entries[menu.currentIndex].destination)
            } else return
            event.accepted = true
        }
        MouseArea {
            anchors.fill: parent
            acceptedButtons: Qt.AllButtons
            onWheel: event => event.accepted = true
            onClicked: mouse => {
                const pos = mapToItem(menu.trigger, mouse.x, mouse.y)
                if (mouse.button === Qt.LeftButton && menu.trigger.contains(pos))
                    menu.toggle(false)
                else if (!panel.contains(mapToItem(panel, mouse.x, mouse.y)))
                    menu.dismiss()
            }
        }
        Item {
            id: panel
            objectName: "qonicMenuPanel"
            property real originY: 0
            y: originY - 7 * (1 - menu.progress)
            width: 238
            height: rows.implicitHeight + 2 * menu.theme.spaceSm
            opacity: menu.progress
            Accessible.role: Accessible.PopupMenu
            Accessible.name: "Qonic 主菜单"
            Rectangle {
                anchors.fill: parent
                anchors.topMargin: 4
                anchors.bottomMargin: -5
                anchors.leftMargin: 2
                anchors.rightMargin: 2
                color: menu.theme.interfaceStyle.fade("#26040b15")
                radius: 16
            }
            PopupSurface {
                anchors.fill: parent
                paletteTheme: menu.theme
                radius: 16
                Rectangle {
                    anchors.fill: parent
                    anchors.margins: 1
                    radius: parent.radius - 1
                    color: menu.theme.background
                    opacity: .45 * menu.theme.glassMix * (1 - menu.theme.interfaceStyle.amount)
                }
            }
            Column {
                id: rows
                x: menu.theme.spaceSm
                y: x
                width: parent.width - 2 * x
                Label {
                    objectName: "qonicPersonalGroup"
                    visible: commands.count > 0
                    height: 30
                    leftPadding: menu.theme.spaceMd
                    verticalAlignment: Text.AlignVCenter
                    text: menu.extensionHost.busy ? "我的 Qonic    ·    扩展处理中" : "我的 Qonic"
                    color: menu.theme.secondaryText
                    font.pixelSize: 12
                    font.weight: Font.DemiBold
                }
                Flickable {
                    id: scroll
                    objectName: "qonicExtensionScroll"
                    visible: commands.count > 0
                    width: parent.width
                    height: Math.min(contentHeight, 280, Math.max(40, menu.height - (video.enabled ? 372 : 332)))
                    contentWidth: width
                    contentHeight: generated.count * 40
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds
                    interactive: contentHeight > height
                    ScrollBar.vertical: QonicScrollBar { theme: menu.theme }
                    Column {
                        width: scroll.width
                        Repeater {
                            id: generated
                            model: commands
                            Entry {
                                id: command
                                required property var model
                                objectName: "qonicCommand/" + model.route
                                destination: "command/" + model.route
                                text: model.title
                                glyph: model.icon
                                enabled: !!model.enabled && !menu.unavailable
                                ink: glyph === "star" ? menu.theme.reminderGold : menu.theme.accent
                                Accessible.description: menu.unavailable ? "扩展正在使用中" : model.kind ? "有未读提醒" : ""
                                Rectangle {
                                    objectName: "qonicMenuUnreadDot"
                                    anchors.right: parent.right
                                    anchors.rightMargin: menu.theme.spaceLg
                                    anchors.verticalCenter: parent.verticalCenter
                                    visible: !!command.model.kind
                                    width: 5
                                    height: width
                                    radius: width / 2
                                    color: command.model.kind === "special" ? menu.theme.reminderBlue : menu.theme.reminderGold
                                }
                            }
                        }
                    }
                }
                Item {
                    visible: commands.count > 0
                    width: parent.width
                    height: 13
                    Rectangle {
                        anchors.centerIn: parent
                        width: parent.width - 2 * menu.theme.spaceMd
                        height: 1
                        color: menu.theme.lightWash(.15)
                    }
                }
                Entry {
                    id: video
                    objectName: "qonicVideoExport"
                    visible: enabled
                    enabled: typeof qonicVideoExport !== "undefined" && !!qonicVideoExport
                    destination: "video"
                    text: "后台录制视频"
                    glyph: "play"
                    ink: menu.theme.accent
                }
                Entry {
                    id: extensions
                    objectName: "qonicExtensions"
                    destination: "extensions"
                    text: "扩展管理"
                    glyph: "extensions"
                    ink: menu.theme.accent
                }
                Entry {
                    id: shortcuts
                    objectName: "qonicShortcuts"
                    destination: "shortcuts"
                    text: "快捷键"
                    glyph: "keyboard"
                }
                Entry {
                    id: settings
                    objectName: "qonicSettings"
                    destination: "settings"
                    text: "设置"
                    glyph: "settings"
                }
                Entry {
                    id: about
                    objectName: "qonicAbout"
                    destination: "about"
                    text: "关于 Qonic"
                    glyph: "info"
                    Rectangle {
                        visible: typeof qonicUpdates !== "undefined" && !!qonicUpdates && qonicUpdates.view.badge
                        anchors.right: parent.right
                        anchors.rightMargin: menu.theme.spaceLg
                        anchors.verticalCenter: parent.verticalCenter
                        width: 6
                        height: width
                        radius: 3
                        color: menu.theme.accent
                    }
                }
            }
        }
    }
}
