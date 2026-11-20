"""MIDI 文件解析。

把 MIDI 音轨转换为绝对时间的音符事件，处理速度变化、多轨合并、
重复音高和鼓通道。支持 mido 可读取的 MIDI 类型 0 和 1。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

try:
    import mido
except ImportError as exc:  # pragma: no cover - 依赖缺失时给出明确提示
    raise ImportError(
        "解析 MIDI 需要 mido。请运行 .venv\\Scripts\\python.exe -m pip install -r requirements.txt"
    ) from exc

from core.errors import SongLoadError
from core.models import NoteEvent

DRUM_CHANNEL = 9


class MidiParseError(SongLoadError):
    """MIDI 文件无法读取或没有可播放音符。"""


@dataclass(frozen=True)
class MidiTrackInfo:
    """MIDI 轨道摘要。"""

    index: int
    name: str
    note_count: int
    drum_note_count: int


@dataclass(frozen=True)
class ParsedMidi:
    """曲谱解析结果（MIDI、ABC 或 Score JSON）。"""

    path: Path
    tracks: tuple[MidiTrackInfo, ...]
    notes: tuple[NoteEvent, ...]
    duration: float
    tempo_changes: int
    warnings: tuple[str, ...] = ()


def _track_name(track: mido.MidiTrack, index: int) -> str:
    """读取轨道名称。

    Args:
        track: mido 轨道。
        index: 轨道序号。

    Returns:
        轨道名称；没有名称时返回 Track N。
    """
    for message in track:
        if message.type == "track_name":
            return str(message.name) or f"Track {index}"
    return f"Track {index}"


def _count_notes(track: mido.MidiTrack) -> tuple[int, int]:
    """统计轨道中的普通音符和鼓音符数量。

    Args:
        track: mido 轨道。

    Returns:
        ``(普通音符数, 鼓音符数)``。
    """
    normal = 0
    drums = 0
    for message in track:
        if message.type == "note_on" and message.velocity > 0:
            if message.channel == DRUM_CHANNEL:
                drums += 1
            else:
                normal += 1
    return normal, drums


def _describe_tracks(midi: mido.MidiFile) -> tuple[MidiTrackInfo, ...]:
    """生成全部轨道的摘要。

    Args:
        midi: 已读取的 MIDI 文件。

    Returns:
        轨道摘要元组。
    """
    infos: list[MidiTrackInfo] = []
    for index, track in enumerate(midi.tracks):
        normal, drums = _count_notes(track)
        infos.append(
            MidiTrackInfo(
                index=index,
                name=_track_name(track, index),
                note_count=normal,
                drum_note_count=drums,
            )
        )
    return tuple(infos)


def _parse_messages(
    messages: Iterable[object],
    ticks_per_beat: int,
    track_id: int,
    include_drums: bool,
) -> tuple[list[NoteEvent], int]:
    """把 MIDI 消息流转换为音符事件。

    Args:
        messages: mido 消息序列，时间字段为相对 tick。
        ticks_per_beat: 每拍 tick 数。
        track_id: 写入 NoteEvent 的轨道编号，合并轨道时为 -1。
        include_drums: 是否保留第 10 通道（通道 9）的鼓音符。

    Returns:
        ``(音符列表, 速度变化次数)``。
    """
    notes: list[NoteEvent] = []
    active: dict[tuple[int, int], tuple[float, int]] = {}
    tempo = 500000
    tempo_changes = 0
    current_time = 0.0

    for message in messages:
        current_time += mido.tick2second(message.time, ticks_per_beat, tempo)

        if message.type == "set_tempo":
            tempo = message.tempo
            tempo_changes += 1
            continue

        if message.type not in ("note_on", "note_off"):
            continue
        if message.channel == DRUM_CHANNEL and not include_drums:
            continue

        key = (message.channel, message.note)
        is_note_on = message.type == "note_on" and message.velocity > 0
        if is_note_on:
            previous = active.get(key)
            if previous is not None:
                start, velocity = previous
                notes.append(
                    NoteEvent(
                        time=start,
                        duration=max(0.0, current_time - start),
                        pitch=message.note,
                        velocity=velocity,
                        channel=message.channel,
                        track=track_id,
                    )
                )
            active[key] = (current_time, message.velocity)
        else:
            previous = active.pop(key, None)
            if previous is None:
                continue
            start, velocity = previous
            notes.append(
                NoteEvent(
                    time=start,
                    duration=max(0.0, current_time - start),
                    pitch=message.note,
                    velocity=velocity,
                    channel=message.channel,
                    track=track_id,
                )
            )

    # 文件结束时仍未收到 note_off 的音符，按零时长处理。
    for (channel, pitch), (start, velocity) in active.items():
        notes.append(
            NoteEvent(
                time=start,
                duration=max(0.0, current_time - start),
                pitch=pitch,
                velocity=velocity,
                channel=channel,
                track=track_id,
            )
        )

    notes.sort(key=lambda note: (note.time, note.pitch, note.channel))
    return notes, tempo_changes


def _build_selected_stream(
    midi: mido.MidiFile,
    track_index: int,
) -> list[object]:
    """构建选定轨道的消息流，同时保留全曲速度信息。

    MIDI 类型 1 的速度变化通常位于 conductor 轨道，选择旋律轨时不能丢失。

    Args:
        midi: MIDI 文件。
        track_index: 选定轨道序号。

    Returns:
        带相对 tick 的消息列表。
    """
    tempo_items: list[tuple[int, int, int, object]] = []
    tick = 0
    for message in mido.merge_tracks(midi.tracks):
        tick += message.time
        if message.type == "set_tempo":
            tempo_items.append((tick, 0, len(tempo_items), message))

    note_items: list[tuple[int, int, int, object]] = []
    tick = 0
    for message in midi.tracks[track_index]:
        tick += message.time
        if message.type in ("note_on", "note_off"):
            note_items.append((tick, 1, len(note_items), message))

    items = tempo_items + note_items
    items.sort(key=lambda item: (item[0], item[1], item[2]))

    stream: list[object] = []
    previous_tick = 0
    for absolute_tick, _priority, _order, message in items:
        stream.append(message.copy(time=absolute_tick - previous_tick))
        previous_tick = absolute_tick
    return stream


def parse_midi(
    path: str | Path,
    track: int | None = None,
    include_drums: bool = False,
    allow_empty: bool = False,
) -> ParsedMidi:
    """解析 MIDI 文件。

    Args:
        path: MIDI 文件路径。
        track: 只解析指定轨道（从 0 开始）；为 None 时合并所有轨道。
        include_drums: 是否把通道 9 的鼓音符当作普通音高处理。
        allow_empty: 为 True 时允许返回没有音符的结果，用于查看轨道信息。

    Returns:
        解析结果。

    Raises:
        MidiParseError: 文件无法读取、格式不支持或没有可播放音符。
    """
    midi_path = Path(path)
    try:
        midi = mido.MidiFile(str(midi_path))
    except FileNotFoundError as exc:
        raise MidiParseError(f"MIDI 文件不存在: {midi_path}") from exc
    except (OSError, EOFError, ValueError) as exc:
        raise MidiParseError(f"无法读取 MIDI 文件 {midi_path}: {exc}") from exc

    if midi.type == 2:
        raise MidiParseError("不支持 MIDI 类型 2（独立轨道时间线），请先转换为类型 0 或 1")

    tracks = _describe_tracks(midi)

    if track is None:
        source_messages = mido.merge_tracks(midi.tracks)
        track_id = -1
    else:
        if not 0 <= track < len(midi.tracks):
            raise MidiParseError(f"轨道编号超出范围: {track}，共 {len(midi.tracks)} 条轨道")
        source_messages = _build_selected_stream(midi, track)
        track_id = track

    notes, tempo_changes = _parse_messages(
        messages=source_messages,
        ticks_per_beat=midi.ticks_per_beat,
        track_id=track_id,
        include_drums=include_drums,
    )

    if not notes and not allow_empty:
        hint = "（鼓通道已被跳过，可用 --include-drums 保留）" if not include_drums else ""
        raise MidiParseError(f"MIDI 中没有可播放的音符{hint}")

    duration = max((note.time + note.duration for note in notes), default=0.0)
    return ParsedMidi(
        path=midi_path,
        tracks=tracks,
        notes=tuple(notes),
        duration=duration,
        tempo_changes=tempo_changes,
    )