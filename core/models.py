"""跨模块共享的数据模型。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class NoteEvent:
    """一个带绝对时间的 MIDI 音符。"""

    time: float
    duration: float
    pitch: int
    velocity: int
    channel: int
    track: int