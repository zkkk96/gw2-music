"""跨模块共享的数据模型。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class NoteEvent:
    """一个带绝对时间的音符。"""

    time: float
    duration: float
    pitch: int
    velocity: int
    channel: int = 0
    track: int = 0


@dataclass(frozen=True)
class Song:
    """一首已解析的曲谱。

    曲谱来源统一为 ABC 或 Score JSON，不再区分钟/轨道。
    """

    title: str
    notes: tuple[NoteEvent, ...]
    duration: float
    path: Path | None = None
    metadata: dict[str, str] = field(default_factory=dict)
    warnings: tuple[str, ...] = ()

    @property
    def note_count(self) -> int:
        """返回音符数量。"""
        return len(self.notes)

    @property
    def has_notes(self) -> bool:
        """返回是否至少有一个音符。"""
        return bool(self.notes)