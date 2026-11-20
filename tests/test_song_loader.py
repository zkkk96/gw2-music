"""core.song_loader 的单元测试。"""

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

    from core.errors import SongLoadError
    from core.score import Score, ScoreNote
    from core.song_loader import load_song

    _DEPENDENCY_ERROR: Exception | None = None
except ImportError as exc:
    _DEPENDENCY_ERROR = exc


def _write_midi(path: Path) -> None:
    """写入测试 MIDI。

    Args:
        path: 输出路径。
    """
    midi = mido.MidiFile(type=1, ticks_per_beat=480)
    meta = mido.MidiTrack()
    meta.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(120), time=0))
    midi.tracks.append(meta)
    track = mido.MidiTrack()
    track.append(mido.MetaMessage("track_name", name="Melody", time=0))
    for pitch in (60, 64):
        track.append(
            mido.Message("note_on", note=pitch, velocity=100, channel=0, time=0)
        )
        track.append(
            mido.Message("note_off", note=pitch, velocity=0, channel=0, time=480)
        )
    midi.tracks.append(track)
    midi.save(path)


@unittest.skipIf(_DEPENDENCY_ERROR is not None, f"依赖未安装: {_DEPENDENCY_ERROR}")
class SongLoaderTests(unittest.TestCase):
    """统一曲谱加载测试。"""

    def setUp(self) -> None:
        """创建临时目录和三种曲谱。"""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

        self.abc_path = self.root / "tune.abc"
        self.abc_path.write_text(
            "X:1\nT:ABC Song\nL:1/4\nQ:1/4=120\nK:C\nC D E F|\n",
            encoding="utf-8",
        )

        self.json_path = self.root / "score.json"
        Score(
            title="JSON Song",
            notes=[ScoreNote(0.0, 0.5, 60), ScoreNote(0.5, 0.5, 64)],
        ).save_json(self.json_path)

        self.midi_path = self.root / "song.mid"
        _write_midi(self.midi_path)

    def tearDown(self) -> None:
        """清理临时目录。"""
        self.temp_dir.cleanup()

    def test_load_abc(self) -> None:
        """ABC 应转换为统一结构。"""
        parsed = load_song(self.abc_path)
        self.assertEqual(len(parsed.notes), 4)
        self.assertEqual(parsed.tracks[0].name, "ABC Song")
        self.assertEqual(parsed.tracks[0].note_count, 4)
        self.assertAlmostEqual(parsed.duration, 2.0)
        self.assertEqual(parsed.warnings, ())

    def test_load_score_json(self) -> None:
        """Score JSON 应转换为统一结构。"""
        parsed = load_song(self.json_path)
        self.assertEqual([note.pitch for note in parsed.notes], [60, 64])
        self.assertEqual(parsed.tracks[0].name, "JSON Song")
        self.assertAlmostEqual(parsed.duration, 1.0)

    def test_load_midi(self) -> None:
        """MIDI 应继续走原有解析器。"""
        parsed = load_song(self.midi_path)
        self.assertEqual([note.pitch for note in parsed.notes], [60, 64])
        self.assertGreaterEqual(len(parsed.tracks), 2)

    def test_abc_track_zero_accepted(self) -> None:
        """ABC 和 JSON 只有一条轨道，track=0 应可用。"""
        parsed = load_song(self.abc_path, track=0)
        self.assertEqual(len(parsed.notes), 4)

    def test_abc_track_one_rejected(self) -> None:
        """ABC 选择不存在的轨道应报错。"""
        with self.assertRaises(SongLoadError):
            load_song(self.abc_path, track=1)
        with self.assertRaises(SongLoadError):
            load_song(self.json_path, track=1)

    def test_unsupported_suffix(self) -> None:
        """不支持的扩展名应报错。"""
        path = self.root / "song.txt"
        path.write_text("hello", encoding="utf-8")
        with self.assertRaises(SongLoadError):
            load_song(path)

    def test_empty_score_rejected(self) -> None:
        """没有音符且未允许为空时应报错。"""
        empty_abc = self.root / "empty.abc"
        empty_abc.write_text("X:1\nT:Empty\nK:C\n", encoding="utf-8")
        with self.assertRaises(SongLoadError):
            load_song(empty_abc)

        parsed = load_song(empty_abc, allow_empty=True)
        self.assertEqual(parsed.notes, ())
        self.assertTrue(parsed.warnings)

    def test_invalid_json_rejected(self) -> None:
        """非法 JSON 应作为曲谱错误上报。"""
        path = self.root / "bad.json"
        path.write_text("{bad", encoding="utf-8")
        with self.assertRaises(SongLoadError):
            load_song(path)


if __name__ == "__main__":
    unittest.main()