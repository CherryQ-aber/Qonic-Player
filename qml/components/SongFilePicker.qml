import QtQuick
import QtQuick.Dialogs

FileDialog {
    id: picker
    required property var library
    property string key
    property string kind
    title: kind === "lyrics" ? "选择歌词文件" : "选择封面图片"
    nameFilters: kind === "lyrics" ? ["歌词文件 (*.lrc *.txt *.lyrics *.json)"]
                                    : ["封面图片 (*.png *.jpg *.jpeg *.webp)"]
    function choose(song, type) {
        key = song
        kind = type
        open()
    }
    onAccepted: library.setSongFile(key, kind, selectedFile)
}
