"""core.playback 的单元测试。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from core.mapper import MappedNote  # noqa: E402
from core.playback import (  # noqa: E402
    PlaybackError,
    PlaybackSettings,
    build_playback_plan,
)


def mapped(time: float, octave: int = 1, function: str = "note_1") -> MappedNote:
    """构造测试用映射音符。

    Args:
        time: 时间。
        octave: 八度。
        function: 功能 ID。

    Returns:
        MappedNote。
    """
    return MappedNote(
        time=time,
        octave=octave,
        functions=(function,),
        pitches=(60,),
    )


class PlaybackPlanTests(unittest.TestCase):
    """时间表测试。"""

    def test_spaced_notes_are_not_delayed(self) -> None:
        """间隔足够的音符不应被延后。"""
        plan = build_playback_plan(
            [mapped(0.0), mapped(0.2)],
            PlaybackSettings(min_interval_ms=60, hold_ms=40),
        )
        self.assertAlmostEqual(plan.notes[0].time, 0.0)
        self.assertAlmostEqual(plan.notes[1].time, 0.2)
        self.assertEqual(plan.max_delay_ms, 0.0)

    def test_dense_notes_are_pushed_apart(self) -> None:
        """过密的音符应被推到最小间隔。"""
        plan = build_playback_plan(
            [mapped(0.0), mapped(0.01), mapped(0.02)],
            PlaybackSettings(min_interval_ms=60, hold_ms=40),
        )
        self.assertAlmostEqual(plan.notes[0].time, 0.0)
        self.assertAlmostEqual(plan.notes[1].time, 0.06)
        self.assertAlmostEqual(plan.notes[2].time, 0.12)
        self.assertAlmostEqual(plan.notes[1].delay_ms, 50.0)
        self.assertAlmostEqual(plan.notes[2].delay_ms, 100.0)
        self.assertAlmostEqual(plan.total_delay_ms, 150.0)

    def test_tempo_scale(self) -> None:
        """tempo_scale=2 应让时间减半。"""
        plan = build_playback_plan(
            [mapped(1.0), mapped(2.0)],
            PlaybackSettings(min_interval_ms=60, hold_ms=40, tempo_scale=2.0),
        )
        self.assertAlmostEqual(plan.notes[0].time, 0.5)
        self.assertAlmostEqual(plan.notes[1].time, 1.0)

    def test_latency_offset(self) -> None:
        """延迟偏移应整体平移时间。"""
        plan = build_playback_plan(
            [mapped(0.5)],
            PlaybackSettings(
                min_interval_ms=60,
                hold_ms=40,
                latency_offset_ms=100,
            ),
        )
        self.assertAlmostEqual(plan.notes[0].time, 0.6)

    def test_negative_time_is_clamped(self) -> None:
        """负延迟不应产生负时间。"""
        plan = build_playback_plan(
            [mapped(0.0)],
            PlaybackSettings(
                min_interval_ms=60,
                hold_ms=40,
                latency_offset_ms=-500,
            ),
        )
        self.assertGreaterEqual(plan.notes[0].time, 0.0)

    def test_notes_are_sorted(self) -> None:
        """输入乱序时应按时间排序。"""
        plan = build_playback_plan(
            [mapped(0.2, function="note_3"), mapped(0.1, function="note_2")],
            PlaybackSettings(min_interval_ms=60, hold_ms=40),
        )
        self.assertEqual(plan.notes[0].functions, ("note_2",))
        self.assertEqual(plan.notes[1].functions, ("note_3",))

    def test_empty_plan(self) -> None:
        """空输入应返回空时间表。"""
        plan = build_playback_plan([])
        self.assertEqual(plan.notes, ())
        self.assertEqual(plan.duration, 0.0)

    def test_delay_warning(self) -> None:
        """大幅延后时应有提示。"""
        notes = [mapped(index * 0.001) for index in range(20)]
        plan = build_playback_plan(
            notes,
            PlaybackSettings(min_interval_ms=100, hold_ms=40),
        )
        self.assertTrue(plan.warnings)

    def test_invalid_settings(self) -> None:
        """非法参数应被拒绝。"""
        with self.assertRaises(PlaybackError):
            PlaybackSettings(min_interval_ms=0)
        with self.assertRaises(PlaybackError):
            PlaybackSettings(min_interval_ms=40, hold_ms=40)
        with self.assertRaises(PlaybackError):
            PlaybackSettings(tempo_scale=0)


if __name__ == "__main__":
    unittest.main()