"""input.sendinput 的单元测试。

测试使用注入的假发送函数，不产生真实键盘事件。
"""

from __future__ import annotations

import ctypes
import sys
import unittest
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from core.keys import parse_chord  # noqa: E402
from input.sendinput import (  # noqa: E402
    INPUT,
    INPUT_KEYBOARD,
    InputError,
    SendInputBackend,
    vk_to_scan,
)


class SendInputBackendTests(unittest.TestCase):
    """后端按下/释放逻辑测试。"""

    def test_input_structure_size(self) -> None:
        """INPUT 结构大小必须符合 Windows ABI。"""
        expected = 40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28
        self.assertEqual(ctypes.sizeof(INPUT), expected)
        self.assertEqual(INPUT_KEYBOARD, 1)

    def test_vk_to_scan(self) -> None:
        """数字键应能转换为扫描码。"""
        self.assertGreater(vk_to_scan(0x31), 0)

    def test_press_and_release_with_modifiers(self) -> None:
        """修饰键应先按下、后释放。"""
        calls: list[tuple[int, bool, bool]] = []
        backend = SendInputBackend(
            send_function=lambda vk, key_up, extended: calls.append((vk, key_up, extended)),
            manage_timer=False,
        )
        chord = parse_chord("Ctrl+Shift+1")
        backend.press(chord)
        backend.release(chord)

        self.assertEqual(
            calls,
            [
                (0x11, False, False),
                (0x10, False, False),
                (0x31, False, False),
                (0x31, True, False),
                (0x10, True, False),
                (0x11, True, False),
            ],
        )

    def test_overlapping_modifier_chords_use_reference_count(self) -> None:
        """两个和弦共用修饰键时只按下和释放一次。"""
        calls: list[tuple[int, bool, bool]] = []
        backend = SendInputBackend(
            send_function=lambda vk, key_up, extended: calls.append((vk, key_up, extended)),
            manage_timer=False,
        )
        first = parse_chord("Shift+1")
        second = parse_chord("Shift+2")

        backend.press(first)
        backend.press(second)
        backend.release(first)
        backend.release(second)

        self.assertEqual(calls.count((0x10, False, False)), 1)
        self.assertEqual(calls.count((0x10, True, False)), 1)
        self.assertEqual(calls.count((0x31, False, False)), 1)
        self.assertEqual(calls.count((0x32, False, False)), 1)

    def test_release_all_clears_pressed_keys(self) -> None:
        """release_all 应释放所有按键。"""
        calls: list[tuple[int, bool, bool]] = []
        backend = SendInputBackend(
            send_function=lambda vk, key_up, extended: calls.append((vk, key_up, extended)),
            manage_timer=False,
        )
        backend.press(parse_chord("Ctrl+1"))
        backend.release_all()

        self.assertEqual(
            calls,
            [
                (0x11, False, False),
                (0x31, False, False),
                (0x31, True, False),
                (0x11, True, False),
            ],
        )
        self.assertEqual(backend._pressed, {})

    def test_press_error_releases_modifiers(self) -> None:
        """主键发送失败时应释放已经按下的修饰键。"""
        calls: list[tuple[int, bool, bool]] = []

        def fake_send(vk: int, key_up: bool, extended: bool) -> None:
            calls.append((vk, key_up, extended))
            if vk == 0x31 and not key_up:
                raise InputError("模拟失败")

        backend = SendInputBackend(send_function=fake_send, manage_timer=False)
        with self.assertRaises(InputError):
            backend.press(parse_chord("Ctrl+1"))

        self.assertIn((0x11, True, False), calls)

    def test_closed_backend_rejects_press(self) -> None:
        """关闭后的后端应拒绝发送。"""
        backend = SendInputBackend(
            send_function=lambda vk, key_up, extended: None,
            manage_timer=False,
        )
        backend.close()
        with self.assertRaises(InputError):
            backend.press(parse_chord("1"))

    def test_tap_presses_and_releases(self) -> None:
        """tap 应产生按下和抬起。"""
        calls: list[tuple[int, bool, bool]] = []
        backend = SendInputBackend(
            send_function=lambda vk, key_up, extended: calls.append((vk, key_up, extended)),
            manage_timer=False,
        )
        backend.tap(parse_chord("1"), hold_ms=0)
        self.assertEqual(calls, [(0x31, False, False), (0x31, True, False)])


if __name__ == "__main__":
    unittest.main()