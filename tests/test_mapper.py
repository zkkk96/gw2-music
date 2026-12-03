"""core.mapper 的单元测试。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from core.arranger import NoteGroup  # noqa: E402
from core.instrument import load_profiles  # noqa: E402
from core.mapper import MapperError, MapperSettings, map_groups  # noqa: E402


class MapperTests(unittest.TestCase):
    """音高映射测试。"""

    def setUp(self) -> None:
        """载入测试乐器。"""
        self.profiles = load_profiles()
        self.c_major = self.profiles["c_major"]
        self.bass = self.profiles["c_major_bass"]
        self.flute = self.profiles["e_major_flute"]

    def test_maps_scale_degree(self) -> None:
        """C5 应映射到八度 1 的音阶 1。"""
        result = map_groups([NoteGroup(0.0, (60,))], self.c_major)
        self.assertEqual(len(result.notes), 1)
        self.assertEqual(result.notes[0].octave, 1)
        self.assertEqual(result.notes[0].functions, ("note_1",))
        self.assertEqual(result.notes[0].pitches, (60,))

    def test_maps_accidental(self) -> None:
        """C#4 应映射到八度 1 的变化音 1。"""
        result = map_groups([NoteGroup(0.0, (61,))], self.c_major)
        self.assertEqual(result.notes[0].octave, 1)
        self.assertEqual(result.notes[0].functions, ("accidental_1",))

    def test_maps_low_octave(self) -> None:
        """C3 应映射到八度 0 的音阶 1。"""
        result = map_groups([NoteGroup(0.0, (48,))], self.c_major)
        self.assertEqual(result.notes[0].octave, 0)
        self.assertEqual(result.notes[0].functions, ("note_1",))

    def test_maps_top_note_to_note_8(self) -> None:
        """最高音 C6 应映射到八度 2 的 note_8。"""
        result = map_groups([NoteGroup(0.0, (84,))], self.c_major)
        self.assertEqual(result.notes[0].octave, 2)
        self.assertEqual(result.notes[0].functions, ("note_8",))

    def test_drops_out_of_range(self) -> None:
        """音域外音符应被丢弃。"""
        result = map_groups([NoteGroup(0.0, (85,))], self.c_major)
        self.assertEqual(result.notes, ())
        self.assertEqual(result.dropped_count, 1)
        self.assertTrue(result.warnings)

    def test_drops_accidental_when_unavailable(self) -> None:
        """不支持变化音的乐器应丢弃调外音。"""
        result = map_groups([NoteGroup(0.0, (37,))], self.bass)
        self.assertEqual(result.notes, ())
        self.assertEqual(result.dropped_count, 1)

    def test_boundary_note_joins_lower_octave(self) -> None:
        """C5 应与 C4 同处八度 0，并用 note_8 表示。"""
        result = map_groups([NoteGroup(0.0, (48, 60))], self.c_major)
        self.assertEqual(len(result.notes), 1)
        self.assertEqual(result.notes[0].octave, 0)
        self.assertEqual(result.notes[0].functions, ("note_1", "note_8"))

    def test_chord_maps_to_one_group(self) -> None:
        """同八度和弦应合并为一次按键组。"""
        result = map_groups([NoteGroup(0.0, (60, 64, 67))], self.c_major)
        self.assertEqual(len(result.notes), 1)
        self.assertEqual(result.notes[0].octave, 1)
        self.assertEqual(result.notes[0].functions, ("note_1", "note_3", "note_5"))

    def test_all_boundary_notes_can_share_octave(self) -> None:
        """两个八度边界音可用 s1 和 s8 同时演奏。"""
        result = map_groups([NoteGroup(0.0, (60, 72))], self.c_major)
        self.assertEqual(len(result.notes), 1)
        self.assertEqual(result.notes[0].octave, 1)
        self.assertEqual(result.notes[0].functions, ("note_1", "note_8"))

    def test_cross_octave_chord_is_split(self) -> None:
        """跨三个八度的和弦应拆成先后发声。"""
        result = map_groups(
            [NoteGroup(0.0, (48, 60, 72))],
            self.c_major,
            MapperSettings(split_gap_ms=100),
        )
        self.assertEqual(len(result.notes), 2)
        self.assertEqual(result.split_chord_count, 1)
        self.assertAlmostEqual(result.notes[0].time, 0.0)
        self.assertAlmostEqual(result.notes[1].time, 0.1)
        self.assertNotEqual(result.notes[0].octave, result.notes[1].octave)

    def test_mono_instrument_splits_chord(self) -> None:
        """单音乐器应把和弦拆成琶音。"""
        result = map_groups(
            [NoteGroup(0.0, (64, 68))],
            self.flute,
            MapperSettings(mono_gap_ms=50),
        )
        self.assertEqual(len(result.notes), 2)
        self.assertEqual(result.mono_split_count, 1)
        self.assertAlmostEqual(result.notes[0].time, 0.0)
        self.assertAlmostEqual(result.notes[1].time, 0.05)
        self.assertEqual(
            {result.notes[0].functions[0], result.notes[1].functions[0]},
            {"note_1", "note_3"},
        )

    def test_prefers_current_octave_for_boundary_note(self) -> None:
        """边界音应优先使用当前八度的 note_8 表示。"""
        result_low = map_groups(
            [NoteGroup(0.0, (60,))],
            self.c_major,
            MapperSettings(initial_octave=0),
        )
        self.assertEqual(result_low.notes[0].octave, 0)
        self.assertEqual(result_low.notes[0].functions, ("note_8",))

        result_high = map_groups(
            [NoteGroup(0.0, (60,))],
            self.c_major,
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
            self.c_major,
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
            self.c_major,
            MapperSettings(initial_octave=1, split_gap_ms=10),
        )
        self.assertEqual([note.octave for note in result.notes], [0, 1])

    def test_force_octave_keeps_all_notes_together(self) -> None:
        """强制八度后所有音应使用同一八度。"""
        result = map_groups(
            [NoteGroup(0.0, (60, 64, 67))],
            self.c_major,
            MapperSettings(force_octave=1),
        )
        self.assertEqual(len(result.notes), 1)
        self.assertEqual(result.notes[0].octave, 1)
        self.assertEqual(result.notes[0].functions, ("note_1", "note_3", "note_5"))
        self.assertEqual(result.split_chord_count, 0)

    def test_force_octave_drops_unrepresentable_note(self) -> None:
        """强制八度内无法表示的音应被丢弃。"""
        result = map_groups(
            [NoteGroup(0.0, (69,))],
            self.c_major,
            MapperSettings(force_octave=0),
        )
        self.assertEqual(result.notes, ())
        self.assertEqual(result.dropped_count, 1)

    def test_force_octave_out_of_range_raises(self) -> None:
        """强制八度超出乐器范围应报错。"""
        with self.assertRaises(MapperError):
            map_groups(
                [NoteGroup(0.0, (60,))],
                self.c_major,
                MapperSettings(force_octave=99),
            )

    def test_lookahead_moves_switch_before_boundary_note(self) -> None:
        """边界音应跟随下一个音的固定八度，把切换提前到本音之前。"""
        # E5(76) 后面是 D#5(75)，D#5 只能落在低八度；当前八度是 1。
        result = map_groups(
            [NoteGroup(0.0, (76,)), NoteGroup(0.5, (75,))],
            self.flute,
            MapperSettings(initial_octave=1),
        )
        self.assertEqual([note.octave for note in result.notes], [0, 0])
        self.assertEqual(result.notes[0].functions, ("note_8",))
        self.assertEqual(result.notes[1].functions, ("note_7",))

    def test_lookahead_follows_next_high_octave(self) -> None:
        """E5 后面是只能在高八度的 F#5 时，应选高八度表示。"""
        result = map_groups(
            [NoteGroup(0.0, (76,)), NoteGroup(0.5, (78,))],
            self.flute,
            MapperSettings(initial_octave=0),
        )
        self.assertEqual([note.octave for note in result.notes], [1, 1])
        self.assertEqual(result.notes[0].functions, ("note_1",))

    def test_no_lookahead_when_next_is_boundary(self) -> None:
        """下一个音也是边界音时无法确定八度，应保持当前八度。"""
        result = map_groups(
            [NoteGroup(0.0, (76,)), NoteGroup(0.5, (76,))],
            self.flute,
            MapperSettings(initial_octave=0),
        )
        self.assertEqual([note.octave for note in result.notes], [0, 0])

    def test_empty_groups_return_empty_result(self) -> None:
        """空输入应返回空结果。"""
        result = map_groups([], self.c_major)
        self.assertEqual(result.notes, ())
        self.assertEqual(result.dropped_count, 0)
        self.assertEqual(result.warnings, ())


if __name__ == "__main__":
    unittest.main()