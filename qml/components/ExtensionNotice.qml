pragma ComponentBehavior: Bound
import QtQuick

// One short-lived, revocable contribution. Existing transient errors take priority.
Loader {
    id: noticeSlot
    required property var host
    required property var shell
    required property var interfaceStyle
    required property bool permitted
    required property bool fits
    required property bool reduced
    active: !!host && !!host.notice.token

    sourceComponent: Item {
        id: toast
        objectName: "extensionNotice"
        readonly property var optics: noticeSlot.interfaceStyle
        readonly property bool permitted: noticeSlot.permitted
        readonly property bool fits: noticeSlot.fits
        readonly property bool reduced: noticeSlot.reduced
        readonly property var entry: noticeSlot.host.notice
        readonly property string token: entry.token || ""
        readonly property color tone: entry.special ? "#7af5d4" : entry.accent==="violet" ? "#c8afff"
                                        : entry.accent==="gold" ? "#ffcd84" : entry.accent==="green" ? "#7eefd4" : "#9ed9ff"
        readonly property var lines: (entry.detail || "").split("  ·  ")
        property bool shown: false
        property string awaiting: ""
        property string witnessed: ""
        property string current: ""
        property int arrivals: 0
        readonly property bool compact: width < 290
        readonly property real inset: compact ? 61 : 77
        implicitWidth: 325
        implicitHeight: lines.length>1 ? (reason.lineCount>1 ? 108 : 90) : 74
        visible: permitted && fits && opacity>.01
        opacity: shown ? 1 : 0
        transform: Translate { x: toast.reduced ? 0 : 14*(1-toast.opacity) }
        Behavior on opacity { enabled: !toast.reduced; NumberAnimation { duration: 210; easing.type: Easing.OutCubic } }
        function dismiss(verb) {
            if (!current || current!==token) return
            lifetime.stop()
            witness.stop()
            arrival.stop()
            awaiting=""
            shown=false
            if (verb==="open" || reduced || !permitted) noticeSlot.host.respondNotice(current,verb)
            else hide.restart()
        }
        function arm() {
            hide.stop()
            if (!token || current===token) return
            current=token
            awaiting=""
            if (!permitted) { dismiss("dismiss"); return }
            ++arrivals
            shown=true
            badge.requestPaint()
            if (!reduced) arrival.restart()
            lifetime.restart()
            witness.restart()
        }
        onTokenChanged: Qt.callLater(arm)
        onReducedChanged: if (reduced) { arrival.stop(); badge.scale=1 }
        Component.onCompleted: arm()
        onPermittedChanged: if (!permitted && current) dismiss("dismiss")
        // A resize can temporarily remove the slot during layout. The original
        // deadline still applies, and a hidden frame never earns a receipt.
        onFitsChanged: {
            if (!fits) awaiting=""
            else if (shown && current===token && current!==witnessed) witness.restart()
        }
        Timer {
            id: lifetime
            interval: toast.entry.special ? 5200 : 3800
            onTriggered: toast.dismiss("dismiss")
        }
        Timer {
            id: hide
            interval: 217
            onTriggered: if (toast.current===toast.token) noticeSlot.host.respondNotice(toast.current,"dismiss")
        }
        Timer {
            id: witness
            interval: toast.reduced ? 1 : 230
            onTriggered: if (toast.shown && toast.visible && toast.current===toast.token) {
                toast.awaiting=toast.current
                noticeSlot.shell.update()
            }
        }
        Connections {
            target: toast.awaiting ? noticeSlot.shell : null
            function onFrameSwapped() {
                const key=toast.awaiting
                toast.awaiting=""
                if (key && key===toast.token && toast.visible && toast.shown) {
                    toast.witnessed=key
                    noticeSlot.host.respondNotice(key,"displayed")
                }
            }
        }
        Rectangle {
            anchors.fill: parent
            radius: 16
            border.color: toast.optics.fade(Qt.rgba(toast.tone.r,toast.tone.g,toast.tone.b,hit.containsMouse ? .60 : .27))
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop {position: 0; color: toast.optics.fade("#fb14263b")}
                GradientStop {position: 1; color: toast.optics.fade("#f8091424")}
            }
            SoftGlassSurface {
                style: toast.optics
                layerSpec: style.overlay
                corner: parent.radius
            }
            Canvas {
                id: badge
                x: toast.compact ? 2 : 5
                width: toast.compact ? 56 : 66; height: width
                anchors.verticalCenter: parent.verticalCenter
                onWidthChanged: if (available) requestPaint()
                onPaint: {
                    const c=getContext("2d"), v=toast.tone, tau=Math.PI*2
                    c.reset()
                    c.translate(width*.5,height*.5)
                    c.scale(width/66,height/66)
                    const bloom=c.createRadialGradient(0,0,1,0,0,33)
                    bloom.addColorStop(0,Qt.rgba(v.r,v.g,v.b,.32))
                    bloom.addColorStop(.6,Qt.rgba(v.r,v.g,v.b,.09))
                    bloom.addColorStop(1,"transparent")
                    c.fillStyle=bloom; c.fillRect(-33,-33,66,66)
                    c.strokeStyle=Qt.rgba(v.r,v.g,v.b,.5); c.lineWidth=.9
                    c.beginPath(); c.arc(0,0,20,0,tau); c.stroke()
                    for (let i=0;i<32;i++) {
                        const x=Math.cos(tau*i/32), y=Math.sin(tau*i/32), r=i%4 ? 24 : 26
                        c.beginPath(); c.moveTo(22*x,22*y); c.lineTo(r*x,r*y); c.stroke()
                    }
                    c.strokeStyle=v; c.lineWidth=1.25; c.fillStyle=Qt.rgba(v.r,v.g,v.b,.16)
                    c.beginPath(); c.moveTo(0,-15)
                    for (let i=0;i<4;i++) {
                        c.bezierCurveTo(2,-5,5,-2,15,0)
                        c.rotate(tau/4)
                    }
                    c.closePath(); c.stroke(); c.fill()
                    c.fillStyle="#f8ffff"
                    c.beginPath(); c.arc(0,0,2,0,tau); c.fill()
                }
                SequentialAnimation {
                    id: arrival
                    NumberAnimation { target: badge; property: "scale"; from: .8; to: 1.05; duration: 430; easing.type: Easing.OutCubic }
                    NumberAnimation { target: badge; property: "scale"; to: 1; duration: 490; easing.type: Easing.InOutSine }
                }
            }
        }
        Column {
            x: toast.inset
            anchors.verticalCenter: parent.verticalCenter
            spacing: 3
            Text {
                color: toast.tone; font.pixelSize: 12
                textFormat: Text.PlainText
                text: toast.entry.title || ""
                width: toast.width-toast.inset-34; elide: Text.ElideRight
            }
            Text {
                color: "#f2f7ff"; font.pixelSize: 16; font.weight: Font.DemiBold
                textFormat: Text.PlainText
                text: toast.lines[0]
                width: toast.width-toast.inset-24; elide: Text.ElideRight
            }
            Text {
                id: reason
                objectName: "extensionNoticeReason"
                color: "#b9cbe0"; font.pixelSize: 12
                visible: toast.lines.length>1
                textFormat: Text.PlainText
                text: toast.lines.slice(1).join(" · ")
                maximumLineCount: 2
                wrapMode: Text.Wrap
                width: toast.width-toast.inset-13; elide: Text.ElideRight
            }
        }
        MouseArea {
            id: hit
            objectName: "extensionNoticeOpen"
            anchors.fill: parent
            cursorShape: Qt.PointingHandCursor
            enabled: toast.shown && toast.current===toast.token
            property string pressedToken: ""
            hoverEnabled: true
            Accessible.role: Accessible.Button
            Accessible.name: (toast.entry.title || "")+"，"+(toast.entry.detail || "")
            Accessible.onPressAction: if (enabled) toast.dismiss("open")
            onPressed: pressedToken=toast.current
            onCanceled: pressedToken=""
            onClicked: if (pressedToken===toast.token) toast.dismiss("open")
        }
        Text {
            anchors.right: parent.right; y: 5
            width: 32; height: 30
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            text: "×"; color: closeHit.containsMouse ? "white" : "#9db1c6"; font.pixelSize: 17
            MouseArea {
                id: closeHit
                objectName: "extensionNoticeDismiss"
                property string pressedToken: ""
                enabled: toast.shown && toast.current===toast.token
                anchors.fill: parent
                cursorShape: Qt.PointingHandCursor
                hoverEnabled: true
                Accessible.role: Accessible.Button
                Accessible.name: "关闭提示"
                Accessible.onPressAction: if (enabled) toast.dismiss("dismiss")
                onPressed: pressedToken=toast.current
                onCanceled: pressedToken=""
                onClicked: if (pressedToken===toast.token) toast.dismiss("dismiss")
            }
        }
    }
}
