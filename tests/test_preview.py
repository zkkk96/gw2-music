"""core.preview 的单元测试。"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

try:
    import mido

    from core.preview import (
        MidiPreviewPlayer,
        PreviewError,
        build_preview_score,
        write_preview_midi,
    )
    from core.score import Score, ScoreNote

    _DEPENDENCY_ERROR: Exception | None = None
except ImportError as exc:
    _DEPENDENCY_ERROR = exc


@unittest.skipIf(_DEPENDENCY_ERROR is not None, f"依赖未安装: {_DEPENDENCY_ERROR}")
class PreviewTests(unittest.TestCase):
    """本地试听测试。"""

    def _score(self) -> Score:
        """返回测试曲谱。"""
        return Score(
            title="Preview",
            notes=[ScoreNote(0.0, 0.5, 60), ScoreNote(0.5, 0.5, 64)],
        )

    def test_build_preview_score(self) -> None:
        """NoteEvent 应转换为试听 Score。"""
        score = self._score()
        rebuilt = build_preview_score(score.to_note_events(), "Test")
        self.assertEqual(len(rebuilt.notes), 2)
        self.assertEqual(rebuilt.title, "Test")

    def test_empty_preview_rejected(self) -> None:
        """没有音符时应报错。"""
        with self.assertRaises(PreviewError):
            build_preview_score([])

    def test_write_preview_midi(self) -> None:
        """临时 MIDI 应包含曲谱中的音高。"""
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "preview.mid"
            write_preview_midi(self._score(), path)
            midi = mido.MidiFile(str(path))
            pitches = [
                message.note
                for track in midi.tracks
                for message in track
                if message.type == "note_on" and message.velocity > 0
            ]
        self.assertEqual(pitches, [60, 64])

    def test_player_commands_and_cleanup(self) -> None:
        """播放器应发送 open/play/stop/close 并清理临时文件。"""
        commands: list[str] = []
        mode = "playing"

        def fake_send(command: str) -> str:
            commands.append(command)
            if command.startswith("status"):
                return mode
            return ""

        player = MidiPreviewPlayer(mci_send=fake_send, alias="unit_test_preview")
        player.play_score(self._score())
        self.assertTrue(any(cmd.startswith("open") for cmd in commands))
        self.assertTrue(any(cmd.startswith("play") for cmd in commands))
        self.assertTrue(player.is_playing())
        self.assertIsNotNone(player._temp_path)
        self.assertTrue(player._temp_path.exists())

        player.stop()
        self.assertFalse(player.is_playing())
        self.assertTrue(any(cmd.startswith("stop") for cmd in commands))

        player.close()
        self.assertTrue(any(cmd.startswith("close") for cmd in commands))
        self.assertIsNone(player._temp_path)

    def test_open_failure_cleans_up(self) -> None:
        """MCI 打开失败时应抛出 PreviewError 并清理。"""

        def failing_send(command: str) -> str:
            if command.startswith("open"):
                raise PreviewError("模拟打开失败")
            return ""

        player = MidiPreviewPlayer(mci_send=failing_send, alias="unit_test_fail")
        with self.assertRaises(PreviewError):
            player.play_score(self._score())
        self.assertIsNone(player._temp_path)
        self.assertFalse(player.is_playing())


if __name__ == "__main__":
    unittest.main()