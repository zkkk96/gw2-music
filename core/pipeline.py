"""共享的曲谱处理管线。

命令行和图形界面都通过这里完成: MIDI/ABC/JSON 解析 -> 编曲 -> 音高映射 -> 时间表。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from core.arranger import ArrangeResult, ArrangeSettings, arrange_notes
from core.instrument import InstrumentProfile
from core.mapper import MapperSettings, MappingResult, map_groups
from core.midi_parser import ParsedMidi
from core.playback import PlaybackPlan, PlaybackSettings, build_playback_plan
from core.song_loader import load_song


@dataclass(frozen=True)
class PipelineSettings:
    """MIDI 处理参数。"""

    track: int | None = None
    include_drums: bool = False
    initial_octave: int = 0
    arrange: ArrangeSettings = field(default_factory=ArrangeSettings)
    split_gap_ms: int = 100
    mono_gap_ms: int = 80
    playback: PlaybackSettings = field(default_factory=PlaybackSettings)


@dataclass(frozen=True)
class PipelineResult:
    """管线各阶段的结果。"""

    parsed: ParsedMidi
    arranged: ArrangeResult
    mapped: MappingResult
    plan: PlaybackPlan

    @property
    def warnings(self) -> tuple[str, ...]:
        """汇总各阶段的提示信息。"""
        return (
            *self.arranged.warnings,
            *self.mapped.warnings,
            *self.plan.warnings,
        )


def build_from_parsed(
    parsed: ParsedMidi,
    profile: InstrumentProfile,
    settings: PipelineSettings,
) -> PipelineResult:
    """基于已解析的 MIDI 生成演奏时间表。

    Args:
        parsed: MIDI 解析结果。
        profile: 目标乐器配置。
        settings: 管线参数。

    Returns:
        各阶段结果。

    Raises:
        ArrangeError: 编曲参数或输入不合法。
        MapperError: 映射参数不合法。
        PlaybackError: 时间表参数不合法。
    """
    arranged = arrange_notes(parsed.notes, profile, settings.arrange)
    mapper_settings = MapperSettings(
        split_gap_ms=settings.split_gap_ms,
        mono_gap_ms=settings.mono_gap_ms,
        initial_octave=settings.initial_octave,
        force_octave=arranged.forced_octave,
    )
    mapped = map_groups(arranged.groups, profile, mapper_settings)
    plan = build_playback_plan(mapped.notes, settings.playback)
    return PipelineResult(
        parsed=parsed,
        arranged=arranged,
        mapped=mapped,
        plan=plan,
    )


def load_and_build(
    midi_path: str | Path,
    profile: InstrumentProfile,
    settings: PipelineSettings,
) -> PipelineResult:
    """读取 MIDI 并生成演奏时间表。

    Args:
        midi_path: MIDI 文件路径。
        profile: 目标乐器配置。
        settings: 管线参数。

    Returns:
        各阶段结果。

    Raises:
        SongLoadError: 曲谱无法读取、格式不支持或没有可播放音符。
        ArrangeError: 编曲参数或输入不合法。
        MapperError: 映射参数不合法。
        PlaybackError: 时间表参数不合法。
    """
    parsed = load_song(
        midi_path,
        track=settings.track,
        include_drums=settings.include_drums,
    )
    return build_from_parsed(parsed, profile, settings)