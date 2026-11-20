"""可编辑的曲谱数据模型。

Score 是编辑器和导入器之间的通用格式：一组带绝对时间、时长和音高的音符。
它可以保存为 JSON、导出 MIDI，也可以转换为播放管线使用的 NoteEvent。
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from core.errors import SongLoadError
from core.models import NoteEvent

SCHEMA_VERSION = 1


def _midi_safe_text(text: str, fallback: str = "Score") -> str:
    """把文本转换为 MIDI 元事件可接受的 ASCII 名称。

    mido 的 track_name 只支持 latin-1，中文标题会导致导出失败。
    这里保留可打印 ASCII，没有剩余内容时使用 fallback。

    Args:
        text: 原始标题。
        fallback: 没有可用 ASCII 字符时的替代名称。

    Returns:
        安全的 MIDI 文本。
    """
    cleaned = "".join(char for char in text if 32 <= ord(char) < 127).strip()
    return cleaned[:100] or fallback


class ScoreError(SongLoadError):
    """曲谱数据不合法。"""


@dataclass
class ScoreNote:
    """一个可编辑音符。"""

    start: float
    duration: float
    pitch: int
    velocity: int = 96

    def __post_init__(self) -> None:
        """校验音符字段。

        Raises:
            ScoreError: 字段超出合法范围。
        """
        if self.start < 0:
            raise ScoreError("音符起始时间不能为负数")
        if self.duration <= 0:
            raise ScoreError("音符时长必须大于 0")
        if not 0 <= self.pitch <= 127:
            raise ScoreError("音高必须在 0-127 之间")
        if not 0 <= self.velocity <= 127:
            raise ScoreError("力度必须在 0-127 之间")

    @property
    def end(self) -> float:
        """返回音符结束时间。"""
        return self.start + self.duration

    def copy(self) -> "ScoreNote":
        """返回一个副本。"""
        return ScoreNote(self.start, self.duration, self.pitch, self.velocity)

    def to_dict(self) -> dict[str, object]:
        """转换为 JSON 字典。"""
        return {
            "start": round(self.start, 6),
            "duration": round(self.duration, 6),
            "pitch": self.pitch,
            "velocity": self.velocity,
        }


@dataclass
class Score:
    """一首可编辑曲谱。"""

    title: str = "未命名曲谱"
    notes: list[ScoreNote] = field(default_factory=list)
    metadata: dict[str, str] = field(default_factory=dict)

    @property
    def duration(self) -> float:
        """返回曲谱总时长。"""
        return max((note.end for note in self.notes), default=0.0)

    @property
    def note_count(self) -> int:
        """返回音符数量。"""
        return len(self.notes)

    def sort_notes(self) -> None:
        """按起始时间和音高排序。"""
        self.notes.sort(key=lambda note: (note.start, note.pitch))

    def copy(self) -> "Score":
        """返回曲谱深拷贝。"""
        return Score(
            title=self.title,
            notes=[note.copy() for note in self.notes],
            metadata=dict(self.metadata),
        )

    def to_note_events(self) -> tuple[NoteEvent, ...]:
        """转换为播放管线使用的音符事件。

        Returns:
            按时间排序的 NoteEvent 元组。
        """
        self.sort_notes()
        return tuple(
            NoteEvent(
                time=note.start,
                duration=note.duration,
                pitch=note.pitch,
                velocity=note.velocity,
                channel=0,
                track=0,
            )
            for note in self.notes
        )

    @classmethod
    def from_note_events(
        cls,
        notes: tuple[NoteEvent, ...] | list[NoteEvent],
        title: str = "未命名曲谱",
        metadata: dict[str, str] | None = None,
    ) -> "Score":
        """从 NoteEvent 构造曲谱。

        Args:
            notes: 音符事件。
            title: 标题。
            metadata: 附加信息。

        Returns:
            曲谱。
        """
        score = cls(
            title=title,
            notes=[
                ScoreNote(
                    start=note.time,
                    duration=max(0.01, note.duration),
                    pitch=note.pitch,
                    velocity=note.velocity,
                )
                for note in notes
            ],
            metadata=dict(metadata or {}),
        )
        score.sort_notes()
        return score

    def to_dict(self) -> dict[str, object]:
        """转换为 JSON 字典。"""
        self.sort_notes()
        return {
            "schema_version": SCHEMA_VERSION,
            "title": self.title,
            "metadata": dict(self.metadata),
            "notes": [note.to_dict() for note in self.notes],
        }

    @classmethod
    def from_dict(cls, data: object) -> "Score":
        """从 JSON 字典构造曲谱。

        Args:
            data: JSON 对象。

        Returns:
            曲谱。

        Raises:
            ScoreError: 数据结构或字段不合法。
        """
        if not isinstance(data, dict):
            raise ScoreError("曲谱根节点必须是 JSON 对象")
        if data.get("schema_version") != SCHEMA_VERSION:
            raise ScoreError(
                f"不支持的曲谱版本: {data.get('schema_version')!r}"
            )
        title = data.get("title", "未命名曲谱")
        if not isinstance(title, str):
            raise ScoreError("title 必须是字符串")
        raw_notes = data.get("notes")
        if not isinstance(raw_notes, list):
            raise ScoreError("notes 必须是数组")

        notes: list[ScoreNote] = []
        for index, raw_note in enumerate(raw_notes):
            if not isinstance(raw_note, dict):
                raise ScoreError(f"第 {index + 1} 个音符必须是对象")
            try:
                notes.append(
                    ScoreNote(
                        start=float(raw_note["start"]),
                        duration=float(raw_note["duration"]),
                        pitch=int(raw_note["pitch"]),
                        velocity=int(raw_note.get("velocity", 96)),
                    )
                )
            except (KeyError, TypeError, ValueError) as exc:
                raise ScoreError(f"第 {index + 1} 个音符无效: {exc}") from exc

        raw_metadata = data.get("metadata", {})
        if not isinstance(raw_metadata, dict):
            raise ScoreError("metadata 必须是对象")
        metadata = {
            str(key): str(value) for key, value in raw_metadata.items()
        }
        score = cls(title=title, notes=notes, metadata=metadata)
        score.sort_notes()
        return score

    def save_json(self, path: Path) -> None:
        """原子写入 JSON 曲谱。

        Args:
            path: 输出路径。

        Raises:
            ScoreError: 写入失败。
        """
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(
                self.to_dict(), ensure_ascii=False, indent=2
            ) + "\n"
            temp_path = path.with_name(path.name + ".tmp")
            temp_path.write_text(payload, encoding="utf-8")
            os.replace(temp_path, path)
        except OSError as exc:
            raise ScoreError(f"无法写入曲谱 {path}: {exc}") from exc

    @classmethod
    def load_json(cls, path: Path) -> "Score":
        """读取 JSON 曲谱。

        Args:
            path: 输入路径。

        Returns:
            曲谱。

        Raises:
            ScoreError: 文件无法读取或内容不合法。
        """
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise ScoreError(f"无法读取曲谱 {path}: {exc}") from exc
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ScoreError(f"曲谱不是合法 JSON: {exc}") from exc
        return cls.from_dict(data)

    def export_midi(self, path: Path, bpm: float = 120.0) -> None:
        """导出为标准 MIDI 文件。

        Args:
            path: 输出路径。
            bpm: 导出速度。

        Raises:
            ScoreError: 写入失败。
        """
        try:
            import mido
        except ImportError as exc:  # pragma: no cover - 运行环境已依赖 mido
            raise ScoreError("导出 MIDI 需要 mido") from exc

        if bpm <= 0:
            raise ScoreError("bpm 必须大于 0")
        try:
            ticks_per_beat = 480
            midi_title = _midi_safe_text(self.title)
            midi = mido.MidiFile(type=1, ticks_per_beat=ticks_per_beat)
            meta = mido.MidiTrack()
            meta.append(mido.MetaMessage("track_name", name=midi_title, time=0))
            meta.append(
                mido.MetaMessage(
                    "set_tempo", tempo=mido.bpm2tempo(bpm), time=0
                )
            )
            midi.tracks.append(meta)

            track = mido.MidiTrack()
            track.append(
                mido.MetaMessage("track_name", name=midi_title, time=0)
            )
            events: list[tuple[int, int, mido.Message]] = []
            for note in self.notes:
                start_tick = int(round(note.start * bpm / 60.0 * ticks_per_beat))
                end_tick = int(
                    round(note.end * bpm / 60.0 * ticks_per_beat)
                )
                end_tick = max(start_tick + 1, end_tick)
                events.append(
                    (
                        start_tick,
                        1,
                        mido.Message(
                            "note_on",
                            note=note.pitch,
                            velocity=note.velocity,
                            channel=0,
                            time=0,
                        ),
                    )
                )
                events.append(
                    (
                        end_tick,
                        0,
                        mido.Message(
                            "note_off",
                            note=note.pitch,
                            velocity=0,
                            channel=0,
                            time=0,
                        ),
                    )
                )
            events.sort(key=lambda item: (item[0], item[1]))
            previous = 0
            for tick, _priority, message in events:
                message.time = tick - previous
                track.append(message)
                previous = tick
            midi.tracks.append(track)
            path.parent.mkdir(parents=True, exist_ok=True)
            midi.save(path)
        except (OSError, UnicodeError) as exc:
            raise ScoreError(f"无法导出 MIDI: {exc}") from exc