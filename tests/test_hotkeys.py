"""win.window 与 win.hotkeys 的单元测试。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from core.keys import parse_chord  # noqa: E402
from win.window import WindowInfo  # noqa: E402

try:
    from win.hotkeys import (  # noqa: E402
        MOD_ALT,
        MOD_CONTROL,
        MOD_NOREPEAT,
        MOD_SHIFT,
        hotkey_register_values,
    )
except ImportError:  # pragma: no cover - 非 Windows 环境
    hotkey_register_values = None


class WindowInfoTests(unittest.TestCase):
    """前台窗口信息测试。"""

    def test_detects_gw2_process_names(self) -> None:
        """应识别 gw2-64.exe 和 gw2.exe。"""
        self.assertTrue(WindowInfo(1, "Guild Wars 2", 100, "Gw2-64.exe").is_gw2)
        self.assertTrue(WindowInfo(1, "Guild Wars 2", 100, "gw2.exe").is_gw2)
        self.assertFalse(WindowInfo(1, "Chrome", 100, "chrome.exe").is_gw2)

    def test_describe_contains_process(self) -> None:
        """描述文本应包含进程名。"""
        info = WindowInfo(1, "Test", 42, "gw2-64.exe")
        self.assertIn("gw2-64.exe", info.describe())


@unittest.skipIf(hotkey_register_values is None, "热键模块不可用")
class HotkeyTests(unittest.TestCase):
    """热键参数测试。"""

    def test_ctrl_alt_function_key(self) -> None:
        """Ctrl+Alt+F10 应转换为对应标志和键码。"""
        modifiers, vk = hotkey_register_values(parse_chord("Ctrl+Alt+F10"))
        self.assertEqual(modifiers & MOD_CONTROL, MOD_CONTROL)
        self.assertEqual(modifiers & MOD_ALT, MOD_ALT)
        self.assertEqual(modifiers & MOD_NOREPEAT, MOD_NOREPEAT)
        self.assertEqual(vk, 0x79)

    def test_shift_key(self) -> None:
        """Shift+F8 应包含 Shift 标志。"""
        modifiers, vk = hotkey_register_values(parse_chord("Shift+F8"))
        self.assertEqual(modifiers & MOD_SHIFT, MOD_SHIFT)
        self.assertEqual(vk, 0x77)

    def test_plain_key(self) -> None:
        """单键热键也应带 NOREPEAT。"""
        modifiers, vk = hotkey_register_values(parse_chord("F10"))
        self.assertEqual(modifiers, MOD_NOREPEAT)
        self.assertEqual(vk, 0x79)


if __name__ == "__main__":
    unittest.main()