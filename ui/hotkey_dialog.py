"""快捷键设置对话框。"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.hotkey_config import HotkeyConfig
from core.keys import KeyChord, KeyChordError, key_name_from_vk
from ui.style import CLAUDE_STYLESHEET

_SPECIAL_KEYS = {
    int(Qt.Key.Key_Escape): "Esc",
    int(Qt.Key.Key_Tab): "Tab",
    int(Qt.Key.Key_Backspace): "Backspace",
    int(Qt.Key.Key_Return): "Enter",
    int(Qt.Key.Key_Enter): "Enter",
    int(Qt.Key.Key_Space): "Space",
    int(Qt.Key.Key_Insert): "Insert",
    int(Qt.Key.Key_Delete): "Delete",
    int(Qt.Key.Key_Home): "Home",
    int(Qt.Key.Key_End): "End",
    int(Qt.Key.Key_PageUp): "PageUp",
    int(Qt.Key.Key_PageDown): "PageDown",
    int(Qt.Key.Key_Left): "Left",
    int(Qt.Key.Key_Up): "Up",
    int(Qt.Key.Key_Right): "Right",
    int(Qt.Key.Key_Down): "Down",
}


def key_name_from_qt_event(event: QKeyEvent) -> str | None:
    """把 Qt 按键事件转换为规范键名。

    Args:
        event: Qt 按键事件。

    Returns:
        规范键名；无法识别时返回 None。
    """
    native_vk = int(event.nativeVirtualKey())
    if native_vk:
        name = key_name_from_vk(native_vk)
        if name is not None:
            return name

    key = int(event.key())
    if int(Qt.Key.Key_A) <= key <= int(Qt.Key.Key_Z):
        return chr(ord("A") + key - int(Qt.Key.Key_A))
    if int(Qt.Key.Key_0) <= key <= int(Qt.Key.Key_9):
        return chr(ord("0") + key - int(Qt.Key.Key_0))
    if int(Qt.Key.Key_F1) <= key <= int(Qt.Key.Key_F24):
        return f"F{key - int(Qt.Key.Key_F1) + 1}"
    special = _SPECIAL_KEYS.get(key)
    if special is not None:
        return special

    text = event.text()
    if len(text) == 1 and text.isalnum():
        return text.upper()
    return None


def modifiers_from_qt_event(event: QKeyEvent) -> tuple[str, ...]:
    """提取 Qt 事件中的修饰键。

    Args:
        event: Qt 按键事件。

    Returns:
        修饰键元组。
    """
    modifiers = event.modifiers()
    result: list[str] = []
    if modifiers & Qt.KeyboardModifier.ControlModifier:
        result.append("Ctrl")
    if modifiers & Qt.KeyboardModifier.AltModifier:
        result.append("Alt")
    if modifiers & Qt.KeyboardModifier.ShiftModifier:
        result.append("Shift")
    return tuple(result)


class HotkeyCaptureButton(QPushButton):
    """点击后捕获一个快捷键组合的按钮。"""

    chord_changed = Signal(object)

    def __init__(self, chord: KeyChord, parent: QWidget | None = None) -> None:
        """初始化捕获按钮。

        Args:
            chord: 当前快捷键。
            parent: 父控件。
        """
        super().__init__(parent)
        self.setObjectName("bindingButton")
        self._chord = chord
        self._capturing = False
        self.clicked.connect(self._start_capture)
        self._update_text()

    @property
    def chord(self) -> KeyChord:
        """返回当前快捷键。"""
        return self._chord

    def set_chord(self, chord: KeyChord) -> None:
        """设置快捷键并刷新文本。

        Args:
            chord: 新快捷键。
        """
        self._chord = chord
        if not self._capturing:
            self._update_text()

    def _update_text(self) -> None:
        """恢复显示当前快捷键。"""
        self.setText(self._chord.display)

    def _start_capture(self) -> None:
        """开始捕获按键。"""
        if self._capturing:
            return
        self._capturing = True
        self.setText("请按键… (Esc 取消)")
        self.setFocus(Qt.FocusReason.OtherFocusReason)
        self.grabKeyboard()

    def _cancel_capture(self) -> None:
        """取消捕获并恢复文本。"""
        if not self._capturing:
            return
        self._capturing = False
        self.releaseKeyboard()
        self._update_text()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        """捕获按键事件。

        Args:
            event: Qt 按键事件。
        """
        if not self._capturing:
            super().keyPressEvent(event)
            return

        if int(event.key()) == int(Qt.Key.Key_Escape):
            self._cancel_capture()
            event.accept()
            return
        if int(event.key()) in {
            int(Qt.Key.Key_Shift),
            int(Qt.Key.Key_Control),
            int(Qt.Key.Key_Alt),
            int(Qt.Key.Key_Meta),
        }:
            self.setText("已按住修饰键，继续按主键…")
            event.accept()
            return
        if event.modifiers() & Qt.KeyboardModifier.MetaModifier:
            self.setText("不支持 Win 键，请换一个…")
            event.accept()
            return

        key_name = key_name_from_qt_event(event)
        if key_name is None:
            self.setText("无法识别该键，请换一个…")
            event.accept()
            return
        try:
            chord = KeyChord(key_name, modifiers_from_qt_event(event))
        except KeyChordError:
            self.setText("该键不可用，请换一个…")
            event.accept()
            return

        self._chord = chord
        self._capturing = False
        self.releaseKeyboard()
        self._update_text()
        self.chord_changed.emit(chord)
        event.accept()

    def focusOutEvent(self, event: object) -> None:  # noqa: N802
        """失去焦点时取消捕获。

        Args:
            event: Qt 焦点事件。
        """
        self._cancel_capture()
        super().focusOutEvent(event)  # type: ignore[arg-type]


class HotkeyDialog(QDialog):
    """编辑播放、暂停/继续和停止热键。"""

    def __init__(self, config: HotkeyConfig, parent: QWidget | None = None) -> None:
        """初始化对话框。

        Args:
            config: 当前快捷键配置。
            parent: 父窗口。
        """
        super().__init__(parent)
        self.setStyleSheet(CLAUDE_STYLESHEET)
        self.setWindowTitle("快捷键设置")
        self.setModal(True)
        self._result = config
        self._buttons: dict[str, HotkeyCaptureButton] = {}
        self._build_ui(config)
        self._validate()

    def _build_ui(self, config: HotkeyConfig) -> None:
        """创建界面。

        Args:
            config: 当前配置。
        """
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 14)
        layout.setSpacing(10)

        hint = QLabel(
            "点击按钮后按下新的组合键，Esc 取消。\n"
            "全局热键在游戏窗口中也有效；单键会拦截游戏内同名按键。"
        )
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        form = QFormLayout()
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(8)
        for key, label, chord in (
            ("play", "播放", config.play),
            ("pause", "暂停/继续", config.pause),
            ("stop", "停止", config.stop),
        ):
            button = HotkeyCaptureButton(chord)
            button.chord_changed.connect(self._validate)
            self._buttons[key] = button
            form.addRow(QLabel(label), button)
        layout.addLayout(form)

        self.issue_label = QLabel("")
        self.issue_label.setWordWrap(True)
        layout.addWidget(self.issue_label)

        row = QHBoxLayout()
        reset_button = QPushButton("恢复默认")
        reset_button.clicked.connect(self._reset_defaults)
        cancel_button = QPushButton("取消")
        cancel_button.clicked.connect(self.reject)
        self.save_button = QPushButton("保存")
        self.save_button.setObjectName("primaryButton")
        self.save_button.clicked.connect(self._on_accept)
        row.addWidget(reset_button)
        row.addStretch(1)
        row.addWidget(cancel_button)
        row.addWidget(self.save_button)
        layout.addLayout(row)

    def _build_config(self) -> HotkeyConfig:
        """根据按钮当前值构建配置。

        Returns:
            快捷键配置。
        """
        return HotkeyConfig(
            play=self._buttons["play"].chord,
            pause=self._buttons["pause"].chord,
            stop=self._buttons["stop"].chord,
            enabled=self._result.enabled,
        )

    def _validate(self, _chord: object = None) -> None:
        """校验当前快捷键并更新提示。

        Args:
            _chord: 可选的信号参数。
        """
        config = self._build_config()
        issues = config.validate()
        errors = [issue.message for issue in issues if issue.is_error]
        warnings = [issue.message for issue in issues if not issue.is_error]
        if errors:
            self.issue_label.setText("错误：" + "；".join(errors))
            self.issue_label.setStyleSheet("color: #A33A2B;")
            self.save_button.setEnabled(False)
        elif warnings:
            self.issue_label.setText("提示：" + "；".join(warnings))
            self.issue_label.setStyleSheet("color: #94631F;")
            self.save_button.setEnabled(True)
        else:
            self.issue_label.setText("快捷键可用。")
            self.issue_label.setStyleSheet("color: #6F6A61;")
            self.save_button.setEnabled(True)

    def _reset_defaults(self) -> None:
        """恢复默认快捷键。"""
        defaults = HotkeyConfig()
        for key, chord in (
            ("play", defaults.play),
            ("pause", defaults.pause),
            ("stop", defaults.stop),
        ):
            self._buttons[key].set_chord(chord)
        self._validate()

    def _on_accept(self) -> None:
        """校验并保存。"""
        config = self._build_config()
        if any(issue.is_error for issue in config.validate()):
            self._validate()
            return
        self._result = config
        self.accept()

    def config(self) -> HotkeyConfig:
        """返回对话框中的配置。

        Returns:
            快捷键配置。
        """
        return self._result