"""core.midi_parser 的单元测试。"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

try:
    import mido

    from core.midi_parser import MidiParseError, parse_midi

    _MIDO_IMPORT_ERROR: Exception | None = None
except ImportError as exc:
    _MIDO_IMPORT_ERROR = exc


def make_midi(
    path: Path,
    tracks: list[list[mido.Message | mido.MetaMessage]],
    midi_type: int = 1,
    ticks_per_beat: int = 480,
) -> None:
    """把消息列表写入临时 MIDI 文件。

    Args:
        path: 输出路径。
        tracks: 每条轨道的消息列表。
        midi_type: MIDI 类型。
        ticks_per_beat: 每拍 tick 数。
    """
    midi = mido.MidiFile(type=midi_type, ticks_per_beat=ticks_per_beat)
    for messages in tracks:
        track = mido.MidiTrack()
        track.extend(messages)
        midi.tracks.append(track)
    midi.save(path)


def melody_track(
    notes: list[tuple[int, int, int, int]],
    name: str = "Melody",
    channel: int = 0,
) -> list[mido.Message | mido.MetaMessage]:
    """生成一条简单旋律轨道。

    Args:
        notes: ``(音高, 起始 tick, 时长 tick, 力度)`` 列表。
        name: 轨道名称。
        channel: MIDI 通道。

    Returns:
        mido 消息列表。
    """
    messages: list[mido.Message | mido.MetaMessage] = [
        mido.MetaMessage("track_name", name=name, time=0)
    ]
    events: list[tuple[int, int, mido.Message]] = []
    for pitch, start, duration, velocity in notes:
        events.append(
            (
                start,
                1,
                mido.Message(
                    "note_on", note=pitch, velocity=velocity, channel=channel, time=0
                ),
            )
        )
        events.append(
            (
                start + duration,
                0,
                mido.Message(
                    "note_off", note=pitch, velocity=0, channel=channel, time=0
                ),
            )
        )

    events.sort(key=lambda item: (item[0], item[1]))
    previous_tick = 0
    for tick, _priority, message in events:
        message.time = tick - previous_tick
        messages.append(message)
        previous_tick = tick
    return messages


@unittest.skipIf(_MIDO_IMPORT_ERROR is not None, f"mido 未安装: {_MIDO_IMPORT_ERROR}")
class MidiParserTests(unittest.TestCase):
    """MIDI 解析测试。"""

    def setUp(self) -> None:
        """创建临时目录。"""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

    def tearDown(self) -> None:
        """清理临时目录。"""
        self.temp_dir.cleanup()

    def test_parses_notes_and_timing(self) -> None:
        """120 BPM 下四分音符时长应为 0.5 秒。"""
        path = self.root / "simple.mid"
        meta = [
            mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(120), time=0),
        ]
        make_midi(path, [meta, melody_track([(60, 0, 480, 100), (64, 480, 480, 90)])])

        parsed = parse_midi(path)
        self.assertEqual(len(parsed.notes), 2)
        self.assertAlmostEqual(parsed.notes[0].time, 0.0)
        self.assertAlmostEqual(parsed.notes[0].duration, 0.5)
        self.assertEqual(parsed.notes[0].pitch, 60)
        self.assertAlmostEqual(parsed.notes[1].time, 0.5)
        self.assertEqual(parsed.notes[1].pitch, 64)
        self.assertAlmostEqual(parsed.duration, 1.0)
        self.assertEqual(parsed.tempo_changes, 1)

    def test_handles_tempo_change(self) -> None:
        """速度变化后的音符应按新速度计时。"""
        path = self.root / "tempo.mid"
        meta = [
            mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(120), time=0),
        ]
        melody = melody_track([(60, 0, 480, 100)])
        melody.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(60), time=0))
        melody.append(
            mido.Message("note_on", note=64, velocity=90, channel=0, time=0)
        )
        melody.append(
            mido.Message("note_off", note=64, velocity=0, channel=0, time=480)
        )
        make_midi(path, [meta, melody])

        parsed = parse_midi(path)
        self.assertEqual(parsed.notes[0].pitch, 60)
        self.assertAlmostEqual(parsed.notes[0].duration, 0.5)
        self.assertEqual(parsed.notes[1].pitch, 64)
        self.assertAlmostEqual(parsed.notes[1].time, 0.5)
        self.assertAlmostEqual(parsed.notes[1].duration, 1.0)

    def test_track_selection(self) -> None:
        """指定轨道时应只解析该轨道。"""
        path = self.root / "tracks.mid"
        make_midi(
            path,
            [
                melody_track([(60, 0, 480, 100)], name="One"),
                melody_track([(72, 0, 480, 100)], name="Two"),
            ],
        )

        parsed = parse_midi(path, track=1)
        self.assertEqual(len(parsed.notes), 1)
        self.assertEqual(parsed.notes[0].pitch, 72)
        self.assertEqual(parsed.notes[0].track, 1)
        self.assertEqual(len(parsed.tracks), 2)
        self.assertEqual(parsed.tracks[1].name, "Two")

    def test_selected_track_uses_global_tempo(self) -> None:
        """选择单轨时仍应使用 conductor 轨的速度。"""
        path = self.root / "tempo-conductor.mid"
        meta = [
            mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(60), time=0),
        ]
        melody = melody_track([(60, 0, 480, 100)])
        make_midi(path, [meta, melody])

        parsed = parse_midi(path, track=1)
        self.assertAlmostEqual(parsed.notes[0].duration, 1.0)
        self.assertEqual(parsed.tempo_changes, 1)

    def test_merged_tracks_use_track_minus_one(self) -> None:
        """合并轨道时 NoteEvent.track 应为 -1。"""
        path = self.root / "merged.mid"
        make_midi(
            path,
            [
                melody_track([(60, 0, 480, 100)]),
                melody_track([(67, 0, 480, 100)]),
            ],
        )
        parsed = parse_midi(path)
        self.assertEqual({note.track for note in parsed.notes}, {-1})
        self.assertEqual({note.pitch for note in parsed.notes}, {60, 67})

    def test_drum_channel_is_skipped(self) -> None:
        """默认跳过通道 9，显式开启后保留。"""
        path = self.root / "drums.mid"
        make_midi(
            path,
            [melody_track([(36, 0, 240, 100)], name="Drums", channel=9)],
        )
        with self.assertRaises(MidiParseError):
            parse_midi(path)

        parsed = parse_midi(path, include_drums=True)
        self.assertEqual(len(parsed.notes), 1)
        self.assertEqual(parsed.notes[0].channel, 9)

    def test_repeated_note_on_closes_previous(self) -> None:
        """同一音高重复 note_on 时应先结束前一个音符。"""
        path = self.root / "repeat.mid"
        make_midi(
            path,
            [
                melody_track(
                    [
                        (60, 0, 480, 100),
                        (60, 240, 240, 80),
                    ]
                )
            ],
        )
        parsed = parse_midi(path)
        self.assertEqual(len(parsed.notes), 2)
        self.assertAlmostEqual(parsed.notes[0].duration, 0.25)
        self.assertAlmostEqual(parsed.notes[1].duration, 0.25)

    def test_invalid_file_raises(self) -> None:
        """损坏的 MIDI 文件应抛出解析错误。"""
        path = self.root / "broken.mid"
        path.write_text("not a midi file", encoding="utf-8")
        with self.assertRaises(MidiParseError):
            parse_midi(path)

    def test_missing_file_raises(self) -> None:
        """不存在的文件应抛出解析错误。"""
        with self.assertRaises(MidiParseError):
            parse_midi(self.root / "missing.mid")

    def test_empty_midi_raises(self) -> None:
        """没有音符的 MIDI 应抛出解析错误。"""
        path = self.root / "empty.mid"
        make_midi(path, [[mido.MetaMessage("track_name", name="Empty", time=0)]])
        with self.assertRaises(MidiParseError):
            parse_midi(path)

    def test_type_2_is_rejected(self) -> None:
        """类型 2 MIDI 应被明确拒绝。"""
        path = self.root / "type2.mid"
        make_midi(
            path,
            [melody_track([(60, 0, 480, 100)])],
            midi_type=2,
        )
        with self.assertRaises(MidiParseError):
            parse_midi(path)


if __name__ == "__main__":
    unittest.main()