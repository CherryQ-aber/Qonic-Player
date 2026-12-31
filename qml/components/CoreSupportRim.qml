import QtQuick

// A stationary support beneath the moving disc. This is not another Core:
// no input, artwork, rotation, playback ownership or beat-event generator.
Item {
    id: rim
    objectName: "coreSupportRim"
    required property real outerRadius
    required property real discRadius
    required property color accentColor
    property real phaseAccent: 0
    property bool reducedMotion: false
    property real contextFactor: 1
    readonly property real exposedWidth: Math.max(0, outerRadius - discRadius)
    readonly property real compression: Math.max(0, Math.min(1,
        (outerRadius / 1.032 - discRadius) / Math.max(1, outerRadius / 1.032 * 0.038)))
    readonly property real illumination: reducedMotion ? 0
        : Math.max(phaseAccent, 0.58 * compression)
    readonly property real softWidth: Math.max(1.2, outerRadius * 0.021)

    // Fixed lower plate: the existing disc covers more or less of it as
    // the frozen scale curve moves. No translation or second spring.
    Rectangle {
        anchors.fill: parent
        radius: width / 2
        color: "#10151b"
        border.width: Math.max(1, rim.outerRadius * 0.012)
        border.color: Qt.rgba(rim.accentColor.r, rim.accentColor.g,
                              rim.accentColor.b, 0.36 * rim.contextFactor)
    }
    // Broad, softly colored exposed band; solid underlying material remains
    // visible at rest, so the rim never looks like an isolated flashing line.
    Rectangle {
        anchors.fill: parent
        anchors.margins: rim.softWidth * 0.40
        radius: width / 2
        color: Qt.tint("#141b24", Qt.rgba(rim.accentColor.r, rim.accentColor.g,
                      rim.accentColor.b, 0.22 + 0.55 * rim.illumination))
        opacity: 0.72 + 0.28 * rim.contextFactor
    }
    Rectangle {
        anchors.fill: parent
        anchors.margins: rim.softWidth * 0.22
        radius: width / 2
        color: "transparent"
        border.width: rim.softWidth
        border.color: rim.accentColor
        opacity: rim.contextFactor * (0.12 + 0.45 * rim.illumination)
    }
    Rectangle {
        anchors.fill: parent
        anchors.margins: rim.softWidth * 0.48
        radius: width / 2
        color: "transparent"
        border.width: Math.max(0.8, rim.softWidth * 0.40)
        border.color: Qt.tint(rim.accentColor, Qt.rgba(1, 1, 1, 0.58))
        opacity: rim.contextFactor * (0.30 + 0.65 * rim.illumination)
    }
}
