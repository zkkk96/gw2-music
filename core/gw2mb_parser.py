"""gw2mb.com Music Box 归档解析与导入。

gw2mb 的 archive 页面把全部曲谱内联在一个 HTML 里，每首曲谱用
ABC 风格的文本保存，但存在一些非标准写法：

    - 时值可以写在音高前面，例如 ``2F``；
    - 八度标记可以写在时值后面，例如 ``B8/7,``；
    - 休止符可能带八度标记，例如 ``z'/5``；
    - 和弦也可以带前置时值，例如 ``2[F,Cf]``。

本模块负责从 HTML 中提取曲谱、把正文规范化成标准 ABC，并转换成
现有的 ``Score``。导入的曲谱会保留来源乐器和来源 id，便于界面标识。

只处理用户本地保存的归档页面，不进行网络抓取。
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

from core.abc_parser import parse_abc
from core.errors import SongLoadError
from core.score import Score

MAX_ARCHIVE_BYTES = 64 * 1024 * 1024
_ALLOWED_METERS = frozenset({"1/1", "1/2", "1/4", "1/8", "1/16"})
_BAR_TOKENS = frozenset({"|", "|:", ":|", "::", "||", "|]", "[|"})
_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_TEMPO_PATTERN = re.compile(r"\d+")
_VOID_TAGS = frozenset(
    {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    }
)
_CAPTURE_CLASSES = {
    "list_instrument": "instrument",
    "list_songtext": "body",
    "list_meter": "meter",
    "list_tempo": "tempo",
    "list_songname": "title",
    "list_user": "transcriber",
    "list_date": "updated",
}

# gw2mb 乐器名的中文显示文本，供导入界面和曲谱信息使用。
GW2MB_INSTRUMENT_LABELS = {
    "harp": "竖琴",
    "lute": "鲁特琴",
    "flute": "长笛",
    "bell": "铃（3 八度）",
    "bell2": "铃（2 八度）",
    "bass": "低音吉他",
    "horn": "号角",
}
GW2MB_INSTRUMENT_ORDER = ("harp", "lute", "flute", "bell", "bell2", "bass", "horn")

# gw2mb 乐器名到本项目乐器配置 ID 的建议映射。
# bell / bell2 的对应关系仍需游戏内确认，导入界面允许用户覆盖。
_GW2MB_PROFILE_IDS = {
    "harp": "c_major",
    "lute": "c_major",
    "flute": "e_major_flute",
    "bass": "c_major_bass",
    "horn": "e_major_horn",
    "bell": "d_dorian_choirbell",
    "bell2": "c_major_bell",
}


class Gw2mbParseError(SongLoadError):
    """归档页面无法读取或结构不合法。"""


class Gw2mbSongError(SongLoadError):
    """单首 gw2mb 曲谱没有可播放的音符。"""


class Gw2mbImportError(SongLoadError):
    """曲谱写入失败或目标文件已存在。"""


@dataclass(frozen=True)
class Gw2mbSong:
    """gw2mb 归档中的一首曲谱。"""

    archive_id: str
    instrument: str
    title: str
    transcriber: str
    updated: str
    meter: str
    tempo: int
    body: str

    @property
    def display_title(self) -> str:
        """返回界面显示用的标题。"""
        return self.title or f"gw2mb {self.archive_id}"


class _ArchiveHtmlParser(HTMLParser):
    """从归档 HTML 中提取歌曲字段。"""

    def __init__(self) -> None:
        """初始化解析状态。"""
        super().__init__(convert_charrefs=True)
        self.songs: list[Gw2mbSong] = []
        self._current: dict[str, str] | None = None
        self._capture_field: str | None = None
        self._capture_tag = ""
        self._capture_depth = 0
        self._buffer: list[str] = []

    def handle_starttag(
        self,
        tag: str,
        attrs: list[tuple[str, str | None]],
    ) -> None:
        """处理开始标签。

        Args:
            tag: 标签名，HTMLParser 已转成小写。
            attrs: 属性列表。
        """
        attributes = {name: value or "" for name, value in attrs}
        if tag == "li" and attributes.get("id", "").isdigit():
            self._finish_song()
            self._current = {
                "archive_id": attributes["id"],
                "instrument": "",
                "body": "",
                "meter": "",
                "tempo": "",
                "title": "",
                "transcriber": "",
                "updated": "",
            }
            return

        if self._current is None:
            return

        if self._capture_field is not None:
            if tag == "br":
                self._buffer.append("\n")
            if tag not in _VOID_TAGS:
                self._capture_depth += 1
            return

        class_text = attributes.get("class", "")
        for class_name in class_text.split():
            field = _CAPTURE_CLASSES.get(class_name)
            if field is not None:
                self._start_capture(field, tag)
                break

    def handle_endtag(self, tag: str) -> None:
        """处理结束标签。

        Args:
            tag: 标签名。
        """
        if self._capture_field is not None:
            if tag == self._capture_tag and self._capture_depth == 0:
                self._finish_capture()
            elif tag not in _VOID_TAGS:
                self._capture_depth = max(0, self._capture_depth - 1)
            return
        if tag == "li":
            self._finish_song()

    def handle_data(self, data: str) -> None:
        """收集正在捕获的文本。

        Args:
            data: 文本片段。
        """
        if self._capture_field is not None:
            self._buffer.append(data)

    def finish(self) -> None:
        """结束解析并提交最后一首歌曲。"""
        self._finish_song()

    def _start_capture(self, field: str, tag: str) -> None:
        """开始捕获一个字段。

        Args:
            field: 字段名。
            tag: 承载字段的标签名。
        """
        self._capture_field = field
        self._capture_tag = tag
        self._capture_depth = 0
        self._buffer = []

    def _finish_capture(self) -> None:
        """结束当前字段捕获并写入歌曲。"""
        if self._current is None or self._capture_field is None:
            return
        raw_text = "".join(self._buffer)
        if self._capture_field == "body":
            text = raw_text.strip()
        else:
            text = re.sub(r"\s+", " ", raw_text).strip()
        self._current[self._capture_field] = text
        self._capture_field = None
        self._capture_tag = ""
        self._capture_depth = 0
        self._buffer = []

    def _finish_song(self) -> None:
        """结束当前歌曲并加入结果列表。"""
        if self._capture_field is not None:
            self._finish_capture()
        if self._current is None:
            return
        current = self._current
        self._current = None
        tempo_match = _TEMPO_PATTERN.search(current.get("tempo", ""))
        tempo = int(tempo_match.group(0)) if tempo_match else 0
        song = Gw2mbSong(
            archive_id=current["archive_id"],
            instrument=current.get("instrument", "").strip().lower(),
            title=current.get("title", "").strip(),
            transcriber=current.get("transcriber", "").strip(),
            updated=current.get("updated", "").strip(),
            meter=current.get("meter", "").strip(),
            tempo=tempo,
            body=current.get("body", "").strip(),
        )
        if song.body or song.instrument:
            self.songs.append(song)


def parse_archive_html(text: str) -> tuple[Gw2mbSong, ...]:
    """解析 gw2mb 归档 HTML 文本。

    Args:
        text: 归档页面文本。

    Returns:
        按页面顺序排列的曲谱元组。

    Raises:
        Gw2mbParseError: 文本为空、不是归档页面或解析失败。
    """
    if not text or not text.strip():
        raise Gw2mbParseError("gw2mb 归档文件为空")

    parser = _ArchiveHtmlParser()
    try:
        parser.feed(text)
        parser.close()
        parser.finish()
    except Exception as exc:  # HTMLParser 对畸形输入也可能抛异常
        raise Gw2mbParseError(f"gw2mb 归档页面解析失败: {exc}") from exc

    if not parser.songs:
        raise Gw2mbParseError(
            "没有从文件中解析到 gw2mb 曲谱，请确认保存的是 archive.php 页面"
        )
    return tuple(parser.songs)


def load_archive(path: str | Path) -> tuple[Gw2mbSong, ...]:
    """读取本地 gw2mb 归档文件。

    Args:
        path: 归档 HTML 路径。

    Returns:
        曲谱元组。

    Raises:
        Gw2mbParseError: 文件不存在、过大、编码不支持或内容不合法。
    """
    archive_path = Path(path)
    try:
        size = archive_path.stat().st_size
    except OSError as exc:
        raise Gw2mbParseError(f"无法读取 gw2mb 归档 {archive_path}: {exc}") from exc

    if size > MAX_ARCHIVE_BYTES:
        raise Gw2mbParseError(
            f"gw2mb 归档文件过大（{size / 1024 / 1024:.1f} MB），"
            f"上限为 {MAX_ARCHIVE_BYTES // 1024 // 1024} MB"
        )

    try:
        text = archive_path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        raise Gw2mbParseError(
            f"gw2mb 归档不是 UTF-8 文本，请重新保存页面: {archive_path}"
        ) from exc
    except OSError as exc:
        raise Gw2mbParseError(f"无法读取 gw2mb 归档 {archive_path}: {exc}") from exc

    return parse_archive_html(text)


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

    ``list_meter`` 在 gw2mb 中表示默认时值（例如 1/4），直接作为
    ABC 的 ``L`` 字段；结合 ``Q:1/4=tempo`` 可以复现原始时值。

    Args:
        song: gw2mb 歌曲。

    Returns:
        带完整头字段的 ABC 文本。
    """
    # “%” 在 ABC 中表示注释，标题和转录者里的百分号需要替换成全角字符。
    title = _single_line(song.title).replace("%", "％") or f"gw2mb {song.archive_id}"
    meter = song.meter if song.meter in _ALLOWED_METERS else "1/4"
    tempo = song.tempo if 20 <= song.tempo <= 300 else 100
    transcriber = _single_line(song.transcriber).replace("%", "％")
    instrument = _single_line(song.instrument).replace("%", "％") or "unknown"

    lines = [
        "X:1",
        f"T:{title}",
        f"O:gw2mb archive {song.archive_id}",
        f"I:gw2mb-instrument={instrument}",
    ]
    if transcriber:
        lines.append(f"Z:{transcriber}")
    lines.extend(
        [
            "M:4/4",
            f"L:{meter}",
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
            f"无法解析 gw2mb 曲谱 {song.archive_id} {song.display_title}: {exc}"
        ) from exc

    score = result.score
    if not score.notes:
        raise Gw2mbSongError(
            f"gw2mb 曲谱 {song.archive_id} {song.display_title} 没有可播放的音符"
        )
    score.metadata.update(
        {
            "source": "gw2mb",
            "archive_id": song.archive_id,
            "source_instrument": song.instrument,
            "source_url": "http://gw2mb.com/archive.php",
            "transcriber": song.transcriber,
            "updated": song.updated,
        }
    )
    return score


def suggest_profile_id(source_instrument: str) -> str | None:
    """返回 gw2mb 乐器建议使用的本乐器配置 ID。

    Args:
        source_instrument: gw2mb 乐器名，例如 ``harp``。

    Returns:
        乐器配置 ID；未知乐器返回 None。
    """
    return _GW2MB_PROFILE_IDS.get(source_instrument.strip().lower())


def instrument_display_name(instrument: str) -> str:
    """返回 gw2mb 乐器的中文显示名。

    Args:
        instrument: gw2mb 乐器名，例如 ``harp``。

    Returns:
        中文名称；未知乐器返回原名或“未知”。
    """
    name = instrument.strip().lower()
    return GW2MB_INSTRUMENT_LABELS.get(name, instrument or "未知")


def safe_filename(song: Gw2mbSong, suffix: str) -> str:
    """生成安全的导入文件名。

    文件名包含来源乐器和归档 id，便于在曲谱列表中标识乐器并避免重名。

    Args:
        song: gw2mb 歌曲。
        suffix: 文件扩展名，例如 ``.abc``。

    Returns:
        去除 Windows 非法字符后的文件名。
    """
    title = _INVALID_FILENAME_CHARS.sub("_", song.display_title)
    title = re.sub(r"\s+", " ", title).strip(" .")
    if not title:
        title = f"gw2mb {song.archive_id}"
    title = title[:80].rstrip(" .") or f"gw2mb {song.archive_id}"
    instrument = _INVALID_FILENAME_CHARS.sub(
        "_", _single_line(song.instrument) or "unknown"
    )
    return f"{title} - [{instrument}] [gw2mb-{song.archive_id}]{suffix}"


def import_song(
    song: Gw2mbSong,
    output_dir: str | Path,
    file_format: str = "abc",
    overwrite: bool = False,
) -> Path:
    """把一首 gw2mb 曲谱写入磁盘。

    Args:
        song: gw2mb 歌曲。
        output_dir: 输出目录。
        file_format: ``abc`` 或 ``json``。
        overwrite: 是否覆盖已存在的文件。

    Returns:
        写入的文件路径。

    Raises:
        ValueError: 文件格式不受支持。
        Gw2mbSongError: 曲谱没有可播放音符。
        Gw2mbImportError: 文件已存在或写入失败。
    """
    if file_format not in {"abc", "json"}:
        raise ValueError(f"不支持的导出格式: {file_format}")

    score = to_score(song)
    directory = Path(output_dir)
    suffix = ".abc" if file_format == "abc" else ".json"
    path = directory / safe_filename(song, suffix)

    if path.exists() and not overwrite:
        raise Gw2mbImportError(f"文件已存在，已跳过: {path.name}")

    try:
        directory.mkdir(parents=True, exist_ok=True)
        if file_format == "abc":
            _write_text_atomic(path, build_abc(song))
        else:
            score.save_json(path)
    except SongLoadError as exc:
        raise Gw2mbImportError(f"写入曲谱失败 {path.name}: {exc}") from exc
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