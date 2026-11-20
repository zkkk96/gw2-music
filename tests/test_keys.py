"""core.keys 的单元测试。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from core.keys import (  # noqa: E402
    EXTENDED_VKS,
    KEY_NAME_TO_VK,
    VK_TO_KEY_NAME,
    KeyChord,
    KeyChordError,
    canonicalize_key_name,
    key_name_from_vk,
    parse_chord,
)


class ParseChordTests(unittest.TestCase):
    """组合键解析测试。"""

    def test_parses_single_key(self) -> None:
        """单键应能解析。"""
        chord = parse_chord("F1")
        self.assertEqual(chord.key, "F1")
        self.assertEqual(chord.modifiers, ())
        self.assertEqual(chord.display, "F1")

    def test_parses_modifiers_in_canonical_order(self) -> None:
        """修饰键应按 Ctrl、Alt、Shift 排序。"""
        chord = parse_chord("shift+ctrl+1")
        self.assertEqual(chord.modifiers, ("Ctrl", "Shift"))
        self.assertEqual(chord.display, "Ctrl+Shift+1")

    def test_parses_aliases(self) -> None:
        """别名应转换为规范名称。"""
        self.assertEqual(parse_chord("escape").key, "Esc")
        self.assertEqual(parse_chord("spacebar").key, "Space")
        self.assertEqual(parse_chord("numpad1").key, "Num1")

    def test_rejects_empty(self) -> None:
        """空字符串应被拒绝。"""
        with self.assertRaises(KeyChordError):
            parse_chord("   ")

    def test_rejects_empty_part(self) -> None:
        """缺少主键或修饰键应被拒绝。"""
        with self.assertRaises(KeyChordError):
            parse_chord("Ctrl+")
        with self.assertRaises(KeyChordError):
            parse_chord("+1")

    def test_rejects_duplicate_modifier(self) -> None:
        """重复修饰键应被拒绝。"""
        with self.assertRaises(KeyChordError):
            parse_chord("Ctrl+Ctrl+1")

    def test_rejects_unknown_key(self) -> None:
        """未知按键应被拒绝。"""
        with self.assertRaises(KeyChordError):
            canonicalize_key_name("NotAKey")


class KeyChordTests(unittest.TestCase):
    """组合键模型测试。"""

    def test_normalizes_lowercase_letter(self) -> None:
        """小写字母应规范化为大写。"""
        self.assertEqual(KeyChord("a").key, "A")

    def test_vk_mapping(self) -> None:
        """常见按键的虚拟键码应正确。"""
        self.assertEqual(KeyChord("1").vk, 0x31)
        self.assertEqual(KeyChord("A").vk, 0x41)
        self.assertEqual(KeyChord("F1").vk, 0x70)
        self.assertEqual(KeyChord("Num1").vk, 0x61)
        self.assertEqual(KeyChord(";").vk, 0xBA)

    def test_extended_keys(self) -> None:
        """方向键与小键盘除号应标记为扩展键。"""
        self.assertTrue(KeyChord("Left").is_extended)
        self.assertTrue(KeyChord("Delete").is_extended)
        self.assertTrue(KeyChord("NumDivide").is_extended)
        self.assertFalse(KeyChord("1").is_extended)

    def test_press_and_release_plan(self) -> None:
        """修饰键应先按下、后释放。"""
        chord = KeyChord("1", ("Ctrl", "Shift"))
        self.assertEqual(
            chord.press_plan(),
            ((0x11, False), (0x10, False), (0x31, False)),
        )
        self.assertEqual(
            chord.release_plan(),
            ((0x31, False), (0x10, False), (0x11, False)),
        )

    def test_display_localizes_special_keys(self) -> None:
        """特殊键应显示为中文名称。"""
        self.assertEqual(KeyChord("Space").display, "空格")
        self.assertEqual(KeyChord("Num1").display, "小键盘1")
        self.assertEqual(KeyChord("Left").display, "左方向")

    def test_dict_roundtrip(self) -> None:
        """字典序列化应可往返。"""
        chord = parse_chord("Alt+Shift+F5")
        restored = KeyChord.from_dict(chord.to_dict())
        self.assertEqual(restored, chord)

    def test_rejects_bad_dict(self) -> None:
        """非法字典应被拒绝。"""
        with self.assertRaises(KeyChordError):
            KeyChord.from_dict([])
        with self.assertRaises(KeyChordError):
            KeyChord.from_dict({"modifiers": []})
        with self.assertRaises(KeyChordError):
            KeyChord.from_dict({"key": "1", "modifiers": "Ctrl"})


class KeyTableViewTests(unittest.TestCase):
    """键名与虚拟键码映射表测试。"""

    def test_vk_names_are_unique(self) -> None:
        """虚拟键码到键名的映射不应有重复覆盖。"""
        self.assertEqual(len(VK_TO_KEY_NAME), len(KEY_NAME_TO_VK))

    def test_key_name_from_vk(self) -> None:
        """虚拟键码应能转换回键名。"""
        self.assertEqual(key_name_from_vk(0x31), "1")
        self.assertEqual(key_name_from_vk(0x70), "F1")
        self.assertIsNone(key_name_from_vk(0xFFFF))

    def test_extended_set_contains_arrows(self) -> None:
        """扩展键集合应包含四个方向键。"""
        for vk in (0x25, 0x26, 0x27, 0x28):
            self.assertIn(vk, EXTENDED_VKS)


if __name__ == "__main__":
    unittest.main()