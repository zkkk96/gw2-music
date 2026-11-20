"""core.pipeline 的单元测试。"""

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

    from core.arranger import ArrangeSettings
    from core.instrument import load_profiles
    from core.midi_parser import MidiParseError
    from core.pipeline import PipelineSettings, build_from_parsed, load_and_build

    _MIDO_IMPORT_ERROR: Exception | None = None
except ImportError as exc:
    _MIDO_IMPORT_ERROR = exc


def _write_midi(path: Path, two_tracks: bool = False) -> None:
    """写入测试 MIDI。

    Args:
        path: 输出路径。
        two_tracks: 是否写入第二条旋律轨。
    """
    midi = mido.MidiFile(type=1, ticks_per_beat=480)
    meta = mido.MidiTrack()
    meta.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(120), time=0))
    midi.tracks.append(meta)

    def make_track(name: str, pitches: tuple[int, ...]) -> mido.MidiTrack:
        track = mido.MidiTrack()
        track.append(mido.MetaMessage("track_name", name=name, time=0))
        for pitch in pitches:
            track.append(
                mido.Message("note_on", note=pitch, velocity=100, channel=0, time=0)
            )
            track.append(
                mido.Message("note_off", note=pitch, velocity=0, channel=0, time=480)
            )
        return track

    midi.tracks.append(make_track("Main", (60, 64, 67)))
    if two_tracks:
        midi.tracks.append(make_track("Other", (72,)))
    midi.save(path)


@unittest.skipIf(_MIDO_IMPORT_ERROR is not None, f"mido 未安装: {_MIDO_IMPORT_ERROR}")
class PipelineTests(unittest.TestCase):
    """共享管线测试。"""

    def setUp(self) -> None:
        """创建临时 MIDI。"""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.midi_path = self.root / "song.mid"
        _write_midi(self.midi_path, two_tracks=True)
        self.profile = load_profiles()["c_major"]

    def tearDown(self) -> None:
        """清理临时目录。"""
        self.temp_dir.cleanup()

    def test_load_and_build(self) -> None:
        """应完成解析、编曲、映射和时间表。"""
        settings = PipelineSettings(
            arrange=ArrangeSettings(auto_transpose=False),
        )
        result = load_and_build(self.midi_path, self.profile, settings)
        self.assertEqual(len(result.parsed.notes), 4)
        self.assertTrue(result.arranged.groups)
        self.assertTrue(result.mapped.notes)
        self.assertTrue(result.plan.notes)
        self.assertGreater(result.plan.duration, 0)

    def test_track_selection(self) -> None:
        """选择轨道后只应包含该轨音符。"""
        settings = PipelineSettings(
            track=2,
            arrange=ArrangeSettings(auto_transpose=False),
        )
        result = load_and_build(self.midi_path, self.profile, settings)
        self.assertEqual([note.pitch for note in result.parsed.notes], [72])

    def test_single_octave_forces_octave(self) -> None:
        """单八度模式应把映射结果限制在同一八度。"""
        settings = PipelineSettings(
            initial_octave=0,
            arrange=ArrangeSettings(
                auto_transpose=False,
                single_octave=True,
            ),
        )
        result = load_and_build(self.midi_path, self.profile, settings)
        self.assertIsNotNone(result.arranged.forced_octave)
        self.assertEqual(
            {note.octave for note in result.mapped.notes},
            {result.arranged.forced_octave},
        )
        self.assertEqual(result.mapped.split_chord_count, 0)

    def test_parsed_result_can_be_reused(self) -> None:
        """已有解析结果时可直接构建，不重复读文件。"""
        settings = PipelineSettings(
            arrange=ArrangeSettings(auto_transpose=False),
        )
        first = load_and_build(self.midi_path, self.profile, settings)
        second = build_from_parsed(first.parsed, self.profile, settings)
        self.assertEqual(len(first.plan.notes), len(second.plan.notes))

    def test_invalid_file_raises(self) -> None:
        """损坏文件应抛出解析错误。"""
        broken = self.root / "broken.mid"
        broken.write_text("not midi", encoding="utf-8")
        with self.assertRaises(MidiParseError):
            load_and_build(broken, self.profile, PipelineSettings())


if __name__ == "__main__":
    unittest.main()