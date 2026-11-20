"""快捷键设置对话框的测试。"""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

try:
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtWidgets import QApplication

    from core.hotkey_config import HotkeyConfig
    from core.keys import parse_chord
    from ui.hotkey_dialog import (
        HotkeyDialog,
        key_name_from_qt_event,
        modifiers_from_qt_event,
    )

    _IMPORT_ERROR: Exception | None = None
except ImportError as exc:
    _IMPORT_ERROR = exc


@unittest.skipIf(_IMPORT_ERROR is not None, f"依赖未安装: {_IMPORT_ERROR}")
class HotkeyDialogTests(unittest.TestCase):
    """快捷键对话框测试。"""

    @classmethod
    def setUpClass(cls) -> None:
        """创建 QApplication。"""
        cls.app = QApplication.instance() or QApplication([])

    def test_initial_values(self) -> None:
        """对话框应显示当前快捷键。"""
        dialog = HotkeyDialog(HotkeyConfig())
        try:
            self.assertEqual(dialog._buttons["play"].text(), "Ctrl+Alt+F7")
            self.assertEqual(dialog._buttons["pause"].text(), "Ctrl+Alt+F8")
            self.assertEqual(dialog._buttons["stop"].text(), "Ctrl+Alt+F10")
            self.assertTrue(dialog.save_button.isEnabled())
        finally:
            dialog.deleteLater()

    def test_duplicate_disables_save(self) -> None:
        """重复快捷键应禁用保存。"""
        dialog = HotkeyDialog(HotkeyConfig())
        try:
            dialog._buttons["play"].set_chord(parse_chord("Ctrl+Alt+F8"))
            dialog._validate()
            self.assertFalse(dialog.save_button.isEnabled())
            self.assertIn("错误", dialog.issue_label.text())
        finally:
            dialog.deleteLater()

    def test_reserved_disables_save(self) -> None:
        """系统保留组合应禁用保存。"""
        dialog = HotkeyDialog(HotkeyConfig())
        try:
            dialog._buttons["play"].set_chord(parse_chord("Alt+Tab"))
            dialog._validate()
            self.assertFalse(dialog.save_button.isEnabled())
        finally:
            dialog.deleteLater()

    def test_reset_defaults(self) -> None:
        """恢复默认应回到 Ctrl+Alt+F7/F8/F10。"""
        dialog = HotkeyDialog(
            HotkeyConfig(
                play=parse_chord("Ctrl+F7"),
                pause=parse_chord("Shift+F8"),
                stop=parse_chord("Alt+F10"),
            )
        )
        try:
            dialog._reset_defaults()
            config = dialog._build_config()
            self.assertEqual(config.play, parse_chord("Ctrl+Alt+F7"))
            self.assertEqual(config.pause, parse_chord("Ctrl+Alt+F8"))
            self.assertEqual(config.stop, parse_chord("Ctrl+Alt+F10"))
        finally:
            dialog.deleteLater()

    def test_qt_event_mapping(self) -> None:
        """Qt 按键事件应映射为规范键名和修饰键。"""
        event = QKeyEvent(
            QEvent.Type.KeyPress,
            int(Qt.Key.Key_F7),
            Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier,
            "F7",
        )
        self.assertEqual(key_name_from_qt_event(event), "F7")
        self.assertEqual(modifiers_from_qt_event(event), ("Ctrl", "Alt"))


if __name__ == "__main__":
    unittest.main()