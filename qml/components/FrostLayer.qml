import QtQuick

// Sample only the ambient sibling, never the application or this plate.
Loader {
    id: frost
    required property var paletteTheme
    required property real corner
    property bool clearOverContent: false
    property bool bar: false
    property bool sidePanel: false
    // Limit diffusion to visible white glass surfaces on supported renderers.
    readonly property bool diffuseGlass: (bar || sidePanel) && paletteTheme.interfaceStyle.active
        && paletteTheme.interfaceStyle.stageBars && paletteTheme.interfaceStyle.gpu
        && paletteTheme.effectiveMaterial === "clear" && paletteTheme.frostAvailable
    readonly property bool frosted: paletteTheme.frostActive
    // Glass controls can be used over a solid stage. Only the stage material
    // decides whether a popup may sample the scene underneath it.
    readonly property bool clearPatch: clearOverContent && paletteTheme.effectiveMaterial === "clear"
        && paletteTheme.frostAvailable && !!environment && environment.visible
    anchors.fill: parent
    z: -1
    active: visible && !!Window.window && width > 0 && height > 0 && (frosted || clearPatch || diffuseGlass)
    opacity: diffuseGlass ? paletteTheme.interfaceStyle.amount : 1
    source: active ? Qt.resolvedUrl("FrostPatch.qml") : ""
    onStatusChanged: if (status === Loader.Error) Qt.callLater(function() { paletteTheme.frostFailed = true })
    readonly property Item environment: paletteTheme.environment
    readonly property real rounding: corner
}
