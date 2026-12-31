import QtQuick
import QtQml.Models

QonicMenu {
    id: sourcePopup
    required property var entries
    property bool includeLocal: false
    signal chosen(string sourceId)
    implicitWidth: Math.min(264, Math.max(160, (parent ? parent.width : 280) - 16))
    maxContentHeight: 9 * 36

    Instantiator {
        model: sourcePopup.includeLocal
               ? [{id: "", name: "本地音乐库", available: true}].concat(sourcePopup.entries)
               : sourcePopup.entries
        delegate: QonicMenuItem {
            required property var modelData
            objectName: sourcePopup.includeLocal
                    ? (!modelData.id ? "globalLocal" : modelData.managed ? "globalNetEase" : "globalSource-" + modelData.id)
                    : "librarySource-" + modelData.id
            theme: sourcePopup.theme
            enabled: !!modelData.available
            text: modelData.name + (enabled ? "" : " · 暂不可用")
            detailHint: modelData.owner ? text + " · " + modelData.owner : ""
            Accessible.name: detailHint || text
            sourceIcon: modelData.icon || ""
            glyph: sourceIcon ? "" : (modelData.id ? "audio" : "library")
            onTriggered: sourcePopup.chosen(modelData.id)
        }
        onObjectAdded: (index, item) => sourcePopup.insertItem(index, item)
        onObjectRemoved: (index, item) => sourcePopup.removeItem(item)
    }
}
