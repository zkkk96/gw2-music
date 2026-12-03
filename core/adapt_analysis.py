"""游戏乐器适配分析。

对一首曲子的每个移调方案做编曲和映射，统计丢弃、折返和八度切换，
用于回答“这首 MIDI 在目标乐器上能弹到什么程度、用哪个移调最合适”。

分析只做纯计算，不发送按键，也不修改原文件。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from core.arranger import ArrangeSettings, arrange_notes
from core.instrument import InstrumentProfile
from core.mapper import MapperSettings, map_groups
from core.models import NoteEvent

NOTE_NAMES: tuple[str, ...] = (
    "C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B",
)
# Krumhansl-Kessler 音级轮廓，按相对主音的半音排列。
_MAJOR_PROFILE: tuple[float, ...] = (
    6.35, 2.23, 3.48, 2.33, 4.38, 4.09,
    2.52, 5.19, 2.39, 3.66, 2.29, 2.88,
)
_MINOR_PROFILE: tuple[float, ...] = (
    6.33, 2.68, 3.52, 5.38, 2.60, 3.53,
    2.54, 4.75, 3.98, 2.69, 3.34, 3.17,
)
_DEFAULT_SHIFTS: range = range(-24, 25)


@dataclass(frozen=True)
class ShiftAnalysis:
    """单个移调方案的统计。"""

    shift: int
    dropped: int
    folded: int
    octave_switches: int
    note_count: int
    playable_count: int

    @property
    def playable_ratio(self) -> float:
        """返回可演奏音符占比。"""
        if self.note_count <= 0:
            return 0.0
        return self.playable_count / self.note_count


@dataclass(frozen=True)
class DroppedPitch:
    """被丢弃的原曲音高。"""

    pitch: int
    count: int

    @property
    def name(self) -> str:
        """返回音名，如 C#5。"""
        return f"{NOTE_NAMES[self.pitch % 12]}{self.pitch // 12 - 1}"


@dataclass(frozen=True)
class TrackAnalysis:
    """单条轨道的适配评分。"""

    index: int
    name: str
    note_count: int
    detected_key: str
    suggested: ShiftAnalysis
    chord_groups: int
    melody_only: bool

    @property
    def score(self) -> tuple[int, int, int, int, int, int]:
        """推荐评分：丢音、折返、和弦、切换越少越好。

        Returns:
            可比较的元组。
        """
        return (
            -self.suggested.dropped,
            -self.suggested.folded,
            -self.chord_groups,
            -self.suggested.octave_switches,
            self.note_count,
            -self.index,
        )

    @property
    def verdict(self) -> str:
        """返回简短结论。"""
        if self.suggested.dropped > 0:
            return "丢音"
        if self.suggested.folded > 0 or self.chord_groups > 0:
            return "一般"
        return "适合"


@dataclass(frozen=True)
class AdaptReport:
    """适配分析结果。"""

    profile_name: str
    note_count: int
    pitch_low: int
    pitch_high: int
    detected_key: str
    suggested: ShiftAnalysis
    analyses: tuple[ShiftAnalysis, ...]
    dropped_pitches: tuple[DroppedPitch, ...]
    warnings: tuple[str, ...]

    @property
    def pitch_range_name(self) -> str:
        """返回原曲音域文本。"""
        low = f"{NOTE_NAMES[self.pitch_low % 12]}{self.pitch_low // 12 - 1}"
        high = f"{NOTE_NAMES[self.pitch_high % 12]}{self.pitch_high // 12 - 1}"
        return f"{low} - {high}"


def _pitch_name(pitch: int) -> str:
    """返回音名。"""
    return f"{NOTE_NAMES[pitch % 12]}{pitch // 12 - 1}"


def _pearson(left: Sequence[float], right: Sequence[float]) -> float:
    """计算皮尔逊相关系数。

    Args:
        left: 第一组数据。
        right: 第二组数据。

    Returns:
        相关系数；方差为零时返回 0。
    """
    count = len(left)
    mean_left = sum(left) / count
    mean_right = sum(right) / count
    covariance = sum(
        (x - mean_left) * (y - mean_right) for x, y in zip(left, right)
    )
    var_left = sum((x - mean_left) ** 2 for x in left)
    var_right = sum((y - mean_right) ** 2 for y in right)
    if var_left <= 0 or var_right <= 0:
        return 0.0
    return covariance / (var_left ** 0.5 * var_right ** 0.5)


def detect_key_candidates(
    pitches: Sequence[int],
    weights: Sequence[float] | None = None,
    top: int = 3,
) -> tuple[str, ...]:
    """根据音级分布推测调性，返回多个候选。

    Args:
        pitches: MIDI 音高序列。
        weights: 每个音的权重，通常用音符时长；为 None 时按出现次数计算。
        top: 返回的候选数量。

    Returns:
        按可能性从高到低排列的调性名称；无音高时为空元组。
    """
    if not pitches:
        return ()

    counts = [0.0] * 12
    if weights is None:
        for pitch in pitches:
            counts[pitch % 12] += 1.0
    else:
        for pitch, weight in zip(pitches, weights):
            counts[pitch % 12] += max(0.0, weight)

    scored: list[tuple[float, str]] = []
    for tonic in range(12):
        for mode_name, profile in (
            ("大调", _MAJOR_PROFILE),
            ("小调", _MINOR_PROFILE),
        ):
            template = [0.0] * 12
            for degree, weight in enumerate(profile):
                template[(tonic + degree) % 12] = weight
            scored.append(
                (_pearson(counts, template), f"{NOTE_NAMES[tonic]} {mode_name}")
            )
    scored.sort(key=lambda item: item[0], reverse=True)
    return tuple(name for _score, name in scored[: max(1, top)])


def detect_key(
    pitches: Sequence[int],
    weights: Sequence[float] | None = None,
) -> str:
    """根据音级分布推测最可能的调性。

    Args:
        pitches: MIDI 音高序列。
        weights: 每个音的权重，通常用音符时长；为 None 时按出现次数计算。

    Returns:
        最可能的调性名称；无音高时返回“未知”。
    """
    candidates = detect_key_candidates(pitches, weights, top=1)
    return candidates[0] if candidates else "未知"


def _fold_pitch(pitch: int, low: int, high: int) -> int | None:
    """把音高按八度折返到音域内。

    Args:
        pitch: 音高。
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


def _classify_pitch(pitch: int, shift: int, profile: InstrumentProfile) -> str:
    """判断移调后的音在乐器上的处理方式。

    Args:
        pitch: 原曲音高。
        shift: 移调半音数。
        profile: 乐器配置。

    Returns:
        ``playable``、``folded`` 或 ``dropped``。
    """
    target = pitch + shift
    if profile.is_playable_pitch(target):
        return "playable"
    folded = _fold_pitch(target, profile.lowest_note, profile.highest_note)
    if folded is not None and profile.is_playable_pitch(folded):
        return "folded"
    return "dropped"


def _count_octave_switches(notes: Sequence[object], initial_octave: int) -> int:
    """统计演奏时的八度切换次数。

    Args:
        notes: 映射后的音符，需带 ``octave`` 属性。
        initial_octave: 起始八度。

    Returns:
        切换次数。
    """
    current = initial_octave
    switches = 0
    for note in notes:
        octave = getattr(note, "octave")
        if octave != current:
            switches += 1
            current = octave
    return switches


def _score(analysis: ShiftAnalysis) -> tuple[int, int, int, int, int, int]:
    """推荐评分。

    优先级：少丢音、少折返、保持原调（纯八度移调）、少切换、位移小。

    Args:
        analysis: 移调统计。

    Returns:
        可比较的元组。
    """
    return (
        -analysis.dropped,
        -analysis.folded,
        1 if analysis.shift % 12 == 0 else 0,
        -analysis.octave_switches,
        -abs(analysis.shift),
        analysis.shift,
    )


def analyze_adaptation(
    notes: Sequence[NoteEvent],
    profile: InstrumentProfile,
    shifts: range | None = None,
    mapper_settings: MapperSettings | None = None,
    melody_only: bool = False,
) -> AdaptReport:
    """分析一首曲子在各移调方案下的可演奏程度。

    Args:
        notes: 原曲音符。
        profile: 目标乐器配置。
        shifts: 要尝试的移调范围；为 None 时使用 -24 到 +24。
        mapper_settings: 映射参数；为 None 时使用默认值。
        melody_only: 是否按旋律提取处理（每个时刻只保留最高音）。

    Returns:
        适配分析结果。

    Raises:
        ValueError: 没有可分析的音符。
    """
    if not notes:
        raise ValueError("没有可分析的音符")

    settings = mapper_settings or MapperSettings()
    analyses: list[ShiftAnalysis] = []
    for shift in (shifts or _DEFAULT_SHIFTS):
        arranged = arrange_notes(
            notes,
            profile,
            ArrangeSettings(
                transpose_semitones=shift,
                auto_transpose=False,
                melody_only=melody_only,
            ),
        )
        mapped = map_groups(arranged.groups, profile, settings)
        analyses.append(
            ShiftAnalysis(
                shift=shift,
                dropped=mapped.dropped_count,
                folded=arranged.folded_count,
                octave_switches=_count_octave_switches(
                    mapped.notes, profile.start_octave
                ),
                note_count=len(notes),
                playable_count=max(0, arranged.note_count - mapped.dropped_count),
            )
        )

    suggested = max(analyses, key=_score)

    dropped_counts: dict[int, int] = {}
    for note in notes:
        if _classify_pitch(note.pitch, suggested.shift, profile) == "dropped":
            dropped_counts[note.pitch] = dropped_counts.get(note.pitch, 0) + 1
    dropped_pitches = tuple(
        sorted(
            (
                DroppedPitch(pitch=pitch, count=count)
                for pitch, count in dropped_counts.items()
            ),
            key=lambda item: (-item.count, item.pitch),
        )
    )

    pitches = [note.pitch for note in notes]
    durations = [max(0.05, note.duration) for note in notes]
    warnings: list[str] = []
    if melody_only and suggested.playable_count < len(notes):
        warnings.append(
            f"旋律提取后保留 {suggested.playable_count} 个音，"
            f"丢弃了 {len(notes) - suggested.playable_count} 个同时发声的伴奏音"
        )
    if suggested.dropped:
        warnings.append(
            f"推荐方案仍有 {suggested.dropped} 个音无法演奏，"
            f"约占 {suggested.dropped / len(notes):.0%}"
        )
    if suggested.folded:
        warnings.append(
            f"{suggested.folded} 个音会折返到其他八度，旋律可能变化"
        )
    if len(notes) < 8:
        warnings.append("音符数量很少，可能不是完整的旋律轨")

    key_candidates = detect_key_candidates(pitches, durations, top=2)
    detected_key = " / ".join(key_candidates) if key_candidates else "未知"

    return AdaptReport(
        profile_name=profile.name,
        note_count=len(notes),
        pitch_low=min(pitches),
        pitch_high=max(pitches),
        detected_key=detected_key,
        suggested=suggested,
        analyses=tuple(analyses),
        dropped_pitches=dropped_pitches,
        warnings=tuple(warnings),
    )


def format_report(report: AdaptReport, top: int = 6) -> str:
    """把分析结果格式化为可读文本。

    Args:
        report: 分析结果。
        top: 表格中展示的候选方案数量。

    Returns:
        多行文本。
    """
    lines = [
        f"乐器: {report.profile_name}",
        f"音符: {report.note_count} 个，原曲音域 {report.pitch_range_name}，"
        f"推测调性（仅供参考）{report.detected_key}",
        "",
        f"推荐移调: {report.suggested.shift:+d} 半音 "
        f"(可演奏 {report.suggested.playable_count}/{report.note_count}，"
        f"丢音 {report.suggested.dropped}，折返 {report.suggested.folded}，"
        f"八度切换 {report.suggested.octave_switches})",
    ]
    if report.dropped_pitches:
        dropped_text = "、".join(
            f"{item.name} x{item.count}" for item in report.dropped_pitches
        )
        lines.append(f"无法演奏的音: {dropped_text}")

    # 按丢音、折返、切换排序，展示最优的若干方案
    ranked = sorted(report.analyses, key=_score, reverse=True)[: max(1, top)]
    lines.append("")
    lines.append("候选方案（按推荐度排序）:")
    lines.append("  移调  可演奏  丢音  折返  切换")
    for analysis in ranked:
        lines.append(
            f"  {analysis.shift:+4d}  {analysis.playable_count:6d}  "
            f"{analysis.dropped:4d}  {analysis.folded:4d}  "
            f"{analysis.octave_switches:4d}"
        )

    if report.warnings:
        lines.append("")
        for warning in report.warnings:
            lines.append(f"提示: {warning}")
    return "\n".join(lines)


def analyze_tracks(
    tracks: Sequence[tuple[int, str, Sequence[NoteEvent]]],
    profile: InstrumentProfile,
    melody_only: bool = False,
) -> tuple[TrackAnalysis, ...]:
    """分析多条轨道的适配度并排序。

    Args:
        tracks: ``(轨道号, 名称, 音符)`` 序列。
        profile: 目标乐器配置。
        melody_only: 是否按旋律提取处理。

    Returns:
        按推荐度从高到低排序的轨道分析；没有可分析轨道时为空元组。
    """
    results: list[TrackAnalysis] = []
    for index, name, notes in tracks:
        if not notes:
            continue
        report = analyze_adaptation(notes, profile, melody_only=melody_only)
        arranged = arrange_notes(
            notes,
            profile,
            ArrangeSettings(
                transpose_semitones=report.suggested.shift,
                auto_transpose=False,
                melody_only=melody_only,
            ),
        )
        chord_groups = sum(
            1 for group in arranged.groups if len(group.pitches) > 1
        )
        results.append(
            TrackAnalysis(
                index=index,
                name=name,
                note_count=len(notes),
                detected_key=report.detected_key,
                suggested=report.suggested,
                chord_groups=chord_groups,
                melody_only=melody_only,
            )
        )
    results.sort(key=lambda item: item.score, reverse=True)
    return tuple(results)


def format_track_report(
    results: Sequence[TrackAnalysis],
    profile_name: str,
) -> str:
    """把轨道推荐结果格式化为文本。

    Args:
        results: 已排序的轨道分析。
        profile_name: 乐器名称。

    Returns:
        多行文本。
    """
    if not results:
        return "没有可分析的轨道。"

    lines = [f"轨道推荐（{profile_name}）:"]
    lines.append(
        "  轨道  名称            音符  移调  丢音  折返  和弦  切换  结论"
    )
    for item in results:
        lines.append(
            f"  [{item.index:>2}]  {item.name[:14]:<14}  {item.note_count:4d}  "
            f"{item.suggested.shift:+4d}  {item.suggested.dropped:4d}  "
            f"{item.suggested.folded:4d}  {item.chord_groups:4d}  "
            f"{item.suggested.octave_switches:4d}  {item.verdict}"
        )
    best = results[0]
    lines.append(
        f"建议：轨道 [{best.index}] {best.name}，"
        f"移调 {best.suggested.shift:+d} 半音"
    )
    return "\n".join(lines)