"""本地 MIDI 试听。

使用 Windows MCI 打开一个临时 MIDI 文件，由系统自带的 MIDI 合成器播放。
不依赖游戏、不发送按键，只用于在编辑/播放前确认曲谱内容。
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import os
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

from core.models import NoteEvent
from core.score import Score, ScoreError

MciSend = Callable[[str], str]


class PreviewError(ValueError):
    """本地试听失败。"""


try:
    _winmm = ctypes.WinDLL("winmm", use_last_error=True)
except OSError:  # pragma: no cover - 非 Windows 环境
    _winmm = None

if _winmm is not None:
    _winmm.mciSendStringW.argtypes = (
        wintypes.LPCWSTR,
        wintypes.LPWSTR,
        wintypes.UINT,
        wintypes.HWND,
    )
    _winmm.mciSendStringW.restype = wintypes.UINT
    _winmm.mciGetErrorStringW.argtypes = (
        wintypes.UINT,
        wintypes.LPWSTR,
        wintypes.UINT,
    )
    _winmm.mciGetErrorStringW.restype = wintypes.BOOL


def _mci_send(command: str) -> str:
    """执行一条 MCI 命令。

    Args:
        command: MCI 命令文本。

    Returns:
        命令返回的字符串。

    Raises:
        PreviewError: MCI 不可用或命令执行失败。
    """
    if _winmm is None:
        raise PreviewError("本地试听只支持 Windows")
    buffer = ctypes.create_unicode_buffer(1024)
    code = _winmm.mciSendStringW(command, buffer, len(buffer), None)
    if code != 0:
        error_buffer = ctypes.create_unicode_buffer(1024)
        _winmm.mciGetErrorStringW(code, error_buffer, len(error_buffer))
        raise PreviewError(
            f"MCI 命令失败: {command} -> {error_buffer.value} (code {code})"
        )
    return buffer.value


def build_preview_score(
    notes: tuple[NoteEvent, ...] | list[NoteEvent],
    title: str = "本地试听",
) -> Score:
    """把 NoteEvent 转成用于试听的 Score。

    Args:
        notes: 音符事件。
        title: 试听标题。

    Returns:
        曲谱。

    Raises:
        PreviewError: 没有音符或转换失败。
    """
    if not notes:
        raise PreviewError("没有可试听的音符")
    try:
        return Score.from_note_events(notes, title=title)
    except ScoreError as exc:
        raise PreviewError(f"试听曲谱无效: {exc}") from exc


def write_preview_midi(score: Score, path: Path) -> None:
    """把曲谱写成用于 MCI 播放的临时 MIDI。

    Args:
        score: 曲谱。
        path: 输出路径。

    Raises:
        PreviewError: 写入或导出失败。
    """
    try:
        score.export_midi(path, bpm=120.0)
    except ScoreError as exc:
        raise PreviewError(f"无法生成试听 MIDI: {exc}") from exc


class MidiPreviewPlayer:
    """使用 MCI 播放本地 MIDI 试听。"""

    def __init__(
        self,
        mci_send: MciSend | None = None,
        alias: str | None = None,
    ) -> None:
        """初始化试听播放器。

        Args:
            mci_send: MCI 发送函数，测试时可注入假实现。
            alias: MCI 别名；默认包含进程 ID。
        """
        self._send: MciSend = mci_send or _mci_send
        self._alias = alias or f"gw2music_preview_{os.getpid()}"
        self._opened = False
        self._active = False
        self._started_at = 0.0
        self._duration = 0.0
        self._temp_path: Path | None = None

    @property
    def duration(self) -> float:
        """返回当前试听时长。"""
        return self._duration

    def play_score(self, score: Score) -> None:
        """开始播放曲谱试听。

        Args:
            score: 曲谱。

        Raises:
            PreviewError: 曲谱为空或 MCI 播放失败。
        """
        if not score.notes:
            raise PreviewError("没有可试听的音符")
        self.close()
        temp_path = Path(tempfile.gettempdir()) / (
            f"gw2music_preview_{os.getpid()}_{int(time.time() * 1000)}.mid"
        )
        write_preview_midi(score, temp_path)
        self._temp_path = temp_path
        try:
            self._send(f'open "{temp_path}" type sequencer alias {self._alias}')
            self._opened = True
            self._send(f"play {self._alias}")
        except PreviewError:
            self._cleanup()
            raise
        self._active = True
        self._duration = max(0.1, score.duration)
        self._started_at = time.monotonic()

    def is_playing(self) -> bool:
        """返回试听是否仍在播放。

        Returns:
            正在播放返回 True。
        """
        if not self._active:
            return False
        try:
            mode = self._send(f"status {self._alias} mode").strip().lower()
        except PreviewError:
            return time.monotonic() - self._started_at < self._duration
        if mode in {"playing", "paused"}:
            return True
        if mode in {"stopped", "not ready"}:
            self._active = False
            return False
        return time.monotonic() - self._started_at < self._duration

    def stop(self) -> None:
        """停止试听。"""
        if not self._opened:
            self._active = False
            return
        try:
            self._send(f"stop {self._alias}")
        except PreviewError as exc:
            print(f"[警告] 停止本地试听失败: {exc}", file=sys.stderr)
        self._active = False

    def close(self) -> None:
        """关闭 MCI 别名并删除临时 MIDI。"""
        self.stop()
        self._cleanup()

    def _cleanup(self) -> None:
        """关闭别名并删除临时文件。"""
        if self._opened:
            try:
                self._send(f"close {self._alias}")
            except PreviewError as exc:
                print(f"[警告] 关闭本地试听失败: {exc}", file=sys.stderr)
            self._opened = False
        if self._temp_path is not None:
            try:
                self._temp_path.unlink(missing_ok=True)
            except OSError as exc:
                print(f"[警告] 删除试听临时文件失败: {exc}", file=sys.stderr)
            self._temp_path = None
        self._active = False

    def __del__(self) -> None:
        """对象销毁时尽力清理。"""
        try:
            self.close()
        except Exception:  # noqa: BLE001 - 析构阶段不能抛异常
            pass