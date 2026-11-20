"""把映射后的音符排成可执行的演奏时间表。

这一层只做纯计算，不发送按键，便于测试和干跑预览。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from core.mapper import MappedNote


class PlaybackError(ValueError):
    """播放参数不合法。"""


@dataclass(frozen=True)
class PlaybackSettings:
    """演奏时间表参数。"""

    min_interval_ms: int = 60
    hold_ms: int = 40
    tempo_scale: float = 1.0
    latency_offset_ms: int = 0

    def __post_init__(self) -> None:
        """校验参数。

        Raises:
            PlaybackError: 参数超出合法范围。
        """
        if self.min_interval_ms <= 0:
            raise PlaybackError("min_interval_ms 必须大于 0")
        if self.hold_ms <= 0:
            raise PlaybackError("hold_ms 必须大于 0")
        if self.hold_ms >= self.min_interval_ms:
            raise PlaybackError("hold_ms 必须小于 min_interval_ms，否则相邻音符会重叠")
        if self.tempo_scale <= 0:
            raise PlaybackError("tempo_scale 必须大于 0")


@dataclass(frozen=True)
class ScheduledNote:
    """已排入时间表的音符。"""

    time: float
    octave: int
    functions: tuple[str, ...]
    hold_ms: int
    delay_ms: float


@dataclass(frozen=True)
class PlaybackPlan:
    """完整演奏时间表。"""

    notes: tuple[ScheduledNote, ...]
    duration: float
    max_delay_ms: float
    total_delay_ms: float
    warnings: tuple[str, ...]


def build_playback_plan(
    notes: Sequence[MappedNote],
    settings: PlaybackSettings | None = None,
) -> PlaybackPlan:
    """生成演奏时间表，并保证音符之间满足最小间隔。

    Args:
        notes: 映射后的音符。
        settings: 播放参数；为 None 时使用默认值。

    Returns:
        演奏时间表。

    Raises:
        PlaybackError: 参数不合法。
    """
    effective_settings = settings or PlaybackSettings()
    if not notes:
        return PlaybackPlan((), 0.0, 0.0, 0.0, ())

    interval_seconds = effective_settings.min_interval_ms / 1000.0
    offset_seconds = effective_settings.latency_offset_ms / 1000.0
    scheduled: list[ScheduledNote] = []
    last_start: float | None = None
    total_delay_ms = 0.0
    max_delay_ms = 0.0

    for note in sorted(notes, key=lambda item: (item.time, item.octave, item.functions)):
        desired = max(0.0, note.time / effective_settings.tempo_scale + offset_seconds)
        if last_start is None:
            start = desired
        else:
            start = max(desired, last_start + interval_seconds)

        delay_ms = (start - desired) * 1000.0
        total_delay_ms += delay_ms
        max_delay_ms = max(max_delay_ms, delay_ms)
        last_start = start

        scheduled.append(
            ScheduledNote(
                time=round(start, 6),
                octave=note.octave,
                functions=note.functions,
                hold_ms=effective_settings.hold_ms,
                delay_ms=round(delay_ms, 3),
            )
        )

    duration = (last_start or 0.0) + effective_settings.hold_ms / 1000.0
    warnings: list[str] = []
    if max_delay_ms > 500.0:
        warnings.append(
            f"为满足最小音符间隔，最大延后 {max_delay_ms:.0f} ms；"
            "可降低 --min-interval-ms 或增加 --tempo"
        )
    elif total_delay_ms > 1000.0:
        warnings.append(
            f"累计延后 {total_delay_ms:.0f} ms，密集段落可能比原曲慢"
        )

    return PlaybackPlan(
        notes=tuple(scheduled),
        duration=duration,
        max_delay_ms=round(max_delay_ms, 3),
        total_delay_ms=round(total_delay_ms, 3),
        warnings=tuple(warnings),
    )