"""GW2 乐器按键送达验证脚本（M0）。

目的
----
验证激战2（Guild Wars 2）是否会接收由 SendInput 注入的扫描码按键，
并测量实际发送时间与目标时间的偏差。该脚本只做验证，不包含谱面解析。

使用前请阅读
------------
1. 本脚本只发送按键，不读取、不修改游戏进程。
2. 仅用于验证乐器演奏，不要在挂机、战斗、采集等场景使用。
3. 运行前请装备好游戏内乐器，并确认游戏处于前台。
4. 停止脚本或异常退出时会尝试释放所有已按下的按键。

示例
----
    py -3 spike/send_keys_spike.py
    py -3 spike/send_keys_spike.py --keys "1 2 3 4 5 6 7 8" --interval-ms 400
    py -3 spike/send_keys_spike.py --dry-run --countdown 1
"""

from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wintypes
import math
import os
import sys
import time

# ---------------------------------------------------------------------------
# Win32 常量与函数声明
# ---------------------------------------------------------------------------

INPUT_KEYBOARD = 0x0001
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_SCANCODE = 0x0008
MAPVK_VK_TO_VSC = 0

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

GW2_PROCESS_NAMES = frozenset({"gw2-64.exe", "gw2.exe"})

# ULONG_PTR 在 32 位与 64 位系统上宽度不同，必须按当前解释器位数选择。
ULONG_PTR = ctypes.c_ulonglong if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_ulong

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
winmm = ctypes.WinDLL("winmm", use_last_error=True)


class MOUSEINPUT(ctypes.Structure):
    """SendInput 的鼠标输入结构，仅用于保证 INPUT 联合体大小正确。"""

    _fields_ = (
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    )


class KEYBDINPUT(ctypes.Structure):
    """SendInput 的键盘输入结构。"""

    _fields_ = (
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    )


class HARDWAREINPUT(ctypes.Structure):
    """SendInput 的硬件输入结构，仅用于保证 INPUT 联合体大小正确。"""

    _fields_ = (
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    )


class _INPUTUNION(ctypes.Union):
    """INPUT 结构中的输入联合体。"""

    _fields_ = (
        ("ki", KEYBDINPUT),
        ("mi", MOUSEINPUT),
        ("hi", HARDWAREINPUT),
    )


class INPUT(ctypes.Structure):
    """SendInput 使用的 INPUT 结构。"""

    _anonymous_ = ("u",)
    _fields_ = (
        ("type", wintypes.DWORD),
        ("u", _INPUTUNION),
    )


user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT

user32.MapVirtualKeyW.argtypes = (wintypes.UINT, wintypes.UINT)
user32.MapVirtualKeyW.restype = wintypes.UINT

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

winmm.timeBeginPeriod.argtypes = (wintypes.UINT,)
winmm.timeBeginPeriod.restype = wintypes.UINT

winmm.timeEndPeriod.argtypes = (wintypes.UINT,)
winmm.timeEndPeriod.restype = wintypes.UINT


# ---------------------------------------------------------------------------
# 键位表
# ---------------------------------------------------------------------------

# 只收录验证阶段需要的按键。数字键对应游戏内乐器音阶 1-8，
# F1-F5 对应变化音，后续会由 profiles/instruments.json 配置替代。
_KEY_VK: dict[str, int] = {}

for _digit in "0123456789":
    _KEY_VK[_digit] = ord(_digit)

for _letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
    _KEY_VK[_letter] = ord(_letter)

for _index in range(1, 13):
    # VK_F1 = 0x70
    _KEY_VK[f"F{_index}"] = 0x6F + _index


# ---------------------------------------------------------------------------
# 数据结构
# ---------------------------------------------------------------------------


class WindowInfo:
    """当前前台窗口的信息。"""

    def __init__(self, hwnd: int, title: str, pid: int, process_name: str) -> None:
        """初始化窗口信息。

        Args:
            hwnd: 窗口句柄。
            title: 窗口标题。
            pid: 窗口所属进程 ID。
            process_name: 进程可执行文件名，例如 Gw2-64.exe。
        """
        self.hwnd = hwnd
        self.title = title
        self.pid = pid
        self.process_name = process_name

    def is_gw2(self) -> bool:
        """判断该窗口是否属于激战2进程。

        Returns:
            进程名为 GW2 可执行文件时返回 True，否则返回 False。
        """
        return self.process_name.lower() in GW2_PROCESS_NAMES

    def describe(self) -> str:
        """返回便于日志输出的窗口描述。

        Returns:
            包含标题、进程名和进程 ID 的字符串。
        """
        return f"标题={self.title!r}, 进程={self.process_name!r}, PID={self.pid}"


# ---------------------------------------------------------------------------
# 窗口与进程
# ---------------------------------------------------------------------------


def _read_process_name(pid: int) -> str:
    """读取指定进程的可执行文件名。

    Args:
        pid: 目标进程 ID。

    Returns:
        可执行文件名（不含路径）；读取失败时返回空字符串。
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
    """获取当前前台窗口及其进程信息。

    Returns:
        前台窗口信息；无法获取窗口句柄时返回空字段的 WindowInfo。
    """
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return WindowInfo(0, "", 0, "")

    title_length = user32.GetWindowTextLengthW(hwnd)
    title_buffer = ctypes.create_unicode_buffer(max(title_length + 1, 1))
    user32.GetWindowTextW(hwnd, title_buffer, len(title_buffer))

    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    process_name = _read_process_name(pid.value)

    return WindowInfo(hwnd=hwnd, title=title_buffer.value, pid=pid.value, process_name=process_name)


def ensure_target_window(require_gw2: bool) -> WindowInfo:
    """确认当前前台窗口符合发送条件。

    Args:
        require_gw2: 为 True 时要求前台窗口属于激战2进程。

    Returns:
        当前前台窗口信息。

    Raises:
        RuntimeError: 前台窗口不是激战2，且 require_gw2 为 True。
    """
    info = get_foreground_window_info()
    if require_gw2 and not info.is_gw2():
        raise RuntimeError(f"前台窗口不是激战2，已中止。当前窗口: {info.describe()}")
    return info


# ---------------------------------------------------------------------------
# 按键发送
# ---------------------------------------------------------------------------


def vk_to_scan(vk: int) -> int:
    """把虚拟键码转换为硬件扫描码。

    Args:
        vk: Windows 虚拟键码。

    Returns:
        对应的扫描码。

    Raises:
        ValueError: 该虚拟键码无法转换为扫描码。
    """
    scan = user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC)
    if scan == 0:
        raise ValueError(f"虚拟键码 0x{vk:02X} 无法转换为扫描码")
    return scan


def send_key(vk: int, key_up: bool, extended: bool = False) -> None:
    """通过 SendInput 发送一次键盘按下或抬起事件。

    Args:
        vk: Windows 虚拟键码。
        key_up: 为 True 时发送抬起事件，否则发送按下事件。
        extended: 是否标记为扩展键（方向键、小键盘部分按键等）。

    Raises:
        OSError: SendInput 未成功发送事件。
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
        raise OSError(f"SendInput 失败，错误码 {error_code}: {ctypes.FormatError(error_code)}")


def release_keys(pressed: set[int]) -> None:
    """释放所有已记录为按下的按键。

    Args:
        pressed: 已按下按键的虚拟键码集合。函数执行后集合会被清空。
    """
    for vk in list(pressed):
        try:
            send_key(vk, key_up=True)
        except OSError as exc:
            print(f"[警告] 释放按键 0x{vk:02X} 失败: {exc}", file=sys.stderr)
        finally:
            pressed.discard(vk)


# ---------------------------------------------------------------------------
# 参数解析与时间控制
# ---------------------------------------------------------------------------


def parse_key_tokens(raw: str) -> list[str]:
    """把命令行参数解析为按键名称列表。

    支持空格或逗号分隔，也支持连续字符串，例如 "12345678"。

    Args:
        raw: 原始按键参数。

    Returns:
        规范化后的按键名称列表，例如 ["1", "2", "F1"]。

    Raises:
        ValueError: 存在无法识别的按键名称。
    """
    tokens: list[str] = []
    for part in raw.replace(",", " ").split():
        upper_part = part.upper()
        if upper_part in _KEY_VK:
            tokens.append(upper_part)
            continue

        # 允许 "1234" 或 "asdf" 这类连续写法。
        for char in upper_part:
            if char not in _KEY_VK:
                raise ValueError(f"无法识别的按键: {char!r}（来自 {part!r}）")
            tokens.append(char)

    if not tokens:
        raise ValueError("按键列表为空")
    return tokens


def sleep_until(deadline: float) -> None:
    """等待到指定的 perf_counter 时间点。

    Args:
        deadline: 目标时间，单位为秒，基于 time.perf_counter()。
    """
    while True:
        remaining = deadline - time.perf_counter()
        if remaining <= 0:
            return
        if remaining > 0.002:
            time.sleep(remaining - 0.0015)
        else:
            # 最后约 2 毫秒自旋，降低 sleep 粒度带来的抖动。
            time.sleep(0)


def _print_timing_stats(deviations: list[float]) -> None:
    """输出发送时间偏差统计。

    Args:
        deviations: 每个音符实际发送时间减去目标时间的值，单位为秒。
    """
    if not deviations:
        return

    milliseconds = [value * 1000.0 for value in deviations]
    absolute = [abs(value) for value in milliseconds]
    average = sum(milliseconds) / len(milliseconds)
    average_absolute = sum(absolute) / len(absolute)
    maximum = max(absolute)
    variance = sum((value - average) ** 2 for value in milliseconds) / len(milliseconds)
    stddev = math.sqrt(variance)

    print()
    print(f"发送音符数: {len(milliseconds)}")
    print(f"平均偏差: {average:+.2f} ms")
    print(f"平均绝对偏差: {average_absolute:.2f} ms")
    print(f"最大绝对偏差: {maximum:.2f} ms")
    print(f"标准差: {stddev:.2f} ms")


def build_argument_parser() -> argparse.ArgumentParser:
    """创建命令行参数解析器。

    Returns:
        配置完成的 ArgumentParser。
    """
    parser = argparse.ArgumentParser(description="GW2 乐器按键送达验证脚本（M0）")
    parser.add_argument(
        "--keys",
        default="12345678",
        help="要发送的按键，空格或逗号分隔，默认 12345678",
    )
    parser.add_argument(
        "--interval-ms",
        type=int,
        default=400,
        help="相邻音符按下事件的间隔，单位毫秒，默认 400",
    )
    parser.add_argument(
        "--hold-ms",
        type=int,
        default=40,
        help="每个按键按住的时长，单位毫秒，默认 40",
    )
    parser.add_argument(
        "--countdown",
        type=int,
        default=5,
        help="开始前的倒计时秒数，默认 5",
    )
    parser.add_argument(
        "--allow-any-window",
        action="store_true",
        help="不检查前台窗口是否为激战2，仅用于在记事本等程序中测试",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="只打印计划，不实际发送按键",
    )
    return parser


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------


def run(args: argparse.Namespace) -> int:
    """执行按键验证流程。

    Args:
        args: 命令行参数。

    Returns:
        进程退出码，0 表示正常结束，1 表示参数或运行错误。
    """
    if args.interval_ms <= args.hold_ms:
        print("错误: --interval-ms 必须大于 --hold-ms", file=sys.stderr)
        return 1

    try:
        tokens = parse_key_tokens(args.keys)
    except ValueError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1

    interval_seconds = args.interval_ms / 1000.0
    hold_seconds = args.hold_ms / 1000.0
    require_gw2 = not args.allow_any_window

    print("GW2 乐器按键送达验证")
    print(f"按键序列: {' '.join(tokens)}")
    print(f"间隔: {args.interval_ms} ms, 按住: {args.hold_ms} ms, 倒计时: {args.countdown} s")
    if args.dry_run:
        print("模式: dry-run（不会发送任何按键）")
    print()

    current = get_foreground_window_info()
    print(f"当前前台窗口: {current.describe() or '无法获取'}")
    print("请在倒计时结束前切换到游戏窗口，并确保乐器已装备。")
    print()

    for remaining in range(args.countdown, 0, -1):
        print(f"{remaining} 秒后开始...")
        time.sleep(1)

    pressed: set[int] = set()
    deviations: list[float] = []

    winmm.timeBeginPeriod(1)
    try:
        if not args.dry_run:
            target = ensure_target_window(require_gw2)
            print(f"目标窗口: {target.describe()}")
        else:
            target = get_foreground_window_info()
            print(f"当前窗口: {target.describe() or '无法获取'}")

        start_time = time.perf_counter()
        for index, token in enumerate(tokens):
            deadline = start_time + index * interval_seconds
            sleep_until(deadline)

            if not args.dry_run:
                # 播放期间失焦会立刻中止，避免把按键送进聊天框或其他程序。
                ensure_target_window(require_gw2)

            actual_time = time.perf_counter()
            deviations.append(actual_time - deadline)

            vk = _KEY_VK[token]
            if args.dry_run:
                print(f"[{index + 1:02d}] 键 {token}: 计划发送，偏差 {(actual_time - deadline) * 1000:+.2f} ms")
            else:
                send_key(vk, key_up=False)
                pressed.add(vk)
                print(f"[{index + 1:02d}] 键 {token}: 已按下，偏差 {(actual_time - deadline) * 1000:+.2f} ms")

            sleep_until(deadline + hold_seconds)
            if not args.dry_run:
                send_key(vk, key_up=True)
                pressed.discard(vk)

    except RuntimeError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\n已中断。", file=sys.stderr)
        return 130
    finally:
        release_keys(pressed)
        winmm.timeEndPeriod(1)

    _print_timing_stats(deviations)
    print()
    print("验证结束。请记录:")
    print("1. 游戏内是否听到了 8 个清晰的音符；")
    print("2. 是否有漏音、连音或按键卡住；")
    print("3. 控制台的最大绝对偏差。")
    return 0


def main() -> int:
    """脚本入口。

    Returns:
        进程退出码。
    """
    if sys.platform != "win32":
        print("错误: 本脚本只支持 Windows。", file=sys.stderr)
        return 1

    parser = build_argument_parser()
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())