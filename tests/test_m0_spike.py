"""M0 验证脚本的单元测试。

运行方式:

    py -3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import ctypes
import sys
import unittest
from pathlib import Path

# 让测试可以直接导入 spike 目录下的脚本。
_SPIKE_DIR = Path(__file__).resolve().parent.parent / "spike"
if str(_SPIKE_DIR) not in sys.path:
    sys.path.insert(0, str(_SPIKE_DIR))

import send_keys_spike as spike  # noqa: E402


class ParseKeyTokensTests(unittest.TestCase):
    """按键参数解析测试。"""

    def test_parses_space_separated_keys(self) -> None:
        """空格分隔的按键应被正确解析。"""
        self.assertEqual(spike.parse_key_tokens("1 2 3"), ["1", "2", "3"])

    def test_parses_compact_digits(self) -> None:
        """连续数字应拆分为单个按键。"""
        self.assertEqual(spike.parse_key_tokens("12345678"), list("12345678"))

    def test_parses_function_keys_case_insensitively(self) -> None:
        """功能键应支持大小写混写。"""
        self.assertEqual(spike.parse_key_tokens("f1 F5"), ["F1", "F5"])

    def test_rejects_unknown_key(self) -> None:
        """无法识别的按键应抛出 ValueError。"""
        with self.assertRaises(ValueError):
            spike.parse_key_tokens("1 ? 3")

    def test_rejects_empty_input(self) -> None:
        """空输入应抛出 ValueError。"""
        with self.assertRaises(ValueError):
            spike.parse_key_tokens("   ")


class InputStructureTests(unittest.TestCase):
    """SendInput 结构体布局测试。"""

    def test_input_size_matches_windows_abi(self) -> None:
        """INPUT 结构大小必须与 Windows ABI 一致。"""
        expected_size = 40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28
        self.assertEqual(ctypes.sizeof(spike.INPUT), expected_size)

    def test_keyboard_event_fields_roundtrip(self) -> None:
        """键盘事件字段应能正确写入并读回。"""
        event = spike.INPUT(type=spike.INPUT_KEYBOARD)
        event.ki = spike.KEYBDINPUT(
            wVk=0,
            wScan=0x02,
            dwFlags=spike.KEYEVENTF_SCANCODE,
            time=0,
            dwExtraInfo=0,
        )
        self.assertEqual(event.type, spike.INPUT_KEYBOARD)
        self.assertEqual(event.ki.wScan, 0x02)
        self.assertEqual(event.ki.dwFlags, spike.KEYEVENTF_SCANCODE)


class ScanCodeTests(unittest.TestCase):
    """扫描码转换测试。"""

    def test_digit_scan_codes_are_available(self) -> None:
        """数字 1-8 必须能转换为扫描码。"""
        for digit in "12345678":
            vk = spike._KEY_VK[digit]
            self.assertGreater(spike.vk_to_scan(vk), 0)

    def test_function_key_scan_codes_are_available(self) -> None:
        """F1-F5 必须能转换为扫描码。"""
        for index in range(1, 6):
            vk = spike._KEY_VK[f"F{index}"]
            self.assertGreater(spike.vk_to_scan(vk), 0)


if __name__ == "__main__":
    unittest.main()