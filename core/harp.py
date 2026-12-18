"""竖琴的固定音域与键位布局。

当前程序只支持竖琴。吟游诗人等使用同一套 C 大调布局的乐器也按此处理：

    - 根音 C3（MIDI 48），共三个八度，范围 C3-C6；
    - 每个八度的 ``1-8`` 对应 C 大调音级，第 8 级是下一个八度的根音；
    - ``F1-F5`` 对应五个变化音，按半音升序排列；
    - ``9`` 降八度、``0`` 升八度，可复音演奏，无持续音和停止键。
"""

from __future__ import annotations

INSTRUMENT_ID = "harp"
NAME = "竖琴"
DESCRIPTION = "C 大调，三个八度，1-8 演奏音阶，F1-F5 演奏变化音，9/0 切换八度。"

ROOT_MIDI_NOTE = 48
OCTAVE_COUNT = 3
START_OCTAVE = 1
SCALE_OFFSETS: tuple[int, ...] = (0, 2, 4, 5, 7, 9, 11, 12)
"""相对根音的半音偏移；最后一项是下一个八度的根音。"""

ACCIDENTAL_OFFSETS: tuple[int, ...] = tuple(
    offset for offset in range(12) if offset not in SCALE_OFFSETS[:-1]
)
"""调外变化音相对根音的半音偏移，对应 F1-F5。"""

OCTAVE_DOWN_FUNCTION = "octave_down"
OCTAVE_UP_FUNCTION = "octave_up"


def lowest_note() -> int:
    """返回竖琴可演奏的最低 MIDI 音高。

    Returns:
        最低音高，C3（48）。
    """
    return ROOT_MIDI_NOTE


def highest_note() -> int:
    """返回竖琴可演奏的最高 MIDI 音高。

    Returns:
        最高音高，C6（84），包含最高八度的第 8 级音。
    """
    return ROOT_MIDI_NOTE + OCTAVE_COUNT * 12


def fits(pitch: int) -> bool:
    """判断音高是否在竖琴音域内。

    Args:
        pitch: MIDI 音高。

    Returns:
        在 C3-C6 范围内时返回 True。
    """
    return lowest_note() <= pitch <= highest_note()


def representations(pitch: int) -> list[tuple[int, str]]:
    """返回音高在竖琴上的可能表示。

    八度边界音（每个八度的 C）既可以用本级 ``1``，也可以用低一级的
    ``8`` 表示，因此会返回两个候选。

    Args:
        pitch: MIDI 音高。

    Returns:
        ``(八度序号, 功能 ID)`` 列表；无法演奏时返回空列表。
    """
    delta = pitch - ROOT_MIDI_NOTE
    if delta < 0 or delta > OCTAVE_COUNT * 12:
        return []

    octave = delta // 12
    semitone = delta % 12

    if semitone == 0:
        candidates: list[tuple[int, str]] = []
        if octave < OCTAVE_COUNT:
            candidates.append((octave, "note_1"))
        if octave > 0:
            candidates.append((octave - 1, "note_8"))
        return candidates

    scale = SCALE_OFFSETS[:-1]
    if semitone in scale:
        degree = scale.index(semitone)
        return [(octave, f"note_{degree + 1}")]

    if semitone in ACCIDENTAL_OFFSETS:
        index = ACCIDENTAL_OFFSETS.index(semitone)
        return [(octave, f"accidental_{index + 1}")]

    return []


def pitch_for(octave: int, function_id: str) -> int | None:
    """根据八度和功能键反推 MIDI 音高。

    Args:
        octave: 八度序号，0-2。
        function_id: 功能 ID，例如 ``note_3`` 或 ``accidental_2``。

    Returns:
        MIDI 音高；功能不是音符时返回 None。
    """
    try:
        if function_id.startswith("note_"):
            degree = int(function_id.split("_", 1)[1]) - 1
            offset = SCALE_OFFSETS[degree]
        elif function_id.startswith("accidental_"):
            index = int(function_id.split("_", 1)[1]) - 1
            offset = ACCIDENTAL_OFFSETS[index]
        else:
            return None
    except (IndexError, ValueError):
        return None
    return ROOT_MIDI_NOTE + octave * 12 + offset


def range_description() -> str:
    """返回界面显示用的音域说明。

    Returns:
        音域文本。
    """
    return f"MIDI {lowest_note()}-{highest_note()}，{OCTAVE_COUNT} 个八度"