"""按 keybinds.json 发送按键的验证脚本。

用途:
    读取用户在键位设置界面保存的自定义键位，按功能 ID 依次发送按键。
    可在记事本或 key_probe.py 中验证改键是否生效。

示例:
    # 查看当前配置
    py -3 spike/send_profile_spike.py --dry-run --countdown 0 --functions all

    # 在记事本中验证音阶 1-8
    py -3 spike/send_profile_spike.py --allow-any-window --functions notes
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
for _path in (_PROJECT_ROOT, _PROJECT_ROOT / "spike"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import send_keys_spike as spike  # noqa: E402
from core.keybinds import (  # noqa: E402
    FUNCTION_BY_ID,
    FUNCTIONS,
    KeyBindings,
    KeyBindingsError,
    default_profile_path,
)
from core.keys import KeyChord  # noqa: E402

SELECTORS: dict[str, tuple[str, ...]] = {
    "notes": tuple(f"note_{index}" for index in range(1, 9)),
    "accidentals": tuple(f"accidental_{index}" for index in range(1, 6)),
    "octaves": ("octave_down", "octave_up"),
    "all": tuple(function.function_id for function in FUNCTIONS),
}


def resolve_function_ids(raw: str) -> list[str]:
    """把命令行选择器解析为功能 ID 列表。

    Args:
        raw: 空格或逗号分隔的选择器，例如 ``notes``、``note_1 octaves``。

    Returns:
        去重且保持顺序的功能 ID 列表。

    Raises:
        ValueError: 选择器为空或包含未知功能。
    """
    result: list[str] = []
    for token in raw.replace(",", " ").split():
        lowered = token.lower()
        if lowered in SELECTORS:
            candidates = SELECTORS[lowered]
        elif token in FUNCTION_BY_ID:
            candidates = (token,)
        else:
            raise ValueError(f"未知功能或分组: {token!r}")

        for function_id in candidates:
            if function_id not in result:
                result.append(function_id)

    if not result:
        raise ValueError("功能列表为空")
    return result


def release_pressed(pressed: dict[int, bool]) -> None:
    """按反序释放所有已按下的键。

    Args:
        pressed: 虚拟键码到是否扩展键的映射。函数执行后会被清空。
    """
    for vk, extended in reversed(list(pressed.items())):
        try:
            spike.send_key(vk, key_up=True, extended=extended)
        except OSError as exc:
            print(f"[警告] 释放按键 0x{vk:02X} 失败: {exc}", file=sys.stderr)
        finally:
            pressed.pop(vk, None)


def build_argument_parser() -> argparse.ArgumentParser:
    """创建命令行参数解析器。

    Returns:
        配置完成的 ArgumentParser。
    """
    parser = argparse.ArgumentParser(description="按自定义键位发送按键")
    parser.add_argument(
        "--profile",
        type=Path,
        default=default_profile_path(),
        help="键位配置文件，默认 profiles/keybinds.json",
    )
    parser.add_argument(
        "--functions",
        default="notes",
        help="功能 ID 或分组：notes、accidentals、octaves、all，也可写 note_1 等，默认 notes",
    )
    parser.add_argument("--interval-ms", type=int, default=400, help="音符间隔，默认 400")
    parser.add_argument("--hold-ms", type=int, default=40, help="按住时长，默认 40")
    parser.add_argument("--countdown", type=int, default=5, help="开始前倒计时秒数，默认 5")
    parser.add_argument(
        "--allow-any-window",
        action="store_true",
        help="不检查前台窗口是否为激战2",
    )
    parser.add_argument("--dry-run", action="store_true", help="只打印配置，不发送按键")
    return parser


def _load_and_print_profile(args: argparse.Namespace) -> tuple[KeyBindings, list[str]] | None:
    """校验参数、载入配置并打印发送计划。

    Args:
        args: 命令行参数。

    Returns:
        配置与功能 ID 列表；参数或配置有误时返回 None。
    """
    if args.interval_ms <= args.hold_ms:
        print("错误: --interval-ms 必须大于 --hold-ms", file=sys.stderr)
        return None

    try:
        function_ids = resolve_function_ids(args.functions)
    except ValueError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return None

    profile_missing = not args.profile.exists()
    try:
        bindings = KeyBindings.load(args.profile)
    except KeyBindingsError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return None

    if profile_missing:
        print(f"提示: 配置文件 {args.profile} 不存在，使用内置默认键位。")
    for warning in bindings.load_warnings:
        print(f"[警告] {warning}")

    errors = [issue.message for issue in bindings.validate() if issue.is_error]
    if errors:
        print("错误: 键位配置存在冲突或非法键位，请先在键位设置界面修正：", file=sys.stderr)
        for message in errors[:5]:
            print(f"  - {message}", file=sys.stderr)
        return None

    print("自定义键位发送验证")
    print(f"配置: {args.profile}")
    print()
    for function_id in function_ids:
        function = FUNCTION_BY_ID[function_id]
        chord = bindings.get(function_id)
        print(f"  {function.label:<18} {chord.display}")
    print()
    return bindings, function_ids


def _play(args: argparse.Namespace, bindings: KeyBindings, function_ids: list[str]) -> int:
    """按计划发送按键并输出统计。

    Args:
        args: 命令行参数。
        bindings: 键位配置。
        function_ids: 要发送的功能 ID 列表。

    Returns:
        进程退出码。
    """
    interval_seconds = args.interval_ms / 1000.0
    hold_seconds = args.hold_ms / 1000.0
    require_gw2 = not args.allow_any_window

    current = spike.get_foreground_window_info()
    print(f"当前前台窗口: {current.describe() or '无法获取'}")
    print("请在倒计时结束前切换到目标窗口。")
    print()

    for remaining in range(args.countdown, 0, -1):
        print(f"{remaining} 秒后开始...")
        time.sleep(1)

    pressed: dict[int, bool] = {}
    deviations: list[float] = []

    spike.winmm.timeBeginPeriod(1)
    try:
        if not args.dry_run:
            target = spike.ensure_target_window(require_gw2)
            print(f"目标窗口: {target.describe()}")
        else:
            target = spike.get_foreground_window_info()
            print(f"当前窗口: {target.describe() or '无法获取'}")

        start_time = time.perf_counter()
        for index, function_id in enumerate(function_ids):
            deadline = start_time + index * interval_seconds
            spike.sleep_until(deadline)

            if not args.dry_run:
                spike.ensure_target_window(require_gw2)

            actual_time = time.perf_counter()
            deviations.append(actual_time - deadline)
            function = FUNCTION_BY_ID[function_id]
            chord = bindings.get(function_id)

            if args.dry_run:
                print(
                    f"[{index + 1:02d}] {function.label}: {chord.display}，"
                    f"计划发送，偏差 {(actual_time - deadline) * 1000:+.2f} ms"
                )
            else:
                for vk, extended in chord.press_plan():
                    spike.send_key(vk, key_up=False, extended=extended)
                    pressed[vk] = extended
                print(
                    f"[{index + 1:02d}] {function.label}: {chord.display}，"
                    f"已按下，偏差 {(actual_time - deadline) * 1000:+.2f} ms"
                )

            spike.sleep_until(deadline + hold_seconds)
            if not args.dry_run:
                release_pressed(pressed)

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
        release_pressed(pressed)
        spike.winmm.timeEndPeriod(1)

    spike._print_timing_stats(deviations)
    print()
    print("验证结束。请检查目标程序是否收到了对应按键。")
    return 0


def run(args: argparse.Namespace) -> int:
    """执行自定义键位验证流程。

    Args:
        args: 命令行参数。

    Returns:
        进程退出码。
    """
    loaded = _load_and_print_profile(args)
    if loaded is None:
        return 1

    bindings, function_ids = loaded
    return _play(args, bindings, function_ids)


def main() -> int:
    """脚本入口。

    Returns:
        进程退出码。
    """
    if sys.platform != "win32":
        print("错误: 本脚本只支持 Windows。", file=sys.stderr)
        return 1

    args = build_argument_parser().parse_args()
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())