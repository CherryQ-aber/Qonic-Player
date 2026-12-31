"""Player and optional system-wide shortcuts. Qt portable strings are the sole on-disk representation."""
from __future__ import annotations

from PySide6.QtCore import QObject, Property, QKeyCombination, Qt, Signal, Slot
from PySide6.QtGui import QKeySequence

from qonic_player.app.services.windows_hotkeys import windows_combination


_GROUPS = (
    ("播放控制", (
        ("playPause", "播放 / 暂停", "Space"),
        ("stop", "停止播放", "Ctrl+Shift+S"),
        ("previous", "上一首", "Ctrl+Left"),
        ("next", "下一首", "Ctrl+Right"),
        ("backward", "快退 5 秒", "Alt+Left"),
        ("forward", "快进 5 秒", "Alt+Right"),
    )),
    ("音量与模式", (
        ("volumeDown", "降低音量 5%", "Ctrl+Down"),
        ("volumeUp", "提高音量 5%", "Ctrl+Up"),
        ("mute", "静音 / 恢复音量", "Ctrl+Shift+M"),
        ("mode", "切换播放模式", "Ctrl+R"),
    )),
    ("音乐与导航", (
        ("favorite", "收藏 / 取消收藏", "Ctrl+D"),
        ("queue", "播放队列", "Ctrl+J"),
        ("lyrics", "显示 / 关闭歌词", "Ctrl+Shift+L"),
        ("library", "音乐库", "Ctrl+B"),
        ("globalSearch", "全局搜索", "Ctrl+K"),
        ("find", "当前区域搜索", "Ctrl+F"),
    )),
    ("窗口与舞台", (
        ("mini", "切换浮窗", "Ctrl+M"),
        ("fullscreen", "切换全屏", "F11"),
        ("immersion", "切换沉浸模式", "Ctrl+I"),
        ("lock", "锁定 / 解锁沉浸模式", "Ctrl+L"),
        ("wake", "显示控制栏", "F10"),
    )),
)
ACTIONS = tuple(dict(key=key, title=title, defaultKey=default, group=group,
                     repeatable=key in {"forward", "backward", "volumeUp", "volumeDown"})
                for group, entries in _GROUPS for key, title, default in entries)
DEFAULTS = {item["key"]: item["defaultKey"] for item in ACTIONS}
_MODIFIERS = (Qt.ControlModifier | Qt.AltModifier | Qt.ShiftModifier).value
_RESERVED = {"Alt+F4", "Alt+Space", "Shift+F10", "Ctrl+Esc", "Ctrl+Alt+Del", "Ctrl+Shift+Esc"}
_PURE = {Qt.Key_Shift, Qt.Key_Control, Qt.Key_Alt, Qt.Key_Meta, Qt.Key_AltGr}


def _sequence(key: int, modifiers: int) -> str:
    # Keep navigation, text composition, native window commands and media keys independent.
    if modifiers & ~_MODIFIERS:
        return ""
    simple = Qt.Key_A <= key <= Qt.Key_Z or Qt.Key_0 <= key <= Qt.Key_9
    function = Qt.Key_F1 <= key <= Qt.Key_F24
    special = key in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down, Qt.Key_Home, Qt.Key_End,
                      Qt.Key_PageUp, Qt.Key_PageDown, Qt.Key_Minus, Qt.Key_Equal, Qt.Key_Plus,
                      Qt.Key_Comma, Qt.Key_Period, Qt.Key_Slash, Qt.Key_BracketLeft, Qt.Key_BracketRight)
    if not (simple or function or key == Qt.Key_Space or (special and modifiers)):
        return ""
    combo = QKeyCombination.fromCombined(key | modifiers)
    text = QKeySequence(combo).toString(QKeySequence.PortableText)
    return "" if text in _RESERVED else text


def _restore(stored):
    bindings = DEFAULTS.copy()
    for action in bindings:
        raw = stored.get(action)
        if raw == "":
            bindings[action] = ""
        elif isinstance(raw, str) and len(raw) < 48:
            sequence = QKeySequence.fromString(raw, QKeySequence.PortableText)
            if sequence.count() == 1:
                combo = sequence[0]
                value = _sequence(combo.key().value, combo.keyboardModifiers().value)
                if value:
                    bindings[action] = value
    active = [value for value in bindings.values() if value]
    # Never install two actions with the same key if a hand-edited file is ambiguous.
    return bindings if len(active) == len(set(active)) else DEFAULTS.copy()


class _KeyMap(QObject):
    changed = Signal()

    def __init__(self, settings, rows, parent=None):
        super().__init__(parent)
        self._settings = settings
        self._rows = rows
        self._defaults = {r["key"]: r["defaultKey"] for r in rows}
        self._bindings = self._defaults.copy()

    @Property("QVariantList", constant=True)
    def actions(self):
        return list(self._rows)

    @Property("QVariantList", constant=True)
    def sections(self):
        return [dict(title=name, rows=[row for row in self._rows if row["group"] == name])
                for name in dict.fromkeys(row["group"] for row in self._rows)]

    @Property("QVariantMap", notify=changed)
    def bindings(self):
        return self._bindings.copy()

    @Property(bool, notify=changed)
    def customized(self):
        return self._bindings != self._defaults

    def _conflict(self, key, value):
        if value:
            for row in self._rows:
                other = row["key"]
                if other != key and self._bindings[other] == value:
                    return f"已用于「{row['title']}」，请换一组按键。"
        return ""

    def _validate(self, key, value):
        if not value:
            return ""
        if len(value) >= 48:
            return "此按键不可用，请重新录制。"
        seq = QKeySequence.fromString(value, QKeySequence.PortableText)
        if seq.count() != 1 or _sequence(seq[0].key().value, seq[0].keyboardModifiers().value) != value:
            return "此按键不可用，请重新录制。"
        return self._conflict(key, value)

    @Slot(str, int, int, result="QVariantMap")
    def capture(self, action, key, modifiers):
        if key in _PURE:
            return {}
        value = _sequence(key, modifiers)
        if not value:
            return dict(error="此按键不可用，请用字母、数字、功能键或组合键。")
        return dict(sequence=value, error=self._validate(action, value))

    @Slot(str, str, result=str)
    def check(self, key, value):
        return self._validate(key, value) if key in self._bindings else "找不到此操作。"

    @Slot(str, str, result=str)
    def assign(self, key, value):
        error = self.check(key, value)
        if error:
            return error
        updated = {**self._bindings, key: value}
        if updated == self._bindings:
            return ""
        return self._save(updated)

    @Slot(result=str)
    def reset(self):
        return self._save(self._defaults.copy())

    def _changes(self, bindings):
        return {k: v for k, v in bindings.items() if v != self._defaults[k]}


class ShortcutViewModel(_KeyMap):
    def __init__(self, settings, parent=None):
        super().__init__(settings, ACTIONS, parent)
        self._bindings = _restore(settings.shortcut_bindings)
        self._global = GlobalShortcuts(settings, self)

    @Property(QObject, constant=True)
    def globalKeys(self):
        return self._global

    def _conflict(self, key, value):
        if value and self._global.enabled and value in self._global.bindings.values():
            return "已用于全局快捷键，请换一组按键。"
        return super()._conflict(key, value)

    def _save(self, bindings):
        if bindings == self._bindings:
            return ""
        if self._global.enabled and set(bindings.values()) & (set(self._global.bindings.values()) - {""}):
            return "默认组合与已启用的全局快捷键冲突，请先调整全局快捷键。"
        if not self._settings.save_shortcut_bindings(self._changes(bindings)):
            return "无法保存快捷键，原设置仍在使用。"
        self._bindings = bindings
        self.changed.emit()
        return ""


_GLOBAL_DEFAULTS = {
    "playPause": "Ctrl+Alt+P", "previous": "Ctrl+Alt+Left", "next": "Ctrl+Alt+Right",
    "volumeUp": "Ctrl+Alt+Up", "volumeDown": "Ctrl+Alt+Down",
}
_GLOBAL_ROWS = tuple(dict(next(row for row in ACTIONS if row["key"] == action),
                          defaultKey=default, group="播放与音量", repeatable=False)
                     for action, default in _GLOBAL_DEFAULTS.items())


class GlobalShortcuts(_KeyMap):
    """Only the real Windows application attaches a native hotkey registrar."""
    activated = Signal(str)
    captured = Signal(str)
    statusChanged = Signal()

    def __init__(self, settings, local):
        super().__init__(settings, _GLOBAL_ROWS, local)
        self._local = local
        self._registrar = None
        self._enabled = self._recording = False
        self._status = ""
        stored = getattr(settings, "global_shortcuts", {})
        changes = stored.get("bindings", {})
        # Discard corrupt mappings without registering a replacement key at startup.
        valid = isinstance(changes, dict) and all(
            k in self._defaults and isinstance(v, str) and (not v or windows_combination(v))
            for k, v in changes.items())
        if valid:
            candidate = {**self._defaults, **changes}
            chords = [v for v in candidate.values() if v]
            valid = len(set(chords)) == len(chords)
            if valid:
                self._bindings = candidate
        self._requested = bool(valid and stored.get("enabled") is True)

    @Property(bool, notify=statusChanged)
    def available(self):
        return self._registrar is not None

    @Property(bool, notify=statusChanged)
    def enabled(self):
        return self._enabled

    @Property(str, notify=statusChanged)
    def status(self):
        return self._status

    def attach(self, registrar):
        self._registrar = registrar
        if self._requested:
            self._status = self._apply(self._bindings, True, persist=False)
        self.statusChanged.emit()

    @Slot(bool)
    def setRecording(self, value):
        self._recording = value

    def pressed(self, text):
        if not self._enabled or not text:
            return
        for key, assigned in self._bindings.items():
            if assigned == text:
                if self._recording:
                    self.captured.emit(text)
                else:
                    self.activated.emit(key)
                return

    def _validate(self, key, value):
        if value and not windows_combination(value):
            return "请用 Ctrl 或 Alt 搭配字母、数字、方向键或功能键，F12 除外。"
        if value and value in self._local.bindings.values():
            return "已用于窗口快捷键，请换一组按键。"
        return super()._validate(key, value)

    @Slot(bool, result=bool)
    def setEnabled(self, enabled):
        self._status = self._apply(self._bindings, enabled)
        self.statusChanged.emit()
        return self._enabled

    def _save(self, bindings):
        error = self._apply(bindings, self._enabled)
        if not error:
            self._status = ""
            self.statusChanged.emit()
        return error

    def _apply(self, bindings, enabled, *, persist=True):
        before = set(self._bindings.values()) - {""} if self._enabled else set()
        desired = set(bindings.values()) - {""} if enabled else set()
        if enabled and not self.available:
            return "当前环境无法注册 Windows 全局快捷键。"
        if enabled and not desired:
            return "请先设置至少一个全局快捷键。"
        conflict = desired & set(self._local.bindings.values())
        if conflict:
            return f"{sorted(conflict)[0]} 已用于窗口快捷键，请修改后再启用。"

        # Reserve additions before releasing the old keys. Both the active set
        # and the saved preferences survive a collision or failed settings write.
        additions = []
        for chord in sorted(desired - before):
            if not self._registrar.reserve(chord):
                for entry in additions:
                    self._registrar.release(entry)
                return f"{chord} 已被占用或系统不允许注册，请更换组合。"
            additions.append(chord)
        if persist and not self._settings.save_global_shortcuts(enabled, self._changes(bindings)):
            for entry in additions:
                self._registrar.release(entry)
            return "无法保存全局快捷键，已保留原设置。"
        for chord in before - desired:
            self._registrar.release(chord)
        self._bindings = bindings
        self._enabled = self._requested = enabled
        self.changed.emit()
        return ""
