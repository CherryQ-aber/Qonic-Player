import QtQuick

// Material only. Siblings keep their original geometry, hit testing, clipping
// and focus. In particular, no row delegate instantiates this component.
Loader {
    id: surface
    required property var style
    required property var layerSpec
    property real corner: layerSpec.radius
    readonly property real spread: layerSpec.spread
    readonly property color fill: layerSpec.fill
    readonly property vector4d optics: layerSpec.optics
    property real shadowOpacity: layerSpec.cast ?? 0
    readonly property color shade: layerSpec.shade ?? style.shade
    readonly property real lowerFadeStart: layerSpec.fadeStart ?? style.defaultFadeStart
    anchors.fill: parent
    anchors.topMargin: layerSpec.topInset ?? 0
    enabled: false
    opacity: active ? style.amount : 0
    active: visible && !!Window.window && width > 0 && height > 0 && style.active
    sourceComponent: !active ? null : style.gpu ? glass : wash

    Component {
        id: glass
        Item {
            ShaderEffect {
                objectName: "librarySurfaceShader"
                anchors.fill: parent
                anchors.margins: -surface.spread
                fragmentShader: Qt.resolvedUrl("../shaders/library_surface.frag.qsb")
                property vector2d panelSize: Qt.vector2d(parent.width, parent.height)
                property real padding: surface.spread
                property real cornerRadius: surface.corner
                property real fadeStart: surface.lowerFadeStart
                property color tint: surface.fill
                property color light: surface.style.light
                property color shade: surface.shade
                property real castOpacity: surface.shadowOpacity
                property color glow: surface.layerSpec.glow ?? "transparent"
                property vector4d optics: surface.optics
                onStatusChanged: if (status === ShaderEffect.Error) surface.style.failed = true
            }
        }
    }
    Component {
        id: wash
        Item {
            objectName: "librarySurfaceWash"
            id: bandsLayer
            // More steps on the very wide dock feather. The cumulative
            // transparency of the bands equals that of the original tint.
            readonly property int bands: Math.max(2, Math.ceil(surface.optics.x / 2.4))
            readonly property color base: Qt.alpha(surface.fill, 1 - Math.pow(1 - surface.fill.a, 1 / bands))
            // The lightweight fallback draws only the lower half of the shadow.
            // Hollow rings keep the translucent interior and the top seek rail clean.
            Item {
                visible: surface.shadowOpacity > 0
                y: parent.height / 2
                x: -surface.spread
                width: parent.width + 2 * surface.spread
                height: parent.height / 2 + surface.spread
                clip: true
                Repeater {
                    model: surface.shadowOpacity > 0 ? 5 : 0
                    Rectangle {
                        required property int index
                        x: surface.spread - (index + 1)
                        y: -bandsLayer.height / 2
                        width: bandsLayer.width + 2 * (index + 1)
                        height: bandsLayer.height + 2 * (index + 1)
                        radius: surface.corner + index + 1
                        color: "transparent"
                        border.width: 2
                        border.color: Qt.alpha("#000000", surface.shadowOpacity * (1 - index / 5) * .66)
                    }
                }
            }
            Repeater {
                model: bandsLayer.bands
                Rectangle {
                    id: veil
                    required property int index
                    anchors.fill: parent
                    readonly property real inset: surface.optics.x * (index * .9 / (bandsLayer.bands - 1) - .25)
                    anchors.margins: inset
                    radius: Math.max(0, surface.corner - inset)
                    readonly property color base: bandsLayer.base
                    gradient: Gradient {
                        GradientStop { position: 0; color: Qt.tint(veil.base, Qt.alpha(surface.style.light, surface.optics.y * .9 / bandsLayer.bands)) }
                        GradientStop { position: .26; color: veil.base }
                        GradientStop { position: surface.lowerFadeStart; color: veil.base }
                        GradientStop { position: 1; color: Qt.alpha(veil.base, veil.base.a * (1 - surface.optics.w)) }
                    }
                }
            }
        }
    }
}
