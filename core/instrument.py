"""乐器音域、调性与键位布局配置。

游戏内乐器不是完整的十二平均律键盘：每件乐器有固定的根音、调式、
八度数量和变化音支持情况。MIDI 映射必须基于这些信息。

配置来源:
    `profiles/instruments.json`，数据参考社区播放器公开的乐器参数。

约定:
    - ``root_midi_note`` 是乐器最低八度的根音（1 级音）。
    - 每个八度可演奏 8 个音级，第 8 级是下一个八度的根音。
    - ``scale_offsets`` 是 8 个相对根音的半音偏移，最后一项固定为 12。
    - ``accidentals=True`` 表示 F1-F5 可演奏调外变化音。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from core.paths import resource_path

SCHEMA_VERSION = 1
_MAJOR_OFFSETS: tuple[int, ...] = (0, 2, 4, 5, 7, 9, 11, 12)
_ALLOWED_LAYOUTS = frozenset({"standard", "flute", "organ"})


class InstrumentProfileError(ValueError):
    """乐器配置不合法。"""


@dataclass(frozen=True)
class InstrumentProfile:
    """一件游戏内乐器的可演奏范围和键位布局。"""

    instrument_id: str
    name: str
    root_midi_note: int
    octave_count: int
    start_octave: int
    scale_offsets: tuple[int, ...]
    accidentals: bool
    mono: bool
    supports_sustain: bool
    note_interval_ms: int
    layout: str
    description: str = ""
    octave_mode: str = "separate"
    has_stop_key: bool = False
    reset_taps: int | None = None

    def __post_init__(self) -> None:
        """校验配置字段。

        Raises:
            InstrumentProfileError: 字段缺失或超出合法范围。
        """
        if not self.instrument_id:
            raise InstrumentProfileError("乐器 ID 不能为空")
        if not self.name:
            raise InstrumentProfileError(f"乐器 {self.instrument_id} 缺少名称")
        if not 0 <= self.root_midi_note <= 127:
            raise InstrumentProfileError(
                f"乐器 {self.instrument_id} 的根音必须在 0-127 之间"
            )
        if not 1 <= self.octave_count <= 4:
            raise InstrumentProfileError(
                f"乐器 {self.instrument_id} 的八度数必须在 1-4 之间"
            )
        if not 0 <= self.start_octave < self.octave_count:
            raise InstrumentProfileError(
                f"乐器 {self.instrument_id} 的起始八度必须在 0 到 {self.octave_count - 1} 之间"
            )
        if len(self.scale_offsets) != 8:
            raise InstrumentProfileError(
                f"乐器 {self.instrument_id} 的 scale_offsets 必须包含 8 项"
            )
        if self.scale_offsets[0] != 0 or self.scale_offsets[-1] != 12:
            raise InstrumentProfileError(
                f"乐器 {self.instrument_id} 的 scale_offsets 必须以 0 开始、12 结束"
            )
        if any(
            left >= right
            for left, right in zip(self.scale_offsets, self.scale_offsets[1:])
        ):
            raise InstrumentProfileError(
                f"乐器 {self.instrument_id} 的 scale_offsets 必须严格递增"
            )
        if any(not 0 <= offset < 12 for offset in self.scale_offsets[:-1]):
            raise InstrumentProfileError(
                f"乐器 {self.instrument_id} 的 scale_offsets 前 7 项必须在 0-11 之间"
            )
        if self.note_interval_ms < 0:
            raise InstrumentProfileError(
                f"乐器 {self.instrument_id} 的 note_interval_ms 不能为负数"
            )
        if self.layout not in _ALLOWED_LAYOUTS:
            raise InstrumentProfileError(
                f"乐器 {self.instrument_id} 的 layout 不受支持: {self.layout!r}"
            )
        if self.octave_mode not in {"separate", "toggle"}:
            raise InstrumentProfileError(
                f"乐器 {self.instrument_id} 的 octave_mode 不受支持: {self.octave_mode!r}"
            )
        if self.octave_mode == "toggle" and self.octave_count != 2:
            raise InstrumentProfileError(
                f"乐器 {self.instrument_id} 的 toggle 八度模式当前只支持两个八度"
            )
        if not isinstance(self.has_stop_key, bool):
            raise InstrumentProfileError("has_stop_key 必须是布尔值")
        if self.reset_taps is not None and self.reset_taps < 1:
            raise InstrumentProfileError(
                f"乐器 {self.instrument_id} 的 reset_taps 必须至少为 1"
            )

    @property
    def lowest_note(self) -> int:
        """返回可演奏的最低 MIDI 音高。"""
        return self.root_midi_note

    @property
    def highest_note(self) -> int:
        """返回可演奏的最高 MIDI 音高，包含最高八度的第 8 级音。"""
        return self.root_midi_note + self.octave_count * 12

    @property
    def accidental_offsets(self) -> tuple[int, ...]:
        """返回调外变化音相对根音的半音偏移，按升序排列。

        Returns:
            5 个半音偏移，对应 F1 到 F5。
        """
        scale_set = set(self.scale_offsets[:-1])
        return tuple(offset for offset in range(12) if offset not in scale_set)

    @property
    def range_description(self) -> str:
        """返回适合界面和日志显示的音域文本。"""
        return f"MIDI {self.lowest_note}-{self.highest_note}，{self.octave_count} 个八度"

    @property
    def octave_range_description(self) -> str:
        """返回八度编号范围文本。"""
        return f"八度 0-{self.octave_count - 1}，默认 {self.start_octave}"

    def fits(self, pitch: int) -> bool:
        """判断音高是否在乐器音域内。

        Args:
            pitch: MIDI 音高。

        Returns:
            在音域内返回 True。
        """
        return self.lowest_note <= pitch <= self.highest_note

    def is_playable_pitch(self, pitch: int) -> bool:
        """判断音高是否能由该乐器直接演奏。

        不支持变化音的乐器只能演奏调内音；八度根音可以使用 note_8。

        Args:
            pitch: MIDI 音高。

        Returns:
            可演奏时返回 True。
        """
        if not self.fits(pitch):
            return False
        if self.accidentals:
            return True
        semitone = (pitch - self.root_midi_note) % 12
        return semitone == 0 or semitone in self.scale_offsets[:-1]

    @classmethod
    def from_dict(cls, data: object) -> "InstrumentProfile":
        """从 JSON 字典创建乐器配置。

        Args:
            data: JSON 对象。

        Returns:
            解析后的配置。

        Raises:
            InstrumentProfileError: 数据结构或字段不合法。
        """
        if not isinstance(data, dict):
            raise InstrumentProfileError("乐器配置必须是 JSON 对象")

        def require(name: str, expected_type: type) -> object:
            if name not in data:
                raise InstrumentProfileError(f"乐器配置缺少字段 {name}")
            value = data[name]
            if not isinstance(value, expected_type):
                raise InstrumentProfileError(f"乐器配置字段 {name} 类型错误")
            return value

        profile_id = require("id", str)
        name = require("name", str)
        root = require("root_midi_note", int)
        octave_count = require("octave_count", int)
        start_octave = require("start_octave", int)
        raw_offsets = require("scale_offsets", list)
        if any(not isinstance(offset, int) for offset in raw_offsets):
            raise InstrumentProfileError("scale_offsets 必须是整数数组")

        accidentals = data.get("accidentals", False)
        mono = data.get("mono", False)
        supports_sustain = data.get("supports_sustain", False)
        note_interval_ms = data.get("note_interval_ms", 0)
        layout = data.get("layout", "standard")
        description = data.get("description", "")
        octave_mode = data.get("octave_mode", "separate")
        has_stop_key = data.get("has_stop_key", False)
        reset_taps = data.get("reset_taps")

        if not isinstance(accidentals, bool):
            raise InstrumentProfileError("accidentals 必须是布尔值")
        if not isinstance(mono, bool):
            raise InstrumentProfileError("mono 必须是布尔值")
        if not isinstance(supports_sustain, bool):
            raise InstrumentProfileError("supports_sustain 必须是布尔值")
        if not isinstance(note_interval_ms, int):
            raise InstrumentProfileError("note_interval_ms 必须是整数")
        if not isinstance(layout, str):
            raise InstrumentProfileError("layout 必须是字符串")
        if not isinstance(description, str):
            raise InstrumentProfileError("description 必须是字符串")
        if not isinstance(octave_mode, str):
            raise InstrumentProfileError("octave_mode 必须是字符串")
        if not isinstance(has_stop_key, bool):
            raise InstrumentProfileError("has_stop_key 必须是布尔值")
        if reset_taps is not None and (
            isinstance(reset_taps, bool) or not isinstance(reset_taps, int)
        ):
            raise InstrumentProfileError("reset_taps 必须是整数或 null")

        return cls(
            instrument_id=profile_id,
            name=name,
            root_midi_note=root,
            octave_count=octave_count,
            start_octave=start_octave,
            scale_offsets=tuple(raw_offsets),
            accidentals=accidentals,
            mono=mono,
            supports_sustain=supports_sustain,
            note_interval_ms=note_interval_ms,
            layout=layout,
            description=description,
            octave_mode=octave_mode,
            has_stop_key=has_stop_key,
            reset_taps=reset_taps,
        )


def default_profiles_path() -> Path:
    """返回默认乐器配置文件路径。

    Returns:
        项目下的 ``profiles/instruments.json``。
    """
    return resource_path("profiles/instruments.json")


def _fallback_profiles() -> tuple[InstrumentProfile, ...]:
    """返回最小可用配置，用于配置文件缺失时的兜底。

    Returns:
        只包含 C 大调三件套的配置元组。
    """
    return (
        InstrumentProfile(
            instrument_id="c_major",
            name="C 大调乐器（内置兜底）",
            root_midi_note=48,
            octave_count=3,
            start_octave=1,
            scale_offsets=_MAJOR_OFFSETS,
            accidentals=True,
            mono=False,
            supports_sustain=False,
            note_interval_ms=0,
            layout="standard",
            description="配置文件缺失时使用的内置 C 大调配置。",
        ),
    )


def load_profiles(path: Path | None = None) -> dict[str, InstrumentProfile]:
    """读取乐器配置。

    Args:
        path: 配置文件路径；为 None 时使用默认路径。

    Returns:
        乐器 ID 到配置的字典，保持文件顺序。

    Raises:
        InstrumentProfileError: 配置文件损坏或字段不合法。
    """
    profile_path = path or default_profiles_path()
    if not profile_path.exists():
        return {profile.instrument_id: profile for profile in _fallback_profiles()}

    try:
        data = json.loads(profile_path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise InstrumentProfileError(f"无法读取乐器配置 {profile_path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise InstrumentProfileError(f"乐器配置不是合法 JSON: {exc}") from exc

    if not isinstance(data, dict):
        raise InstrumentProfileError("乐器配置根节点必须是 JSON 对象")
    if data.get("schema_version") != SCHEMA_VERSION:
        raise InstrumentProfileError(
            f"不支持的乐器配置版本: {data.get('schema_version')!r}"
        )

    raw_profiles = data.get("profiles")
    if not isinstance(raw_profiles, list) or not raw_profiles:
        raise InstrumentProfileError("乐器配置缺少非空的 profiles 数组")

    profiles: dict[str, InstrumentProfile] = {}
    for raw_profile in raw_profiles:
        profile = InstrumentProfile.from_dict(raw_profile)
        if profile.instrument_id in profiles:
            raise InstrumentProfileError(f"乐器 ID 重复: {profile.instrument_id}")
        profiles[profile.instrument_id] = profile
    return profiles


def find_profile(
    profiles: Iterable[InstrumentProfile],
    instrument_id: str,
) -> InstrumentProfile:
    """按 ID 查找乐器配置。

    Args:
        profiles: 乐器配置集合。
        instrument_id: 目标乐器 ID。

    Returns:
        匹配的配置。

    Raises:
        InstrumentProfileError: 未找到指定 ID。
    """
    for profile in profiles:
        if profile.instrument_id == instrument_id:
            return profile
    raise InstrumentProfileError(f"未知乐器 ID: {instrument_id}")