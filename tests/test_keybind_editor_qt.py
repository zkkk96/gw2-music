"""PySide6 键位设置界面的交互测试。

使用 offscreen 平台运行，不弹出窗口。按键事件使用轻量假对象，直接测试
捕获逻辑；没有安装 PySide6 时整个测试类跳过。
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

try:
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtWidgets import QApplication, QMessageBox

    from ui.keybind_editor import KeybindEditorWindow

    _PYSIDE_IMPORT_ERROR: Exception | None = None
except ImportError as exc:
    _PYSIDE_IMPORT_ERROR = exc

from core.keybinds import KeyBindings  # noqa: E402
from core.keys import KeyChord, parse_chord  # noqa: E402


class FakeKeyEvent:
    """模拟 QKeyEvent 的最小接口，用于直接测试捕获逻辑。"""

    def __init__(
        self,
        key: int,
        native_vk: int = 0,
        modifiers: Qt.KeyboardModifier | None = None,
        text: str = "",
        auto_repeat: bool = False,
    ) -> None:
        """初始化假按键事件。

        Args:
            key: Qt Key 值。
            native_vk: Windows 虚拟键码。
            modifiers: Qt 修饰键标志；None 表示无修饰键。
            text: 事件文本。
            auto_repeat: 是否为自动重复。
        """
        self._key = int(key)
        self._native_vk = native_vk
        self._modifiers = modifiers or Qt.KeyboardModifier.NoModifier
        self._text = text
        self._auto_repeat = auto_repeat

    def key(self) -> int:
        """返回 Qt Key。"""
        return self._key

    def nativeVirtualKey(self) -> int:  # noqa: N802
        """返回 Windows 虚拟键码。"""
        return self._native_vk

    def modifiers(self) -> Qt.KeyboardModifier:
        """返回修饰键状态。"""
        return self._modifiers

    def text(self) -> str:
        """返回事件文本。"""
        return self._text

    def isAutoRepeat(self) -> bool:  # noqa: N802
        """返回是否自动重复。"""
        return self._auto_repeat

    def type(self) -> QEvent.Type:
        """返回事件类型。"""
        return QEvent.Type.KeyPress


@unittest.skipIf(_PYSIDE_IMPORT_ERROR is not None, f"PySide6 未安装: {_PYSIDE_IMPORT_ERROR}")
class KeybindEditorQtTests(unittest.TestCase):
    """Qt 键位设置窗口测试。"""

    @classmethod
    def setUpClass(cls) -> None:
        """创建 QApplication。"""
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        """创建隐藏窗口和临时配置。"""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.profile_path = Path(self.temp_dir.name) / "keybinds.json"
        self.window = KeybindEditorWindow(self.profile_path, show_startup_dialogs=False)

    def tearDown(self) -> None:
        """销毁窗口并清理临时目录。"""
        self.window.capturing = None
        self.window.deleteLater()
        self.app.processEvents()
        self.temp_dir.cleanup()

    def test_initial_binding_texts(self) -> None:
        """默认键位应显示在按钮上。"""
        self.assertEqual(self.window.buttons["note_1"].text(), "1")
        self.assertEqual(self.window.buttons["accidental_1"].text(), "F1")
        self.assertEqual(self.window.buttons["octave_down"].text(), "9")

    def test_rebind_note_with_letter(self) -> None:
        """按下字母键应完成重新绑定。"""
        self.window._begin_capture("note_1")
        self.window._handle_capture_key(
            FakeKeyEvent(Qt.Key.Key_A, native_vk=0x41, text="a")
        )

        self.assertEqual(self.window.bindings.get("note_1"), KeyChord("A"))
        self.assertIsNone(self.window.capturing)
        self.assertEqual(self.window.buttons["note_1"].text(), "A")
        self.assertTrue(self.window.dirty)

    def test_rebind_note_with_shift(self) -> None:
        """按住 Shift 后按键应生成带修饰键的组合。"""
        self.window._begin_capture("note_1")
        self.window._handle_capture_key(
            FakeKeyEvent(
                Qt.Key.Key_1,
                native_vk=0x31,
                modifiers=Qt.KeyboardModifier.ShiftModifier,
                text="!",
            )
        )

        self.assertEqual(self.window.bindings.get("note_1"), parse_chord("Shift+1"))
        self.assertIsNone(self.window.capturing)

    def test_duplicate_key_is_rejected(self) -> None:
        """已被占用的键不得重复绑定。"""
        self.window._begin_capture("note_1")
        self.window._handle_capture_key(
            FakeKeyEvent(Qt.Key.Key_2, native_vk=0x32, text="2")
        )

        self.assertEqual(self.window.bindings.get("note_1"), KeyChord("1"))
        self.assertEqual(self.window.capturing, "note_1")
        self.assertIn("已被", self.window.message_label.text())

    def test_octave_modes_can_share_key(self) -> None:
        """标准八度和长笛八度可以共用同一个键。"""
        self.window._begin_capture("octave_toggle")
        self.window._handle_capture_key(
            FakeKeyEvent(Qt.Key.Key_9, native_vk=0x39, text="9")
        )

        self.assertEqual(self.window.bindings.get("octave_toggle"), KeyChord("9"))
        self.assertIsNone(self.window.capturing)

    def test_escape_cancels_capture(self) -> None:
        """Esc 应取消捕获且不修改键位。"""
        self.window._begin_capture("note_2")
        self.window._handle_capture_key(
            FakeKeyEvent(Qt.Key.Key_Escape, native_vk=0x1B)
        )

        self.assertIsNone(self.window.capturing)
        self.assertEqual(self.window.bindings.get("note_2"), KeyChord("2"))

    def test_reserved_combo_is_rejected(self) -> None:
        """系统保留组合不得被绑定。"""
        self.window._begin_capture("note_1")
        self.window._handle_capture_key(
            FakeKeyEvent(
                Qt.Key.Key_F4,
                native_vk=0x73,
                modifiers=Qt.KeyboardModifier.AltModifier,
            )
        )

        self.assertEqual(self.window.bindings.get("note_1"), KeyChord("1"))
        self.assertEqual(self.window.capturing, "note_1")
        self.assertIn("系统保留", self.window.message_label.text())

    def test_conflict_disables_save_button(self) -> None:
        """导入造成的冲突应禁用保存按钮。"""
        self.window.bindings.set_binding("note_1", KeyChord("2"))
        self.window._refresh_all()

        self.assertFalse(self.window.save_button.isEnabled())

    def test_save_writes_profile(self) -> None:
        """保存后配置文件应存在且可重新读取。"""
        self.window._begin_capture("note_1")
        self.window._handle_capture_key(
            FakeKeyEvent(Qt.Key.Key_A, native_vk=0x41, text="a")
        )
        self.assertTrue(self.window._save())

        self.assertTrue(self.profile_path.exists())
        loaded = KeyBindings.load(self.profile_path)
        self.assertEqual(loaded.get("note_1"), KeyChord("A"))
        self.assertFalse(self.window.dirty)

    def test_reset_restores_defaults(self) -> None:
        """确认恢复默认后应清除修改。"""
        self.window.bindings.set_binding("note_1", KeyChord("A"))
        self.window._refresh_all()

        with mock.patch(
            "ui.keybind_editor.QMessageBox.question",
            return_value=QMessageBox.StandardButton.Yes,
        ):
            self.window._reset_to_defaults()

        self.assertEqual(self.window.bindings.get("note_1"), KeyChord("1"))

    def test_invalid_profile_falls_back_to_defaults(self) -> None:
        """损坏的配置应载入默认键位并记录错误。"""
        self.profile_path.write_text("{broken", encoding="utf-8")
        broken_window = KeybindEditorWindow(
            self.profile_path, show_startup_dialogs=False
        )
        try:
            self.assertIsNotNone(broken_window.load_error)
            self.assertEqual(broken_window.bindings.get("note_1"), KeyChord("1"))
        finally:
            broken_window.capturing = None
            broken_window.deleteLater()
            self.app.processEvents()

    def test_partial_profile_adds_defaults(self) -> None:
        """缺少功能的配置应自动补默认值。"""
        import json

        self.profile_path.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "bindings": {"note_1": {"key": "A", "modifiers": []}},
                }
            ),
            encoding="utf-8",
        )
        partial_window = KeybindEditorWindow(
            self.profile_path, show_startup_dialogs=False
        )
        try:
            self.assertEqual(partial_window.bindings.get("note_1"), KeyChord("A"))
            self.assertEqual(partial_window.bindings.get("note_2"), KeyChord("2"))
            self.assertTrue(partial_window.bindings.load_warnings)
        finally:
            partial_window.capturing = None
            partial_window.deleteLater()
            self.app.processEvents()


if __name__ == "__main__":
    unittest.main()