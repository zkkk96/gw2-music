"""基于 Windows SendInput 的键盘后端。

使用扫描码而不是虚拟键码，避免输入法和键盘布局影响。后端会记录当前按下的
按键，异常时统一释放，降低卡键风险。
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import sys
import time
from typing import Callable

from core.keys import MODIFIER_VK, KeyChord

INPUT_KEYBOARD = 0x0001
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_SCANCODE = 0x0008
MAPVK_VK_TO_VSC = 0

ULONG_PTR = ctypes.c_ulonglong if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_ulong

user32 = ctypes.WinDLL("user32", use_last_error=True)
winmm = ctypes.WinDLL("winmm", use_last_error=True)


class MOUSEINPUT(ctypes.Structure):
    """SendInput 鼠标结构，仅用于保证联合体大小。"""

    _fields_ = (
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    )


class KEYBDINPUT(ctypes.Structure):
    """SendInput 键盘结构。"""

    _fields_ = (
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    )


class HARDWAREINPUT(ctypes.Structure):
    """SendInput 硬件结构，仅用于保证联合体大小。"""

    _fields_ = (
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    )


class _INPUTUNION(ctypes.Union):
    """INPUT 联合体。"""

    _fields_ = (
        ("ki", KEYBDINPUT),
        ("mi", MOUSEINPUT),
        ("hi", HARDWAREINPUT),
    )


class INPUT(ctypes.Structure):
    """SendInput 的 INPUT 结构。"""

    _anonymous_ = ("u",)
    _fields_ = (
        ("type", wintypes.DWORD),
        ("u", _INPUTUNION),
    )


user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT
user32.MapVirtualKeyW.argtypes = (wintypes.UINT, wintypes.UINT)
user32.MapVirtualKeyW.restype = wintypes.UINT
winmm.timeBeginPeriod.argtypes = (wintypes.UINT,)
winmm.timeBeginPeriod.restype = wintypes.UINT
winmm.timeEndPeriod.argtypes = (wintypes.UINT,)
winmm.timeEndPeriod.restype = wintypes.UINT

SendKeyFunction = Callable[[int, bool, bool], None]


class InputError(RuntimeError):
    """发送键盘事件失败。"""


def vk_to_scan(vk: int) -> int:
    """把虚拟键码转换为扫描码。

    Args:
        vk: Windows 虚拟键码。

    Returns:
        扫描码。

    Raises:
        InputError: 键码无法转换。
    """
    scan = user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC)
    if scan == 0:
        raise InputError(f"虚拟键码 0x{vk:02X} 无法转换为扫描码")
    return scan


def send_key(vk: int, key_up: bool, extended: bool = False) -> None:
    """发送一次键盘事件。

    Args:
        vk: Windows 虚拟键码。
        key_up: 是否发送抬起事件。
        extended: 是否使用扩展键标志。

    Raises:
        InputError: SendInput 未能发送事件。
    """
    scan = vk_to_scan(vk)
    flags = KEYEVENTF_SCANCODE
    if extended:
        flags |= KEYEVENTF_EXTENDEDKEY
    if key_up:
        flags |= KEYEVENTF_KEYUP

    event = INPUT(type=INPUT_KEYBOARD)
    event.ki = KEYBDINPUT(
        wVk=0,
        wScan=scan,
        dwFlags=flags,
        time=0,
        dwExtraInfo=0,
    )
    sent = user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(INPUT))
    if sent != 1:
        error_code = ctypes.get_last_error()
        raise InputError(
            f"SendInput 失败，错误码 {error_code}: {ctypes.FormatError(error_code)}"
        )


class SendInputBackend:
    """Windows SendInput 键盘后端。"""

    def __init__(
        self,
        send_function: SendKeyFunction | None = None,
        manage_timer: bool = True,
    ) -> None:
        """初始化后端。

        Args:
            send_function: 自定义发送函数，测试时注入假实现。
            manage_timer: 是否调整系统定时器精度。
        """
        self._send: SendKeyFunction = send_function or send_key
        self._manage_timer = manage_timer
        self._pressed: dict[int, bool] = {}
        self._modifier_refs: dict[int, int] = {}
        self._closed = False
        if manage_timer:
            winmm.timeBeginPeriod(1)

    def press(self, chord: KeyChord) -> None:
        """按下组合键。

        Args:
            chord: 组合键。

        Raises:
            InputError: 后端已关闭或发送失败。
        """
        if self._closed:
            raise InputError("输入后端已关闭")

        try:
            for modifier in chord.modifiers:
                vk = MODIFIER_VK[modifier]
                references = self._modifier_refs.get(vk, 0)
                if references == 0:
                    self._send(vk, False, False)
                self._modifier_refs[vk] = references + 1
                self._pressed[vk] = False
            self._send(chord.vk, False, chord.is_extended)
            self._pressed[chord.vk] = chord.is_extended
        except Exception:
            self.release_all()
            raise

    def release(self, chord: KeyChord) -> None:
        """释放组合键。

        Args:
            chord: 组合键。
        """
        errors: list[str] = []
        try:
            self._send(chord.vk, True, chord.is_extended)
        except Exception as exc:  # noqa: BLE001 - 释放阶段需要尽力完成所有按键
            errors.append(f"释放 0x{chord.vk:02X} 失败: {exc}")
        finally:
            self._pressed.pop(chord.vk, None)

        for modifier in reversed(chord.modifiers):
            vk = MODIFIER_VK[modifier]
            references = self._modifier_refs.get(vk, 0)
            if references > 1:
                self._modifier_refs[vk] = references - 1
                continue
            try:
                self._send(vk, True, False)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"释放修饰键 0x{vk:02X} 失败: {exc}")
            finally:
                self._modifier_refs.pop(vk, None)
                self._pressed.pop(vk, None)

        for message in errors:
            print(f"[警告] {message}", file=sys.stderr)

    def release_all(self) -> None:
        """释放所有仍按下的按键。"""
        for vk, extended in reversed(list(self._pressed.items())):
            try:
                self._send(vk, True, extended)
            except Exception as exc:  # noqa: BLE001
                print(f"[警告] 释放按键 0x{vk:02X} 失败: {exc}", file=sys.stderr)
            finally:
                self._pressed.pop(vk, None)
        self._modifier_refs.clear()

    def tap(self, chord: KeyChord, hold_ms: int) -> None:
        """按下并释放一个组合键。

        Args:
            chord: 组合键。
            hold_ms: 按住时长。
        """
        self.press(chord)
        try:
            time.sleep(max(0, hold_ms) / 1000.0)
        finally:
            self.release(chord)

    def close(self) -> None:
        """释放所有按键并恢复系统定时器精度。"""
        if self._closed:
            return
        self.release_all()
        if self._manage_timer:
            winmm.timeEndPeriod(1)
        self._closed = True

    def __enter__(self) -> "SendInputBackend":
        """进入上下文。"""
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        """退出上下文并关闭后端。"""
        self.close()