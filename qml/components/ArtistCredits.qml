import QtQuick

// Links use credit positions from the provider. Never infer an ID from a display name.
Text {
    id: credits
    required property var theme
    property string names: ""
    property var links: []
    property string album: ""
    property bool albumLink: false
    property string suffix: ""
    property bool accented: false
    property color baseColor: accented ? Qt.alpha(theme.accent, 0.82) : theme.secondaryText
    property bool interactive: true
    readonly property string artists: interactive && links.length ? links.join(" / ") : names
    readonly property string divider: artists && album ? " · " : ""
    readonly property bool linked: interactive && (links.length > 0 || (albumLink && !!album))
    readonly property string highlighted: hit.item ? hit.item.hoveredLink : ""
    readonly property bool needsPicker: !!hit.item && hit.item.crowded
    readonly property bool picking: picker.active
    signal chosen(int credit)
    signal albumChosen()

    function escaped(value) {
        return String(value).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    }
    // Match by position, including duplicate names and names containing '/'.
    function label(value, key, targets) {
        const name = escaped(value)
        if (targets) return '<a href="' + key + '">' + name + '</a>'
        return highlighted === key ? '<font color="' + theme.accent + '">' + name + '</font>' : name
    }
    function linkText(targets) {
        const people = links.length
            ? links.map((name, i) => label(name, String(i), targets)).join(" / ")
            : escaped(names)
        const title = albumLink && album ? label(album, "album", targets) : escaped(album)
        return people + divider + title + escaped(suffix)
    }
    color: baseColor
    textFormat: highlighted ? Text.StyledText : Text.PlainText
    text: highlighted ? linkText(false) : artists + divider + album + suffix
    maximumLineCount: 1
    elide: Text.ElideRight
    verticalAlignment: Text.AlignVCenter
    font.pixelSize: theme.typeMetadata
    // StyledText always underlines anchors. Use its native hit testing for wrapped
    // and elided credits. Only the hovered name changes colour.
    Loader {
        id: hit
        anchors.fill: parent
        active: credits.visible && credits.linked
        sourceComponent: Text {
            id: targets
            opacity: 0
            Accessible.ignored: true
            textFormat: Text.StyledText
            text: credits.linkText(true)
            font: credits.font
            wrapMode: credits.wrapMode
            horizontalAlignment: credits.horizontalAlignment
            verticalAlignment: credits.verticalAlignment
            maximumLineCount: credits.maximumLineCount
            elide: credits.elide
            // An elided album in a compact row must not intercept a short artist list.
            readonly property bool crowded: credits.links.length > 1 && truncated
                    && (!credits.album || people.advanceWidth > width)
            TextMetrics {
                id: people
                font: credits.font
                text: credits.album && targets.truncated ? credits.artists : ""
            }
            HoverHandler { cursorShape: targets.crowded || targets.hoveredLink ? Qt.PointingHandCursor : Qt.ArrowCursor }
            MouseArea {
                anchors.fill: parent
                enabled: targets.crowded
                onClicked: picker.active = true
            }
            onLinkActivated: link => {
                if (link === "album") credits.albumChosen()
                else credits.chosen(Number(link))
            }
        }
    }
    Loader {
        id: picker
        active: false
        onLoaded: item.popupAtAnchor(credits)
        sourceComponent: QonicMenu {
            id: menu
            objectName: "artistPicker"
            theme: credits.theme
            alignToLeftEdge: true
            maxContentHeight: 7 * 36
            onClosed: picker.active = false
            Connections {
                target: credits
                function onLinksChanged() { menu.close() }
                function onVisibleChanged() { if (!credits.visible) menu.close() }
                function onNeedsPickerChanged() { if (!credits.needsPicker) menu.close() }
            }
            Repeater {
                model: credits.links
                delegate: QonicMenuItem {
                    required property int index
                    required property string modelData
                    objectName: "artistPick-" + index
                    theme: credits.theme
                    text: modelData
                    textColor: highlighted ? theme.accent : theme.primaryText
                    onTriggered: credits.chosen(index)
                }
            }
        }
    }
}
