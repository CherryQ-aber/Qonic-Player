import QtQuick
import QtQuick.Effects

Item {
    id: patch
    readonly property bool diffuseGlass: parent.diffuseGlass
    readonly property bool frosted: parent.frosted || diffuseGlass
    objectName: diffuseGlass ? (parent.sidePanel ? "softPanelPatch" : "softBarPatch")
                : frosted ? "ambientFrostPatch" : "ambientClearPatch"
    readonly property Item field: parent.environment
    // mapToItem alone does not track an ancestor's animated translation.
    function origin(item) {
        let dx = 0, dy = 0
        for (let node = item; node; node = node.parent) {
            dx += node.x
            dy += node.y
        }
        return Qt.point(dx, dy)
    }
    readonly property point offset: origin(patch)
    ShaderEffectSource {
        id: sample
        sourceItem: patch.field
        sourceRect: Qt.rect(patch.offset.x, patch.offset.y, patch.width, patch.height)
        // Clear overlays keep the detail of the same local background, with
        // no blur, display capture or recursive sampling of other controls.
        textureSize: patch.frosted
            ? Qt.size(Math.ceil(patch.width / 4), Math.ceil(patch.height / 4))
            : Qt.size(Math.ceil(patch.width), Math.ceil(patch.height))
        visible: false
        live: patch.visible
        recursive: false
        smooth: true
    }
    Rectangle {
        id: contour
        anchors.fill: parent
        radius: patch.parent.rounding
        layer.enabled: true
        visible: false
    }
    MultiEffect {
        anchors.fill: parent
        source: sample
        autoPaddingEnabled: false
        blurEnabled: patch.frosted
        blurMax: 32
        blur: patch.diffuseGlass ? (patch.parent.sidePanel ? .62 : .35) : .82
        saturation: patch.diffuseGlass ? -.12 : patch.frosted ? -.15 : 0
        brightness: patch.frosted && !patch.diffuseGlass ? .08 - .19*(patch.field.illumination || 0) : 0
        maskEnabled: true
        maskSource: contour
    }
    Rectangle {
        anchors.fill: parent
        radius: patch.parent.rounding
        color: "transparent"
        visible: patch.frosted
        border.color: patch.field.edgeTint || "white"
        opacity: (.12 + .09*(patch.field.illumination || 0)) * (1 - patch.parent.paletteTheme.interfaceStyle.amount)
    }
}
