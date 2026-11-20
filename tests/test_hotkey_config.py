"""core.hotkey_config 的单元测试。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from core.hotkey_config import (  # noqa: E402
    DEFAULT_PAUSE_HOTKEY,
    DEFAULT_PLAY_HOTKEY,
    DEFAULT_STOP_HOTKEY,
    HotkeyConfig,
    HotkeyConfigError,
)
from core.keys import parse_chord  # noqa: E402


class HotkeyConfigTests(unittest.TestCase):
    """快捷键配置测试。"""

    def test_defaults(self) -> None:
        """默认快捷键应为 Ctrl+Alt+F7/F8/F10。"""
        config = HotkeyConfig()
        self.assertEqual(config.play, DEFAULT_PLAY_HOTKEY)
        self.assertEqual(config.pause, DEFAULT_PAUSE_HOTKEY)
        self.assertEqual(config.stop, DEFAULT_STOP_HOTKEY)
        self.assertIn("F7", config.summary())
        self.assertFalse(config.validate())

    def test_duplicate_is_error(self) -> None:
        """重复快捷键应被拒绝。"""
        config = HotkeyConfig(
            play=parse_chord("Ctrl+Alt+F8"),
            pause=parse_chord("Ctrl+Alt+F8"),
        )
        issues = config.validate()
        self.assertTrue(any(issue.is_error for issue in issues))
        self.assertTrue(any("同一快捷键" in issue.message for issue in issues))

    def test_reserved_combo_is_error(self) -> None:
        """系统保留组合应被拒绝。"""
        config = HotkeyConfig(play=parse_chord("Alt+Tab"))
        issues = config.validate()
        self.assertTrue(any(issue.is_error for issue in issues))
        self.assertTrue(any("不可用" in issue.message for issue in issues))

    def test_single_key_is_warning(self) -> None:
        """单键快捷键应给出警告但不阻止。"""
        config = HotkeyConfig(play=parse_chord("F7"))
        issues = config.validate()
        self.assertFalse(any(issue.is_error for issue in issues))
        self.assertTrue(any(not issue.is_error for issue in issues))

    def test_dict_roundtrip(self) -> None:
        """字典序列化应可往返。"""
        config = HotkeyConfig(
            play=parse_chord("Ctrl+F7"),
            pause=parse_chord("Shift+F8"),
            stop=parse_chord("Alt+F10"),
            enabled=False,
        )
        restored = HotkeyConfig.from_dict(config.to_dict())
        self.assertEqual(restored, config)

    def test_invalid_dict_raises(self) -> None:
        """非法字典应抛出配置错误。"""
        with self.assertRaises(HotkeyConfigError):
            HotkeyConfig.from_dict([])
        with self.assertRaises(HotkeyConfigError):
            HotkeyConfig.from_dict({"play": {"key": "X"}})

    def test_keychord_dict_preserves_special_keys(self) -> None:
        """特殊键应通过规范键名保存，而不是本地化显示名。"""
        config = HotkeyConfig(play=parse_chord("Ctrl+Alt+Space"))
        data = config.to_dict()
        self.assertEqual(data["play"]["key"], "Space")
        self.assertEqual(HotkeyConfig.from_dict(data).play.key, "Space")


if __name__ == "__main__":
    unittest.main()