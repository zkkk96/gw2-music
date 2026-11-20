"""统一加载 MIDI、ABC 和 Score JSON 曲谱。

播放管线、命令行和主界面都通过这里读取曲谱，按扩展名分发：
    - ``.mid`` / ``.midi`` -> core.midi_parser
    - ``.abc`` -> core.abc_parser
    - ``.json`` -> core.score.Score
"""

from __future__ import annotations

from pathlib import Path

from core.abc_parser import parse_abc_file
from core.errors import SongLoadError
from core.midi_parser import MidiTrackInfo, ParsedMidi, parse_midi
from core.score import Score

_MIDI_SUFFIXES = frozenset({".mid", ".midi"})
_SUPPORTED_SUFFIXES = frozenset({".mid", ".midi", ".abc", ".json"})


def _score_to_parsed(
    score: Score,
    path: Path,
    warnings: tuple[str, ...],
    allow_empty: bool,
) -> ParsedMidi:
    """把 Score 转换为统一的 ParsedMidi 结构。

    Args:
        score: 曲谱。
        path: 来源路径。
        warnings: 解析警告。
        allow_empty: 是否允许没有音符。

    Returns:
        统一的曲谱结构。

    Raises:
        SongLoadError: 没有音符且不允许为空。
    """
    if not score.notes and not allow_empty:
        raise SongLoadError(f"曲谱中没有可播放的音符: {path.name}")
    notes = score.to_note_events()
    title = score.title or path.stem
    tracks = (
        MidiTrackInfo(
            index=0,
            name=title,
            note_count=len(notes),
            drum_note_count=0,
        ),
    )
    return ParsedMidi(
        path=path,
        tracks=tracks,
        notes=notes,
        duration=score.duration,
        tempo_changes=0,
        warnings=tuple(warnings),
    )


def load_song(
    path: str | Path,
    track: int | None = None,
    include_drums: bool = False,
    allow_empty: bool = False,
) -> ParsedMidi:
    """按扩展名加载曲谱。

    Args:
        path: 曲谱路径。
        track: 只加载指定轨道；ABC/JSON 只支持 None 或 0。
        include_drums: 是否保留 MIDI 鼓通道。
        allow_empty: 是否允许返回没有音符的结果。

    Returns:
        统一的曲谱结构。

    Raises:
        SongLoadError: 文件无法读取、格式不支持或没有音符。
    """
    song_path = Path(path)
    suffix = song_path.suffix.lower()

    if suffix in _MIDI_SUFFIXES:
        return parse_midi(
            song_path,
            track=track,
            include_drums=include_drums,
            allow_empty=allow_empty,
        )

    if suffix == ".abc":
        if track not in (None, 0):
            raise SongLoadError("ABC 曲谱只有一条轨道，--track 只能为 0 或省略")
        result = parse_abc_file(song_path)
        return _score_to_parsed(
            result.score,
            song_path,
            result.warnings,
            allow_empty,
        )

    if suffix == ".json":
        if track not in (None, 0):
            raise SongLoadError("JSON 曲谱只有一条轨道，--track 只能为 0 或省略")
        score = Score.load_json(song_path)
        return _score_to_parsed(score, song_path, (), allow_empty)

    supported = ", ".join(sorted(_SUPPORTED_SUFFIXES))
    raise SongLoadError(
        f"不支持的曲谱格式 {suffix or '(无扩展名)'}，支持: {supported}"
    )