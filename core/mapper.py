"""把音高映射为竖琴功能键。

映射规则：

    - 每个八度的 ``1-8`` 对应 C 大调音级，第 8 级是下一个八度的根音；
    - ``F1-F5`` 对应调外变化音；
    - 八度边界音可以在相邻八度间用 ``1`` 或上一个八度的 ``8`` 表示；
    - 跨八度的和弦会拆成多个先后发声的子和弦，由播放器在中间切换八度。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from core import harp
from core.chords import NoteGroup


class MapperError(ValueError):
    """映射参数不合法。"""


@dataclass(frozen=True)
class MapperSettings:
    """映射参数。"""

    split_gap_ms: int = 60
    initial_octave: int | None = None

    def __post_init__(self) -> None:
        """校验参数范围。

        Raises:
            MapperError: 参数为负数或超出竖琴八度范围。
        """
        if self.split_gap_ms < 0:
            raise MapperError("split_gap_ms 不能为负数")
        if self.initial_octave is not None and not (
            0 <= self.initial_octave < harp.OCTAVE_COUNT
        ):
            raise MapperError("initial_octave 必须在竖琴八度范围内")


@dataclass(frozen=True)
class MappedNote:
    """要同时按下的一组功能键。"""

    time: float
    octave: int
    functions: tuple[str, ...]
    pitches: tuple[int, ...]


@dataclass(frozen=True)
class MappingResult:
    """映射结果与统计。"""

    notes: tuple[MappedNote, ...]
    dropped_count: int
    split_chord_count: int
    warnings: tuple[str, ...]


def _forced_octaves(pitches: Sequence[int]) -> set[int]:
    """返回一组音高中无法移动的八度集合。

    只有单一表示的音才能确定八度；八度边界音有多个表示，无法确定，
    不加入结果。

    Args:
        pitches: 同一和弦内的音高。

    Returns:
        确定的八度集合；全部是边界音或不可演奏时为空集。
    """
    forced: set[int] = set()
    for pitch in pitches:
        reps = harp.representations(pitch)
        if len(reps) == 1:
            forced.add(reps[0][0])
    return forced


def _assign_representations(
    pitches: Sequence[int],
    preferred_octave: int,
    next_forced_octaves: set[int] | None = None,
) -> tuple[dict[int, list[tuple[int, str]]], list[int]]:
    """把一组音高分配到八度子组。

    Args:
        pitches: 同一和弦内的音高。
        preferred_octave: 当前八度，优先用它表示边界音。
        next_forced_octaves: 下一个和弦组中确定无法移动的八度集合。
            边界音会优先选择这些八度，把切换提前到本音之前，减少
            乐句内部（两个相邻音之间）的跨八度跳变。

    Returns:
        ``(八度 -> [(音高, 功能 ID)] 的字典, 无法映射的音高列表)``。
    """
    next_octaves = next_forced_octaves or set()
    rep_map: dict[int, list[tuple[int, str]]] = {}
    unplayable: list[int] = []
    for pitch in pitches:
        reps = harp.representations(pitch)
        if not reps:
            unplayable.append(pitch)
        else:
            rep_map[pitch] = reps

    if not rep_map:
        return {}, unplayable

    groups: dict[int, list[tuple[int, str]]] = {}
    flexible: list[tuple[int, list[tuple[int, str]]]] = []
    for pitch, reps in rep_map.items():
        if len(reps) == 1:
            octave, function = reps[0]
            groups.setdefault(octave, []).append((pitch, function))
        else:
            flexible.append((pitch, reps))

    if not groups:
        # 全部都是八度边界音时，优先选择下一个音无法移动的八度，
        # 把切换提前到当前音之前；其次才用当前八度表示。
        first_reps = next(iter(rep_map.values()))
        seed_octave = next(
            (octave for octave, _function in first_reps if octave in next_octaves),
            next(
                (octave for octave, _function in first_reps if octave == preferred_octave),
                first_reps[0][0],
            ),
        )
        groups[seed_octave] = []

    for pitch, reps in flexible:
        candidates = [
            (
                1 if octave in next_octaves else 0,
                1 if octave == preferred_octave else 0,
                len(groups[octave]),
                -abs(octave - preferred_octave),
                octave,
            )
            for octave, _function in reps
            if octave in groups
        ]
        if candidates:
            (
                _matches_next,
                _preferred,
                _count,
                _distance,
                chosen_octave,
            ) = max(candidates)
            function = next(
                function for octave, function in reps if octave == chosen_octave
            )
            groups[chosen_octave].append((pitch, function))
        else:
            # 优先选择与下一个音一致且离当前八度最近的表示。
            octave, function = min(
                reps,
                key=lambda item: (
                    0 if item[0] in next_octaves else 1,
                    abs(item[0] - preferred_octave),
                    item[0],
                ),
            )
            groups.setdefault(octave, []).append((pitch, function))

    return groups, unplayable


def _dedupe_functions(
    items: Sequence[tuple[int, str]],
) -> tuple[tuple[int, ...], tuple[str, ...]]:
    """按功能 ID 去重，并返回排序后的音高和功能键。

    Args:
        items: ``(音高, 功能 ID)`` 列表。

    Returns:
        ``(音高元组, 功能 ID 元组)``。
    """
    function_to_pitch: dict[str, int] = {}
    for pitch, function in items:
        function_to_pitch[function] = pitch
    functions = tuple(sorted(function_to_pitch))
    pitches = tuple(sorted(function_to_pitch.values()))
    return pitches, functions


def _map_group(
    group: NoteGroup,
    settings: MapperSettings,
    current_octave: int,
    next_pitches: Sequence[int] = (),
) -> tuple[list[MappedNote], int, int, int]:
    """映射一个和弦组。

    Args:
        group: 和弦组。
        settings: 映射参数。
        current_octave: 当前八度，用于优先选择表示。
        next_pitches: 下一个和弦组的音高，用于提前决定边界音的八度。

    Returns:
        ``(映射结果列表, 丢弃数, 是否发生跨八度拆分, 结束八度)``。
    """
    subgroups, unplayable = _assign_representations(
        group.pitches,
        current_octave,
        _forced_octaves(next_pitches),
    )
    if not subgroups:
        return [], len(unplayable), 0, current_octave

    split_gap = settings.split_gap_ms / 1000.0
    mapped: list[MappedNote] = []
    offset = 0.0
    # 子和弦按八度从低到高演奏：低音先响，最后停在较高的旋律八度，
    # 通常比反过来更符合听感，也能减少后续旋律的切换。
    sorted_octaves = sorted(subgroups)

    for index, octave in enumerate(sorted_octaves):
        if index > 0:
            offset += split_gap
        pitches, functions = _dedupe_functions(subgroups[octave])
        if not functions:
            continue
        mapped.append(
            MappedNote(
                time=round(group.time + offset, 6),
                octave=octave,
                functions=functions,
                pitches=pitches,
            )
        )

    split = 1 if len(sorted_octaves) > 1 else 0
    end_octave = sorted_octaves[-1] if sorted_octaves else current_octave
    return mapped, len(unplayable), split, end_octave


def map_groups(
    groups: Sequence[NoteGroup],
    settings: MapperSettings | None = None,
) -> MappingResult:
    """把和弦组映射为功能键序列。

    Args:
        groups: 和弦组。
        settings: 映射参数；为 None 时使用默认值。

    Returns:
        映射结果与统计。
    """
    effective_settings = settings or MapperSettings()
    initial_octave = (
        effective_settings.initial_octave
        if effective_settings.initial_octave is not None
        else harp.START_OCTAVE
    )
    current_octave = max(0, min(initial_octave, harp.OCTAVE_COUNT - 1))

    notes: list[MappedNote] = []
    dropped_count = 0
    split_chord_count = 0

    group_list = list(groups)
    for index, group in enumerate(group_list):
        next_pitches: Sequence[int] = (
            group_list[index + 1].pitches
            if index + 1 < len(group_list)
            else ()
        )
        mapped, dropped, split, end_octave = _map_group(
            group, effective_settings, current_octave, next_pitches
        )
        current_octave = end_octave
        dropped_count += dropped
        split_chord_count += split
        notes.extend(mapped)

    notes.sort(key=lambda note: (note.time, note.octave, note.functions))
    warnings: list[str] = []
    if dropped_count:
        warnings.append(
            f"{dropped_count} 个音符超出竖琴音域，已丢弃"
        )
    if split_chord_count:
        warnings.append(f"{split_chord_count} 个跨八度和弦被拆成先后发声")

    return MappingResult(
        notes=tuple(notes),
        dropped_count=dropped_count,
        split_chord_count=split_chord_count,
        warnings=tuple(warnings),
    )