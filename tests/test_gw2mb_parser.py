"""gw2mb 归档解析与导入测试。"""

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
    Gw2mbSong,
    Gw2mbSongError,
    build_abc,
    import_song,
    instrument_display_name,
    load_archive,
    normalize_song_body,
    parse_archive_html,
    safe_filename,
    suggest_profile_id,
    to_score,
)
from core.score import Score  # noqa: E402

_SAMPLE_HTML = """
<html><body>
<ul>
<li id="10629"><span class="list_instrument">harp</span>
<span class="list_songtext">Z/2
[A,DF]3/4 F/4 D, 2F B8/7, z'/5 2[F,Cf] D/,4 c1'/2 [A,A]/2
</span><span class="list_meter">1/4</span><span class="list_tempo">100</span>
<div class="list_buttons"><input type="submit" value="Playback"></div>
<h2 class="list_songname"><a></a>Another Brick In the Wall - Pink Floyd</h2>
User: <span class="list_user">solm</span><br />
<span class="date_div">Updated: <span class="list_date">2026-12-01 23:31</span></span></li>
<li id="10744"><span class="list_instrument">bell</span>
<span class="list_songtext">z z</span><span class="list_meter">1/2</span>
<span class="list_tempo">90</span>
<h2 class="list_songname"><a></a>Empty Song &#039;Test&#039;</h2>
User: <span class="list_user">tester</span><br />
<span class="date_div">Updated: <span class="list_date">2026-11-01 10:00</span></span></li>
</ul>
</body></html>
"""


def _sample_song() -> Gw2mbSong:
    """返回测试用歌曲。

    Returns:
        与 ``_SAMPLE_HTML`` 第一条对应的歌曲。
    """
    return Gw2mbSong(
        archive_id="10629",
        instrument="harp",
        title="Another Brick In the Wall - Pink Floyd",
        transcriber="solm",
        updated="2026-12-01 23:31",
        meter="1/4",
        tempo=100,
        body="Z/2 [A,DF]3/4 F/4 D, 2F B8/7, z'/5 2[F,Cf] D/,4 c1'/2",
    )


class Gw2mbArchiveParseTests(unittest.TestCase):
    """归档 HTML 解析测试。"""

    def test_parse_fields_and_entities(self) -> None:
        """解析标题、乐器、作者、时间和实体。"""
        songs = parse_archive_html(_SAMPLE_HTML)
        self.assertEqual(len(songs), 2)

        first = songs[0]
        self.assertEqual(first.archive_id, "10629")
        self.assertEqual(first.instrument, "harp")
        self.assertEqual(first.title, "Another Brick In the Wall - Pink Floyd")
        self.assertEqual(first.transcriber, "solm")
        self.assertEqual(first.updated, "2026-12-01 23:31")
        self.assertEqual(first.meter, "1/4")
        self.assertEqual(first.tempo, 100)
        self.assertIn("[A,DF]3/4", first.body)

        second = songs[1]
        self.assertEqual(second.title, "Empty Song 'Test'")
        self.assertEqual(second.meter, "1/2")
        self.assertEqual(second.tempo, 90)

    def test_empty_input_rejected(self) -> None:
        """空文本必须报错。"""
        with self.assertRaises(Exception):
            parse_archive_html("   ")

    def test_non_archive_rejected(self) -> None:
        """普通 HTML 必须报错。"""
        with self.assertRaises(Exception):
            parse_archive_html("<html><body>hello</body></html>")


class Gw2mbNormalizeTests(unittest.TestCase):
    """曲谱正文规范化测试。"""

    def test_gw2mb_dialect(self) -> None:
        """覆盖时值前置、八度后置、休止符八度等写法。"""
        body = (
            "2F B8/7, z'/5 2[F,Cf] [G/4] [eC1/2] [g'/2] "
            "D/,4 c1'/2 [A,A]/2"
        )
        expected = (
            "F2 B,8/7 z/5 [F,Cf]2 [G]/4 [eC]1/2 [g']/2 "
            "D,/4 c'1/2 [A,A]/2"
        )
        self.assertEqual(normalize_song_body(body), expected)

    def test_bars_preserved(self) -> None:
        """小节线保持原样。"""
        self.assertEqual(normalize_song_body("C | D"), "C | D")


class Gw2mbConvertTests(unittest.TestCase):
    """ABC 生成与 Score 转换测试。"""

    def test_build_abc_headers(self) -> None:
        """ABC 头包含来源乐器和时间设置。"""
        abc_text = build_abc(_sample_song())
        self.assertIn("T:Another Brick In the Wall - Pink Floyd", abc_text)
        self.assertIn("O:gw2mb archive 10629", abc_text)
        self.assertIn("I:gw2mb-instrument=harp", abc_text)
        self.assertIn("L:1/4", abc_text)
        self.assertIn("Q:1/4=100", abc_text)
        self.assertIn("K:C", abc_text)

    def test_to_score(self) -> None:
        """转换后的 Score 包含音符和来源元数据。"""
        score = to_score(_sample_song())
        self.assertGreater(len(score.notes), 0)
        self.assertEqual(score.metadata["source"], "gw2mb")
        self.assertEqual(score.metadata["archive_id"], "10629")
        self.assertEqual(score.metadata["source_instrument"], "harp")

    def test_empty_song_rejected(self) -> None:
        """只有休止符的歌曲必须报错。"""
        song = Gw2mbSong(
            archive_id="1",
            instrument="lute",
            title="Empty",
            transcriber="",
            updated="",
            meter="1/4",
            tempo=100,
            body="z z",
        )
        with self.assertRaises(Gw2mbSongError):
            to_score(song)

    def test_instrument_mapping(self) -> None:
        """乐器映射返回建议的配置 ID。"""
        self.assertEqual(suggest_profile_id("harp"), "c_major")
        self.assertEqual(suggest_profile_id("flute"), "e_major_flute")
        self.assertIsNone(suggest_profile_id("unknown"))
        self.assertEqual(instrument_display_name("harp"), "竖琴")

    def test_safe_filename_contains_instrument_marker(self) -> None:
        """文件名包含乐器标记和归档 id。"""
        filename = safe_filename(_sample_song(), ".abc")
        self.assertIn("[harp]", filename)
        self.assertIn("[gw2mb-10629]", filename)
        self.assertTrue(filename.endswith(".abc"))


class Gw2mbImportTests(unittest.TestCase):
    """文件导入测试。"""

    def test_import_abc_and_json(self) -> None:
        """ABC 和 JSON 都能写入，并带乐器标识。"""
        song = _sample_song()
        with tempfile.TemporaryDirectory() as temp_dir:
            abc_path = import_song(song, temp_dir, "abc")
            self.assertTrue(abc_path.exists())
            self.assertIn("[harp]", abc_path.name)
            self.assertIn("[gw2mb-10629]", abc_path.name)
            self.assertIn("I:gw2mb-instrument=harp", abc_path.read_text("utf-8"))

            json_path = import_song(song, temp_dir, "json")
            self.assertTrue(json_path.exists())
            score = Score.load_json(json_path)
            self.assertEqual(score.metadata["source_instrument"], "harp")

    def test_existing_file_skipped_unless_overwrite(self) -> None:
        """默认跳过已存在的文件，允许覆盖。"""
        song = _sample_song()
        with tempfile.TemporaryDirectory() as temp_dir:
            import_song(song, temp_dir, "abc")
            with self.assertRaises(Gw2mbImportError):
                import_song(song, temp_dir, "abc")
            path = import_song(song, temp_dir, "abc", overwrite=True)
            self.assertTrue(path.exists())


class Gw2mbRealArchiveTests(unittest.TestCase):
    """对已下载归档的只读校验（文件不存在时跳过）。"""

    _ARCHIVE = _PROJECT_ROOT / "downloads" / "Music Box _ Archive.html"

    @unittest.skipUnless(_ARCHIVE.exists(), "未找到本地 gw2mb 归档")
    def test_real_archive(self) -> None:
        """真实归档应能解析出全部曲目和乐器。"""
        songs = load_archive(self._ARCHIVE)
        self.assertGreaterEqual(len(songs), 4000)
        instruments = {song.instrument for song in songs}
        self.assertTrue({"harp", "lute", "flute", "bass", "horn"} <= instruments)
        self.assertEqual(songs[0].archive_id, "10629")


if __name__ == "__main__":
    unittest.main()