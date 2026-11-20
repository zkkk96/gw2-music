"""全局热键监听。

使用 Win32 RegisterHotKey 在独立线程中监听暂停/继续和急停热键。
热键回调线程只负责设置播放器状态，不直接发送按键。
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import sys
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from core.keys import KeyChord

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
PM_NOREMOVE = 0x0000

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

user32.RegisterHotKey.argtypes = (
    wintypes.HWND,
    ctypes.c_int,
    wintypes.UINT,
    wintypes.UINT,
)
user32.RegisterHotKey.restype = wintypes.BOOL
user32.UnregisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int)
user32.UnregisterHotKey.restype = wintypes.BOOL
user32.GetMessageW.argtypes = (
    ctypes.POINTER(wintypes.MSG),
    wintypes.HWND,
    wintypes.UINT,
    wintypes.UINT,
)
user32.GetMessageW.restype = wintypes.BOOL
user32.PeekMessageW.argtypes = (
    ctypes.POINTER(wintypes.MSG),
    wintypes.HWND,
    wintypes.UINT,
    wintypes.UINT,
    wintypes.UINT,
)
user32.PeekMessageW.restype = wintypes.BOOL
user32.PostThreadMessageW.argtypes = (
    wintypes.DWORD,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
)
user32.PostThreadMessageW.restype = wintypes.BOOL
kernel32.GetCurrentThreadId.argtypes = ()
kernel32.GetCurrentThreadId.restype = wintypes.DWORD


def hotkey_register_values(chord: KeyChord) -> tuple[int, int]:
    """把组合键转换为 RegisterHotKey 参数。

    Args:
        chord: 组合键。

    Returns:
        ``(修饰键标志, 虚拟键码)``。
    """
    modifiers = MOD_NOREPEAT
    if "Ctrl" in chord.modifiers:
        modifiers |= MOD_CONTROL
    if "Alt" in chord.modifiers:
        modifiers |= MOD_ALT
    if "Shift" in chord.modifiers:
        modifiers |= MOD_SHIFT
    return modifiers, chord.vk


@dataclass(frozen=True)
class HotkeyBinding:
    """一条全局热键。"""

    hotkey_id: int
    name: str
    chord: KeyChord
    callback: Callable[[], None]


class HotkeyListener(threading.Thread):
    """在独立线程中注册并监听全局热键。"""

    def __init__(self, bindings: Sequence[HotkeyBinding]) -> None:
        """初始化监听器。

        Args:
            bindings: 热键绑定列表。
        """
        super().__init__(name="gw2-hotkeys", daemon=True)
        self._bindings = tuple(bindings)
        self._thread_id = 0
        self._ready = threading.Event()
        self._stop_requested = threading.Event()

    def run(self) -> None:
        """注册热键并进入 Windows 消息循环。"""
        registered: dict[int, HotkeyBinding] = {}
        try:
            for binding in self._bindings:
                modifiers, vk = hotkey_register_values(binding.chord)
                if user32.RegisterHotKey(None, binding.hotkey_id, modifiers, vk):
                    registered[binding.hotkey_id] = binding
                else:
                    error_code = ctypes.get_last_error()
                    print(
                        f"[警告] 无法注册热键 {binding.name} "
                        f"({binding.chord.display})，错误码 {error_code}",
                        file=sys.stderr,
                    )

            self._thread_id = int(kernel32.GetCurrentThreadId())
            message = wintypes.MSG()
            # 先创建线程消息队列，确保 stop() 可以 PostThreadMessage。
            user32.PeekMessageW(ctypes.byref(message), None, 0, 0, PM_NOREMOVE)
            self._ready.set()

            while not self._stop_requested.is_set():
                result = user32.GetMessageW(ctypes.byref(message), None, 0, 0)
                if result == 0:
                    break
                if result == -1:
                    print("[警告] 热键消息循环异常退出", file=sys.stderr)
                    break
                if message.message == WM_HOTKEY:
                    binding = registered.get(int(message.wParam))
                    if binding is None:
                        continue
                    try:
                        binding.callback()
                    except Exception as exc:  # noqa: BLE001 - 热键回调不能终止线程
                        print(f"[警告] 热键回调失败: {exc}", file=sys.stderr)
        finally:
            for hotkey_id in registered:
                user32.UnregisterHotKey(None, hotkey_id)
            self._ready.clear()

    def stop(self, wait_seconds: float = 2.0) -> None:
        """停止监听线程。

        Args:
            wait_seconds: 等待线程退出的秒数。
        """
        self._stop_requested.set()
        if self.is_alive() and self._ready.wait(timeout=wait_seconds):
            user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        self.join(timeout=wait_seconds)