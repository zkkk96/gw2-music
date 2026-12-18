"""共享的曲谱处理管线。

界面通过这里完成: ABC/JSON 解析 -> 和弦分组 -> 竖琴键位映射 -> 时间表。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from core import harp
from core.chords import GroupResult, GroupSettings, group_notes
from core.mapper import MapperSettings, MappingResult, map_groups
from core.models import Song
from core.playback import PlaybackPlan, PlaybackSettings, build_playback_plan
from core.song_loader import load_song


@dataclass(frozen=True)
class PipelineSettings:
    """曲谱处理参数。"""

    group: GroupSettings = field(default_factory=GroupSettings)
    playback: PlaybackSettings = field(default_factory=PlaybackSettings)
    initial_octave: int = harp.START_OCTAVE


@dataclass(frozen=True)
class PipelineResult:
    """管线各阶段的结果。"""

    song: Song
    grouped: GroupResult
    mapped: MappingResult
    plan: PlaybackPlan

    @property
    def warnings(self) -> tuple[str, ...]:
        """汇总各阶段的提示信息。"""
        return (
            *self.song.warnings,
            *self.grouped.warnings,
            *self.mapped.warnings,
            *self.plan.warnings,
        )


def build_from_song(
    song: Song,
    settings: PipelineSettings,
) -> PipelineResult:
    """基于已解析的曲谱生成演奏时间表。

    Args:
        song: 已解析曲谱。
        settings: 管线参数。

    Returns:
        各阶段结果。

    Raises:
        GroupError: 和弦分组参数不合法。
        MapperError: 映射参数不合法。
        PlaybackError: 时间表参数不合法。
    """
    grouped = group_notes(song.notes, settings.group)
    mapped = map_groups(
        grouped.groups,
        MapperSettings(initial_octave=settings.initial_octave),
    )
    plan = build_playback_plan(mapped.notes, settings.playback)
    return PipelineResult(
        song=song,
        grouped=grouped,
        mapped=mapped,
        plan=plan,
    )


def load_and_build(
    song_path: str | Path,
    settings: PipelineSettings,
) -> PipelineResult:
    """读取曲谱并生成演奏时间表。

    Args:
        song_path: ABC 或 JSON 曲谱路径。
        settings: 管线参数。

    Returns:
        各阶段结果。

    Raises:
        SongLoadError: 曲谱无法读取、格式不支持或没有可播放音符。
        GroupError: 和弦分组参数不合法。
        MapperError: 映射参数不合法。
        PlaybackError: 时间表参数不合法。
    """
    return build_from_song(load_song(song_path), settings)