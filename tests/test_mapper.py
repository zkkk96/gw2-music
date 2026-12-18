"""core.mapper 的单元测试。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from core.chords import NoteGroup  # noqa: E402
from core.mapper import MapperError, MapperSettings, map_groups  # noqa: E402


class MapperTests(unittest.TestCase):
    """竖琴音高映射测试。"""

    def test_maps_scale_degree(self) -> None:
        """C4 应映射到八度 1 的音阶 1。"""
        result = map_groups([NoteGroup(0.0, (60,))])
        self.assertEqual(len(result.notes), 1)
        self.assertEqual(result.notes[0].octave, 1)
        self.assertEqual(result.notes[0].functions, ("note_1",))
        self.assertEqual(result.notes[0].pitches, (60,))

    def test_maps_accidental(self) -> None:
        """C#4 应映射到八度 1 的变化音 1。"""
        result = map_groups([NoteGroup(0.0, (61,))])
        self.assertEqual(result.notes[0].octave, 1)
        self.assertEqual(result.notes[0].functions, ("accidental_1",))

    def test_maps_low_octave(self) -> None:
        """C3 应映射到八度 0 的音阶 1。"""
        result = map_groups([NoteGroup(0.0, (48,))])
        self.assertEqual(result.notes[0].octave, 0)
        self.assertEqual(result.notes[0].functions, ("note_1",))

    def test_maps_top_note_to_note_8(self) -> None:
        """最高音 C6 应映射到八度 2 的 note_8。"""
        result = map_groups([NoteGroup(0.0, (84,))])
        self.assertEqual(result.notes[0].octave, 2)
        self.assertEqual(result.notes[0].functions, ("note_8",))

    def test_drops_out_of_range(self) -> None:
        """音域外音符应被丢弃。"""
        result = map_groups([NoteGroup(0.0, (85,))])
        self.assertEqual(result.notes, ())
        self.assertEqual(result.dropped_count, 1)
        self.assertTrue(result.warnings)

    def test_boundary_note_joins_lower_octave(self) -> None:
        """C4 应与 C3 同处八度 0，并用 note_8 表示。"""
        result = map_groups([NoteGroup(0.0, (48, 60))])
        self.assertEqual(len(result.notes), 1)
        self.assertEqual(result.notes[0].octave, 0)
        self.assertEqual(result.notes[0].functions, ("note_1", "note_8"))

    def test_chord_maps_to_one_group(self) -> None:
        """同八度和弦应合并为一次按键组。"""
        result = map_groups([NoteGroup(0.0, (60, 64, 67))])
        self.assertEqual(len(result.notes), 1)
        self.assertEqual(result.notes[0].octave, 1)
        self.assertEqual(result.notes[0].functions, ("note_1", "note_3", "note_5"))

    def test_all_boundary_notes_can_share_octave(self) -> None:
        """两个八度边界音可用 note_1 和 note_8 同时演奏。"""
        result = map_groups([NoteGroup(0.0, (60, 72))])
        self.assertEqual(len(result.notes), 1)
        self.assertEqual(result.notes[0].octave, 1)
        self.assertEqual(result.notes[0].functions, ("note_1", "note_8"))

    def test_cross_octave_chord_is_split(self) -> None:
        """跨三个八度的和弦应拆成先后发声。"""
        result = map_groups(
            [NoteGroup(0.0, (48, 60, 72))],
            MapperSettings(split_gap_ms=100),
        )
        self.assertEqual(len(result.notes), 2)
        self.assertEqual(result.split_chord_count, 1)
        self.assertAlmostEqual(result.notes[0].time, 0.0)
        self.assertAlmostEqual(result.notes[1].time, 0.1)
        self.assertNotEqual(result.notes[0].octave, result.notes[1].octave)

    def test_prefers_current_octave_for_boundary_note(self) -> None:
        """边界音应优先使用当前八度的 note_8 表示。"""
        result_low = map_groups(
            [NoteGroup(0.0, (60,))],
            MapperSettings(initial_octave=0),
        )
        self.assertEqual(result_low.notes[0].octave, 0)
        self.assertEqual(result_low.notes[0].functions, ("note_8",))

        result_high = map_groups(
            [NoteGroup(0.0, (60,))],
            MapperSettings(initial_octave=1),
        )
        self.assertEqual(result_high.notes[0].octave, 1)
        self.assertEqual(result_high.notes[0].functions, ("note_1",))

    def test_sequence_keeps_current_octave(self) -> None:
        """低音与旋律交替时应尽量减少八度切换。"""
        groups = [
            NoteGroup(0.0, (48, 60)),
            NoteGroup(0.5, (60,)),
            NoteGroup(1.0, (55,)),
            NoteGroup(1.5, (69,)),
        ]
        result = map_groups(
            groups,
            MapperSettings(initial_octave=0),
        )
        self.assertEqual(
            [note.octave for note in result.notes],
            [0, 0, 0, 1],
        )

    def test_split_chord_plays_lower_octave_first(self) -> None:
        """跨八度和弦应先演奏低八度，最后停在旋律八度。"""
        result = map_groups(
            [NoteGroup(0.0, (55, 69))],
            MapperSettings(initial_octave=1, split_gap_ms=10),
        )
        self.assertEqual([note.octave for note in result.notes], [0, 1])

    def test_lookahead_moves_switch_before_boundary_note(self) -> None:
        """边界音应跟随下一个音的固定八度，把切换提前到本音之前。"""
        # C5(72) 后面是 B4(71)，B4 只能落在八度 1；当前八度是 2。
        result = map_groups(
            [NoteGroup(0.0, (72,)), NoteGroup(0.5, (71,))],
            MapperSettings(initial_octave=2),
        )
        self.assertEqual([note.octave for note in result.notes], [1, 1])
        self.assertEqual(result.notes[0].functions, ("note_8",))
        self.assertEqual(result.notes[1].functions, ("note_7",))

    def test_no_lookahead_when_next_is_boundary(self) -> None:
        """下一个音也是边界音时无法确定八度，应保持当前八度。"""
        result = map_groups(
            [NoteGroup(0.0, (72,)), NoteGroup(0.5, (72,))],
            MapperSettings(initial_octave=0),
        )
        self.assertEqual([note.octave for note in result.notes], [2, 2])

    def test_invalid_initial_octave_raises(self) -> None:
        """超出竖琴八度范围的初始八度应报错。"""
        with self.assertRaises(MapperError):
            MapperSettings(initial_octave=99)

    def test_empty_groups_return_empty_result(self) -> None:
        """空输入应返回空结果。"""
        result = map_groups([])
        self.assertEqual(result.notes, ())
        self.assertEqual(result.dropped_count, 0)
        self.assertEqual(result.warnings, ())


if __name__ == "__main__":
    unittest.main()