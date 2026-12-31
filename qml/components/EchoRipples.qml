pragma ComponentBehavior: Bound
import QtQuick

Item {
    id: field
    objectName: "echoRipples"
    required property var host
    required property var motion
    visible: motion.frontCount > 0

    // The pool is mutable. Publish only six vectors per frame; the scene graph
    // keeps the same shader and geometry throughout the complete train of waves.
    function pack(data, offset, revision) {
        return Qt.vector4d(data[offset], data[offset+1], data[offset+2], data[offset+3])
    }
    function front(index, revision) {
        return Qt.point(motion.waves.radii[index], motion.waves.weights[index])
    }
    Loader {
        anchors.fill: parent
        active: field.host.gpu
        sourceComponent: ShaderEffect {
            objectName: "echoRippleShader"
            property vector2d viewport: Qt.vector2d(width, height)
            property var foliage: field.host.art.lighting === 3 ? field.host.lotusMask : null
            property vector2d maskScale: foliage ? foliage.uvScale : Qt.vector2d(0,0)
            property vector4d radii0: field.pack(field.motion.waves.radii, 0, field.motion.revision)
            property vector4d radii1: field.pack(field.motion.waves.radii, 4, field.motion.revision)
            property vector4d radii2: field.pack(field.motion.waves.radii, 8, field.motion.revision)
            property vector4d power0: field.pack(field.motion.waves.weights, 0, field.motion.revision)
            property vector4d power1: field.pack(field.motion.waves.weights, 4, field.motion.revision)
            property vector4d power2: field.pack(field.motion.waves.weights, 8, field.motion.revision)
            property vector4d pigment: Qt.vector4d(field.host.options.echoIntensity/100,
                field.host.options.echoSoftness/100, field.host.art.lighting, field.motion.frontCount)
            property color crest: field.host.art.crest
            property color halo: field.host.art.halo
            property real beachSeconds: field.host.beachSeconds
            property real shoreLift: field.host.shoreLift
            fragmentShader: "../shaders/echo_ripples.frag.qsb"
            onStatusChanged: if (status === ShaderEffect.Error) field.host.theme.echoFailed = true
        }
    }
    // Native, unfilled circles if shader packages or GPU support are absent.
    Repeater {
        model: field.host.gpu ? 0 : field.motion.frontCount
        Rectangle {
            required property int index
            readonly property point sample: field.front(index, field.motion.revision)
            x: -radius
            y: -radius
            width: sample.x*2
            height: width
            radius: width/2
            color: "transparent"
            border.color: field.host.art.crest
            border.width: Math.max(1, field.height/620)
            opacity: sample.y*.38*field.host.options.echoIntensity/100
        }
    }
}
