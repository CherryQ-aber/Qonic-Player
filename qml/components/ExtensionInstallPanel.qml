pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: card
    objectName: "extensionPackagePanel"
    required property var manager
    required property var theme
    required property var info
    readonly property bool complete: !!info.complete
    readonly property bool updating: !!info.priorVersion
    property bool expanded: false
    implicitHeight: content.implicitHeight + theme.spaceLg * 2
    color: theme.glass ? theme.lightWash(.06) : theme.input
    border.color: theme.hairline
    radius: theme.rowRadius

    component TextLine: Label {
        Layout.fillWidth: true
        font.pixelSize: card.theme.typeControl
        color: card.theme.secondaryText
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        visible: text.length > 0
    }

    component Field: RowLayout {
        required property string caption
        required property string value
        visible: value.length > 0
        Layout.fillWidth: true
        spacing: card.theme.spaceMd
        TextLine {
            Layout.fillWidth: false
            Layout.preferredWidth: 72
            Layout.alignment: Qt.AlignTop
            text: parent.caption
        }
        TextLine { color: card.theme.primaryText; text: parent.value }
    }

    ColumnLayout {
        id: content
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.margins: card.theme.spaceLg
        spacing: card.theme.spaceMd
        RowLayout {
            Layout.fillWidth: true
            spacing: card.theme.spaceMd
            Item {
                implicitHeight: 46
                implicitWidth: 46
                Image {
                    id: logo
                    objectName: "extensionPackageIcon"
                    anchors.fill: parent
                    source: card.info.iconUrl || ""
                    sourceSize: Qt.size(92, 92)
                    fillMode: Image.PreserveAspectFit
                    cache: false
                }
                Glyph {
                    visible: logo.status !== Image.Ready
                    anchors.centerIn: parent
                    kind: "extensions"
                    ink: card.theme.accent
                }
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 3
                TextLine {
                    objectName: "extensionPackageTitle"
                    text: (card.info.name || "") + "  ·  v" + (card.info.version || "")
                    font.pixelSize: 17
                    font.weight: Font.DemiBold
                    color: card.theme.primaryText
                }
                TextLine {
                    objectName: "extensionPackageIdentity"
                    text: (card.info.identity || "") + "    ·    文件完整性已验证"
                    color: card.info.official ? card.theme.accent : card.theme.reminderGold
                    font.weight: Font.Medium
                }
            }
            TextLine {
                Layout.fillWidth: false
                Layout.preferredWidth: implicitWidth
                text: card.complete ? (card.updating ? "更新完成" : "安装完成")
                                    : card.updating ? "更新扩展" : "安装扩展"
                color: card.theme.primaryText
            }
        }
        ColumnLayout {
            visible: !card.complete
            Layout.fillWidth: true
            spacing: card.theme.spaceSm
            TextLine { text: card.info.description || "" }
            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: card.theme.hairline }
            Field { caption: "作者声明"; value: card.info.author || "" }
            Field { caption: "原版本"; value: card.info.priorVersion || "" }
            Field {
                caption: "兼容性"
                value: card.info.problem || "适用于当前播放器"
            }
            Field { caption: "所需权限"; value: card.info.permissions || "" }
            Field { caption: "新增权限"; value: card.info.added || "" }
            Field { caption: "必要依赖"; value: card.info.required || "" }
            Field { caption: "可选联动"; value: card.info.optional || "" }
            AppButton {
                objectName: "extensionPackageDetails"
                text: card.expanded ? "收起详情" : "技术详情"
                implicitWidth: 106
                glyph: "down"
                quiet: true
                theme: card.theme
                onClicked: card.expanded = !card.expanded
            }
            TextEdit {
                objectName: "extensionPackageDigests"
                visible: card.expanded
                Layout.fillWidth: true
                readOnly: true
                selectByMouse: true
                textFormat: TextEdit.PlainText
                wrapMode: TextEdit.Wrap
                color: card.theme.secondaryText
                selectionColor: card.theme.accentFill
                selectedTextColor: card.theme.accentInk
                font.pixelSize: card.theme.typeMetadata
                text: "扩展 ID    " + card.info.id + "\n宿主 ≥ " + card.info.minHost + "    ·    SDK ≥ "
                      + card.info.sdk + "    ·    API " + card.info.api + "    ·    .qonicext v1"
                      + "\n签名    " + card.info.signature
                      + (card.info.publisher ? "\n公钥 SHA-256    " + card.info.publisher : "")
                      + "\n清单 SHA-256    " + card.info.digest + "\n文件 SHA-256    " + card.info.archive
            }
            Rectangle {
                Layout.fillWidth: true
                visible: !!card.info.risk || !!card.info.problem
                radius: card.theme.rowRadius
                color: card.theme.glass ? card.theme.lightWash(.06) : card.theme.selected
                implicitHeight: message.implicitHeight + 22
                TextLine {
                    id: message
                    objectName: "extensionPackageRisk"
                    anchors.fill: parent
                    anchors.margins: 11
                    text: card.info.problem || card.info.risk || ""
                    color: card.info.problem ? card.theme.error : card.theme.primaryText
                    lineHeight: 1.23
                }
            }
            PreferenceSwitch {
                id: consent
                objectName: "extensionPackageConsent"
                theme: card.theme
                visible: !!card.info.confirm && !card.info.problem
                enabled: !card.manager.busy
                text: card.info.official ? (card.updating ? "我确认更新后的权限" : "我了解风险并确认所需权限")
                                         : "我了解风险并信任此扩展"
            }
        }
        TextLine {
            objectName: "extensionPackageResult"
            text: !card.complete ? "" : card.info.restart ? "新版本已安装。请重启播放器，再到扩展管理中手动启用。"
                  : !card.info.canEnable ? "已安装。请用普通模式启动播放器，再手动启用。"
                  : "已安装，当前未启用。也可以稍后在扩展管理中打开开关。"
            color: card.theme.primaryText
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: card.theme.spaceSm
            TextLine {
                text: card.manager.operation === "installPackage" ? "正在安装…"
                    : card.complete || card.info.problem ? "" : "安装后不会自动启用"
            }
            Item { Layout.fillWidth: true; visible: card.complete || !!card.info.problem }
            AppButton {
                objectName: "extensionPackageCancel"
                theme: card.theme
                enabled: !card.manager.busy
                text: card.complete ? (card.info.canEnable ? "稍后启用" : "完成") : "取消"
                quiet: true
                implicitWidth: 96
                onClicked: card.manager.dismissPackage(false)
            }
            AppButton {
                objectName: "extensionPackageConfirm"
                theme: card.theme
                visible: !card.info.problem && (!card.complete || !!card.info.canEnable)
                enabled: !card.manager.busy && (card.complete || !card.info.confirm || consent.checked)
                text: card.complete ? "立即启用" : card.updating ? "确认更新" : "确认安装"
                selected: true
                implicitWidth: 110
                onClicked: {
                    if (card.complete) card.manager.dismissPackage(true)
                    else card.manager.confirmPackage(consent.checked)
                }
            }
        }
    }
}
