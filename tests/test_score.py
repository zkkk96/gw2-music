"""core.score 的单元测试。"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from core.models import NoteEvent  # noqa: E402
from core.score import Score, ScoreError, ScoreNote  # noqa: E402

try:
    import mido

    _MIDO_AVAILABLE = True
except ImportError:
    _MIDO_AVAILABLE = False


def _midi_pitches(path: Path) -> list[int]:
    """读取 MIDI 中 note_on 的音高。

    Args:
        path: MIDI 文件路径。

    Returns:
        音高列表。
    """
    midi = mido.MidiFile(str(path))
    return [
        message.note
        for track in midi.tracks
        for message in track
        if message.type == "note_on" and message.velocity > 0
    ]


class ScoreModelTests(unittest.TestCase):
    """曲谱模型测试。"""

    def test_note_end_and_validation(self) -> None:
        """音符结束时间计算正确，非法字段被拒绝。"""
        note = ScoreNote(start=1.0, duration=0.5, pitch=60)
        self.assertAlmostEqual(note.end, 1.5)
        with self.assertRaises(ScoreError):
            ScoreNote(start=-1, duration=0.5, pitch=60)
        with self.assertRaises(ScoreError):
            ScoreNote(start=0, duration=0, pitch=60)
        with self.assertRaises(ScoreError):
            ScoreNote(start=0, duration=1, pitch=200)

    def test_duration_and_sort(self) -> None:
        """总时长和排序应正确。"""
        score = Score(
            title="Test",
            notes=[
                ScoreNote(1.0, 0.5, 64),
                ScoreNote(0.0, 0.25, 60),
            ],
        )
        score.sort_notes()
        self.assertEqual([note.pitch for note in score.notes], [60, 64])
        self.assertAlmostEqual(score.duration, 1.5)

    def test_from_note_events(self) -> None:
        """NoteEvent 应能转换为可编辑曲谱。"""
        events = [
            NoteEvent(0.0, 0.5, 60, 100, 0, 0),
            NoteEvent(0.5, 0.5, 64, 90, 0, 0),
        ]
        score = Score.from_note_events(events, title="Converted")
        self.assertEqual(score.title, "Converted")
        self.assertEqual(len(score.notes), 2)
        self.assertEqual(score.to_note_events()[1].pitch, 64)

    def test_json_roundtrip(self) -> None:
        """JSON 保存读取应保持一致。"""
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "score.json"
            score = Score(
                title="我的曲子",
                notes=[ScoreNote(0.0, 0.5, 60), ScoreNote(0.5, 0.5, 64)],
                metadata={"composer": "test"},
            )
            score.save_json(path)
            loaded = Score.load_json(path)
        self.assertEqual(loaded.title, "我的曲子")
        self.assertEqual(len(loaded.notes), 2)
        self.assertEqual(loaded.metadata["composer"], "test")
        self.assertFalse(path.with_name(path.name + ".tmp").exists())

    def test_invalid_json_raises(self) -> None:
        """非法 JSON 应抛出 ScoreError。"""
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "bad.json"
            path.write_text("{bad", encoding="utf-8")
            with self.assertRaises(ScoreError):
                Score.load_json(path)

    def test_future_schema_rejected(self) -> None:
        """未来版本号应被拒绝。"""
        with self.assertRaises(ScoreError):
            Score.from_dict({"schema_version": 99, "notes": []})

    def test_missing_notes_field_rejected(self) -> None:
        """缺少 notes 应被拒绝。"""
        with self.assertRaises(ScoreError):
            Score.from_dict({"schema_version": 1})

    def test_serialized_note_fields(self) -> None:
        """序列化音符应包含全部字段。"""
        data = Score(notes=[ScoreNote(0.0, 0.5, 60, 80)]).to_dict()
        note = data["notes"][0]
        self.assertEqual(note["pitch"], 60)
        self.assertEqual(note["velocity"], 80)
        json.dumps(data)


@unittest.skipUnless(_MIDO_AVAILABLE, "mido 未安装")
class ScoreMidiTests(unittest.TestCase):
    """MIDI 导出测试。"""

    def test_export_midi(self) -> None:
        """导出的 MIDI 应能被重新解析。"""
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "score.mid"
            score = Score(
                title="Export",
                notes=[
                    ScoreNote(0.0, 0.5, 60),
                    ScoreNote(0.5, 0.5, 64),
                ],
            )
            score.export_midi(path, bpm=120)
            pitches = _midi_pitches(path)
        self.assertEqual(pitches, [60, 64])

    def test_export_midi_with_chinese_title(self) -> None:
        """中文标题不应导致 MIDI 导出失败。"""
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "chinese.mid"
            score = Score(
                title="中文标题",
                notes=[ScoreNote(0.0, 0.5, 60)],
            )
            score.export_midi(path, bpm=120)
            pitches = _midi_pitches(path)
        self.assertEqual(pitches, [60])

    def test_invalid_bpm_rejected(self) -> None:
        """非正速度应被拒绝。"""
        score = Score(notes=[ScoreNote(0.0, 0.5, 60)])
        with tempfile.TemporaryDirectory() as temp_dir:
            with self.assertRaises(ScoreError):
                score.export_midi(Path(temp_dir) / "x.mid", bpm=0)


if __name__ == "__main__":
    unittest.main()