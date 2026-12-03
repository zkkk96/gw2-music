"""core.arranger 的单元测试。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from core.arranger import (  # noqa: E402
    ArrangeError,
    ArrangeSettings,
    arrange_notes,
)
from core.instrument import load_profiles  # noqa: E402
from core.models import NoteEvent  # noqa: E402


def note(time: float, pitch: int, velocity: int = 100, duration: float = 0.5) -> NoteEvent:
    """构造测试音符。

    Args:
        time: 起始时间。
        pitch: MIDI 音高。
        velocity: 力度。
        duration: 时长。

    Returns:
        NoteEvent。
    """
    return NoteEvent(
        time=time,
        duration=duration,
        pitch=pitch,
        velocity=velocity,
        channel=0,
        track=0,
    )


class ArrangeTests(unittest.TestCase):
    """编曲测试。"""

    def setUp(self) -> None:
        """载入 C 大调乐器。"""
        self.profile = load_profiles()["c_major"]

    def test_auto_transpose_chooses_octave(self) -> None:
        """低音区音符应整体上移八度。"""
        result = arrange_notes(
            [note(0.0, 24), note(0.0, 36)],
            self.profile,
        )
        self.assertEqual(result.transpose_applied, 24)
        self.assertEqual(result.groups[0].pitches, (48, 60))

    def test_auto_transpose_leaves_fitting_notes(self) -> None:
        """音域内的音符不应移调。"""
        result = arrange_notes([note(0.0, 60), note(0.0, 64)], self.profile)
        self.assertEqual(result.transpose_applied, 0)
        self.assertEqual(result.groups[0].pitches, (60, 64))

    def test_auto_transpose_high_notes_down(self) -> None:
        """过高音符应整体下移八度。"""
        result = arrange_notes([note(0.0, 90)], self.profile)
        self.assertEqual(result.transpose_applied, -12)
        self.assertEqual(result.groups[0].pitches, (78,))

    def test_fold_out_of_range(self) -> None:
        """关闭自动移调后，超出音域的音符应折返。"""
        result = arrange_notes(
            [note(0.0, 100)],
            self.profile,
            ArrangeSettings(auto_transpose=False),
        )
        self.assertEqual(result.folded_count, 1)
        self.assertEqual(result.groups[0].pitches, (76,))

    def test_drop_out_of_range_when_fold_disabled(self) -> None:
        """禁止折返时，超出音域的音符应被丢弃。"""
        result = arrange_notes(
            [note(0.0, 100), note(0.5, 60)],
            self.profile,
            ArrangeSettings(auto_transpose=False, fold_out_of_range=False),
        )
        self.assertEqual(result.dropped_count, 1)
        self.assertEqual(result.note_count, 1)

    def test_groups_notes_within_chord_window(self) -> None:
        """时间窗内的音符应合并为和弦。"""
        result = arrange_notes(
            [note(0.0, 60), note(0.005, 64), note(0.03, 67)],
            self.profile,
            ArrangeSettings(auto_transpose=False, chord_window_ms=20),
        )
        self.assertEqual(len(result.groups), 2)
        self.assertEqual(result.groups[0].pitches, (60, 64))
        self.assertEqual(result.groups[1].pitches, (67,))

    def test_quantize_aligns_time(self) -> None:
        """量化后时间应对齐到网格。"""
        result = arrange_notes(
            [note(0.004, 60), note(0.006, 64)],
            self.profile,
            ArrangeSettings(auto_transpose=False, quantize_ms=10, chord_window_ms=20),
        )
        self.assertEqual(len(result.groups), 1)
        self.assertEqual(result.groups[0].time, 0.0)

    def test_polyphony_keeps_loudest_notes(self) -> None:
        """复音超限时应保留力度更高的音符。"""
        notes = [
            note(0.0, 60, velocity=127),
            note(0.0, 62, velocity=60),
            note(0.0, 64, velocity=61),
            note(0.0, 65, velocity=62),
            note(0.0, 67, velocity=63),
            note(0.0, 69, velocity=64),
        ]
        result = arrange_notes(
            notes,
            self.profile,
            ArrangeSettings(auto_transpose=False, max_polyphony=5),
        )
        self.assertEqual(result.polyphony_trimmed, 1)
        self.assertIn(60, result.groups[0].pitches)
        self.assertEqual(len(result.groups[0].pitches), 5)

    def test_duplicate_pitch_is_deduplicated(self) -> None:
        """同一和弦内重复音高只保留一次。"""
        result = arrange_notes(
            [note(0.0, 60, velocity=50), note(0.0, 60, velocity=100)],
            self.profile,
            ArrangeSettings(auto_transpose=False),
        )
        self.assertEqual(result.groups[0].pitches, (60,))
        self.assertEqual(result.polyphony_trimmed, 0)

    def test_melody_only_keeps_highest_note(self) -> None:
        """旋律提取应只保留同时发声的最高音。"""
        notes = [note(0.0, 60), note(0.0, 64), note(0.0, 67)]
        result = arrange_notes(
            notes,
            self.profile,
            ArrangeSettings(melody_only=True),
        )
        self.assertEqual(len(result.groups), 1)
        self.assertEqual(result.groups[0].pitches, (67,))
        self.assertEqual(result.polyphony_trimmed, 2)
        self.assertTrue(any("旋律提取" in warning for warning in result.warnings))

    def test_melody_only_keeps_sequential_notes(self) -> None:
        """旋律提取不应丢弃时间上错开的音。"""
        notes = [note(0.0, 60), note(0.5, 64), note(1.0, 67)]
        result = arrange_notes(
            notes,
            self.profile,
            ArrangeSettings(melody_only=True),
        )
        self.assertEqual(len(result.groups), 3)
        self.assertEqual(result.polyphony_trimmed, 0)

    def test_single_octave_chooses_best_window(self) -> None:
        """单八度模式应选择容纳音符最多的窗口。"""
        result = arrange_notes(
            [note(0.0, 60), note(0.0, 64), note(0.0, 67)],
            self.profile,
            ArrangeSettings(single_octave=True),
        )
        self.assertTrue(all(60 <= pitch <= 71 for pitch in result.groups[0].pitches))
        self.assertEqual(result.folded_count, 0)
        self.assertEqual(result.forced_octave, 1)

    def test_single_octave_folds_top_note(self) -> None:
        """单八度模式下，窗口外音符应折返。"""
        result = arrange_notes(
            [note(0.0, 60), note(0.0, 64), note(0.0, 72)],
            self.profile,
            ArrangeSettings(single_octave=True),
        )
        self.assertEqual(result.folded_count, 1)
        self.assertTrue(all(60 <= pitch <= 71 for pitch in result.groups[0].pitches))

    def test_diatonic_instrument_transposes_to_playable_key(self) -> None:
        """E 大调长笛播放 C 大调旋律时应整体移调到可演奏的调。"""
        flute = load_profiles()["e_major_flute"]
        c_major_scale = [60, 62, 64, 65, 67, 69, 71, 72]
        result = arrange_notes(
            [note(0.0, pitch) for pitch in c_major_scale],
            flute,
            ArrangeSettings(auto_transpose=True, max_polyphony=8),
        )
        self.assertEqual(result.transpose_applied, 4)
        self.assertEqual(result.dropped_count, 0)
        self.assertTrue(all(flute.is_playable_pitch(pitch) for pitch in result.groups[0].pitches))

    def test_user_transpose(self) -> None:
        """用户移调应叠加在自动移调上。"""
        result = arrange_notes(
            [note(0.0, 60)],
            self.profile,
            ArrangeSettings(transpose_semitones=12, auto_transpose=False),
        )
        self.assertEqual(result.transpose_applied, 12)
        self.assertEqual(result.groups[0].pitches, (72,))

    def test_empty_notes_raises(self) -> None:
        """空音符列表应抛出错误。"""
        with self.assertRaises(ArrangeError):
            arrange_notes([], self.profile)

    def test_invalid_settings_raise(self) -> None:
        """非法参数应被拒绝。"""
        with self.assertRaises(ArrangeError):
            ArrangeSettings(max_polyphony=0)
        with self.assertRaises(ArrangeError):
            ArrangeSettings(quantize_ms=-1)


if __name__ == "__main__":
    unittest.main()