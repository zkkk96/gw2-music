"""粘贴导入 gw2mb 曲谱的对话框。

支持两种粘贴内容：
    - BlishHUD XML；
    - Music Box 记谱文本。

对话框会自动识别格式，解析后显示音符数、时长和警告，确认后保存为
ABC 文件并加入播放列表。
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.errors import SongLoadError
from core.gw2mb_parser import (
    Gw2mbImportError,
    Gw2mbParseError,
    Gw2mbSong,
    Gw2mbSongError,
    import_song,
    parse_blishhud_xml,
    parse_pasted_notation,
    to_score,
)
from core.paths import user_data_path
from ui.style import CLAUDE_STYLESHEET

_METERS = ("1/1", "1/2", "1/4", "1/8", "1/16")


class PasteImportDialog(QDialog):
    """粘贴并导入一首竖琴曲谱。"""

    song_imported = Signal(str)

    def __init__(
        self,
        output_dir: Path | None = None,
        parent: QWidget | None = None,
    ) -> None:
        """初始化对话框。

        Args:
            output_dir: 曲谱保存目录；默认为用户数据目录下的 songs/gw2mb。
            parent: 父窗口。
        """
        super().__init__(parent)
        self.setStyleSheet(CLAUDE_STYLESHEET)
        self._output_dir = output_dir or user_data_path("songs/gw2mb")
        self._parsed: Gw2mbSong | None = None
        self.setWindowTitle("粘贴导入曲谱")
        self.setMinimumSize(720, 620)
        self._build_ui()
        self._update_format_hint()

    def _build_ui(self) -> None:
        """创建界面。"""
        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        hint = QLabel(
            "在 gw2mb.com 打开曲谱，使用 Export Song 复制 BlishHUD XML，"
            "或直接粘贴 Music Box 记谱文本。只支持竖琴。"
        )
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        layout.addWidget(hint)

        self.content_edit = QPlainTextEdit()
        self.content_edit.setObjectName("contentEdit")
        self.content_edit.setPlaceholderText(
            "在此粘贴 BlishHUD XML 或 Music Box 记谱..."
        )
        self.content_edit.setMinimumHeight(220)
        self.content_edit.textChanged.connect(self._on_content_changed)
        layout.addWidget(self.content_edit, 1)

        self.format_label = QLabel("")
        self.format_label.setObjectName("muted")
        layout.addWidget(self.format_label)

        form = QFormLayout()
        form.setSpacing(6)
        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText("曲名；XML 模式会自动填入")
        form.addRow("标题", self.title_edit)

        self.meter_combo = QComboBox()
        self.meter_combo.addItems(_METERS)
        self.meter_combo.setCurrentText("1/4")
        form.addRow("拍号", self.meter_combo)

        self.tempo_spin = QSpinBox()
        self.tempo_spin.setRange(20, 300)
        self.tempo_spin.setValue(100)
        self.tempo_spin.setSuffix(" BPM")
        form.addRow("速度", self.tempo_spin)

        self.transcriber_edit = QLineEdit()
        self.transcriber_edit.setPlaceholderText("可选")
        form.addRow("转录者", self.transcriber_edit)
        layout.addLayout(form)

        self.preview_label = QLabel("粘贴内容后点击“解析预览”。")
        self.preview_label.setWordWrap(True)
        self.preview_label.setObjectName("muted")
        layout.addWidget(self.preview_label)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.parse_button = QPushButton("解析预览")
        self.parse_button.clicked.connect(self._on_parse_clicked)
        self.import_button = QPushButton("导入")
        self.import_button.setObjectName("primaryButton")
        self.import_button.setEnabled(False)
        self.import_button.clicked.connect(self._on_import_clicked)
        self.cancel_button = QPushButton("取消")
        self.cancel_button.clicked.connect(self.reject)
        buttons.addWidget(self.parse_button)
        buttons.addWidget(self.import_button)
        buttons.addStretch(1)
        buttons.addWidget(self.cancel_button)
        layout.addLayout(buttons)

    def _on_content_changed(self) -> None:
        """内容变化时重置解析结果并更新格式提示。"""
        self._parsed = None
        self.import_button.setEnabled(False)
        self._update_format_hint()

    def _is_xml(self) -> bool:
        """判断粘贴内容是否为 XML。

        Returns:
            XML 内容返回 True。
        """
        text = self.content_edit.toPlainText().lstrip()
        return text.startswith("<?xml") or text.startswith("<song")

    def _update_format_hint(self) -> None:
        """更新格式提示和字段可用状态。"""
        is_xml = self._is_xml()
        if not self.content_edit.toPlainText().strip():
            self.format_label.setText("等待粘贴内容。")
        elif is_xml:
            self.format_label.setText(
                "已识别为 BlishHUD XML，标题/拍号/速度会自动从 XML 读取。"
            )
        else:
            self.format_label.setText(
                "已识别为 Music Box 记谱，请填写标题、拍号和速度。"
            )
        for widget in (
            self.title_edit,
            self.meter_combo,
            self.tempo_spin,
            self.transcriber_edit,
        ):
            widget.setEnabled(not is_xml)

    def _parse_content(self) -> Gw2mbSong:
        """解析当前粘贴内容。

        Returns:
            解析后的歌曲。

        Raises:
            Gw2mbParseError: 内容无法解析。
        """
        text = self.content_edit.toPlainText()
        if not text.strip():
            raise Gw2mbParseError("请先粘贴曲谱内容")
        if self._is_xml():
            return parse_blishhud_xml(text)
        return parse_pasted_notation(
            text,
            title=self.title_edit.text(),
            meter=self.meter_combo.currentText(),
            tempo=self.tempo_spin.value(),
            transcriber=self.transcriber_edit.text(),
        )

    def _on_parse_clicked(self) -> None:
        """解析并显示预览。"""
        try:
            song = self._parse_content()
            score = to_score(song)
        except (Gw2mbParseError, Gw2mbSongError, SongLoadError) as exc:
            self._parsed = None
            self.import_button.setEnabled(False)
            self.preview_label.setStyleSheet("color: #A33A2B;")
            self.preview_label.setText(f"解析失败：{exc}")
            return

        self._parsed = song
        self._fill_metadata(song)
        lines = [
            f"曲名：{song.display_title}",
            f"音符：{len(score.notes)} 个，时长 {score.duration:.1f}s",
            f"拍号：{song.meter}，速度：{song.tempo} BPM",
        ]
        if song.transcriber:
            lines.append(f"转录者：{song.transcriber}")
        lines.extend(f"[提示] {warning}" for warning in song.warnings)
        self.preview_label.setStyleSheet("color: #3A352E;")
        self.preview_label.setText("\n".join(lines))
        self.import_button.setEnabled(True)

    def _fill_metadata(self, song: Gw2mbSong) -> None:
        """把解析出的元数据填回控件。

        Args:
            song: 解析后的歌曲。
        """
        if song.title:
            self.title_edit.setText(song.title)
        if song.meter in _METERS:
            self.meter_combo.setCurrentText(song.meter)
        self.tempo_spin.setValue(song.tempo)
        if song.transcriber:
            self.transcriber_edit.setText(song.transcriber)

    def _on_import_clicked(self) -> None:
        """保存曲谱并关闭对话框。"""
        if self._parsed is None:
            self._on_parse_clicked()
            if self._parsed is None:
                return

        try:
            path = import_song(self._parsed, self._output_dir)
        except Gw2mbImportError as exc:
            if "已存在" not in str(exc):
                QMessageBox.warning(self, "导入失败", str(exc))
                return
            answer = QMessageBox.question(
                self,
                "文件已存在",
                f"{exc}\n是否覆盖？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
            try:
                path = import_song(self._parsed, self._output_dir, overwrite=True)
            except (Gw2mbImportError, Gw2mbSongError) as retry_exc:
                QMessageBox.warning(self, "导入失败", str(retry_exc))
                return
        except Gw2mbSongError as exc:
            QMessageBox.warning(self, "导入失败", str(exc))
            return

        self.song_imported.emit(str(path))
        self.accept()