import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

RowLayout {
    id: card
    required property var theme
    required property var profile
    required property string artwork
    property bool large: false
    spacing: large ? 16 : 12
    readonly property int side: large ? 76 : 52
    readonly property string works: [profile.count ? profile.count + " 首歌曲" : "",
        profile.albumCount != null ? profile.albumCount + " 张专辑" : ""].filter(Boolean).join("  ·  ")

    CoverTile {
        Layout.preferredWidth: card.side
        Layout.preferredHeight: card.side
        radius: card.side / 2
        decodeSize: card.large ? 160 : 112
        theme: card.theme
        source: card.artwork
    }
    ColumnLayout {
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        spacing: 3
        Label {
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            text: card.profile.title || ""
            textFormat: Text.PlainText
            font.pixelSize: card.large ? card.theme.typeSection : card.theme.typeBody
            font.weight: Font.DemiBold
            color: card.theme.primaryText
            elide: Text.ElideRight
        }
        Label {
            visible: !!text
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            textFormat: Text.PlainText
            text: [card.profile.aliases || "", card.large ? "" : card.works].filter(Boolean).join("   ·   ")
            color: card.theme.secondaryText
            font.pixelSize: card.theme.typeMetadata
            elide: Text.ElideRight
        }
        Label {
            visible: card.large && !!text
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            text: card.works
            color: card.theme.mutedText
            font.pixelSize: card.theme.typeMetadata
            elide: Text.ElideRight
        }
    }
    Label {
        visible: !card.large
        text: card.width >= 400 ? "歌手主页  ›" : "歌手  ›"
        color: card.theme.accent
        font.pixelSize: card.theme.typeControl
    }
}
