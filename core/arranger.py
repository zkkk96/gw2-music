"""把 MIDI 音符整理成适合游戏乐器演奏的和弦组。

职责:
    - 整体移调，优先选择能容纳最多音符的八度偏移。
    - 把超出音域的音符折返到其他八度，或按配置丢弃。
    - 量化时间并把同时发声的音符合并为和弦。
    - 限制复音数量，避免游戏内丢音。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from core.instrument import InstrumentProfile
from core.models import NoteEvent


class ArrangeError(ValueError):
    """编曲参数或输入不合法。"""


@dataclass(frozen=True)
class ArrangeSettings:
    """编曲参数。"""

    transpose_semitones: int = 0
    auto_transpose: bool = True
    fold_out_of_range: bool = True
    quantize_ms: int = 10
    chord_window_ms: int = 20
    max_polyphony: int = 5
    single_octave: bool = False
    melody_only: bool = False

    def __post_init__(self) -> None:
        """校验参数范围。

        Raises:
            ArrangeError: 参数超出合法范围。
        """
        if self.quantize_ms < 0:
            raise ArrangeError("quantize_ms 不能为负数")
        if self.chord_window_ms < 0:
            raise ArrangeError("chord_window_ms 不能为负数")
        if self.max_polyphony < 1:
            raise ArrangeError("max_polyphony 必须至少为 1")


@dataclass(frozen=True)
class NoteGroup:
    """同一时间窗内的一组音高。"""

    time: float
    pitches: tuple[int, ...]


@dataclass(frozen=True)
class ArrangeResult:
    """编曲结果与统计。"""

    groups: tuple[NoteGroup, ...]
    transpose_applied: int
    folded_count: int
    dropped_count: int
    polyphony_trimmed: int
    warnings: tuple[str, ...]
    forced_octave: int | None = None

    @property
    def note_count(self) -> int:
        """返回编曲后保留的音符总数。"""
        return sum(len(group.pitches) for group in self.groups)


def _choose_shift(pitches: Sequence[int], profile: InstrumentProfile) -> int:
    """选择能让最多音符可演奏的移调量。

    支持变化音的乐器只按八度移调，保持原调；不支持变化音的乐器
    可以按半音移调，把整首曲子移到乐器调式内。

    Args:
        pitches: 原始 MIDI 音高。
        profile: 乐器配置。

    Returns:
        移调半音数。
    """
    shifts = range(-60, 61, 12) if profile.accidentals else range(-36, 37)
    best_shift = 0
    best_score = (-1, 0, 0)
    for shift in shifts:
        count = sum(
            1 for pitch in pitches if profile.is_playable_pitch(pitch + shift)
        )
        score = (count, -abs(shift), shift)
        if score > best_score:
            best_score = score
            best_shift = shift
    return best_shift


def _choose_single_octave_window(
    pitches: Sequence[int],
    profile: InstrumentProfile,
) -> tuple[int, int]:
    """选择一个能容纳最多音符的单八度窗口。

    Args:
        pitches: 移调后的 MIDI 音高。
        profile: 乐器配置。

    Returns:
        ``(最低音, 最高音)``，窗口宽度为 12 个半音。
    """
    start_low = profile.root_midi_note + profile.start_octave * 12
    best_low = start_low
    best_score = (-1, 0)
    for octave in range(profile.octave_count):
        low = profile.root_midi_note + octave * 12
        high = low + 11
        count = sum(1 for pitch in pitches if low <= pitch <= high)
        score = (count, -abs(low - start_low))
        if score > best_score:
            best_score = score
            best_low = low
    return best_low, best_low + 11


def _fold_into_bounds(pitch: int, low: int, high: int) -> int | None:
    """把音高按八度折返到指定范围。

    Args:
        pitch: MIDI 音高。
        low: 最低音。
        high: 最高音。

    Returns:
        折返后的音高；无法折返时返回 None。
    """
    while pitch < low:
        pitch += 12
    while pitch > high:
        pitch -= 12
    if low <= pitch <= high:
        return pitch
    return None


def _quantize_time(seconds: float, quantize_ms: int) -> float:
    """把时间量化到指定网格。

    Args:
        seconds: 原始时间。
        quantize_ms: 网格大小，单位毫秒；0 表示不量化。

    Returns:
        量化后的时间。
    """
    if quantize_ms <= 0:
        return seconds
    grid = quantize_ms / 1000.0
    return round(seconds / grid) * grid


def _limit_group_polyphony(
    pitches_with_velocity: list[tuple[int, int]],
    max_polyphony: int,
    melody_only: bool = False,
) -> tuple[tuple[int, ...], int]:
    """去重并限制单个和弦的复音数量。

    保留力度最高的音符；力度相同时优先保留高音，便于保留旋律。
    旋律提取模式下只保留音高最高的音，其余计入裁剪数。

    Args:
        pitches_with_velocity: ``(音高, 力度)`` 列表。
        max_polyphony: 最大复音数。
        melody_only: 是否只保留最高音作为旋律。

    Returns:
        ``(排序后的音高元组, 被裁掉的音符数)``。
    """
    by_pitch: dict[int, int] = {}
    for pitch, velocity in pitches_with_velocity:
        by_pitch[pitch] = max(by_pitch.get(pitch, 0), velocity)

    items = list(by_pitch.items())
    if melody_only and len(items) > 1:
        # 旋律通常位于最高声部，只保留最高音。
        return (max(by_pitch),), len(items) - 1

    trimmed = max(0, len(items) - max_polyphony)
    if trimmed:
        items.sort(key=lambda item: (-item[1], -item[0]))
        items = items[:max_polyphony]

    return tuple(sorted(pitch for pitch, _velocity in items)), trimmed


def _group_notes(
    notes: Sequence[tuple[float, int, int]],
    settings: ArrangeSettings,
) -> tuple[tuple[NoteGroup, ...], int]:
    """把音符量化并按时间窗分组。

    Args:
        notes: ``(时间, 音高, 力度)`` 列表。
        settings: 编曲参数。

    Returns:
        ``(和弦组元组, 被复音限制裁掉的音符数)``。
    """
    prepared = [
        (_quantize_time(time, settings.quantize_ms), pitch, velocity)
        for time, pitch, velocity in notes
    ]
    prepared.sort(key=lambda item: (item[0], item[1]))

    window_seconds = settings.chord_window_ms / 1000.0
    raw_groups: list[tuple[float, list[tuple[int, int]]]] = []
    current: list[tuple[int, int]] = []
    group_start: float | None = None

    for time, pitch, velocity in prepared:
        if group_start is None:
            group_start = time
        if time - group_start > window_seconds:
            raw_groups.append((group_start, current))
            current = []
            group_start = time
        current.append((pitch, velocity))
    if current and group_start is not None:
        raw_groups.append((group_start, current))

    groups: list[NoteGroup] = []
    total_trimmed = 0
    for time, items in raw_groups:
        pitches, trimmed = _limit_group_polyphony(
            items,
            settings.max_polyphony,
            settings.melody_only,
        )
        total_trimmed += trimmed
        if pitches:
            groups.append(NoteGroup(time=round(time, 6), pitches=pitches))

    return tuple(groups), total_trimmed


def arrange_notes(
    notes: Sequence[NoteEvent],
    profile: InstrumentProfile,
    settings: ArrangeSettings | None = None,
) -> ArrangeResult:
    """把 MIDI 音符整理为适合乐器的和弦组。

    Args:
        notes: MIDI 音符列表。
        profile: 目标乐器配置。
        settings: 编曲参数；为 None 时使用默认值。

    Returns:
        编曲结果。

    Raises:
        ArrangeError: 输入为空或参数不合法。
    """
    if not notes:
        raise ArrangeError("没有可编曲的音符")

    effective_settings = settings or ArrangeSettings()
    low = profile.lowest_note
    high = profile.highest_note
    user_shift = effective_settings.transpose_semitones
    auto_shift = 0
    forced_octave: int | None = None
    warnings: list[str] = []
    user_shifted = [note.pitch + user_shift for note in notes]

    if effective_settings.single_octave:
        if effective_settings.auto_transpose and not profile.accidentals:
            auto_shift = _choose_shift(user_shifted, profile)
        window_low, window_high = _choose_single_octave_window(
            [pitch + auto_shift for pitch in user_shifted],
            profile,
        )
        low, high = window_low, window_high
        forced_octave = (window_low - profile.root_midi_note) // 12
        warnings.append(f"单八度模式：目标音域 MIDI {low}-{high}")
    elif effective_settings.auto_transpose:
        auto_shift = _choose_shift(user_shifted, profile)

    total_shift = user_shift + auto_shift
    if user_shift:
        warnings.append(f"用户移调 {user_shift:+d} 半音")
    if auto_shift:
        if auto_shift % 12 == 0:
            warnings.append(f"自动八度移调 {auto_shift:+d} 半音以适配音域")
        else:
            warnings.append(f"自动移调 {auto_shift:+d} 半音以适配乐器音阶")

    adjusted: list[tuple[float, int, int]] = []
    folded_count = 0
    dropped_count = 0

    for note in notes:
        pitch = note.pitch + total_shift
        if not low <= pitch <= high:
            if effective_settings.fold_out_of_range:
                folded = _fold_into_bounds(pitch, low, high)
                if folded is None:
                    dropped_count += 1
                    continue
                if folded != pitch:
                    folded_count += 1
                pitch = folded
            else:
                dropped_count += 1
                continue
        adjusted.append((note.time, pitch, note.velocity))

    groups, polyphony_trimmed = _group_notes(adjusted, effective_settings)

    if folded_count:
        warnings.append(f"{folded_count} 个音符被折返到其他八度")
    if dropped_count:
        warnings.append(f"{dropped_count} 个音符超出音域且无法折返，已丢弃")
    if polyphony_trimmed:
        if effective_settings.melody_only:
            warnings.append(
                f"旋律提取丢弃了 {polyphony_trimmed} 个同时发声的非最高音"
            )
        else:
            warnings.append(
                f"{polyphony_trimmed} 个和弦音符超过复音上限 "
                f"{effective_settings.max_polyphony}，已保留力度较高的音符"
            )

    return ArrangeResult(
        groups=groups,
        transpose_applied=total_shift,
        folded_count=folded_count,
        dropped_count=dropped_count,
        polyphony_trimmed=polyphony_trimmed,
        warnings=tuple(warnings),
        forced_octave=forced_octave,
    )