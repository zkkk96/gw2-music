"""键位设置界面的交互测试。

测试直接调用事件处理函数，不依赖真实键盘输入。窗口会被隐藏，避免测试时
弹出界面。
"""

from __future__ import annotations

import json
import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest import mock

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from core.keybinds import KeyBindings  # noqa: E402
from core.keys import KeyChord, parse_chord  # noqa: E402
from ui.keybind_editor_tk import KeybindEditorApp  # noqa: E402


def make_event(keysym: str, keycode: int, state: int = 0) -> tk.Event:
    """构造一个 Tk 按键事件。

    Args:
        keysym: Tk keysym，例如 ``a`` 或 ``Shift_L``。
        keycode: Windows 虚拟键码。
        state: Tk 修饰键状态位。

    Returns:
        可用于事件处理函数的 Event 对象。
    """
    event = tk.Event()
    event.keysym = keysym
    event.keycode = keycode
    event.state = state
    return event


class KeybindEditorTests(unittest.TestCase):
    """键位设置窗口测试。"""

    def setUp(self) -> None:
        """创建隐藏窗口和临时配置。"""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.profile_path = Path(self.temp_dir.name) / "keybinds.json"
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = KeybindEditorApp(self.root, self.profile_path)

    def tearDown(self) -> None:
        """销毁窗口并清理临时目录。"""
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        self.temp_dir.cleanup()

    def test_initial_binding_texts(self) -> None:
        """默认键位应显示在按钮上。"""
        self.assertEqual(self.app.buttons["note_1"].cget("text"), "1")
        self.assertEqual(self.app.buttons["accidental_1"].cget("text"), "F1")
        self.assertEqual(self.app.buttons["octave_down"].cget("text"), "9")

    def test_rebind_note_with_letter(self) -> None:
        """按下字母键应完成重新绑定。"""
        self.app._begin_capture("note_1")
        self.app._on_key_press(make_event("a", 65))

        self.assertEqual(self.app.bindings.get("note_1"), KeyChord("A"))
        self.assertIsNone(self.app.capturing)
        self.assertEqual(self.app.buttons["note_1"].cget("text"), "A")
        self.assertTrue(self.app.dirty)

    def test_rebind_note_with_shift(self) -> None:
        """按住 Shift 后按键应生成带修饰键的组合。"""
        self.app._begin_capture("note_1")
        self.app._on_key_press(make_event("Shift_L", 16))
        self.app._on_key_press(make_event("exclam", 49, state=0x0001))

        self.assertEqual(self.app.bindings.get("note_1"), parse_chord("Shift+1"))
        self.assertIsNone(self.app.capturing)

    def test_duplicate_key_is_rejected(self) -> None:
        """已被占用的键不得重复绑定。"""
        self.app._begin_capture("note_1")
        self.app._on_key_press(make_event("2", 50))

        self.assertEqual(self.app.bindings.get("note_1"), KeyChord("1"))
        self.assertEqual(self.app.capturing, "note_1")
        self.assertIn("已被", self.app.message_var.get())

    def test_escape_cancels_capture(self) -> None:
        """Esc 应取消捕获且不修改键位。"""
        self.app._begin_capture("note_2")
        self.app._on_key_press(make_event("Escape", 27))

        self.assertIsNone(self.app.capturing)
        self.assertEqual(self.app.bindings.get("note_2"), KeyChord("2"))

    def test_reserved_combo_is_rejected(self) -> None:
        """系统保留组合不得被绑定。"""
        self.app._begin_capture("note_1")
        self.app._on_key_press(make_event("F4", 115, state=0x20000))

        self.assertEqual(self.app.bindings.get("note_1"), KeyChord("1"))
        self.assertEqual(self.app.capturing, "note_1")
        self.assertIn("系统保留", self.app.message_var.get())

    def test_conflict_disables_save_button(self) -> None:
        """导入造成的冲突应禁用保存按钮。"""
        self.app.bindings.set_binding("note_1", KeyChord("2"))
        self.app._refresh_all()

        self.assertIn("disabled", self.app.save_button.state())

    def test_save_writes_profile(self) -> None:
        """保存后配置文件应存在且可重新读取。"""
        self.app._begin_capture("note_1")
        self.app._on_key_press(make_event("a", 65))
        self.assertTrue(self.app._save())

        self.assertTrue(self.profile_path.exists())
        loaded = KeyBindings.load(self.profile_path)
        self.assertEqual(loaded.get("note_1"), KeyChord("A"))
        self.assertFalse(self.app.dirty)

    def test_reset_requires_confirmation_and_restores_defaults(self) -> None:
        """确认恢复默认后应清除修改。"""
        self.app.bindings.set_binding("note_1", KeyChord("A"))
        self.app._refresh_all()

        with mock.patch("ui.keybind_editor_tk.messagebox.askyesno", return_value=True):
            self.app._reset_to_defaults()

        self.assertEqual(self.app.bindings.get("note_1"), KeyChord("1"))
        # 原配置本来就是默认值，恢复默认后与文件一致，因此没有未保存修改。
        self.assertFalse(self.app.dirty)

    def test_invalid_profile_falls_back_to_defaults(self) -> None:
        """损坏的配置应载入默认键位并记录错误。"""
        self.root.destroy()
        self.profile_path.write_text("{broken", encoding="utf-8")
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = KeybindEditorApp(self.root, self.profile_path)

        self.assertIsNotNone(self.app.load_error)
        self.assertEqual(self.app.bindings.get("note_1"), KeyChord("1"))

    def test_partial_profile_adds_defaults(self) -> None:
        """缺少功能的配置应自动补默认值。"""
        self.root.destroy()
        self.profile_path.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "bindings": {"note_1": {"key": "A", "modifiers": []}},
                }
            ),
            encoding="utf-8",
        )
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = KeybindEditorApp(self.root, self.profile_path)

        self.assertEqual(self.app.bindings.get("note_1"), KeyChord("A"))
        self.assertEqual(self.app.bindings.get("note_2"), KeyChord("2"))
        self.assertTrue(self.app.bindings.load_warnings)


if __name__ == "__main__":
    unittest.main()