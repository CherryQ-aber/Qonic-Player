"""Modeless local video export. The worker never shares the playback controller."""
import json
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QSettings, QStandardPaths, QTemporaryDir, QUrl, Qt, Slot
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QProgressBar, QPushButton, QVBoxLayout, QWidget,
)

from qonic_player.runtime import layout

PRESETS = dict(pulse="Pulse · 脉冲", flow="Flow · 流动", osu="osu! · 律动圆环",
               nexus="Nexus · 织界", aether="Aether · 以太", echo="唱片世界", rave="Rave · 狂欢")
SCENES = dict(starfield="星海", quiet="静谧", field="共振场", aurora="极光",
              geometry="量子隧道", nebula="星云", artwork="封面环境", static="静态")


def choices(items):
    box = QComboBox()
    for key, title in items.items():
        box.addItem(title, key)
    return box


class VideoExport(QObject):
    def __init__(self, controller, parent, *, settings=None):
        super().__init__(parent)
        self.controller = controller
        self.settings = settings
        self.panel = None
        self.job = None
        self.process = QProcess(self)
        self.process.setWorkingDirectory(str(layout.resources))
        self.process.readyReadStandardOutput.connect(self.read_status)
        self.process.setStandardErrorFile(QProcess.nullDevice())
        self.process.finished.connect(self.finished)
        self.process.errorOccurred.connect(self.failed)

    @Slot()
    def openPanel(self):
        if self.panel is None:
            self.build()
        if not self.job and not self.song.text():
            self.current()
        if not self.job:
            problem = layout.video_problem()
            self.action.setEnabled(not problem)
            if problem:
                self.status.setText(problem)
        self.panel.showNormal()
        self.panel.raise_()
        self.panel.activateWindow()

    def build(self):
        self.panel = QDialog()
        self.panel.setAttribute(Qt.WA_QuitOnClose, False)
        self.panel.setWindowTitle("Qonic Player · 后台录制视频")
        self.panel.setMinimumWidth(500)
        layout = QVBoxLayout(self.panel)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(14)
        layout.addWidget(QLabel("<b>录制本地歌曲</b>　1080p · 60 FPS · MP4"))
        self.inputs = QWidget()
        layout.addWidget(self.inputs)
        form = QFormLayout(self.inputs)
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(10)
        self.song = QLineEdit()
        self.song.setPlaceholderText("选择本地音乐文件")
        self.folder = QLineEdit(QStandardPaths.writableLocation(QStandardPaths.MoviesLocation))
        for title, field, actions in [
            ("歌曲", self.song, [("当前歌曲", self.current), ("浏览", self.pick)]),
            ("保存到", self.folder, [("选择目录", self.destination)]),
        ]:
            row = QHBoxLayout()
            row.addWidget(field)
            for label, callback in actions:
                button = QPushButton(label)
                button.clicked.connect(callback)
                row.addWidget(button)
            form.addRow(title, row)
        self.theme = choices(PRESETS)
        self.scene = choices(SCENES)
        self.theme.currentIndexChanged.connect(self.update_scene)
        self.scale = choices({100: "中", 75: "小", 120: "大"})
        self.mode = choices({1: "沉浸模式", 0: "日常模式"})
        self.length = choices({0: "整首歌曲", 30: "前 30 秒"})
        for title, box in [("主题", self.theme), ("背景", self.scene), ("歌词字号", self.scale),
                           ("显示", self.mode), ("时长", self.length)]:
            form.addRow(title, box)
        self.status = QLabel("可关闭此面板继续录制。退出播放器会停止录制。")
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        self.bar = QProgressBar()
        self.bar.setValue(0)
        layout.addWidget(self.bar)
        layout.addWidget(self.status)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.view = QPushButton("打开视频所在目录")
        self.view.setEnabled(False)
        self.view.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.saved)))
        row.addWidget(self.view)
        row.addStretch()
        self.action = QPushButton("开始录制")
        self.action.clicked.connect(self.toggle)
        row.addWidget(self.action)

    def update_scene(self):
        self.scene.setEnabled(self.theme.currentData() not in ("echo", "rave"))
        self.status.setText("唱片世界和 Rave 使用各自已保存的场景。" if not self.scene.isEnabled()
                            else "录制设置仅用于本次导出。")

    def current(self):
        track = self.controller.current_track
        path = Path(track.file_path) if track and track.file_path else None
        self.song.setText(str(path) if path and path.is_absolute() and path.is_file() else "")
        if not self.song.text():
            self.status.setText("请浏览并选择本地音频文件。")

    def pick(self):
        path, _ = QFileDialog.getOpenFileName(self.panel, "选择歌曲", "",
                                             "音频 (*.flac *.mp3 *.wav *.m4a *.ogg *.opus *.aac *.aiff)")
        if path:
            self.song.setText(path)

    def destination(self):
        path = QFileDialog.getExistingDirectory(self.panel, "保存视频", self.folder.text())
        if path:
            self.folder.setText(path)

    def toggle(self):
        if self.job:
            self.request_stop()
            self.action.setEnabled(False)
            self.status.setText("正在停止录制…")
            return
        song, folder = Path(self.song.text()), Path(self.folder.text())
        if not song.is_absolute() or not song.is_file() or not folder.is_absolute() or not folder.is_dir():
            self.status.setText("请选择有效的本地歌曲和已有的保存目录。")
            return
        problem = layout.video_problem()
        if problem:
            self.status.setText(problem)
            return
        self.job = QTemporaryDir()
        config = dict(song=str(song), folder=str(folder), theme=self.theme.currentData(),
                      scene=self.scene.currentData(), scale=self.scale.currentData(),
                      immersive=self.mode.currentData(), seconds=self.length.currentData())
        path = Path(self.job.path(), "job.json")
        try:
            if not self.job.isValid():
                raise OSError()
            if self.settings is not None:
                self.settings.export_video_preferences(
                    QSettings(str(path.with_name("settings.ini")), QSettings.IniFormat))
            path.write_text(json.dumps(config), encoding="utf-8")
        except OSError:
            self.job = None
            self.status.setText("无法创建临时任务，请检查磁盘空间。")
            return
        self.saved = str(folder)
        self.inputs.setEnabled(False)
        self.view.setEnabled(False)
        self.action.setText("取消录制")
        self.status.setText("正在准备后台播放器…")
        self.bar.setValue(0)
        self.result = ""
        self.process.start(*layout.video_command(path))

    def read_status(self):
        while self.process.canReadLine():
            line = bytes(self.process.readLine()).decode("ascii", "ignore")
            if line.startswith("VIDEO "):
                percent, text = json.loads(line[6:])
                self.bar.setValue(percent)
                self.status.setText(text)
                self.result = text

    def failed(self, error):
        if error == QProcess.FailedToStart:
            self.finished(-1)

    def finished(self, code):
        self.read_status()
        if self.job and Path(self.job.path(), "cancel").exists() and self.bar.value() != 100:
            self.status.setText("录制已取消。")
        elif code or self.bar.value() != 100:
            self.status.setText(self.result if self.result.startswith("失败") else "录制中断，请检查音频、编码器和磁盘空间。")
        self.view.setEnabled(self.bar.value() == 100)
        self.action.setText("开始录制")
        self.action.setEnabled(True)
        self.inputs.setEnabled(True)
        self.job = None

    def request_stop(self):
        try:
            Path(self.job.path(), "cancel").touch()
        except OSError:
            self.process.kill()

    def shutdown(self):
        if self.panel:
            self.panel.hide()
        if self.job:
            self.request_stop()
            if not self.process.waitForFinished(3000):
                self.process.kill()
                self.process.waitForFinished(1000)
