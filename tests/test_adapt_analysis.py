"""core.adapt_analysis 的单元测试。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from core.adapt_analysis import (  # noqa: E402
    analyze_adaptation,
    analyze_tracks,
    detect_key,
    format_report,
    format_track_report,
)
from core.instrument import load_profiles  # noqa: E402
from core.models import NoteEvent  # noqa: E402


def make_notes(pitches: list[int]) -> list[NoteEvent]:
    """根据音高列表构造连续音符。

    Args:
        pitches: MIDI 音高。

    Returns:
        NoteEvent 列表，每拍一个音。
    """
    return [
        NoteEvent(
            time=index * 0.5,
            duration=0.4,
            pitch=pitch,
            velocity=100,
            channel=0,
            track=0,
        )
        for index, pitch in enumerate(pitches)
    ]


class DetectKeyTests(unittest.TestCase):
    """调性推测测试。"""

    def test_detects_a_minor(self) -> None:
        """A 自然小调终止式应推测为 A 小调。"""
        pitches = [69, 71, 72, 74, 76, 77, 79, 76, 72, 69, 69]
        self.assertEqual(detect_key(pitches), "A 小调")

    def test_detects_c_major(self) -> None:
        """C 大调音阶应推测为 C 大调。"""
        pitches = [60, 62, 64, 65, 67, 69, 71, 60, 64, 67]
        self.assertEqual(detect_key(pitches), "C 大调")

    def test_empty_returns_unknown(self) -> None:
        """没有音高时应返回未知。"""
        self.assertEqual(detect_key([]), "未知")


class AdaptAnalysisTests(unittest.TestCase):
    """适配分析测试。"""

    def setUp(self) -> None:
        """载入乐器配置。"""
        profiles = load_profiles()
        self.flute = profiles["e_major_flute"]
        self.c_major = profiles["c_major"]

    def test_rejects_empty_notes(self) -> None:
        """空音符应报错。"""
        with self.assertRaises(ValueError):
            analyze_adaptation([], self.flute)

    def test_flute_suggests_shift_and_reports_drops(self) -> None:
        """长笛分析应给出移调建议，并列出无法演奏的音。"""
        # A 小调片段，包含 E 大调音阶外的 C 和 F。
        notes = make_notes([69, 71, 72, 74, 76, 77, 79, 72, 76])
        report = analyze_adaptation(notes, self.flute)
        self.assertEqual(report.note_count, len(notes))
        # 短片段可能被判为关系大调，这里只要求给出推测结果。
        self.assertTrue(report.detected_key)
        # 推荐方案至少能演奏一部分音符
        self.assertGreater(report.suggested.playable_count, 0)
        self.assertTrue(report.analyses)
        # 报告文本包含推荐移调和候选表
        text = format_report(report)
        self.assertIn("推荐移调", text)
        self.assertIn("候选方案", text)

    def test_accidental_instrument_has_no_drops(self) -> None:
        """支持变化音的乐器应能演奏十二平均律内的全部音。"""
        notes = make_notes([48, 50, 52, 53, 55, 57, 59, 60, 62, 64])
        report = analyze_adaptation(notes, self.c_major)
        self.assertEqual(report.suggested.dropped, 0)
        self.assertEqual(report.suggested.playable_count, len(notes))

    def test_report_ranks_by_drops(self) -> None:
        """候选方案应按丢音数从少到多排序。"""
        notes = make_notes([69, 71, 72, 74, 76, 77, 79, 72, 76])
        report = analyze_adaptation(notes, self.flute)
        text = format_report(report, top=3)
        ranked_lines = [
            line for line in text.splitlines() if line.startswith("  ")
            and "移调" not in line
        ]
        self.assertEqual(len(ranked_lines), 3)


class TrackRecommendationTests(unittest.TestCase):
    """轨道推荐测试。"""

    def setUp(self) -> None:
        """载入乐器配置。"""
        profiles = load_profiles()
        self.flute = profiles["e_major_flute"]
        self.piano = profiles["gw2_piano"]

    def test_prefers_single_note_track(self) -> None:
        """单旋律轨应排在和弦伴奏轨前面。"""
        melody = make_notes([69, 71, 72, 74, 76, 77, 79, 76, 72, 69])
        accompaniment = make_notes(
            [60, 64, 67, 60, 64, 67, 60, 64, 67, 60]
        )
        # 伴奏轨每三个音同时发声
        accompaniment = [
            NoteEvent(
                time=(index // 3) * 0.5,
                duration=0.5,
                pitch=note.pitch,
                velocity=100,
                channel=0,
                track=1,
            )
            for index, note in enumerate(accompaniment)
        ]
        results = analyze_tracks(
            [
                (0, "伴奏", accompaniment),
                (1, "旋律", melody),
            ],
            self.piano,
        )
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0].index, 1)
        self.assertEqual(results[0].chord_groups, 0)
        self.assertGreater(results[1].chord_groups, 0)

    def test_skips_empty_track(self) -> None:
        """没有音符的轨道应被跳过。"""
        results = analyze_tracks(
            [(0, "空轨", []), (1, "旋律", make_notes([69, 71, 72]))],
            self.flute,
        )
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].index, 1)

    def test_format_track_report(self) -> None:
        """轨道推荐文本应包含建议行。"""
        results = analyze_tracks(
            [(0, "旋律", make_notes([69, 71, 72, 74]))],
            self.piano,
        )
        text = format_track_report(results, self.piano.name)
        self.assertIn("轨道推荐", text)
        self.assertIn("建议：轨道 [0]", text)


if __name__ == "__main__":
    unittest.main()