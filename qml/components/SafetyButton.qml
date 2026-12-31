import QtQuick

AppButton {
    required property var library
    readonly property string status: visible && library && library.safetyStatus || "inactive"
    readonly property string description: status === "inactive"
        ? (text === "安全检查" ? "常规模式下可手动查重" : "启用歌曲身份检查")
        : status === "alert" ? "有待确认的异常"
        : status === "kept" ? "已保留异常占位" : "未发现异常"
    text: "安全检查"
    glyph: status === "alert" || status === "kept" ? "shieldAlert" : "shield"
    glyphColor: status === "inactive" ? foreground : status === "alert" ? "#ff6974" : status === "kept" ? "#ffad54" : "#51dba2"
    Accessible.name: text + "，" + description
    QonicTip { message: parent.description; theme: parent.theme }
}
