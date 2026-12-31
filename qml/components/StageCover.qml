import QtQuick

Rectangle {
    id: cover
    required property var player
    required property var library
    color: "#222840"
    height: width
    Text {
        anchors.centerIn: parent
        text: "Q"
        font.pixelSize: parent.width * .48
        color: "#bbcde8"
    }
    Image {
        anchors.fill: parent
        objectName: "bannerArtwork"
        cache: !source.toString().startsWith("image://sessionart/")
        asynchronous: true
        fillMode: Image.PreserveAspectCrop
        // Resize the quad without invalidating an in-flight image request.
        sourceSize: Qt.size(192,192)
        source: cover.player.hasTrack && cover.library.coverOwner === cover.player.currentTrackId
                ? cover.library.currentArtworkUrl : ""
        visible: status === Image.Ready
    }
}
