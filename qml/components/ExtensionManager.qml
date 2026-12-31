pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs

ColumnLayout {
    id: page
    objectName: "extensionManager"
    required property var manager
    required property var theme
    signal returnToTop()
    readonly property var review: manager.packageReview || ({})
    readonly property bool reviewing: !!review.id
    readonly property var records: reviewing ? [] : manager.rows
    onReviewingChanged: returnToTop()
    property bool completed: !!review.complete
    onCompletedChanged: returnToTop()
    readonly property int installed: records.filter(item => item.installed).length
    readonly property var stateLabels: ({
        NOT_INSTALLED: "可安装", DISABLED: "已停用", READY: "等待启用",
        ACTIVE: "运行中", FAILED: "加载失败", INCOMPATIBLE: "暂不可用",
        UPDATE_PENDING: "更新待重启", RESTART_REQUIRED: "需要重启"
    })
    readonly property var progress: ({
        install: "正在安装…", uninstall: "正在卸载…", enable: "正在启用…", disable: "正在停用…",
        inspectPackage: "正在验证文件和发布者…", clearArchive: "正在清除扩展数据…",
        refresh: "正在检查本地来源…", restore: "正在恢复扩展…"
    })
    spacing: theme.spaceMd
    Component.onCompleted: manager.manage(true)
    Component.onDestruction: if (manager) manager.manage(false)

    component Note: Label {
        Layout.fillWidth: true
        color: page.theme.secondaryText
        font.pixelSize: page.theme.typeControl
        textFormat: Text.PlainText
        wrapMode: Text.Wrap
        visible: text.length > 0
    }

    component ClearAction: ColumnLayout {
        id: erase
        required property string owner
        property bool checking: false
        Layout.fillWidth: true
        Note {
            text: erase.checking ? "这将永久清除当前档案中该扩展的数据、设置、缓存和备份，无法撤销。" : ""
            color: page.theme.error
        }
        RowLayout {
            Layout.fillWidth: true
            Item { Layout.fillWidth: true }
            AppButton {
                visible: erase.checking
                text: "取消"
                theme: page.theme
                quiet: true
                onClicked: erase.checking = false
            }
            AppButton {
                objectName: "extensionClear/" + erase.owner
                enabled: !page.manager.busy
                theme: page.theme
                implicitWidth: 122
                text: erase.checking ? "确认永久清除" : "清除扩展数据"
                destructive: erase.checking
                quiet: !erase.checking
                onClicked: {
                    if (erase.checking) {
                        erase.checking = false
                        page.manager.clearArchive(erase.owner, true)
                    } else erase.checking = true
                }
            }
        }
    }

    FileDialog {
        id: chooser
        objectName: "extensionFileDialog"
        title: "选择 Qonic 扩展包"
        fileMode: FileDialog.OpenFile
        nameFilters: ["Qonic 扩展包 (*.qonicext)"]
        onAccepted: page.manager.inspectPackage(selectedFile)
    }
    Note {
        objectName: "extensionRecovery"
        text: page.manager.recoveryMode ? "恢复模式 · 已跳过第三方扩展和独立音乐源，可在此停用或卸载。" : ""
        color: page.theme.reminderGold
        Accessible.role: Accessible.StaticText
    }
    RowLayout {
        visible: !page.reviewing
        Layout.fillWidth: true
        spacing: page.theme.spaceMd
        Note { text: "也可将单个 .qonicext 文件拖到此处" }
        AppButton {
            objectName: "extensionFromFile"
            text: "从文件安装"
            implicitWidth: 124
            selected: true
            enabled: !page.manager.busy
            theme: page.theme
            onClicked: chooser.open()
        }
    }
    Loader {
        Layout.fillWidth: true
        active: page.reviewing
        visible: active
        sourceComponent: ExtensionInstallPanel {
            manager: page.manager
            theme: page.theme
            info: page.review
        }
    }
    Note {
        objectName: "extensionProgress"
        text: page.manager.problem || page.progress[page.manager.operation] || ""
        color: page.manager.problem ? page.theme.error : page.theme.secondaryText
        Accessible.role: Accessible.StaticText
    }
    ColumnLayout {
        objectName: "extensionEmpty"
        visible: !page.reviewing && !page.manager.busy && !page.records.length && !page.manager.problem
        Layout.fillWidth: true
        Layout.topMargin: 48
        spacing: page.theme.spaceMd
        Glyph {
            Layout.alignment: Qt.AlignHCenter
            kind: "extensions"
            ink: page.theme.accent
            implicitWidth: 32
        }
        Label {
            Layout.alignment: Qt.AlignHCenter
            text: "暂时没有扩展"
            font.pixelSize: 16
            color: page.theme.primaryText
        }
        Note {
            horizontalAlignment: Text.AlignHCenter
            text: "未找到可安装的本地官方扩展。你可以继续使用播放器的全部基础功能。"
        }
    }

    Repeater {
        model: page.records
        ColumnLayout {
            id: entry
            required property int index
            required property var modelData
            readonly property var info: modelData
            readonly property string owner: info.id
            readonly property bool failed: info.state === "FAILED" || info.state === "INCOMPATIBLE"
            property bool confirming: false
            property bool activating: false
            property bool showingAccess: false
            property bool expanded: false
            objectName: "extensionRow/" + owner
            Layout.fillWidth: true
            spacing: page.theme.spaceSm
            Label {
                visible: entry.index === 0 || entry.index === page.installed
                text: entry.info.installed ? "已安装" : "本地可用"
                color: page.theme.primaryText
                font.pixelSize: page.theme.typeBody
                font.weight: Font.DemiBold
                Layout.topMargin: entry.index === 0 ? 4 : 12
                Layout.bottomMargin: 4
            }
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: details.implicitHeight + page.theme.spaceLg * 2
                color: page.theme.glass ? page.theme.lightWash(.06) : page.theme.input
                border.color: page.theme.hairline
                radius: page.theme.rowRadius
                ColumnLayout {
                    id: details
                    anchors.top: parent.top
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.margins: page.theme.spaceLg
                    spacing: page.theme.spaceMd

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: page.theme.spaceMd
                        Item {
                            implicitWidth: 44
                            implicitHeight: 44
                            Image {
                                id: icon
                                objectName: "extensionIcon/" + entry.owner
                                anchors.fill: parent
                                source: entry.info.iconUrl
                                sourceSize: Qt.size(88, 88)
                                fillMode: Image.PreserveAspectFit
                                cache: false
                            }
                            Glyph {
                                visible: icon.status !== Image.Ready
                                anchors.centerIn: parent
                                kind: "extensions"
                                ink: page.theme.accent
                            }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 4
                            Note {
                                text: entry.info.name
                                color: page.theme.primaryText
                                font.pixelSize: 16
                                font.weight: Font.DemiBold
                            }
                            Note {
                                text: entry.info.source + (entry.info.version ? "  ·  v" + entry.info.version : "")
                                font.pixelSize: page.theme.typeMetadata
                            }
                        }
                        Label {
                            objectName: "extensionStatus/" + entry.owner
                            text: entry.info.skipped ? "已跳过" : (entry.failed && entry.info.wanted ? "已请求启用 · " : "")
                                  + (page.stateLabels[entry.info.state] || entry.info.state)
                            color: entry.failed ? page.theme.error : entry.info.restart ? page.theme.reminderGold
                                   : entry.info.active ? page.theme.accent : page.theme.secondaryText
                            font.pixelSize: page.theme.typeControl
                        }
                        PreferenceSwitch {
                            objectName: "extensionToggle/" + entry.owner
                            visible: entry.info.installed
                            enabled: entry.info.canToggle && !page.manager.busy && !entry.confirming
                            opacity: enabled ? 1 : .55
                            theme: page.theme
                            Layout.fillWidth: false
                            Layout.preferredWidth: 44
                            Accessible.name: (entry.info.wanted ? "停用" : "启用") + entry.info.name
                            checked: entry.info.wanted
                            onClicked: {
                                if (entry.info.clearsLogin && entry.info.wanted) {
                                    checked = Qt.binding(function() { return entry.info.wanted })
                                    stopSource.open()
                                } else if (entry.info.thirdParty && !entry.info.wanted) {
                                    entry.activating = !entry.activating
                                    checked = Qt.binding(function() { return entry.info.wanted })
                                } else page.manager.operate(entry.owner, entry.info.wanted ? "disable" : "enable")
                            }
                        }
                        AppButton {
                            objectName: "extensionInstall/" + entry.owner
                            visible: !entry.info.installed
                            enabled: entry.info.canInstall && !page.manager.busy
                            theme: page.theme
                            text: "安装"
                            selected: true
                            onClicked: page.manager.operate(entry.owner, "install")
                        }
                    }
                    AccountActionDialog {
                        id: stopSource
                        theme: page.theme
                        heading: "停用此音乐源？"
                        detail: "将停止此来源的播放并清除本机保存的登录。公开曲目引用、设置和存档会保留。"
                        actionText: "确认停用"
                        onConfirmed: if (entry.info.wanted) page.manager.operate(entry.owner, "disable")
                    }
                    Note { text: entry.info.description }
                    Note { text: entry.info.thirdParty ? "作者声明　" + entry.info.author : "" }
                    Note {
                        text: entry.showingAccess || entry.activating ?
                              "扩展 ID　" + entry.owner + "\n作者　" + (entry.info.author || "未声明")
                              + "\n申请权限　" + entry.info.permissions
                              + (entry.info.publisher ? "\n公钥 SHA-256　" + entry.info.publisher : "") : ""
                    }
                    Note {
                        text: entry.activating ? (entry.info.publisher ? "第三方签名无法保证安全。" : "未签名，无法验证发布者身份。")
                              + "启用后代码在播放器进程内运行，可能访问文件和网络。SDK 权限不是系统沙箱。" : ""
                        color: page.theme.reminderGold
                    }
                    RowLayout {
                        visible: entry.activating
                        Layout.fillWidth: true
                        Item { Layout.fillWidth: true }
                        AppButton {
                            text: "取消"
                            theme: page.theme
                            quiet: true
                            onClicked: entry.activating = false
                        }
                        AppButton {
                            objectName: "extensionTrustEnable/" + entry.owner
                            text: "信任并启用"
                            implicitWidth: 120
                            theme: page.theme
                            selected: true
                            enabled: !page.manager.busy
                            onClicked: {
                                entry.activating = false
                                page.manager.operate(entry.owner, "enable")
                            }
                        }
                    }
                    Note {
                        text: [entry.info.guidance || entry.info.detail, entry.info.offerIssue].filter(Boolean).join(" · ")
                        color: entry.failed ? page.theme.error : entry.info.restart ? page.theme.reminderGold
                               : page.theme.primaryText
                    }
                    Note { text: entry.info.requires ? "必要依赖　" + entry.info.requires : "" }
                    Note { text: entry.info.optional ? "可选联动　" + entry.info.optional : "" }
                    Note { text: entry.info.affected ? "以下扩展需要它，卸载前请先处理　" + entry.info.affected : "" }
                    Rectangle {
                        visible: entry.info.installed
                        Layout.fillWidth: true
                        implicitHeight: 1
                        color: page.theme.hairline
                    }
                    RowLayout {
                        visible: entry.info.installed && !entry.confirming && !entry.activating
                        Layout.fillWidth: true
                        spacing: page.theme.spaceSm
                        AppButton {
                            visible: entry.info.options.length > 0
                            objectName: "extensionOptions/" + entry.owner
                            theme: page.theme
                            text: entry.expanded ? "收起" : entry.info.options.some(option => option.route)
                                  ? "扩展设置" : "运行说明"
                            glyph: "down"
                            implicitWidth: 108
                            quiet: true
                            onClicked: entry.expanded = !entry.expanded
                        }
                        AppButton {
                            visible: !!entry.info.hasBackups
                            objectName: "extensionBackups/" + entry.owner
                            enabled: !page.manager.busy
                            theme: page.theme
                            text: "打开备份文件夹"
                            quiet: true
                            onClicked: page.manager.openBackups(entry.owner)
                        }
                        AppButton {
                            visible: entry.info.canActivate
                            objectName: "extensionRetry/" + entry.owner
                            enabled: entry.info.canToggle && !page.manager.busy
                            theme: page.theme
                            text: entry.failed ? "重试" : "立即启用"
                            onClicked: page.manager.operate(entry.owner, "enable")
                        }
                        Item { Layout.fillWidth: true }
                        AppButton {
                            objectName: "extensionAccess/" + entry.owner
                            text: entry.showingAccess ? "收起权限" : "查看权限"
                            theme: page.theme
                            quiet: true
                            onClicked: entry.showingAccess = !entry.showingAccess
                        }
                        AppButton {
                            visible: entry.info.update && entry.info.canInstall
                            objectName: "extensionUpdate/" + entry.owner
                            theme: page.theme
                            selected: true
                            implicitWidth: 154
                            enabled: !page.manager.busy
                            text: "更新至 " + entry.info.available
                            onClicked: page.manager.operate(entry.owner, "install")
                        }
                        AppButton {
                            objectName: "extensionUninstall/" + entry.owner
                            theme: page.theme
                            text: "卸载"
                            quiet: true
                            enabled: entry.info.canRemove && !page.manager.busy
                            onClicked: entry.confirming = true
                        }
                    }
                    ClearAction {
                        owner: entry.owner
                        visible: !!entry.info.canClear && !entry.confirming && !entry.activating
                    }
                    Repeater {
                        model: entry.expanded && !entry.confirming ? entry.info.options : []
                        RowLayout {
                            required property var modelData
                            Layout.fillWidth: true
                            Note { text: parent.modelData.title + "　" + parent.modelData.description }
                            AppButton {
                                objectName: "extensionSetting/" + (parent.modelData.route || "")
                                theme: page.theme
                                text: "打开"
                                visible: !!parent.modelData.route
                                enabled: !page.manager.busy
                                onClicked: page.manager.invoke(parent.modelData.route)
                            }
                        }
                    }
                    RowLayout {
                        visible: entry.confirming
                        Layout.fillWidth: true
                        Note { text: entry.info.clearsLogin ? "移除扩展并清除本机登录，保留普通存档。"
                                                           : "卸载会移除扩展程序，个人存档将保留。" }
                        AppButton {
                            objectName: "extensionCancel/" + entry.owner
                            theme: page.theme
                            text: "取消"
                            quiet: true
                            onClicked: entry.confirming = false
                        }
                        AppButton {
                            objectName: "extensionConfirm/" + entry.owner
                            theme: page.theme
                            text: "确认卸载"
                            destructive: true
                            enabled: entry.info.canRemove && !page.manager.busy
                            onClicked: page.manager.operate(entry.owner, "uninstall")
                        }
                    }
                }
            }
        }
    }
    Repeater {
        model: page.reviewing ? [] : (page.manager.retainedArchives || [])
        ColumnLayout {
            id: saved
            required property string modelData
            Layout.fillWidth: true
            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: page.theme.hairline }
            Note { text: "已卸载 · 已保留个人存档　" + saved.modelData }
            ClearAction { owner: saved.modelData }
        }
    }
}
