"""统一加载 ABC 和 Score JSON 曲谱。

播放管线、导入器和主界面都通过这里读取曲谱，按扩展名分发：
    - ``.abc`` -> core.abc_parser
    - ``.json`` -> core.score.Score
"""

from __future__ import annotations

from pathlib import Path

from core.abc_parser import parse_abc_file
from core.errors import SongLoadError
from core.models import Song
from core.score import Score

_SUPPORTED_SUFFIXES = frozenset({".abc", ".json"})


def _score_to_song(
    score: Score,
    path: Path,
    warnings: tuple[str, ...],
    allow_empty: bool,
) -> Song:
    """把 Score 转换为统一的 Song 结构。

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
    return Song(
        title=score.title or path.stem,
        notes=score.to_note_events(),
        duration=score.duration,
        path=path,
        metadata=dict(score.metadata),
        warnings=tuple(warnings),
    )


def load_song(
    path: str | Path,
    allow_empty: bool = False,
) -> Song:
    """按扩展名加载曲谱。

    Args:
        path: 曲谱路径。
        allow_empty: 是否允许返回没有音符的结果。

    Returns:
        统一的曲谱结构。

    Raises:
        SongLoadError: 文件无法读取、格式不支持或没有音符。
    """
    song_path = Path(path)
    suffix = song_path.suffix.lower()

    if suffix == ".abc":
        result = parse_abc_file(song_path)
        return _score_to_song(
            result.score,
            song_path,
            result.warnings,
            allow_empty,
        )

    if suffix == ".json":
        score = Score.load_json(song_path)
        return _score_to_song(score, song_path, (), allow_empty)

    supported = ", ".join(sorted(_SUPPORTED_SUFFIXES))
    raise SongLoadError(
        f"不支持的曲谱格式 {suffix or '(无扩展名)'}，支持: {supported}"
    )