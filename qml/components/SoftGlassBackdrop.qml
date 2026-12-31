import QtQuick

// One cover-derived field behind flat workspaces and the floating player.
// The immersive stage supplies its own environment. No extra artwork decode.
Item {
    id: field
    required property var style
    required property var paletteSource
    // The view model clears corners while the next artwork is still pending.
    // Keep the displayed field until resolution, including a genuine miss.
    property var corners: []
    readonly property bool sampled: corners.length === 4
    function refresh() { corners = paletteSource ? paletteSource.artworkCorners || [] : [] }
    Component.onCompleted: refresh()
    Connections {
        target: field.paletteSource
        ignoreUnknownSignals: true
        function onCurrentArtworkChanged() { field.refresh() }
        function onArtworkCornersChanged() {
            if (field.paletteSource.artworkCorners.length === 4) field.refresh()
        }
    }
    property color nw: sampled ? style.grade(corners[0]) : style.defaultNw
    property color ne: sampled ? style.grade(corners[1]) : style.defaultNe
    property color sw: sampled ? style.grade(corners[2]) : style.defaultSw
    property color se: sampled ? style.grade(corners[3]) : style.defaultSe
    property color glow: sampled ? style.grade(paletteSource.currentArtworkAccentColor) : style.defaultGlow
    component SwatchFade: ColorAnimation { duration: field.style.paletteMs }
    Behavior on nw { SwatchFade {} }
    Behavior on ne { SwatchFade {} }
    Behavior on sw { SwatchFade {} }
    Behavior on se { SwatchFade {} }
    Behavior on glow { SwatchFade {} }

    Loader {
        anchors.fill: parent
        sourceComponent: field.style.gpu ? ambient : wash
    }
    Component {
        id: ambient
        ShaderEffect {
            objectName: "libraryAmbientShader"
            fragmentShader: Qt.resolvedUrl("../shaders/library_ambient.frag.qsb")
            property color northWest: field.nw
            property color northEast: field.ne
            property color southWest: field.sw
            property color southEast: field.se
            property color accent: field.glow
            property real softness: field.style.softness
            onStatusChanged: if (status === ShaderEffect.Error) field.style.failed = true
        }
    }
    Component {
        id: wash
        Rectangle {
            objectName: "libraryAmbientWash"
            gradient: Gradient {
                GradientStop { position: 0; color: field.nw }
                GradientStop { position: .6; color: field.sw }
                GradientStop { position: 1; color: field.se }
            }
            Rectangle {
                anchors.fill: parent
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: "transparent" }
                    GradientStop { position: .58; color: Qt.alpha(field.glow, .32) }
                    GradientStop { position: 1; color: Qt.alpha(field.ne, .86) }
                }
            }
        }
    }
}
