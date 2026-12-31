import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: picker
    required property var theme
    required property var targets
    property bool canCreate: true
    signal selected(string key)
    signal startCreate()
    signal coverWindow(var keys)
    spacing: theme.spaceMd

    function reset() {
        search.clear()
        filter(true)
    }

    function focusSearch() {
        search.forceActiveFocus()
    }

    // A cover or membership update should never destroy the focused row.
    // Rebuild the list only if the visible keys or their order changed.
    property var byKey: ({})
    function filter(resetPosition) {
        const query = search.text.trim().toLowerCase()
        const rows = Object.create(null)
        const keys = []
        for (const row of targets) {
            if (rows[row.key] || !row.name.toLowerCase().includes(query)) continue
            rows[row.key] = row
            keys.push(row.key)
        }
        byKey = rows
        const old = choices.model
        if (resetPosition || old.length !== keys.length || keys.some((key, i) => old[i] !== key)) {
            const current = old[choices.currentIndex]
            const top = choices.indexAt(1, choices.contentY + 1)
            const anchor = keys.indexOf(old[top])
            const offset = choices.contentY - choices.originY - top * choices.pitch
            choices.model = keys
            choices.currentIndex = resetPosition || !old.length ? (keys.length ? 0 : -1) : keys.indexOf(current)
            if (!resetPosition && anchor >= 0)
                choices.contentY = choices.originY + anchor * choices.pitch + offset
            else
                choices.positionViewAtBeginning()
        }
    }
    onTargetsChanged: if (choices) filter(false)
    Component.onCompleted: filter(true)

    function choose(key) {
        const row = byKey[key]
        if (enabled && row && !row.included && !row.busy)
            selected(key)
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: picker.theme.spaceSm
        LibrarySearchField {
            id: search
            objectName: "neEditSearch"
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            theme: picker.theme
            placeholderText: "搜索我的歌单"
            Accessible.name: placeholderText
            rightPadding: clearSearch.visible ? clearSearch.width + 4 : theme.spaceMd
            onTextChanged: if (choices) picker.filter(true)
            Keys.onPressed: event => {
                if (inputMethodComposing || !choices.count) return
                if (event.key === Qt.Key_Up || event.key === Qt.Key_Down) {
                    event.accepted = true
                    const step = event.key === Qt.Key_Down ? 1 : -1
                    const next = choices.selectionVisible ? choices.currentIndex + step : choices.firstVisible
                    choices.currentIndex = Math.max(0, Math.min(choices.count - 1, next))
                    choices.positionViewAtIndex(choices.currentIndex, ListView.Contain)
                } else if (event.key === Qt.Key_Enter || event.key === Qt.Key_Return) {
                    event.accepted = true
                    if (!event.isAutoRepeat && !choices.moving && choices.selectionVisible)
                        picker.choose(choices.model[choices.currentIndex])
                }
            }
            AppButton {
                id: clearSearch
                objectName: "neEditClear"
                anchors.verticalCenter: parent.verticalCenter
                anchors.right: parent.right
                anchors.rightMargin: 2
                visible: !!search.text
                theme: picker.theme
                iconOnly: true
                quiet: true
                glyph: "close"
                width: 30
                height: 30
                Accessible.name: "清空歌单搜索"
                onClicked: { search.clear(); search.forceActiveFocus() }
            }
        }
        AppButton {
            objectName: "neEditNew"
            visible: picker.canCreate
            theme: picker.theme
            text: "新建歌单"
            glyph: "plus"
            selected: true
            implicitWidth: 100
            onClicked: picker.startCreate()
        }
    }
    ListView {
        id: choices
        objectName: "neEditList"
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.minimumHeight: 0
        readonly property int pitch: 54
        // Never submit a target that was scrolled out of view.
        readonly property int firstVisible: Math.ceil((contentY - originY - 1) / pitch)
        readonly property bool selectionVisible: currentIndex >= 0 && currentIndex >= firstVisible
            && (currentIndex + 1) * pitch <= contentY - originY + height + 1
        model: []
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        keyNavigationEnabled: false
        highlightMoveDuration: 0
        ScrollBar.vertical: QonicScrollBar { theme: picker.theme }
        CoverViewport {
            view: choices
            stride: choices.pitch
            onRequested: (first, count) => picker.coverWindow(choices.model.slice(first, first + count))
        }
        Label {
            anchors.centerIn: parent
            visible: !choices.count
            color: picker.theme.secondaryText
            font.pixelSize: picker.theme.typeBody
            text: search.text.trim() ? "没有匹配的歌单" : "还没有可添加的歌单"
        }
        delegate: ItemDelegate {
            id: target
            required property string modelData
            readonly property var row: picker.byKey[modelData] || ({})
            readonly property bool present: !!row.included
            readonly property bool working: !!row.busy
            readonly property bool highlightedKey: ListView.isCurrentItem && search.activeFocus
            objectName: "neEditTarget-" + modelData
            enabled: !!row.key && !present && !working
            width: choices.width - picker.theme.scrollBarGutter
            height: choices.pitch
            padding: picker.theme.spaceSm
            focusPolicy: Qt.NoFocus
            hoverEnabled: true
            Accessible.name: nameLabel.text + " " + action.text
            Accessible.selected: highlightedKey
            onClicked: picker.choose(modelData)
            background: Rectangle {
                radius: picker.theme.rowRadius
                color: target.highlightedKey ? picker.theme.selectedRowFill(target.hovered, target.pressed, false)
                     : target.pressed ? picker.theme.pressed : target.hovered ? picker.theme.hover : "transparent"
            }
            contentItem: RowLayout {
                spacing: picker.theme.spaceMd
                CoverTile {
                    objectName: "neEditCover-" + target.modelData
                    Layout.preferredWidth: 38
                    Layout.preferredHeight: 38
                    radius: 7
                    theme: picker.theme
                    source: (target.row.cover || "").startsWith("image://qonicaccount/") ? target.row.cover : ""
                    decodeSize: 96
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    spacing: 3
                    Label {
                        id: nameLabel
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        textFormat: Text.PlainText
                        text: target.row.name || ""
                        color: picker.theme.primaryText
                        font.pixelSize: picker.theme.typeBody
                        elide: Text.ElideRight
                    }
                    Label {
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        text: [target.row.recent ? "最近使用" : "",
                               target.row.count >= 0 ? target.row.count + " 首" : ""].filter(Boolean).join(" · ")
                        visible: !!text
                        font.pixelSize: picker.theme.typeMetadata
                        color: picker.theme.mutedText
                        elide: Text.ElideRight
                    }
                }
                Glyph {
                    visible: !target.working
                    kind: target.present ? "check" : "plus"
                    ink: action.color
                    Layout.rightMargin: -picker.theme.spaceSm
                }
                Label {
                    id: action
                    Layout.rightMargin: picker.theme.spaceXs
                    text: target.working ? "处理中…" : target.present ? "已添加" : "添加"
                    color: target.working || target.present ? picker.theme.mutedText : picker.theme.accent
                    font.pixelSize: picker.theme.typeControl
                }
            }
            QonicTip {
                theme: picker.theme
                message: nameLabel.text
                requested: target.hovered && nameLabel.truncated
            }
        }
    }
}
