"""gw2mb 粘贴导入与 ABC 转换测试。"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from core.gw2mb_parser import (  # noqa: E402
    Gw2mbImportError,
    Gw2mbParseError,
    Gw2mbSong,
    build_abc,
    import_song,
    normalize_song_body,
    parse_blishhud_xml,
    parse_pasted_notation,
    safe_filename,
    to_score,
)

_SAMPLE_XML = """<?xml version="1.0" encoding="utf-8"?>
<song>
    <artist>GW2MB</artist>
    <title>Test Song</title>
    <user>Tester</user>
    <instrument>harp</instrument>
    <tempo>120</tempo>
    <meter>1/4</meter>
    <algorithm>favor notes</algorithm>
    <melody>C D E F</melody>
</song>
"""


class NormalizeTests(unittest.TestCase):
    """记谱规范化测试。"""

    def test_length_before_pitch(self) -> None:
        """时值写在音高前面应移到后面。"""
        self.assertEqual(normalize_song_body("2F"), "F2")

    def test_octave_after_length(self) -> None:
        """八度标记写在时值后面应保留。"""
        self.assertEqual(normalize_song_body("B8/7,"), "B,8/7")

    def test_rest_octave_is_removed(self) -> None:
        """休止符的八度标记应被去掉。"""
        self.assertEqual(normalize_song_body("z'/5"), "z/5")

    def test_chord_length_is_moved_outside(self) -> None:
        """和弦的前置时值应移到方括号之后。"""
        self.assertEqual(normalize_song_body("2[F,Cf]"), "[F,Cf]2")

    def test_barlines_are_kept(self) -> None:
        """小节线应保留，便于 ABC 解析。"""
        self.assertEqual(normalize_song_body("C | D"), "C | D")


class BlishHudXmlTests(unittest.TestCase):
    """BlishHUD XML 解析测试。"""

    def test_parse_all_fields(self) -> None:
        """应读取标题、作者、拍号、速度和旋律。"""
        song = parse_blishhud_xml(_SAMPLE_XML)
        self.assertEqual(song.title, "Test Song")
        self.assertEqual(song.transcriber, "Tester")
        self.assertEqual(song.instrument, "harp")
        self.assertEqual(song.tempo, 120)
        self.assertEqual(song.meter, "1/4")
        self.assertEqual(normalize_song_body(song.body), "C D E F")

    def test_archive_id_from_filename(self) -> None:
        """文件名中的 gw2mb ID 应被提取。"""
        song = parse_blishhud_xml(
            _SAMPLE_XML, source_name="Test - [harp] [gw2mb-12345].xml"
        )
        self.assertEqual(song.archive_id, "12345")

    def test_rejects_non_harp(self) -> None:
        """非竖琴曲谱应被拒绝。"""
        text = _SAMPLE_XML.replace("<instrument>harp</instrument>", "<instrument>lute</instrument>")
        with self.assertRaises(Gw2mbParseError):
            parse_blishhud_xml(text)

    def test_rejects_empty_melody(self) -> None:
        """空旋律应被拒绝。"""
        text = _SAMPLE_XML.replace("<melody>C D E F</melody>", "<melody> </melody>")
        with self.assertRaises(Gw2mbParseError):
            parse_blishhud_xml(text)

    def test_rejects_malformed_xml(self) -> None:
        """损坏的 XML 应报错。"""
        with self.assertRaises(Gw2mbParseError):
            parse_blishhud_xml("<song><melody>")

    def test_rejects_doctype(self) -> None:
        """包含 DOCTYPE 的 XML 应被拒绝。"""
        text = '<?xml version="1.0"?><!DOCTYPE song><song><melody>C</melody></song>'
        with self.assertRaises(Gw2mbParseError):
            parse_blishhud_xml(text)

    def test_invalid_meter_and_tempo_fall_back(self) -> None:
        """异常拍号和速度应回退并记录警告。"""
        text = _SAMPLE_XML.replace("<meter>1/4</meter>", "<meter>3/4</meter>").replace(
            "<tempo>120</tempo>", "<tempo>0</tempo>"
        )
        song = parse_blishhud_xml(text)
        self.assertEqual(song.meter, "1/4")
        self.assertEqual(song.tempo, 100)
        self.assertEqual(len(song.warnings), 2)


class PastedNotationTests(unittest.TestCase):
    """Music Box 记谱粘贴测试。"""

    def test_parse_notation(self) -> None:
        """应保留标题、拍号、速度和转录者。"""
        song = parse_pasted_notation(
            "C D E F",
            title="My Song",
            meter="1/2",
            tempo=90,
            transcriber="Someone",
        )
        self.assertEqual(song.title, "My Song")
        self.assertEqual(song.meter, "1/2")
        self.assertEqual(song.tempo, 90)
        self.assertEqual(song.transcriber, "Someone")
        self.assertEqual(song.instrument, "harp")

    def test_empty_body_rejected(self) -> None:
        """空正文应报错。"""
        with self.assertRaises(Gw2mbParseError):
            parse_pasted_notation("   ", title="Empty")

    def test_invalid_meter_and_tempo_fall_back(self) -> None:
        """异常拍号和速度应回退并记录警告。"""
        song = parse_pasted_notation("C", title="T", meter="3/4", tempo=999)
        self.assertEqual(song.meter, "1/4")
        self.assertEqual(song.tempo, 100)
        self.assertEqual(len(song.warnings), 2)


class AbcTimingTests(unittest.TestCase):
    """拍号到 ABC 默认时值的换算测试。"""

    def test_meter_length_mapping(self) -> None:
        """站点拍号分母 x 应映射到 L:1/(16/x)。"""
        expected = {
            "1/1": 0.125,
            "1/2": 0.25,
            "1/4": 0.5,
            "1/8": 1.0,
            "1/16": 2.0,
        }
        for meter, duration in expected.items():
            with self.subTest(meter=meter):
                song = Gw2mbSong(
                    title="T",
                    body="C",
                    meter=meter,
                    tempo=120,
                )
                score = to_score(song)
                self.assertAlmostEqual(score.notes[0].duration, duration)

    def test_build_abc_uses_converted_length(self) -> None:
        """1/2 拍号应写入 L:1/8。"""
        song = Gw2mbSong(title="T", body="C", meter="1/2", tempo=120)
        abc = build_abc(song)
        self.assertIn("L:1/8", abc)
        self.assertIn("Q:1/4=120", abc)


class ImportTests(unittest.TestCase):
    """导入写盘测试。"""

    def setUp(self) -> None:
        """创建临时目录和歌曲。"""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.song = parse_pasted_notation("C D E F", title="Import Test")

    def tearDown(self) -> None:
        """清理临时目录。"""
        self.temp_dir.cleanup()

    def test_safe_filename(self) -> None:
        """文件名应包含乐器标记并去掉非法字符。"""
        song = Gw2mbSong(
            title='a/b:c*?"d',
            body="C",
            archive_id="42",
        )
        name = safe_filename(song)
        self.assertEqual(name, "a_b_c___d - [harp] [gw2mb-42].abc")

    def test_import_writes_abc(self) -> None:
        """导入应写出可解析的 ABC 文件。"""
        path = import_song(self.song, self.root)
        self.assertTrue(path.exists())
        self.assertEqual(path.suffix, ".abc")
        self.assertIn("T:Import Test", path.read_text(encoding="utf-8"))
        self.assertTrue(to_score(self.song).notes)

    def test_import_existing_raises(self) -> None:
        """文件已存在时默认应报错。"""
        import_song(self.song, self.root)
        with self.assertRaises(Gw2mbImportError):
            import_song(self.song, self.root)

    def test_import_overwrite(self) -> None:
        """允许覆盖时应成功写入。"""
        first = import_song(self.song, self.root)
        second = import_song(self.song, self.root, overwrite=True)
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()