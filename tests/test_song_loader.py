"""core.song_loader 的单元测试。"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from core.errors import SongLoadError  # noqa: E402
from core.score import Score, ScoreNote  # noqa: E402
from core.song_loader import load_song  # noqa: E402


class SongLoaderTests(unittest.TestCase):
    """统一曲谱加载测试。"""

    def setUp(self) -> None:
        """创建临时目录和两种曲谱。"""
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

    def tearDown(self) -> None:
        """清理临时目录。"""
        self.temp_dir.cleanup()

    def test_load_abc(self) -> None:
        """ABC 应转换为统一结构。"""
        song = load_song(self.abc_path)
        self.assertEqual(len(song.notes), 4)
        self.assertEqual(song.title, "ABC Song")
        self.assertEqual(song.note_count, 4)
        self.assertAlmostEqual(song.duration, 2.0)
        self.assertEqual(song.warnings, ())
        self.assertEqual(song.path, self.abc_path)

    def test_load_score_json(self) -> None:
        """Score JSON 应转换为统一结构。"""
        song = load_song(self.json_path)
        self.assertEqual([note.pitch for note in song.notes], [60, 64])
        self.assertEqual(song.title, "JSON Song")
        self.assertAlmostEqual(song.duration, 1.0)

    def test_midi_is_rejected(self) -> None:
        """MIDI 已不再支持。"""
        path = self.root / "song.mid"
        path.write_bytes(b"not midi")
        with self.assertRaises(SongLoadError):
            load_song(path)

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

        song = load_song(empty_abc, allow_empty=True)
        self.assertEqual(song.notes, ())
        self.assertTrue(song.warnings)

    def test_invalid_json_rejected(self) -> None:
        """非法 JSON 应作为曲谱错误上报。"""
        path = self.root / "bad.json"
        path.write_text("{bad", encoding="utf-8")
        with self.assertRaises(SongLoadError):
            load_song(path)


if __name__ == "__main__":
    unittest.main()