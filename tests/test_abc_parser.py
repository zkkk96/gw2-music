"""core.abc_parser 的单元测试。"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from core.abc_parser import AbcParseError, parse_abc, parse_abc_file  # noqa: E402


def wrap(body: str, headers: str = "L:1/4\nQ:1/4=120\nK:C") -> str:
    """包装 ABC 头字段。

    Args:
        body: 正文。
        headers: 头字段。

    Returns:
        完整 ABC 文本。
    """
    return f"X:1\nT:Test\n{headers}\n{body}\n"


class AbcBasicTests(unittest.TestCase):
    """ABC 基础解析测试。"""

    def test_simple_scale(self) -> None:
        """简单音阶应解析出正确时间和音高。"""
        result = parse_abc(wrap("C D E F|G A B c|"))
        score = result.score
        self.assertEqual(len(score.notes), 8)
        self.assertEqual(
            [note.pitch for note in score.notes],
            [60, 62, 64, 65, 67, 69, 71, 72],
        )
        self.assertAlmostEqual(score.notes[0].start, 0.0)
        self.assertAlmostEqual(score.notes[1].start, 0.5)
        self.assertAlmostEqual(score.notes[0].duration, 0.5)

    def test_key_signature(self) -> None:
        """K:G 应把 F 升高半音。"""
        result = parse_abc(wrap("F G A B|", headers="L:1/4\nK:G"))
        self.assertEqual(result.score.notes[0].pitch, 66)

    def test_accidental_and_bar_reset(self) -> None:
        """临时升降号在同一小节有效，过小节恢复。"""
        result = parse_abc(wrap("^C C|=C C|"))
        pitches = [note.pitch for note in result.score.notes]
        self.assertEqual(pitches, [61, 61, 60, 60])

    def test_durations(self) -> None:
        """时值倍数和分数应正确。"""
        result = parse_abc(wrap("C2 C/2 C// C3/2", headers="L:1/8\nQ:1/4=120\nK:C"))
        notes = result.score.notes
        self.assertAlmostEqual(notes[0].duration, 0.5)
        self.assertAlmostEqual(notes[1].duration, 0.125)
        self.assertAlmostEqual(notes[2].duration, 0.0625)
        self.assertAlmostEqual(notes[3].duration, 0.375)
        self.assertAlmostEqual(notes[1].start, 0.5)
        self.assertAlmostEqual(notes[2].start, 0.625)

    def test_rest(self) -> None:
        """休止应推进时间但不产生音符。"""
        result = parse_abc(wrap("C z C"))
        self.assertEqual(len(result.score.notes), 2)
        self.assertAlmostEqual(result.score.notes[1].start, 1.0)

    def test_chord(self) -> None:
        """和弦应产生同一时间的多个音。"""
        result = parse_abc(wrap("[CEG]"))
        self.assertEqual(len(result.score.notes), 3)
        self.assertEqual([note.pitch for note in result.score.notes], [60, 64, 67])
        self.assertTrue(all(note.start == 0.0 for note in result.score.notes))

    def test_repeat(self) -> None:
        """简单重复段应播放两次。"""
        result = parse_abc(wrap("|: C D :|"))
        self.assertEqual(len(result.score.notes), 4)
        self.assertEqual([note.pitch for note in result.score.notes], [60, 62, 60, 62])

    def test_tie(self) -> None:
        """连音线应合并为更长的音。"""
        result = parse_abc(wrap("C- C"))
        self.assertEqual(len(result.score.notes), 1)
        self.assertAlmostEqual(result.score.notes[0].duration, 1.0)

    def test_tempo(self) -> None:
        """Q:1/4=60 时四分音符应为一秒。"""
        result = parse_abc(wrap("C D", headers="L:1/4\nQ:1/4=60\nK:C"))
        self.assertAlmostEqual(result.score.notes[0].duration, 1.0)

    def test_title_and_metadata(self) -> None:
        """标题和元信息应写入曲谱。"""
        text = "X:1\nT:My Song\nC:Someone\nM:3/4\nL:1/8\nQ:1/4=100\nK:D\nD E F|"
        result = parse_abc(text)
        self.assertEqual(result.score.title, "My Song")
        self.assertEqual(result.score.metadata["composer"], "Someone")
        self.assertEqual(result.score.metadata["key"], "D")
        self.assertEqual(result.score.metadata["tempo"], "100")

    def test_empty_body_returns_warning(self) -> None:
        """没有音符时应返回空曲谱和警告。"""
        result = parse_abc("X:1\nT:Empty\nK:C\n")
        self.assertEqual(result.score.notes, [])
        self.assertTrue(result.warnings)

    def test_empty_text_raises(self) -> None:
        """空文本应抛出解析错误。"""
        with self.assertRaises(AbcParseError):
            parse_abc("   ")

    def test_unsupported_ending_warns(self) -> None:
        """第一/第二结尾应记录警告。"""
        result = parse_abc(wrap("|: C D [1 E F :| [2 G A |"))
        self.assertTrue(any("结尾" in warning for warning in result.warnings))

    def test_file_parse(self) -> None:
        """文件解析应使用文件名作为缺失标题。"""
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "tune.abc"
            path.write_text("X:1\nL:1/4\nK:C\nC D E\n", encoding="utf-8")
            result = parse_abc_file(path)
        self.assertEqual(result.score.title, "tune")
        self.assertEqual(len(result.score.notes), 3)


if __name__ == "__main__":
    unittest.main()