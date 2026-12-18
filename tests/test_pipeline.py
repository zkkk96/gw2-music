"""core.pipeline 的单元测试。"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from core.chords import GroupSettings  # noqa: E402
from core.errors import SongLoadError  # noqa: E402
from core.pipeline import PipelineSettings, build_from_song, load_and_build  # noqa: E402
from core.playback import PlaybackSettings  # noqa: E402
from core.song_loader import load_song  # noqa: E402


class PipelineTests(unittest.TestCase):
    """共享管线测试。"""

    def setUp(self) -> None:
        """创建临时 ABC。"""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.abc_path = self.root / "song.abc"
        self.abc_path.write_text(
            "X:1\nT:Pipeline Song\nL:1/4\nQ:1/4=120\nK:C\n"
            "C E G c|[CEG] z2|\n",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        """清理临时目录。"""
        self.temp_dir.cleanup()

    def test_load_and_build(self) -> None:
        """应完成解析、分组、映射和时间表。"""
        settings = PipelineSettings(
            playback=PlaybackSettings(min_interval_ms=20, hold_ms=5)
        )
        result = load_and_build(self.abc_path, settings)
        self.assertEqual(result.song.title, "Pipeline Song")
        self.assertEqual(len(result.song.notes), 7)
        self.assertTrue(result.grouped.groups)
        self.assertTrue(result.mapped.notes)
        self.assertTrue(result.plan.notes)
        self.assertGreater(result.plan.duration, 0)

    def test_parsed_result_can_be_reused(self) -> None:
        """已有 Song 时可直接构建，不重复读文件。"""
        settings = PipelineSettings(
            playback=PlaybackSettings(min_interval_ms=20, hold_ms=5)
        )
        song = load_song(self.abc_path)
        first = build_from_song(song, settings)
        second = build_from_song(song, settings)
        self.assertEqual(len(first.plan.notes), len(second.plan.notes))

    def test_chord_is_grouped(self) -> None:
        """同一时间窗内的音符应合并为一个和弦组。"""
        settings = PipelineSettings(
            group=GroupSettings(quantize_ms=10, chord_window_ms=20),
            playback=PlaybackSettings(min_interval_ms=20, hold_ms=5),
        )
        result = load_and_build(self.abc_path, settings)
        chord = next(
            group for group in result.grouped.groups if len(group.pitches) == 3
        )
        self.assertEqual(chord.pitches, (60, 64, 67))

    def test_invalid_file_raises(self) -> None:
        """损坏文件应抛出解析错误。"""
        broken = self.root / "broken.abc"
        broken.write_bytes(b"\xff\xfe\x00")
        with self.assertRaises(SongLoadError):
            load_and_build(broken, PipelineSettings())


if __name__ == "__main__":
    unittest.main()