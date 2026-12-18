"""gw2mb Music Box 曲谱的粘贴导入与规范化。

支持两种粘贴内容：

    - BlishHUD XML：站点 Export Song 生成的 ``<song>`` 文档；
    - Music Box 记谱：站点播放器使用的那段文本，写法接近 ABC，但
      允许时值前置、八度标记后置等非标准形式。

两种内容最终都会转换成标准 ABC 文本，保存为 ``.abc`` 曲谱。

注意：gw2mb 的拍号不是 ABC 的默认时值。站点的时值公式是
``默认时值 = 全音符 × 拍号分母 / 16``，因此 ``1/2`` 对应 ``L:1/8``，
``1/8`` 对应 ``L:1/2``。
"""

from __future__ import annotations

import os
import re
import xml.etree.ElementTree as ElementTree
from dataclasses import dataclass, field
from pathlib import Path

from core.abc_parser import parse_abc
from core.errors import SongLoadError
from core.score import Score

MAX_IMPORT_BYTES = 8 * 1024 * 1024
_ALLOWED_METERS = frozenset({"1/1", "1/2", "1/4", "1/8", "1/16"})
_ABC_LENGTH_BY_METER = {
    "1/1": "1/16",
    "1/2": "1/8",
    "1/4": "1/4",
    "1/8": "1/2",
    "1/16": "1/1",
}
_BAR_TOKENS = frozenset({"|", "|:", ":|", "::", "||", "|]", "[|"})
_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_TEMPO_PATTERN = re.compile(r"\d+")
_ARCHIVE_ID_PATTERN = re.compile(r"gw2mb-(\d+)", re.IGNORECASE)


class Gw2mbParseError(SongLoadError):
    """粘贴内容无法识别或结构不合法。"""


class Gw2mbSongError(SongLoadError):
    """曲谱没有可播放的音符。"""


class Gw2mbImportError(SongLoadError):
    """曲谱写入失败或目标文件已存在。"""


@dataclass(frozen=True)
class Gw2mbSong:
    """一首待导入的 gw2mb 曲谱。"""

    title: str
    body: str
    meter: str = "1/4"
    tempo: int = 100
    transcriber: str = ""
    archive_id: str = ""
    updated: str = ""
    instrument: str = "harp"
    warnings: tuple[str, ...] = field(default_factory=tuple)

    @property
    def display_title(self) -> str:
        """返回界面显示用的标题。"""
        return self.title or (
            f"gw2mb {self.archive_id}" if self.archive_id else "未命名曲谱"
        )


def normalize_song_body(body: str) -> str:
    """把 gw2mb 曲谱正文规范化为标准 ABC 片段。

    Args:
        body: 原始曲谱正文。

    Returns:
        规范化后的正文，音符之间以空格分隔。
    """
    tokens: list[str] = []
    for raw_token in body.split():
        token = raw_token.strip()
        if not token:
            continue
        normalized = _normalize_token(token)
        if normalized:
            tokens.append(normalized)
    return " ".join(tokens)


def _normalize_token(token: str) -> str:
    """规范化单个记号。

    gw2mb 的 JS 通过“删除数字和斜杠得到音高、删除字母得到时值”的方式
    解析，这里采用同样的规则，从而兼容时值前置、八度标记后置等写法。

    Args:
        token: 原始记号。

    Returns:
        规范化后的记号；无法识别时原样返回。
    """
    if token in _BAR_TOKENS:
        return token

    if "[" in token or "]" in token:
        return _normalize_chord_token(token)

    pitch = "".join(char for char in token if char not in "0123456789/")
    length = "".join(char for char in token if char in "0123456789/")
    if not pitch:
        return length
    if pitch[0] in "zZxX":
        # 休止符的八度标记没有意义，直接去掉。
        pitch = pitch[0]
    return pitch + length


def _normalize_chord_token(token: str) -> str:
    """规范化带和弦括号的记号。

    gw2mb 的和弦时值可能写在括号内部、括号前面或括号后面，例如
    ``[G/4]``、``2[F,Cf]``、``[A,A]/2``。gw2mb 的 JS 会把整个记号里的
    数字和斜杠都当作和弦时值，因此这里也把时值统一移动到括号之后。

    Args:
        token: 含 ``[]`` 的记号。

    Returns:
        规范化后的记号；括号不完整时原样返回。
    """
    if token.count("[") != 1 or token.count("]") != 1:
        return token

    pitch = "".join(char for char in token if char not in "0123456789/")
    length = "".join(char for char in token if char in "0123456789/")
    if not pitch.startswith("[") or not pitch.endswith("]"):
        return token
    return pitch + length


def build_abc(song: Gw2mbSong) -> str:
    """把 gw2mb 歌曲转换为标准 ABC 文本。

    Args:
        song: gw2mb 歌曲。

    Returns:
        带完整头字段的 ABC 文本。
    """
    # “%” 在 ABC 中表示注释，标题和转录者里的百分号需要替换成全角字符。
    title = _single_line(song.title).replace("%", "％") or song.display_title
    meter = song.meter if song.meter in _ALLOWED_METERS else "1/4"
    default_length = _ABC_LENGTH_BY_METER[meter]
    tempo = song.tempo if 20 <= song.tempo <= 300 else 100
    transcriber = _single_line(song.transcriber).replace("%", "％")

    lines = ["X:1", f"T:{title}"]
    if song.archive_id:
        lines.append(f"O:gw2mb archive {song.archive_id}")
    lines.append("I:gw2mb-instrument=harp")
    if transcriber:
        lines.append(f"Z:{transcriber}")
    lines.extend(
        [
            "M:4/4",
            f"L:{default_length}",
            f"Q:1/4={tempo}",
            "K:C",
            normalize_song_body(song.body),
            "",
        ]
    )
    return "\n".join(lines)


def to_score(song: Gw2mbSong) -> Score:
    """把 gw2mb 歌曲转换为 Score。

    Args:
        song: gw2mb 歌曲。

    Returns:
        曲谱对象，metadata 中包含来源信息。

    Raises:
        Gw2mbSongError: 曲谱无法解析或没有音符。
    """
    abc_text = build_abc(song)
    try:
        result = parse_abc(abc_text, title_fallback=song.display_title)
    except SongLoadError as exc:
        raise Gw2mbSongError(
            f"无法解析曲谱 {song.display_title}: {exc}"
        ) from exc

    score = result.score
    if not score.notes:
        raise Gw2mbSongError(f"曲谱 {song.display_title} 没有可播放的音符")
    score.metadata.update(
        {
            "source": "gw2mb",
            "source_instrument": "harp",
        }
    )
    if song.archive_id:
        score.metadata["archive_id"] = song.archive_id
    if song.transcriber:
        score.metadata["transcriber"] = song.transcriber
    return score


def parse_blishhud_xml(
    text: str | bytes,
    source_name: str = "",
) -> Gw2mbSong:
    """解析 BlishHUD XML 曲谱。

    Args:
        text: XML 文本或字节。
        source_name: 来源文件名，用于提取 gw2mb 归档 ID。

    Returns:
        解析后的歌曲。

    Raises:
        Gw2mbParseError: 内容过大、不是合法 XML、乐器不是竖琴或缺少旋律。
    """
    raw = text.encode("utf-8") if isinstance(text, str) else text
    if len(raw) > MAX_IMPORT_BYTES:
        raise Gw2mbParseError(
            f"内容过大（{len(raw) / 1024 / 1024:.1f} MB），"
            f"上限为 {MAX_IMPORT_BYTES // 1024 // 1024} MB"
        )

    head = raw[:4096].decode("utf-8", errors="ignore").lower()
    if "<!doctype" in head or "<!entity" in head:
        raise Gw2mbParseError("不支持包含 DOCTYPE 或 ENTITY 的 XML")

    try:
        root = ElementTree.fromstring(raw)
    except ElementTree.ParseError as exc:
        raise Gw2mbParseError(f"XML 解析失败: {exc}") from exc

    if root.tag.lower() != "song":
        raise Gw2mbParseError("XML 根节点必须是 <song>")

    values = {
        child.tag.lower(): (child.text or "").strip()
        for child in root
    }

    def read(tag: str) -> str:
        return values.get(tag, "")

    melody = read("melody")
    if not melody:
        raise Gw2mbParseError("BlishHUD XML 缺少 <melody> 内容")

    instrument = read("instrument").lower() or "harp"
    if instrument != "harp":
        raise Gw2mbParseError(
            f"只支持竖琴曲谱，当前 XML 的乐器是 {instrument!r}"
        )

    warnings: list[str] = []
    meter = read("meter") or "1/4"
    if meter not in _ALLOWED_METERS:
        warnings.append(f"不支持的拍号 {meter!r}，已按 1/4 处理")
        meter = "1/4"

    raw_tempo = read("tempo")
    tempo_match = _TEMPO_PATTERN.search(raw_tempo)
    if tempo_match is None:
        tempo = 100
        if raw_tempo:
            warnings.append(f"无法识别速度 {raw_tempo!r}，已按 100 处理")
    else:
        tempo = int(tempo_match.group(0))
        if not 20 <= tempo <= 300:
            warnings.append(f"速度 {tempo} 超出 20-300，已按 100 处理")
            tempo = 100

    archive_match = _ARCHIVE_ID_PATTERN.search(source_name)
    archive_id = archive_match.group(1) if archive_match is not None else ""

    return Gw2mbSong(
        title=read("title") or _stem_title(source_name),
        body=melody,
        meter=meter,
        tempo=tempo,
        transcriber=read("user"),
        archive_id=archive_id,
        instrument="harp",
        warnings=tuple(warnings),
    )


def load_blishhud_xml(path: str | Path) -> Gw2mbSong:
    """读取本地 BlishHUD XML 文件。

    Args:
        path: XML 文件路径。

    Returns:
        解析后的歌曲。

    Raises:
        Gw2mbParseError: 文件无法读取、过大或内容不合法。
    """
    xml_path = Path(path)
    try:
        size = xml_path.stat().st_size
    except OSError as exc:
        raise Gw2mbParseError(f"无法读取 XML 文件 {xml_path}: {exc}") from exc
    if size > MAX_IMPORT_BYTES:
        raise Gw2mbParseError(
            f"XML 文件过大（{size / 1024 / 1024:.1f} MB），"
            f"上限为 {MAX_IMPORT_BYTES // 1024 // 1024} MB"
        )
    try:
        text = xml_path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        raise Gw2mbParseError(f"无法读取 XML 文件 {xml_path}: {exc}") from exc
    return parse_blishhud_xml(text, source_name=xml_path.name)


def parse_pasted_notation(
    body: str,
    title: str,
    meter: str = "1/4",
    tempo: int = 100,
    transcriber: str = "",
) -> Gw2mbSong:
    """解析手动粘贴的 Music Box 记谱。

    Args:
        body: 粘贴的记谱正文。
        title: 曲名。
        meter: 拍号，例如 ``1/4``。
        tempo: 速度。
        transcriber: 转录者。

    Returns:
        解析后的歌曲。

    Raises:
        Gw2mbParseError: 正文为空或参数不合法。
    """
    normalized = normalize_song_body(body)
    if not normalized:
        raise Gw2mbParseError("没有识别到任何记谱内容")

    warnings: list[str] = []
    if meter not in _ALLOWED_METERS:
        warnings.append(f"不支持的拍号 {meter!r}，已按 1/4 处理")
        meter = "1/4"
    if not 20 <= tempo <= 300:
        warnings.append(f"速度 {tempo} 超出 20-300，已按 100 处理")
        tempo = 100

    return Gw2mbSong(
        title=_single_line(title) or "粘贴导入曲谱",
        body=normalized,
        meter=meter,
        tempo=tempo,
        transcriber=_single_line(transcriber),
        instrument="harp",
        warnings=tuple(warnings),
    )


def safe_filename(song: Gw2mbSong, suffix: str = ".abc") -> str:
    """生成安全的导入文件名。

    Args:
        song: gw2mb 歌曲。
        suffix: 文件扩展名。

    Returns:
        去除 Windows 非法字符后的文件名。
    """
    title = _INVALID_FILENAME_CHARS.sub("_", song.display_title)
    title = re.sub(r"\s+", " ", title).strip(" .")
    if not title:
        title = "gw2mb-harp"
    title = title[:80].rstrip(" .") or "gw2mb-harp"
    if song.archive_id:
        return f"{title} - [harp] [gw2mb-{song.archive_id}]{suffix}"
    return f"{title} - [harp]{suffix}"


def import_song(
    song: Gw2mbSong,
    output_dir: str | Path,
    overwrite: bool = False,
) -> Path:
    """把一首 gw2mb 曲谱保存为 ABC 文件。

    Args:
        song: gw2mb 歌曲。
        output_dir: 输出目录。
        overwrite: 是否覆盖已存在的文件。

    Returns:
        写入的文件路径。

    Raises:
        Gw2mbSongError: 曲谱没有可播放音符。
        Gw2mbImportError: 文件已存在或写入失败。
    """
    # 先转换一次，确保导入的文件确实可以播放。
    to_score(song)
    directory = Path(output_dir)
    path = directory / safe_filename(song, ".abc")

    if path.exists() and not overwrite:
        raise Gw2mbImportError(f"文件已存在，已跳过: {path.name}")

    try:
        directory.mkdir(parents=True, exist_ok=True)
        _write_text_atomic(path, build_abc(song))
    except OSError as exc:
        raise Gw2mbImportError(f"写入曲谱失败 {path.name}: {exc}") from exc
    return path


def _write_text_atomic(path: Path, text: str) -> None:
    """原子写入文本文件。

    Args:
        path: 目标路径。
        text: 文件内容。
    """
    temp_path = path.with_name(path.name + ".tmp")
    temp_path.write_text(text, encoding="utf-8")
    os.replace(temp_path, path)


def _single_line(text: str) -> str:
    """把文本压缩成单行。

    Args:
        text: 原始文本。

    Returns:
        去除换行和多余空白的文本。
    """
    return re.sub(r"\s+", " ", text).strip()


def _stem_title(source_name: str) -> str:
    """从文件名生成标题。

    Args:
        source_name: 来源文件名。

    Returns:
        去掉扩展名和来源标记的标题。
    """
    stem = Path(source_name).stem if source_name else ""
    stem = re.sub(r"\s*-\s*\[harp\].*$", "", stem, flags=re.IGNORECASE)
    return _single_line(stem) or "粘贴导入曲谱"