import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

RowLayout {
    id: identity
    required property var theme
    required property var info
    property bool detailed: false
    spacing: detailed ? 16 : 8
    readonly property string nickname: info.signed
        ? (info.nickname || "音乐源用户") : "登录账号"
    CoverTile {
        id: avatar
        objectName: identity.detailed ? "settingsAccountAvatar" : "libraryAccountAvatar"
        Layout.preferredWidth: identity.detailed ? 64 : 28
        Layout.preferredHeight: Layout.preferredWidth
        theme: identity.theme
        radius: width / 2
        source: identity.info.signed ? identity.info.avatar || "" : ""
        showPlaceholder: false
        decodeSize: 128
        Glyph {
            visible: avatar.status !== Image.Ready
            anchors.centerIn: parent
            kind: "artists"
            ink: identity.theme.accent
            implicitWidth: identity.detailed ? 30 : 17
        }
    }
    ColumnLayout {
        spacing: 3
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        Label {
            objectName: identity.detailed ? "settingsAccountName" : "libraryAccountName"
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            elide: Text.ElideRight
            textFormat: Text.PlainText
            color: identity.theme.primaryText
            font.pixelSize: identity.detailed ? 18 : identity.theme.typeControl
            font.weight: Font.DemiBold
            text: identity.detailed && !identity.info.signed ? "未登录" : identity.nickname
        }
        Label {
            objectName: identity.detailed ? "settingsAccountId" : ""
            visible: identity.detailed && !!identity.info.signed
            text: visible ? "ID  " + identity.info.uid : ""
            textFormat: Text.PlainText
            color: identity.theme.secondaryText
            font.pixelSize: identity.theme.typeControl
        }
    }
}
