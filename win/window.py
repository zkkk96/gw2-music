"""检测前台窗口是否为激战2。

播放器在发送按键前调用这里，避免把音符打进聊天框或其他程序。
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import os
from dataclasses import dataclass

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
GW2_PROCESS_NAMES = frozenset({"gw2-64.exe", "gw2.exe"})

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

user32.GetForegroundWindow.argtypes = ()
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.GetWindowTextLengthW.argtypes = (wintypes.HWND,)
user32.GetWindowTextLengthW.restype = ctypes.c_int
user32.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
user32.GetWindowTextW.restype = ctypes.c_int

kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = (
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.LPWSTR,
    ctypes.POINTER(wintypes.DWORD),
)
kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
kernel32.CloseHandle.restype = wintypes.BOOL


class WindowFocusError(RuntimeError):
    """前台窗口不是目标游戏。"""


@dataclass(frozen=True)
class WindowInfo:
    """前台窗口信息。"""

    hwnd: int
    title: str
    pid: int
    process_name: str

    @property
    def is_gw2(self) -> bool:
        """返回前台窗口是否属于激战2进程。"""
        return self.process_name.lower() in GW2_PROCESS_NAMES

    def describe(self) -> str:
        """返回适合日志输出的描述。"""
        return f"标题={self.title!r}, 进程={self.process_name!r}, PID={self.pid}"


def _read_process_name(pid: int) -> str:
    """读取进程可执行文件名。

    Args:
        pid: 进程 ID。

    Returns:
        可执行文件名；读取失败时返回空字符串。
    """
    if pid <= 0:
        return ""
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ""
    try:
        buffer = ctypes.create_unicode_buffer(32768)
        size = wintypes.DWORD(len(buffer))
        if not kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return ""
        return os.path.basename(buffer.value)
    finally:
        kernel32.CloseHandle(handle)


def get_foreground_window_info() -> WindowInfo:
    """读取当前前台窗口信息。

    Returns:
        前台窗口信息；无法获取时各字段为空。
    """
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return WindowInfo(hwnd=0, title="", pid=0, process_name="")

    title_length = user32.GetWindowTextLengthW(hwnd)
    title_buffer = ctypes.create_unicode_buffer(max(title_length + 1, 1))
    user32.GetWindowTextW(hwnd, title_buffer, len(title_buffer))

    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    process_name = _read_process_name(pid.value)
    return WindowInfo(
        hwnd=int(hwnd),
        title=title_buffer.value,
        pid=pid.value,
        process_name=process_name,
    )


def ensure_gw2_foreground() -> WindowInfo:
    """确认当前前台窗口属于激战2。

    Returns:
        前台窗口信息。

    Raises:
        WindowFocusError: 前台不是激战2。
    """
    info = get_foreground_window_info()
    if not info.is_gw2:
        raise WindowFocusError(f"前台窗口不是激战2：{info.describe()}")
    return info