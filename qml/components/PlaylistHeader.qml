import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Providers supply the actions below the title. Only the title shares space with the source switch.
Item {
    id: header
    required property var theme
    required property real sourceWidth
    required property var coverPaths
    required property string title
    required property string countText
    property string detailsText: ""
    property string backLabel: ""
    property bool selectionActive: false
    property alias backButton: back
    property alias coverTile: cover
    property alias titleLabel: heading
    property alias countLabel: count
    default property alias actionRows: details.data
    signal returnRequested()

    implicitHeight: layout.implicitHeight
    RowLayout {
        id: layout
        anchors.fill: parent
        spacing: header.theme.spaceSm
        AppButton {
            id: back
            visible: header.backLabel.length > 0
            theme: header.theme
            glyph: "back"
            iconOnly: true
            quiet: true
            Layout.alignment: Qt.AlignTop
            implicitWidth: 36
            Accessible.name: header.backLabel
            onClicked: header.returnRequested()
            QonicTip { theme: header.theme; message: parent.Accessible.name }
        }
        PlaylistCover {
            id: cover
            Layout.preferredWidth: 72
            Layout.rightMargin: header.theme.spaceXs
            Layout.preferredHeight: 72
            decodeSize: 160
            theme: header.theme
            paths: header.coverPaths
            color: header.theme.artwork
            radius: 10
        }
        ColumnLayout {
            id: details
            Layout.fillWidth: true
            spacing: header.theme.spaceSm
            RowLayout {
                Layout.fillWidth: true
                Layout.preferredHeight: header.theme.controlHeight
                Layout.rightMargin: header.sourceWidth
                spacing: header.theme.spaceSm
                Label {
                    id: heading
                    Layout.minimumWidth: 0
                    // Reserve the final fractional glyph at non-integer display scales.
                    Layout.maximumWidth: Math.ceil(implicitWidth) + 1
                    Layout.fillWidth: true
                    text: header.title
                    textFormat: Text.PlainText
                    color: header.theme.primaryText
                    font.pixelSize: header.theme.typeSection
                    font.weight: Font.DemiBold
                    elide: width < implicitWidth ? Text.ElideRight : Text.ElideNone
                    HoverHandler { id: titleHover }
                    QonicTip {
                        theme: header.theme
                        message: [heading.truncated ? heading.text : "", header.detailsText].filter(Boolean).join("\n")
                        requested: titleHover.hovered
                    }
                }
                Label {
                    id: count
                    text: header.countText
                    font.pixelSize: header.theme.typeMetadata
                    color: header.selectionActive ? header.theme.accent : header.theme.secondaryText
                }
                Item { Layout.fillWidth: true }
            }
        }
    }
}
