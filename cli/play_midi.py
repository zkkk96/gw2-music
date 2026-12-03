"""MIDI 命令行播放器。

示例:

    # 只预览，不发送按键
    .venv\\Scripts\\python.exe cli/play_midi.py song.mid --dry-run

    # 在游戏中演奏
    .venv\\Scripts\\python.exe cli/play_midi.py song.mid --instrument c_major

    # 列出乐器配置和 MIDI 轨道
    .venv\\Scripts\\python.exe cli/play_midi.py --list-instruments
    .venv\\Scripts\\python.exe cli/play_midi.py song.mid --list-tracks
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

try:
    from core.adapt_analysis import (
        analyze_adaptation,
        analyze_tracks,
        format_report,
        format_track_report,
    )
    from core.arranger import ArrangeError, ArrangeSettings, ArrangeResult
    from core.instrument import (
        InstrumentProfile,
        InstrumentProfileError,
        find_profile,
        load_profiles,
    )
    from core.key_log import KeyLogError, KeyLogWriter, LoggingBackend, describe_chord
    from core.keybinds import (
        FUNCTION_BY_ID,
        KeyBindings,
        KeyBindingsError,
        default_profile_path,
    )
    from core.keys import KeyChordError, parse_chord
    from core.mapper import MapperError, MappingResult
    from core.errors import SongLoadError
    from core.midi_parser import ParsedMidi
    from core.models import NoteEvent
    from core.pipeline import PipelineSettings, build_from_parsed
    from core.song_loader import load_song
    from core.playback import (
        PlaybackError,
        PlaybackPlan,
        PlaybackSettings,
        ScheduledNote,
    )
    from core.player import Player, PlayerConfig, PlaybackReport, PlayerError
    from input.sendinput import InputError, SendInputBackend
    from win.hotkeys import HotkeyBinding, HotkeyListener
except ImportError as _import_error:
    if __name__ == "__main__":
        print(
            "错误: 缺少运行依赖。请使用项目虚拟环境：\n"
            "  .venv\\Scripts\\python.exe -m pip install -r requirements.txt",
            file=sys.stderr,
        )
        raise SystemExit(1) from _import_error
    raise


class CliError(RuntimeError):
    """命令行流程错误。"""


def build_argument_parser() -> argparse.ArgumentParser:
    """创建命令行参数解析器。

    Returns:
        配置完成的 ArgumentParser。
    """
    parser = argparse.ArgumentParser(description="GW2 Music MIDI 播放器")
    parser.add_argument("midi_file", nargs="?", help="曲谱文件路径（.mid/.midi/.abc/.json）")
    parser.add_argument("--instrument", default="c_major", help="乐器配置 ID，默认 c_major")
    parser.add_argument("--list-instruments", action="store_true", help="列出乐器配置")
    parser.add_argument("--list-tracks", action="store_true", help="列出 MIDI 轨道")
    parser.add_argument(
        "--analyze",
        action="store_true",
        help="分析该曲在当前乐器上各移调方案的可演奏程度，不播放",
    )
    parser.add_argument(
        "--recommend-tracks",
        action="store_true",
        help="逐条轨道分析并推荐最适合演奏的轨道，不播放",
    )
    parser.add_argument("--track", type=int, default=None, help="只解析指定轨道，从 0 开始")
    parser.add_argument("--include-drums", action="store_true", help="保留通道 9 的鼓音符")
    parser.add_argument(
        "--keybinds",
        type=Path,
        default=default_profile_path(),
        help="键位配置文件，默认 profiles/keybinds.json",
    )
    parser.add_argument("--transpose", type=int, default=0, help="额外移调半音数")
    parser.add_argument(
        "--no-auto-transpose",
        dest="auto_transpose",
        action="store_false",
        help="关闭自动八度移调",
    )
    parser.add_argument(
        "--no-fold",
        dest="fold",
        action="store_false",
        help="禁止把超出音域的音符折返到其他八度",
    )
    parser.add_argument("--single-octave", action="store_true", help="单八度模式，避免切换八度")
    parser.add_argument("--quantize-ms", type=int, default=10, help="时间量化网格，默认 10ms")
    parser.add_argument(
        "--chord-window-ms", type=int, default=20, help="和弦合并时间窗，默认 20ms"
    )
    parser.add_argument("--max-polyphony", type=int, default=5, help="单和弦最大复音数")
    parser.add_argument(
        "--melody",
        action="store_true",
        help="旋律提取：合并轨道后每个时刻只保留最高音，适合单音乐器",
    )
    parser.add_argument("--tempo", type=float, default=1.0, help="速度倍率，2.0 为两倍速")
    parser.add_argument("--min-interval-ms", type=int, default=60, help="最小音符间隔")
    parser.add_argument("--hold-ms", type=int, default=40, help="每个音符按住时长")
    parser.add_argument("--split-gap-ms", type=int, default=100, help="跨八度子和弦间隔")
    parser.add_argument("--mono-gap-ms", type=int, default=80, help="单音乐器琶音间隔")
    parser.add_argument("--countdown", type=float, default=5.0, help="开始前倒计时秒数")
    parser.add_argument("--startup-delay-ms", type=int, default=300, help="八度准备后的等待")
    parser.add_argument(
        "--no-octave-reset",
        dest="octave_reset",
        action="store_false",
        help="不发送降八度重置，假设乐器处于起始八度",
    )
    parser.add_argument(
        "--allow-any-window",
        action="store_true",
        help="不检查前台是否为激战2，用于记事本测试",
    )
    parser.add_argument("--dry-run", action="store_true", help="只预览，不发送按键")
    parser.add_argument("--no-hotkeys", action="store_true", help="不注册全局热键")
    parser.add_argument(
        "--pause-hotkey", default="Ctrl+Alt+F8", help="暂停/继续热键"
    )
    parser.add_argument("--stop-hotkey", default="Ctrl+Alt+F10", help="急停热键")
    parser.add_argument(
        "--key-log",
        type=Path,
        default=None,
        help="把每个实际发送的按键写入该文件，用于播放后比对诊断",
    )
    parser.add_argument("--quiet", action="store_true", help="减少播放过程中的输出")
    parser.add_argument(
        "--max-preview-events",
        type=int,
        default=40,
        help="dry-run 最多显示的事件数",
    )
    return parser


def _load_keybinds(path: Path) -> KeyBindings:
    """读取并校验键位配置。

    Args:
        path: 配置路径。

    Returns:
        键位配置。

    Raises:
        CliError: 配置无法读取或存在错误级问题。
    """
    missing = not path.exists()
    try:
        bindings = KeyBindings.load(path)
    except KeyBindingsError as exc:
        raise CliError(str(exc)) from exc

    if missing:
        print(f"提示: 键位配置 {path} 不存在，使用内置默认键位。")
    issues = bindings.validate()
    errors = [issue.message for issue in issues if issue.is_error]
    if errors:
        raise CliError("键位配置存在错误：\n" + "\n".join(f"  - {item}" for item in errors))
    for issue in issues:
        if not issue.is_error:
            print(f"[键位提示] {issue.message}")
    return bindings


def _build_plan(
    args: argparse.Namespace,
    parsed: ParsedMidi,
    profile: InstrumentProfile,
) -> tuple[ArrangeResult, MappingResult, PlaybackPlan]:
    """执行编曲、映射和时间表生成。

    Args:
        args: 命令行参数。
        parsed: MIDI 解析结果。
        profile: 乐器配置。

    Returns:
        ``(编曲结果, 映射结果, 时间表)``。

    Raises:
        CliError: 任一阶段失败。
    """
    try:
        min_interval = max(args.min_interval_ms, profile.note_interval_ms)
        if min_interval > args.min_interval_ms:
            print(
                f"提示: 该乐器建议最小间隔 {profile.note_interval_ms} ms，"
                f"已从 {args.min_interval_ms} ms 调整。"
            )
        settings = PipelineSettings(
            initial_octave=(
                profile.start_octave
                if profile.octave_mode == "toggle"
                else (0 if args.octave_reset else profile.start_octave)
            ),
            arrange=ArrangeSettings(
                transpose_semitones=args.transpose,
                auto_transpose=args.auto_transpose,
                fold_out_of_range=args.fold,
                quantize_ms=args.quantize_ms,
                chord_window_ms=args.chord_window_ms,
                max_polyphony=args.max_polyphony,
                single_octave=args.single_octave,
                melody_only=args.melody,
            ),
            split_gap_ms=args.split_gap_ms,
            mono_gap_ms=args.mono_gap_ms,
            playback=PlaybackSettings(
                min_interval_ms=min_interval,
                hold_ms=args.hold_ms,
                tempo_scale=args.tempo,
            ),
        )
        result = build_from_parsed(parsed, profile, settings)
    except (ArrangeError, MapperError, PlaybackError) as exc:
        raise CliError(str(exc)) from exc

    return result.arranged, result.mapped, result.plan


def _print_instruments(profiles: dict[str, InstrumentProfile]) -> None:
    """打印乐器配置列表。

    Args:
        profiles: 乐器配置字典。
    """
    print("可用乐器配置：")
    for profile in profiles.values():
        flags = []
        if profile.accidentals:
            flags.append("变化音")
        if profile.mono:
            flags.append("单音")
        if profile.supports_sustain:
            flags.append("持续音")
        if profile.note_interval_ms:
            flags.append(f"间隔 {profile.note_interval_ms}ms")
        flag_text = f" [{', '.join(flags)}]" if flags else ""
        print(
            f"  {profile.instrument_id:<22} {profile.name}{flag_text}\n"
            f"    {profile.range_description}，{profile.octave_range_description}"
        )


def _print_tracks(parsed: ParsedMidi) -> None:
    """打印 MIDI 轨道列表。

    Args:
        parsed: MIDI 解析结果。
    """
    print(f"曲谱: {parsed.path} ({parsed.path.suffix.lower()})")
    print(f"时长: {parsed.duration:.2f}s，速度变化: {parsed.tempo_changes}")
    print("轨道：")
    for track in parsed.tracks:
        drum_text = f"，鼓音符 {track.drum_note_count}" if track.drum_note_count else ""
        print(
            f"  [{track.index}] {track.name}：普通音符 {track.note_count}{drum_text}"
        )


def _count_octave_switches(notes: tuple[ScheduledNote, ...], initial_octave: int) -> int:
    """统计时间表中的八度切换次数。

    Args:
        notes: 时间表音符。
        initial_octave: 起始八度。

    Returns:
        八度切换的总级数。
    """
    current = initial_octave
    switches = 0
    for note in notes:
        switches += abs(note.octave - current)
        current = note.octave
    return switches


def _print_summary(
    args: argparse.Namespace,
    parsed: ParsedMidi,
    profile: InstrumentProfile,
    arranged: ArrangeResult,
    mapped: MappingResult,
    plan: PlaybackPlan,
    keybinds: KeyBindings,
) -> None:
    """打印播放摘要。

    Args:
        args: 命令行参数。
        parsed: MIDI 解析结果。
        profile: 乐器配置。
        arranged: 编曲结果。
        mapped: 映射结果。
        plan: 时间表。
        keybinds: 键位配置。
    """
    print()
    print(f"曲谱: {parsed.path}")
    if (
        parsed.path.suffix.lower() in {".abc", ".json"}
        and parsed.tracks
        and parsed.tracks[0].name
    ):
        print(f"标题: {parsed.tracks[0].name}")
    print(
        f"时长: {parsed.duration:.2f}s，音符: {len(parsed.notes)}，"
        f"速度变化: {parsed.tempo_changes}"
    )
    print(f"乐器: {profile.name} ({profile.instrument_id})")
    print(f"音域: {profile.range_description}，{profile.octave_range_description}")
    print(f"键位: {keybinds.source_path or args.keybinds}")
    print(
        f"编曲: 移调 {arranged.transpose_applied:+d}，折返 {arranged.folded_count}，"
        f"丢弃 {arranged.dropped_count}，复音裁剪 {arranged.polyphony_trimmed}"
    )
    print(
        f"映射: {len(mapped.notes)} 个按键组，跨八度拆分 {mapped.split_chord_count}，"
        f"单音拆分 {mapped.mono_split_count}，丢弃 {mapped.dropped_count}"
    )
    initial_octave = 0 if args.octave_reset else profile.start_octave
    octave_switches = _count_octave_switches(plan.notes, initial_octave)
    print(
        f"时间表: {len(plan.notes)} 个事件，预计 {plan.duration:.2f}s，"
        f"最大延后 {plan.max_delay_ms:.1f}ms，八度切换 {octave_switches} 次"
    )

    for warning in (*parsed.warnings, *arranged.warnings, *mapped.warnings, *plan.warnings):
        print(f"[提示] {warning}")
    if octave_switches > max(4, len(plan.notes) // 3):
        print("[提示] 八度切换较多，可尝试 --track 选择单轨，或使用 --single-octave。")
    if profile.supports_sustain:
        print("[提示] 该乐器需要持续按键，当前版本按短音发送，效果可能偏断奏。")
    if profile.mono:
        print("[提示] 该乐器为单音，和弦会被拆成琶音。")
    if not profile.accidentals:
        print("[提示] 该乐器不启用 F1-F5 变化音，调外音会被丢弃。")


def _format_functions(functions: tuple[str, ...], keybinds: KeyBindings) -> str:
    """格式化功能键文本。

    Args:
        functions: 功能 ID 元组。
        keybinds: 键位配置。

    Returns:
        可读文本。
    """
    parts = []
    for function_id in functions:
        label = FUNCTION_BY_ID[function_id].label
        key = keybinds.get(function_id).display
        parts.append(f"{label} [{key}]")
    return " + ".join(parts)


def _print_dry_run(
    args: argparse.Namespace,
    plan: PlaybackPlan,
    keybinds: KeyBindings,
    profile: InstrumentProfile,
) -> None:
    """打印干跑预览。

    Args:
        args: 命令行参数。
        plan: 时间表。
        keybinds: 键位配置。
        profile: 乐器配置。
    """
    print()
    print("干跑预览（不会发送按键）：")
    if args.octave_reset:
        down_key = keybinds.get("octave_down").display
        reset_taps = (
            profile.reset_taps
            if profile.reset_taps is not None
            else profile.octave_count
        )
        print(f"  八度重置：{down_key} x {reset_taps}")
        current_octave = 0
    else:
        current_octave = profile.start_octave
        print(f"  假设当前八度：{current_octave}")

    limit = max(0, args.max_preview_events)
    for index, note in enumerate(plan.notes):
        if index >= limit:
            print(f"  ... 其余 {len(plan.notes) - limit} 个事件未显示")
            break
        while current_octave < note.octave:
            print(
                f"  [{note.time:7.2f}s] 升八度 -> {current_octave + 1} "
                f"[{keybinds.get('octave_up').display}]"
            )
            current_octave += 1
        while current_octave > note.octave:
            print(
                f"  [{note.time:7.2f}s] 降八度 -> {current_octave - 1} "
                f"[{keybinds.get('octave_down').display}]"
            )
            current_octave -= 1
        delay_text = f" (+{note.delay_ms:.0f}ms)" if note.delay_ms > 0.5 else ""
        print(
            f"  [{note.time:7.2f}s] 八度 {note.octave} | "
            f"{_format_functions(note.functions, keybinds)}{delay_text}"
        )
    print("干跑完成。")


def _create_hotkey_listener(
    args: argparse.Namespace,
    player: Player,
) -> HotkeyListener | None:
    """创建并启动全局热键监听。

    Args:
        args: 命令行参数。
        player: 播放器。

    Returns:
        已启动的监听器；未启用时返回 None。

    Raises:
        CliError: 热键配置不合法。
    """
    if args.no_hotkeys:
        print("全局热键已关闭。")
        return None

    try:
        pause_chord = parse_chord(args.pause_hotkey)
        stop_chord = parse_chord(args.stop_hotkey)
    except KeyChordError as exc:
        raise CliError(f"热键配置无效: {exc}") from exc

    if pause_chord == stop_chord:
        raise CliError("暂停热键和急停热键不能相同")
    if not pause_chord.modifiers or not stop_chord.modifiers:
        print("[提示] 单键全局热键会拦截游戏内同名按键，建议使用 Ctrl/Alt 组合。")

    bindings = [
        HotkeyBinding(1, "暂停/继续", pause_chord, player.request_pause_toggle),
        HotkeyBinding(2, "急停", stop_chord, player.request_stop),
    ]
    listener = HotkeyListener(bindings)
    listener.start()
    print(f"热键：{pause_chord.display} 暂停/继续，{stop_chord.display} 停止")
    return listener


def _print_report(report: PlaybackReport) -> None:
    """打印播放报告。

    Args:
        report: 播放结果。
    """
    print()
    print(
        f"播放结果：{report.played} 个音符，用时 {report.elapsed:.1f}s，"
        f"暂停 {report.paused_count} 次，最大延后 {report.max_late_ms:.1f}ms"
    )
    if report.stopped:
        print("已手动停止。")
    for error in report.errors:
        print(f"[错误] {error}")


def _key_log_header(
    args: argparse.Namespace,
    plan: PlaybackPlan,
    keybinds: KeyBindings,
    profile: InstrumentProfile,
) -> list[str]:
    """构造按键日志的头部说明。

    Args:
        args: 命令行参数。
        plan: 时间表。
        keybinds: 键位配置。
        profile: 乐器配置。

    Returns:
        说明行列表。
    """
    lines = [
        f"曲谱: {args.midi_file}",
        f"乐器: {profile.name} id={profile.instrument_id} "
        f"root={profile.root_midi_note} octaves={profile.octave_count} "
        f"octave_mode={profile.octave_mode}",
        f"时间表: {len(plan.notes)} 个音符，时长 {plan.duration:.3f}s，"
        f"min_interval={args.min_interval_ms}ms hold={args.hold_ms}ms "
        f"transpose={args.transpose} auto_transpose={args.auto_transpose}",
    ]
    for function, chord in keybinds.items():
        lines.append(f"键位 {function.function_id}: {chord.display}")
    return lines


def _run_playback(
    args: argparse.Namespace,
    plan: PlaybackPlan,
    keybinds: KeyBindings,
    profile: InstrumentProfile,
) -> int:
    """执行实际演奏。

    Args:
        args: 命令行参数。
        plan: 时间表。
        keybinds: 键位配置。
        profile: 乐器配置。

    Returns:
        进程退出码。
    """
    config = PlayerConfig(
        countdown_seconds=args.countdown,
        startup_delay_ms=args.startup_delay_ms,
        reset_octave=args.octave_reset,
        allow_any_window=args.allow_any_window,
        verbose=not args.quiet,
    )

    writer: KeyLogWriter | None = None
    if args.key_log is not None:
        try:
            writer = KeyLogWriter(
                args.key_log,
                header=_key_log_header(args, plan, keybinds, profile),
            )
            print(f"按键日志: {writer.path}")
        except KeyLogError as exc:
            print(f"警告: 按键日志未启用: {exc}", file=sys.stderr)
            writer = None

    listener: HotkeyListener | None = None
    try:
        with SendInputBackend() as real_backend:
            backend = real_backend
            if writer is not None:
                backend = LoggingBackend(
                    real_backend,
                    writer,
                    describe=lambda chord: describe_chord(keybinds, chord),
                )
            player = Player(
                backend, keybinds, profile, config, key_log=writer
            )
            listener = _create_hotkey_listener(args, player)
            try:
                report = player.play(plan)
            except KeyboardInterrupt:
                player.request_stop()
                print("\n已中断。", file=sys.stderr)
                return 130
            finally:
                if listener is not None:
                    listener.stop()
            _print_report(report)
            if report.errors:
                return 1
            return 0
    except (InputError, PlayerError, CliError) as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1
    finally:
        if writer is not None:
            writer.close()


def main(argv: list[str] | None = None) -> int:
    """命令行入口。

    Args:
        argv: 参数列表；为 None 时使用 sys.argv。

    Returns:
        进程退出码。
    """
    parser = build_argument_parser()
    args = parser.parse_args(argv)

    if sys.platform != "win32":
        print("错误: 本工具只支持 Windows。", file=sys.stderr)
        return 1

    try:
        profiles = load_profiles()
    except InstrumentProfileError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1

    if args.list_instruments:
        _print_instruments(profiles)
        return 0

    if not args.midi_file:
        print("错误: 需要提供曲谱文件，或使用 --list-instruments。", file=sys.stderr)
        return 2

    try:
        profile = find_profile(profiles.values(), args.instrument)
    except InstrumentProfileError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1

    try:
        parsed = load_song(
            args.midi_file,
            track=args.track,
            include_drums=args.include_drums,
            allow_empty=args.list_tracks,
        )
    except SongLoadError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1

    if args.list_tracks:
        _print_tracks(parsed)
        return 0

    if args.recommend_tracks:
        track_inputs: list[tuple[int, str, Sequence[NoteEvent]]] = []
        for info in parsed.tracks:
            if info.note_count <= 0:
                continue
            try:
                track_parsed = load_song(
                    args.midi_file,
                    track=info.index,
                    include_drums=args.include_drums,
                    allow_empty=True,
                )
            except SongLoadError as exc:
                print(
                    f"[提示] 轨道 {info.index} 解析失败: {exc}",
                    file=sys.stderr,
                )
                continue
            track_inputs.append((info.index, info.name, track_parsed.notes))
        results = analyze_tracks(
            track_inputs,
            profile,
            melody_only=args.melody,
        )
        print()
        print(format_track_report(results, profile.name))
        return 0

    if args.analyze:
        try:
            report = analyze_adaptation(
                parsed.notes,
                profile,
                melody_only=args.melody,
            )
        except ValueError as exc:
            print(f"错误: {exc}", file=sys.stderr)
            return 1
        print()
        print(format_report(report))
        print()
        print(
            f"播放建议: --instrument {profile.instrument_id} "
            f"--no-auto-transpose --transpose {report.suggested.shift:+d}"
        )
        return 0

    try:
        keybinds = _load_keybinds(args.keybinds)
    except CliError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1

    try:
        arranged, mapped, plan = _build_plan(args, parsed, profile)
    except CliError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1

    _print_summary(args, parsed, profile, arranged, mapped, plan, keybinds)

    if not plan.notes:
        print("错误: 没有可演奏的音符。", file=sys.stderr)
        return 1
    if args.dry_run:
        _print_dry_run(args, plan, keybinds, profile)
        return 0

    return _run_playback(args, plan, keybinds, profile)


if __name__ == "__main__":
    raise SystemExit(main())