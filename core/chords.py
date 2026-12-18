"""把音符按时间分组成和弦。

竖琴是复音乐器，同一时间窗内的音符会一起按下。这里负责：

    - 把时间量化到固定网格，消除 ABC 解析产生的微小抖动；
    - 把落在同一时间窗内的音符合并为和弦；
    - 限制单个和弦的复音数量，避免游戏内丢音。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from core.models import NoteEvent


class GroupError(ValueError):
    """和弦分组参数或输入不合法。"""


@dataclass(frozen=True)
class GroupSettings:
    """和弦分组参数。"""

    quantize_ms: int = 10
    chord_window_ms: int = 20
    max_polyphony: int = 5

    def __post_init__(self) -> None:
        """校验参数范围。

        Raises:
            GroupError: 参数超出合法范围。
        """
        if self.quantize_ms < 0:
            raise GroupError("quantize_ms 不能为负数")
        if self.chord_window_ms < 0:
            raise GroupError("chord_window_ms 不能为负数")
        if self.max_polyphony < 1:
            raise GroupError("max_polyphony 必须至少为 1")


@dataclass(frozen=True)
class NoteGroup:
    """同一时间窗内的一组音高。"""

    time: float
    pitches: tuple[int, ...]


@dataclass(frozen=True)
class GroupResult:
    """和弦分组结果与统计。"""

    groups: tuple[NoteGroup, ...]
    trimmed_count: int
    warnings: tuple[str, ...]

    @property
    def note_count(self) -> int:
        """返回分组后保留的音符总数。"""
        return sum(len(group.pitches) for group in self.groups)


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


def _limit_polyphony(
    pitches_with_velocity: list[tuple[int, int]],
    max_polyphony: int,
) -> tuple[tuple[int, ...], int]:
    """去重并限制单个和弦的复音数量。

    保留力度最高的音符；力度相同时优先保留高音，便于保留旋律。

    Args:
        pitches_with_velocity: ``(音高, 力度)`` 列表。
        max_polyphony: 最大复音数。

    Returns:
        ``(排序后的音高元组, 被裁掉的音符数)``。
    """
    by_pitch: dict[int, int] = {}
    for pitch, velocity in pitches_with_velocity:
        by_pitch[pitch] = max(by_pitch.get(pitch, 0), velocity)

    items = list(by_pitch.items())
    trimmed = max(0, len(items) - max_polyphony)
    if trimmed:
        items.sort(key=lambda item: (-item[1], -item[0]))
        items = items[:max_polyphony]

    return tuple(sorted(pitch for pitch, _velocity in items)), trimmed


def group_notes(
    notes: Sequence[NoteEvent],
    settings: GroupSettings | None = None,
) -> GroupResult:
    """把音符量化并按时间窗分组成和弦。

    Args:
        notes: 曲谱音符。
        settings: 分组参数；为 None 时使用默认值。

    Returns:
        分组结果与统计。

    Raises:
        GroupError: 参数不合法。
    """
    effective_settings = settings or GroupSettings()
    if not notes:
        return GroupResult(groups=(), trimmed_count=0, warnings=())

    prepared = [
        (
            _quantize_time(note.time, effective_settings.quantize_ms),
            note.pitch,
            note.velocity,
        )
        for note in notes
    ]
    prepared.sort(key=lambda item: (item[0], item[1]))

    window_seconds = effective_settings.chord_window_ms / 1000.0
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
        pitches, trimmed = _limit_polyphony(
            items,
            effective_settings.max_polyphony,
        )
        total_trimmed += trimmed
        if pitches:
            groups.append(NoteGroup(time=round(time, 6), pitches=pitches))

    warnings: list[str] = []
    if total_trimmed:
        warnings.append(
            f"{total_trimmed} 个和弦音符超过复音上限 "
            f"{effective_settings.max_polyphony}，已保留力度较高的音符"
        )

    return GroupResult(
        groups=tuple(groups),
        trimmed_count=total_trimmed,
        warnings=tuple(warnings),
    )