import QtQuick

Item {
    id: sky
    required property string artwork
    required property color accent
    required property bool motion
    required property real centerX
    required property real centerY
    property var visualHost: null
    property bool sceneActive: true
    clip: true
    // Pointer movement is purely presentational and never consumes a click.
    readonly property real pointerX: motion && pointer.hovered && width > 0
        ? Math.max(-1, Math.min(1, 2 * pointer.point.position.x / width - 1)) : 0
    readonly property real pointerY: motion && pointer.hovered && height > 0
        ? Math.max(-1, Math.min(1, 2 * pointer.point.position.y / height - 1)) : 0
    HoverHandler { id: pointer; enabled: sky.motion; blocking: false }

    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0; color: "#211629" }
            GradientStop { position: 1; color: "#100e19" }
        }
    }
    Image {
        anchors.centerIn: parent
        width: parent.width * 1.08
        height: parent.height * 1.08
        anchors.horizontalCenterOffset: sky.motion
            ? Math.max(-sky.width * 0.035, Math.min(sky.width * 0.035,
                (sky.width / 2 - sky.centerX) * 0.08 - sky.pointerX * sky.width * 0.015)) : 0
        anchors.verticalCenterOffset: -sky.pointerY * sky.height * 0.015
        Behavior on anchors.horizontalCenterOffset { NumberAnimation { duration: sky.motion ? 180 : 0; easing.type: Easing.OutCubic } }
        Behavior on anchors.verticalCenterOffset { NumberAnimation { duration: sky.motion ? 180 : 0; easing.type: Easing.OutCubic } }
        fillMode: Image.PreserveAspectCrop
        source: sky.artwork
        sourceSize.width: 960
        asynchronous: true
        opacity: status === Image.Ready ? 0.29 : 0
        Behavior on opacity { NumberAnimation { duration: sky.motion ? 450 : 0 } }
    }
    // Static low-resolution falloff. Moving the texture does not repaint it.
    Canvas {
        width: 384
        height: width
        x: sky.centerX - width / 2
        y: sky.centerY - height / 2
        scale: Math.max(sky.width, sky.height * 1.55) / width
        property color tint: sky.accent
        onTintChanged: requestPaint()
        onPaint: {
            const c = getContext("2d")
            const g = c.createRadialGradient(192,192,0,192,192,192)
            g.addColorStop(0, Qt.rgba(tint.r, tint.g, tint.b, 0.42))
            g.addColorStop(0.45, "#392e1539")
            g.addColorStop(1, "#00130d1c")
            c.clearRect(0,0,384,384)
            c.fillStyle = g
            c.fillRect(0,0,384,384)
        }
    }
    // One background owner. In the real Shell this is the full window,
    // including the area behind the header and persistent transport.
    Loader {
        anchors.fill: parent
        active: sky.visualHost !== null && sky.sceneActive
        sourceComponent: OsuSideFlashes {
            host: sky.visualHost
            enabledScene: sky.sceneActive && sky.motion
        }
    }
}
