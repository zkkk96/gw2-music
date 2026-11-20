"""输入后端协议。

播放器只依赖这个协议，测试时可以换成记录型后端，不产生真实按键。
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from core.keys import KeyChord


@runtime_checkable
class InputBackend(Protocol):
    """把组合键发送到操作系统的后端。"""

    def press(self, chord: KeyChord) -> None:
        """按下组合键。

        Args:
            chord: 要按下的组合键。
        """
        ...

    def release(self, chord: KeyChord) -> None:
        """释放组合键。

        Args:
            chord: 要释放的组合键。
        """
        ...

    def release_all(self) -> None:
        """释放所有仍处于按下状态的按键。"""
        ...

    def tap(self, chord: KeyChord, hold_ms: int) -> None:
        """按下并释放组合键。

        Args:
            chord: 组合键。
            hold_ms: 按住时长。
        """
        ...