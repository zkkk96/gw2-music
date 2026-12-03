"""曲谱信息与播放控制面板。"""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)


class PlaybackPanel(QWidget):
    """曲谱信息和播放控制。"""

    play_clicked = Signal()
    pause_clicked = Signal()
    stop_clicked = Signal()
    preview_clicked = Signal()
    preview_stop_clicked = Signal()
    analyze_clicked = Signal()
    recommend_clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        """初始化面板。

        Args:
            parent: 父控件。
        """
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addWidget(self._build_song_group())
        layout.addWidget(self._build_transport_group())

    def _build_song_group(self) -> QGroupBox:
        """创建曲谱信息组。

        Returns:
            曲谱信息组。
        """
        group = QGroupBox("当前曲谱")
        inner = QVBoxLayout(group)
        inner.setSpacing(6)

        self.song_title_label = QLabel("未选择曲谱")
        self.song_title_label.setObjectName("songTitle")
        inner.addWidget(self.song_title_label)

        self.song_info_label = QLabel("从左侧列表选择或添加 MIDI/ABC 曲谱。")
        self.song_info_label.setObjectName("muted")
        self.song_info_label.setWordWrap(True)
        self.song_info_label.setStyleSheet("color: #6B7280;")
        inner.addWidget(self.song_info_label)

        track_row = QHBoxLayout()
        track_row.addWidget(QLabel("轨道"))
        self.track_combo = QComboBox()
        self.track_combo.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        self.track_combo.setEnabled(False)
        track_row.addWidget(self.track_combo, 1)
        self.recommend_button = QPushButton("推荐轨道")
        self.recommend_button.setObjectName("transportButton")
        self.recommend_button.setToolTip(
            "逐条轨道分析，推荐最适合当前乐器演奏的轨道"
        )
        self.recommend_button.setEnabled(False)
        self.recommend_button.clicked.connect(self.recommend_clicked.emit)
        track_row.addWidget(self.recommend_button)
        inner.addLayout(track_row)
        return group

    def _build_transport_group(self) -> QGroupBox:
        """创建播放控制组。

        Returns:
            播放控制组。
        """
        group = QGroupBox("播放控制")
        inner = QVBoxLayout(group)
        inner.setSpacing(8)

        row = QHBoxLayout()
        self.play_button = QPushButton("播放")
        self.play_button.setObjectName("primaryButton")
        self.play_button.setMinimumHeight(36)
        self.play_button.clicked.connect(self.play_clicked.emit)
        self.pause_button = QPushButton("暂停")
        self.pause_button.setObjectName("transportButton")
        self.pause_button.setEnabled(False)
        self.pause_button.clicked.connect(self.pause_clicked.emit)
        self.stop_button = QPushButton("停止")
        self.stop_button.setObjectName("dangerButton")
        self.stop_button.setMinimumHeight(36)
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self.stop_clicked.emit)
        self.preview_button = QPushButton("本地试听")
        self.preview_button.setObjectName("transportButton")
        self.preview_button.clicked.connect(self.preview_clicked.emit)
        self.preview_stop_button = QPushButton("停止试听")
        self.preview_stop_button.setEnabled(False)
        self.preview_stop_button.clicked.connect(self.preview_stop_clicked.emit)
        self.analyze_button = QPushButton("适配分析")
        self.analyze_button.setObjectName("transportButton")
        self.analyze_button.setToolTip(
            "分析当前曲谱在各种移调下的可演奏程度，结果写入日志"
        )
        self.analyze_button.setEnabled(False)
        self.analyze_button.clicked.connect(self.analyze_clicked.emit)
        self.time_label = QLabel("00:00 / 00:00")
        self.time_label.setObjectName("muted")

        row.addWidget(self.play_button)
        row.addWidget(self.pause_button)
        row.addWidget(self.stop_button)
        row.addWidget(self.preview_button)
        row.addWidget(self.preview_stop_button)
        row.addWidget(self.analyze_button)
        row.addStretch(1)
        row.addWidget(self.time_label)
        inner.addLayout(row)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 1000)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        inner.addWidget(self.progress_bar)

        hint = QLabel("点击播放后请在倒计时内切回游戏窗口；失焦会自动暂停。")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        inner.addWidget(hint)
        return group

    def set_tracks(self, tracks: Sequence[tuple[int, str, int, int]]) -> None:
        """填充轨道下拉框。

        Args:
            tracks: ``(轨道号, 名称, 普通音符数, 鼓音符数)``。
        """
        self.track_combo.blockSignals(True)
        self.track_combo.clear()
        self.track_combo.addItem("合并全部轨道", None)
        for index, name, note_count, drum_count in tracks:
            label = f"[{index}] {name} · 音符 {note_count}"
            if drum_count:
                label += f" · 鼓 {drum_count}"
            self.track_combo.addItem(label, index)
        self.track_combo.setCurrentIndex(0)
        self.track_combo.blockSignals(False)
        self.track_combo.setEnabled(bool(tracks))

    def current_track(self) -> int | None:
        """返回当前轨道。

        Returns:
            轨道编号；合并全部轨道时返回 None。
        """
        data = self.track_combo.currentData()
        return None if data is None else int(data)

    def set_song(self, title: str, info: str, tooltip: str) -> None:
        """设置曲谱信息。

        Args:
            title: 曲谱名称。
            info: 详细信息。
            tooltip: 完整路径提示。
        """
        self.song_title_label.setText(title)
        self.song_title_label.setToolTip(tooltip)
        self.song_info_label.setText(info)
        self.song_info_label.setStyleSheet("color: #6B7280;")

    def set_error(self, title: str, message: str) -> None:
        """显示曲谱错误。

        Args:
            title: 曲谱名称。
            message: 错误内容。
        """
        self.song_title_label.setText(title)
        self.song_info_label.setText(message)
        self.song_info_label.setStyleSheet("color: #B00020;")

    def clear_song(self) -> None:
        """清空曲谱信息。"""
        self.song_title_label.setText("未选择曲谱")
        self.song_title_label.setToolTip("")
        self.song_info_label.setText("从左侧列表选择或添加 MIDI/ABC 曲谱。")
        self.song_info_label.setStyleSheet("color: #6B7280;")
        self.track_combo.blockSignals(True)
        self.track_combo.clear()
        self.track_combo.blockSignals(False)
        self.track_combo.setEnabled(False)
        self.reset_progress()

    def set_total(self, seconds: float) -> None:
        """设置总时长。

        Args:
            seconds: 总秒数。
        """
        self.time_label.setText(f"00:00 / {self._format_time(seconds)}")

    def set_progress(self, current: float, total: float) -> None:
        """更新进度和时间。

        Args:
            current: 当前时间。
            total: 总时长。
        """
        if total <= 0:
            return
        self.progress_bar.setValue(max(0, min(1000, int(current / total * 1000))))
        self.time_label.setText(
            f"{self._format_time(current)} / {self._format_time(total)}"
        )

    def complete(self) -> None:
        """把进度设为完成。"""
        self.progress_bar.setValue(1000)

    def reset_progress(self) -> None:
        """重置进度显示。"""
        self.progress_bar.setValue(0)
        self.time_label.setText("00:00 / 00:00")

    def set_state(self, active: bool, playable: bool, keybind_ok: bool) -> None:
        """更新按钮和轨道可用状态。

        Args:
            active: 是否正在播放。
            playable: 是否有可播放曲谱。
            keybind_ok: 键位配置是否正常。
        """
        self.play_button.setEnabled(not active and playable and keybind_ok)
        self.pause_button.setEnabled(active)
        self.stop_button.setEnabled(active)
        self.analyze_button.setEnabled(not active and playable)
        self.recommend_button.setEnabled(not active and playable)
        self.track_combo.setEnabled(
            not active and self.track_combo.count() > 0
        )

    def set_pause_text(self, paused: bool) -> None:
        """更新暂停按钮文本。

        Args:
            paused: 是否暂停。
        """
        self.pause_button.setText("继续" if paused else "暂停")

    def set_preview_state(self, active: bool, available: bool) -> None:
        """更新本地试听按钮状态。

        Args:
            active: 是否正在试听。
            available: 是否有可试听的曲谱。
        """
        self.preview_button.setEnabled(available and not active)
        self.preview_stop_button.setEnabled(active)

    @staticmethod
    def _format_time(seconds: float) -> str:
        """格式化时间。

        Args:
            seconds: 秒数。

        Returns:
            mm:ss。
        """
        total = max(0, int(seconds))
        return f"{total // 60:02d}:{total % 60:02d}"