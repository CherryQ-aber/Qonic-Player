import QtQuick

// Optional GPU overlay, not a new Core or timing authority.
Item {
    id: material
    property int materialMode: 0
    property color primaryColor: "white"
    property color secondaryColor: Qt.hsva(primaryColor.hsvHue < 0 ? 0.62
        : (primaryColor.hsvHue + 0.17) % 1,
        Math.max(0.25, primaryColor.hsvSaturation * 0.86),
        Math.max(0.55, primaryColor.hsvValue), 1)
    property real innerFraction: 0.50
    property real rimFraction: 0.82
    property real impact: 0
    // Compression-only halo; other material modes ignore this input.
    property real contactGlow: 0
    property real flowTime: 0
    property real strength: 1
    readonly property bool gpuAllowed: typeof qonicShaderAssetsReady !== "undefined" && qonicShaderAssetsReady
        && (GraphicsInfo.api === GraphicsInfo.Direct3D11
            || GraphicsInfo.api === GraphicsInfo.Direct3D12
            || GraphicsInfo.api === GraphicsInfo.OpenGL
            || GraphicsInfo.api === GraphicsInfo.Vulkan
            || GraphicsInfo.api === GraphicsInfo.Metal)
    readonly property bool gpuActive: effectLoader.item !== null
        && effectLoader.item.status !== ShaderEffect.Error
    Loader {
        id: effectLoader
        anchors.fill: parent
        active: material.gpuAllowed && material.visible && material.width > 0
        sourceComponent: Component {
            ShaderEffect {
                objectName: "qonicMaterialShader"
                fragmentShader: Qt.resolvedUrl("../shaders/core_material.frag.qsb")
                property real mode: material.materialMode
                property color primary: material.primaryColor
                property color secondary: material.secondaryColor
                property real innerFraction: material.innerFraction
                property real rimFraction: material.rimFraction
                property real impact: material.impact
                property real contactGlow: material.contactGlow
                property real flowTime: material.flowTime
                property real strength: material.strength
                visible: status !== ShaderEffect.Error
            }
        }
    }
}
