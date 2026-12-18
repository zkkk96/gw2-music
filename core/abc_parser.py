"""ABC 记谱解析器。

支持 GW2 社区常见的标准 ABC 子集：头字段、调号、升降号、时值、和弦、
休止、简单重复段和行内速度/调号变化。不支持多声部、装饰音细节、
第一/第二结尾和复杂连音，遇到时会记录警告并尽量继续。

解析结果是 ``core.score.Score``，可直接交给曲谱编辑器或播放管线。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from core.errors import SongLoadError
from core.score import Score, ScoreNote

_LETTER_SEMITONE = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_SHARP_ORDER = ("F", "C", "G", "D", "A", "E", "B")
_FLAT_ORDER = ("B", "E", "A", "D", "G", "C", "F")
_MAJOR_SIGNATURES: dict[int, int] = {
    0: 0,   # C
    7: 1,   # G
    2: 2,   # D
    9: 3,   # A
    4: 4,   # E
    11: 5,  # B
    6: 6,   # F#
    1: -5,  # Db
    5: -1,  # F
    10: -2, # Bb
    3: -3,  # Eb
    8: -4,  # Ab
}
_MODE_OFFSETS = {
    "maj": 0,
    "major": 0,
    "ion": 0,
    "ionian": 0,
    "min": 3,
    "minor": 3,
    "m": 3,
    "aeo": 3,
    "aeolian": 3,
    "dor": -2,
    "dorian": -2,
    "phr": -4,
    "phrygian": -4,
    "lyd": 5,
    "lydian": 5,
    "mix": -7,
    "mixolydian": -7,
    "loc": 1,
    "locrian": 1,
}


class AbcParseError(SongLoadError):
    """ABC 文本不合法或无法解析。"""


@dataclass(frozen=True)
class AbcParseResult:
    """ABC 解析结果。"""

    score: Score
    warnings: tuple[str, ...]


def _parse_fraction(text: str, default: Fraction) -> Fraction:
    """解析 ``1/8`` 形式的分数。

    Args:
        text: 文本。
        default: 无法解析时的默认值。

    Returns:
        分数。
    """
    match = re.search(r"(\d+)\s*/\s*(\d+)", text)
    if not match:
        return default
    numerator = int(match.group(1))
    denominator = int(match.group(2))
    if numerator <= 0 or denominator <= 0:
        return default
    return Fraction(numerator, denominator)


def _parse_tempo(text: str | None) -> tuple[float, Fraction]:
    """解析 Q 字段。

    Args:
        text: Q 字段内容。

    Returns:
        ``(BPM, 拍长分数)``。
    """
    if not text:
        return 120.0, Fraction(1, 4)
    match = re.search(r"(?:(\d+)\s*/\s*(\d+)\s*=\s*)?(\d+)", text)
    if not match:
        return 120.0, Fraction(1, 4)
    bpm = float(match.group(3))
    if bpm <= 0:
        return 120.0, Fraction(1, 4)
    beat = Fraction(1, 4)
    if match.group(1) and match.group(2):
        numerator = int(match.group(1))
        denominator = int(match.group(2))
        if numerator > 0 and denominator > 0:
            beat = Fraction(numerator, denominator)
    return bpm, beat


def _parse_key(text: str) -> tuple[dict[str, int], str, list[str]]:
    """解析 K 字段并生成调号升降映射。

    Args:
        text: K 字段内容。

    Returns:
        ``(字母 -> 升降号, 规范化调名, 警告列表)``。
    """
    warnings: list[str] = []
    cleaned = text.strip().split()[0] if text.strip() else "C"
    if cleaned.lower() in {"none", "c"}:
        return {}, "C", warnings

    match = re.match(r"^([A-Ga-g])([#b]?)(.*)$", cleaned)
    if not match:
        warnings.append(f"无法识别调号 {text!r}，按 C 大调处理")
        return {}, "C", warnings

    root_letter = match.group(1).upper()
    accidental = 1 if match.group(2) == "#" else -1 if match.group(2) == "b" else 0
    mode_text = match.group(3).lower() or "maj"
    mode_offset = _MODE_OFFSETS.get(mode_text)
    if mode_offset is None:
        warnings.append(f"不支持的调式 {mode_text!r}，按同名大调处理")
        mode_offset = 0

    tonic_pc = (_LETTER_SEMITONE[root_letter] + accidental) % 12
    relative_pc = (tonic_pc + mode_offset) % 12
    signature = _MAJOR_SIGNATURES.get(relative_pc, 0)

    accidentals: dict[str, int] = {}
    if signature > 0:
        for letter in _SHARP_ORDER[:signature]:
            accidentals[letter] = 1
    elif signature < 0:
        for letter in _FLAT_ORDER[: -signature]:
            accidentals[letter] = -1
    return accidentals, cleaned, warnings


def _split_headers(text: str) -> tuple[dict[str, list[str]], str, list[str]]:
    """拆分 ABC 头字段和正文。

    Args:
        text: ABC 全文。

    Returns:
        ``(头字段字典, 正文, 警告列表)``。
    """
    headers: dict[str, list[str]] = {}
    body_lines: list[str] = []
    warnings: list[str] = []
    in_body = False

    for raw_line in text.splitlines():
        line = raw_line.split("%", 1)[0].strip()
        if not line:
            continue
        if not in_body:
            match = re.match(r"^([A-Za-z]):\s*(.*)$", line)
            if match:
                field = match.group(1).upper()
                headers.setdefault(field, []).append(match.group(2).strip())
                if field == "K":
                    in_body = True
                continue
            in_body = True
        body_lines.append(line)

    if "K" not in headers:
        warnings.append("缺少 K 调号字段，按 C 大调处理")
    voice_count = len(headers.get("V", []))
    if voice_count > 1:
        warnings.append(f"检测到 {voice_count} 个声部，已合并为单轨")
    return headers, "\n".join(body_lines), warnings


def _expand_repeats(body: str, warnings: list[str]) -> str:
    """展开简单的 ``|: ... :|`` 重复段。

    Args:
        body: ABC 正文。
        warnings: 警告列表。

    Returns:
        展开后的正文。
    """
    if "[1" in body or "[2" in body:
        warnings.append("暂不支持第一/第二结尾，已按顺序播放")
    if "::" in body:
        warnings.append("遇到 :: 重复标记，按相邻重复段处理")
        body = body.replace("::", ":| |:")

    result: list[str] = []
    position = 0
    while position < len(body):
        start = body.find("|:", position)
        if start == -1:
            result.append(body[position:])
            break
        result.append(body[position:start])
        end = body.find(":|", start + 2)
        if end == -1:
            warnings.append("存在未闭合的 |: 重复段，按单次播放")
            result.append(body[start + 2 :])
            break
        section = body[start + 2 : end]
        if "|:" in section:
            warnings.append("嵌套重复段可能解析不准确")
        result.append(section)
        result.append(section)
        position = end + 2
    return "".join(result)


class _AbcParser:
    """逐字符解析 ABC 正文。"""

    def __init__(
        self,
        body: str,
        default_length: Fraction,
        bpm: float,
        beat_fraction: Fraction,
        key_accidentals: dict[str, int],
        warnings: list[str],
    ) -> None:
        """初始化解析器。

        Args:
            body: 已展开重复段的正文。
            default_length: 默认音符时值（整音符的分数）。
            bpm: 速度。
            beat_fraction: Q 字段定义的拍长。
            key_accidentals: 调号映射。
            warnings: 外部警告列表。
        """
        self.text = body
        self.index = 0
        self.default_length = default_length
        self.bpm = bpm
        self.beat_fraction = beat_fraction
        self.key_accidentals = key_accidentals
        self.warnings = warnings
        self._warned: set[str] = set()
        self.bar_accidentals: dict[tuple[str, int], int] = {}
        self.notes: list[ScoreNote] = []
        self.time = 0.0
        self.last_note: ScoreNote | None = None
        self.tie_pending = False

    def parse(self) -> Score:
        """解析正文。

        Returns:
            曲谱。
        """
        while self.index < len(self.text):
            char = self.text[self.index]
            if char in " \t\r\n\\":
                self.index += 1
            elif char == '"':
                self._skip_delimited('"')
            elif char == "!":
                self._skip_delimited("!")
            elif char == "+":
                self._skip_delimited("+")
            elif char == "{":
                self._skip_delimited("}")
            elif char == "[":
                self._handle_bracket()
            elif char == "|":
                self.bar_accidentals.clear()
                self.tie_pending = False
                self.index += 1
            elif char == ":":
                self.index += 1
            elif char in "zZxX":
                self._handle_rest()
            elif char in "^_=" or char.upper() in "ABCDEFG":
                self._handle_note()
            elif char == "-":
                self.tie_pending = self.last_note is not None
                self.index += 1
            elif char in "<>":
                self._warn_once("暂不支持 broken rhythm（>/<），已忽略")
                self.index += 1
            elif char in "()~&?":
                self.index += 1
            elif char.isdigit():
                self.index += 1
            else:
                self._warn_once(f"忽略未知字符 {char!r}")
                self.index += 1

        self.notes.sort(key=lambda note: (note.start, note.pitch))
        return Score(
            title="",
            notes=self.notes,
        )

    def _warn_once(self, message: str) -> None:
        """只记录一次同类警告。

        Args:
            message: 警告文本。
        """
        if message not in self._warned:
            self._warned.add(message)
            self.warnings.append(message)

    def _skip_delimited(self, delimiter: str) -> None:
        """跳过成对分隔符内的内容。

        Args:
            delimiter: 结束分隔符。
        """
        end = self.text.find(delimiter, self.index + 1)
        self.index = len(self.text) if end < 0 else end + 1

    def _seconds(self, fraction: Fraction) -> float:
        """把 ABC 时值转换为秒。

        Args:
            fraction: 整音符的分数。

        Returns:
            秒数。
        """
        whole_note_seconds = (60.0 / self.bpm) / float(self.beat_fraction)
        return max(0.001, float(fraction) * whole_note_seconds)

    def _parse_length(self, index: int) -> tuple[Fraction, int]:
        """解析音符或休止的时值。

        Args:
            index: 时值起始位置。

        Returns:
            ``(整音符分数, 新位置)``。
        """
        start = index
        while index < len(self.text) and self.text[index].isdigit():
            index += 1
        numerator = int(self.text[start:index]) if index > start else 1
        denominator = 1
        if index < len(self.text) and self.text[index] == "/":
            index += 1
            denominator = 2
            digit_start = index
            while index < len(self.text) and self.text[index].isdigit():
                index += 1
            if index > digit_start:
                denominator = int(self.text[digit_start:index])
            while index < len(self.text) and self.text[index] == "/":
                denominator *= 2
                index += 1
        if numerator <= 0 or denominator <= 0:
            return self.default_length, index
        return self.default_length * Fraction(numerator, denominator), index

    def _parse_pitch(
        self,
        text: str,
        index: int,
    ) -> tuple[int | None, int | None, str, int, int]:
        """解析一个音高组件（不含时值）。

        Args:
            text: 当前文本。
            index: 起始位置。

        Returns:
            ``(MIDI 音高, 显式升降, 字母, 八度, 新位置)``。
            无法解析时音高为 None。
        """
        explicit: int | None = None
        while index < len(text) and text[index] in "^_=":
            char = text[index]
            if char == "^":
                explicit = (explicit or 0) + 1
            elif char == "_":
                explicit = (explicit or 0) - 1
            else:
                explicit = 0
            index += 1

        if index >= len(text):
            return None, None, "", 0, index
        letter_char = text[index]
        if letter_char.upper() not in _LETTER_SEMITONE:
            return None, explicit, "", 0, index
        letter = letter_char.upper()
        index += 1

        octave = 4 if letter_char.isupper() else 5
        while index < len(text) and text[index] in "',":
            if text[index] == "'":
                octave += 1
            else:
                octave -= 1
            index += 1

        key_accidental = self.key_accidentals.get(letter, 0)
        bar_accidental = self.bar_accidentals.get((letter, octave))
        if explicit is not None:
            accidental = explicit
        elif bar_accidental is not None:
            accidental = bar_accidental
        else:
            accidental = key_accidental

        pitch = (octave + 1) * 12 + _LETTER_SEMITONE[letter] + accidental
        if not 0 <= pitch <= 127:
            self._warn_once(f"音高超出 MIDI 范围: {letter}{octave}")
            return None, explicit, letter, octave, index
        return pitch, explicit, letter, octave, index

    def _add_note(
        self,
        pitch: int,
        seconds: float,
        explicit: int | None,
        letter: str,
        octave: int,
    ) -> None:
        """添加一个单音，并处理连音线。

        Args:
            pitch: MIDI 音高。
            seconds: 时长。
            explicit: 显式升降号。
            letter: 字母。
            octave: 八度。
        """
        if explicit is not None:
            self.bar_accidentals[(letter, octave)] = explicit
        if self.tie_pending and self.last_note is not None and self.last_note.pitch == pitch:
            self.last_note.duration += seconds
            self.time += seconds
            self.tie_pending = False
            return
        note = ScoreNote(self.time, seconds, pitch)
        self.notes.append(note)
        self.last_note = note
        self.time += seconds
        self.tie_pending = False

    def _handle_note(self) -> None:
        """解析一个单音。"""
        pitch, explicit, letter, octave, index = self._parse_pitch(
            self.text, self.index
        )
        if pitch is None:
            self.index = max(index, self.index + 1)
            return
        fraction, index = self._parse_length(index)
        self._add_note(
            pitch,
            self._seconds(fraction),
            explicit,
            letter,
            octave,
        )
        self.index = index
        if self.index < len(self.text) and self.text[self.index] == "-":
            self.tie_pending = True
            self.index += 1

    def _handle_rest(self) -> None:
        """解析休止符。"""
        self.index += 1
        fraction, self.index = self._parse_length(self.index)
        self.time += self._seconds(fraction)
        self.last_note = None
        self.tie_pending = False

    def _handle_bracket(self) -> None:
        """解析和弦、行内字段或结尾标记。"""
        if self.text.startswith("[K:", self.index):
            self._handle_inline_field("K")
            return
        if self.text.startswith("[L:", self.index):
            self._handle_inline_field("L")
            return
        if self.text.startswith("[Q:", self.index):
            self._handle_inline_field("Q")
            return
        if self.text.startswith("[M:", self.index):
            self._handle_inline_field("M")
            return
        if self.text.startswith("[V:", self.index):
            self._handle_inline_field("V")
            return
        if (
            self.index + 1 < len(self.text)
            and self.text[self.index + 1].isdigit()
        ):
            self._warn_once("暂不支持第一/第二结尾标记，已按顺序播放")
            self.index += 1
            return
        self._handle_chord()

    def _handle_inline_field(self, field: str) -> None:
        """处理 ``[K:...]`` 等行内字段。

        Args:
            field: 字段字母。
        """
        end = self.text.find("]", self.index + 3)
        if end < 0:
            self.index += 1
            return
        value = self.text[self.index + 3 : end].strip()
        if field == "K":
            accidentals, _key_name, key_warnings = _parse_key(value)
            self.key_accidentals = accidentals
            for warning in key_warnings:
                self._warn_once(warning)
        elif field == "L":
            self.default_length = _parse_fraction(value, self.default_length)
        elif field == "Q":
            self.bpm, self.beat_fraction = _parse_tempo(value)
        elif field == "V":
            self._warn_once("行内声部切换未单独处理，已合并到单轨")
        self.index = end + 1

    def _handle_chord(self) -> None:
        """解析 ``[CEG]`` 和弦。"""
        end = self.text.find("]", self.index + 1)
        if end < 0:
            self._warn_once("和弦缺少 ]，已跳过")
            self.index += 1
            return
        inside = self.text[self.index + 1 : end]
        fraction, new_index = self._parse_length(end + 1)
        seconds = self._seconds(fraction)

        components: list[tuple[int, int | None, str, int]] = []
        cursor = 0
        while cursor < len(inside):
            char = inside[cursor]
            if char in " \t\r\n^_=" or char.upper() in "ABCDEFG":
                pitch, explicit, letter, octave, next_cursor = self._parse_pitch(
                    inside, cursor
                )
                if pitch is not None:
                    components.append((pitch, explicit, letter, octave))
                cursor = max(next_cursor, cursor + 1)
            else:
                cursor += 1

        if not components:
            self._warn_once("空和弦已跳过")
            self.index = new_index
            return
        for pitch, explicit, letter, octave in components:
            if explicit is not None:
                self.bar_accidentals[(letter, octave)] = explicit
            self.notes.append(ScoreNote(self.time, seconds, pitch))
        self.time += seconds
        self.last_note = None
        self.tie_pending = False
        self.index = new_index


def parse_abc(text: str, title_fallback: str = "ABC 曲谱") -> AbcParseResult:
    """解析 ABC 文本。

    Args:
        text: ABC 文本。
        title_fallback: 缺少 T 字段时使用的标题。

    Returns:
        解析结果。

    Raises:
        AbcParseError: 文本为空。
    """
    if not text.strip():
        raise AbcParseError("ABC 文本为空")

    headers, body, warnings = _split_headers(text)
    title = (headers.get("T") or [title_fallback])[0] or title_fallback
    composer = (headers.get("C") or [""])[0]
    meter = (headers.get("M") or [""])[0]
    length_text = (headers.get("L") or ["1/8"])[0]
    default_length = _parse_fraction(length_text, Fraction(1, 8))
    bpm, beat_fraction = _parse_tempo((headers.get("Q") or [None])[0])
    key_text = (headers.get("K") or ["C"])[0]
    key_accidentals, key_name, key_warnings = _parse_key(key_text)
    warnings.extend(key_warnings)

    expanded = _expand_repeats(body, warnings)
    parser = _AbcParser(
        body=expanded,
        default_length=default_length,
        bpm=bpm,
        beat_fraction=beat_fraction,
        key_accidentals=key_accidentals,
        warnings=warnings,
    )
    score = parser.parse()
    score.title = title
    score.metadata = {
        "composer": composer,
        "key": key_name,
        "meter": meter,
        "tempo": f"{bpm:g}",
        "default_length": str(default_length),
        "format": "abc",
    }
    if not score.notes:
        warnings.append("ABC 中没有解析到音符")
    return AbcParseResult(score=score, warnings=tuple(dict.fromkeys(warnings)))


def parse_abc_file(path: Path) -> AbcParseResult:
    """读取并解析 ABC 文件。

    Args:
        path: 文件路径。

    Returns:
        解析结果。

    Raises:
        AbcParseError: 文件无法读取或内容为空。
    """
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        raise AbcParseError(f"无法读取 ABC 文件 {path}: {exc}") from exc
    return parse_abc(text, title_fallback=path.stem)