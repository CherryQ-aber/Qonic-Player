import QtQuick

// Shared material, rim and incident light for panels, menus and notifications.
Rectangle {
    id: panel
    required property var paletteTheme
    property bool overContent: false
    property bool reading: false
    readonly property real blend: paletteTheme.glassMix
    // Off stage there is no ambient texture to blur. Use a diffuse wash there
    // without capturing the app, controls or the hidden artwork.
    readonly property bool onStage: !!paletteTheme.environment && paletteTheme.environment.visible
    readonly property bool sidePanel: onStage && !overContent
    readonly property bool diffuse: !onStage && paletteTheme.effectiveMaterial === "frosted"
    readonly property color light: paletteTheme.glassLight
    readonly property color tint: paletteTheme.echoInk ? "#ed142221"
        : paletteTheme.raveOnStage ? "#c30b1026"
        : diffuse ? Qt.rgba(.103, .147, .197, .93)
        : Qt.rgba(.038, .066, .108, reading ? .21 : .35)
    radius: paletteTheme.largeSurfaceRadius + 7 * blend
    readonly property var materials: paletteTheme.interfaceStyle
    // Hidden tooltip backgrounds in delegates must stay out of the transition.
    readonly property real styleMix: visible && !!Window.window ? materials.amount : 0
    readonly property color base: paletteTheme.mixedColor(paletteTheme.panel, tint, blend)
    color: styleMix > 0 ? Qt.alpha(base, base.a * (1 - styleMix)) : base
    border.color: Qt.rgba(1, 1, 1, (.09 + .045 * blend) * (1 - styleMix))

    Loader {
        anchors.fill: parent
        active: panel.styleMix > 0
        enabled: false
        sourceComponent: SoftGlassSurface {
            style: panel.materials
            layerSpec: panel.sidePanel ? (panel.reading ? style.reader : style.drawer)
                       : panel.paletteTheme.lightPanel ? style.lightOverlay : style.overlay
            corner: panel.radius
        }
    }

    // Over a list, show the environment through the glass, not the text of
    // the previous layer. A flat workspace uses its own neutral backdrop.
    FrostLayer {
        id: backing
        paletteTheme: panel.paletteTheme
        corner: parent.radius
        clearOverContent: panel.overContent
        sidePanel: panel.sidePanel
    }
    Rectangle {
        z: -1
        anchors.fill: parent
        radius: panel.radius
        objectName: "panelBackdrop"
        visible: panel.blend > 0 && !panel.paletteTheme.frostActive
                 && (!panel.onStage || (panel.overContent && !backing.item))
        // A flat page has no stage texture. Reuse its actual base so album
        // labels and controls do not leak into a menu or search result.
        color: panel.paletteTheme.background
        opacity: (panel.onStage ? .88 : 1) * panel.blend * (1 - panel.styleMix)
    }
    Rectangle {
        z: -1
        opacity: (1 - panel.blend) * (1 - panel.styleMix)
        anchors.fill: parent
        anchors.topMargin: 8
        anchors.bottomMargin: -5 - 5 * panel.blend
        anchors.leftMargin: 3
        anchors.rightMargin: 3
        radius: panel.radius
        color: "#3903060b"
    }
    Rectangle {
        anchors.fill: parent
        anchors.margins: 1
        radius: panel.radius - 1
        opacity: 1 - panel.styleMix
        gradient: Gradient {
            GradientStop { position: 0; color: panel.paletteTheme.mixedColor("#0effffff", panel.paletteTheme.lightWash(.105), panel.blend) }
            GradientStop { position: 0.42; color: "transparent" }
        }
    }
}
