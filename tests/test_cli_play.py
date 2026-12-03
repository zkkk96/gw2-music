"""命令行播放器的集成测试（只使用 dry-run，不发送按键）。"""

from __future__ import annotations

import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

try:
    import mido

    from cli.play_midi import main

    _MIDO_IMPORT_ERROR: Exception | None = None
except ImportError as exc:
    _MIDO_IMPORT_ERROR = exc


def _write_midi(path: Path, with_notes: bool = True) -> None:
    """生成测试 MIDI。

    Args:
        path: 输出路径。
        with_notes: 是否写入音符。
    """
    midi = mido.MidiFile(type=1, ticks_per_beat=480)

    conductor = mido.MidiTrack()
    conductor.append(mido.MetaMessage("track_name", name="Conductor", time=0))
    conductor.append(
        mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(120), time=0)
    )
    midi.tracks.append(conductor)

    melody = mido.MidiTrack()
    melody.append(mido.MetaMessage("track_name", name="Melody", time=0))
    if with_notes:
        for index, pitch in enumerate((60, 64, 67, 72)):
            melody.append(
                mido.Message(
                    "note_on", note=pitch, velocity=100, channel=0, time=0
                )
            )
            melody.append(
                mido.Message(
                    "note_off",
                    note=pitch,
                    velocity=0,
                    channel=0,
                    time=480,
                )
            )
    midi.tracks.append(melody)
    midi.save(path)


def _run_cli(arguments: list[str]) -> tuple[int, str, str]:
    """运行 CLI 并捕获输出。

    Args:
        arguments: 命令行参数。

    Returns:
        ``(退出码, stdout, stderr)``。
    """
    stdout = io.StringIO()
    stderr = io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        code = main(arguments)
    return code, stdout.getvalue(), stderr.getvalue()


@unittest.skipIf(_MIDO_IMPORT_ERROR is not None, f"mido 未安装: {_MIDO_IMPORT_ERROR}")
class CliDryRunTests(unittest.TestCase):
    """命令行流程测试。"""

    def setUp(self) -> None:
        """创建临时目录和 MIDI。"""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.midi_path = self.root / "test.mid"
        _write_midi(self.midi_path)

    def tearDown(self) -> None:
        """清理临时目录。"""
        self.temp_dir.cleanup()

    def test_list_instruments(self) -> None:
        """应能列出乐器配置。"""
        code, stdout, _stderr = _run_cli(["--list-instruments"])
        self.assertEqual(code, 0)
        self.assertIn("c_major", stdout)
        self.assertIn("e_major_flute", stdout)
        self.assertIn("变化音", stdout)

    def test_list_tracks(self) -> None:
        """应能列出 MIDI 轨道。"""
        code, stdout, _stderr = _run_cli([str(self.midi_path), "--list-tracks"])
        self.assertEqual(code, 0)
        self.assertIn("Conductor", stdout)
        self.assertIn("Melody", stdout)
        self.assertIn("普通音符 4", stdout)

    def test_dry_run(self) -> None:
        """dry-run 应输出预览且不发送按键。"""
        code, stdout, stderr = _run_cli(
            [str(self.midi_path), "--dry-run", "--countdown", "0"]
        )
        self.assertEqual(code, 0, stderr)
        self.assertIn("干跑预览", stdout)
        # C4 是八度边界音，会跟随下一个音选八度 1 的 note_1，
        # 让整段旋律保持同一八度。
        self.assertIn("八度 1 | 音阶 1", stdout)
        self.assertIn("八度", stdout)

    def test_abc_dry_run(self) -> None:
        """ABC 曲谱应能通过同一命令干跑。"""
        abc_path = self.root / "tune.abc"
        abc_path.write_text(
            "X:1\nT:ABC Song\nL:1/4\nQ:1/4=120\nK:C\nC D E F|\n",
            encoding="utf-8",
        )
        code, stdout, stderr = _run_cli(
            [str(abc_path), "--dry-run", "--countdown", "0"]
        )
        self.assertEqual(code, 0, stderr)
        self.assertIn("ABC Song", stdout)
        self.assertIn("音符: 4", stdout)
        self.assertIn("干跑预览", stdout)

    def test_track_selection_dry_run(self) -> None:
        """选择旋律轨应保留 conductor 的速度。"""
        code, stdout, stderr = _run_cli(
            [
                str(self.midi_path),
                "--track",
                "1",
                "--dry-run",
                "--countdown",
                "0",
            ]
        )
        self.assertEqual(code, 0, stderr)
        self.assertIn("速度变化: 1", stdout)

    def test_list_tracks_for_empty_midi(self) -> None:
        """没有音符的 MIDI 也应能查看轨道。"""
        empty_path = self.root / "empty.mid"
        _write_midi(empty_path, with_notes=False)
        code, stdout, _stderr = _run_cli([str(empty_path), "--list-tracks"])
        self.assertEqual(code, 0)
        self.assertIn("Melody", stdout)

    def test_missing_file_argument(self) -> None:
        """缺少 MIDI 文件时应返回用法错误。"""
        code, _stdout, stderr = _run_cli([])
        self.assertEqual(code, 2)
        self.assertIn("需要提供曲谱文件", stderr)

    def test_invalid_instrument(self) -> None:
        """未知乐器应报错。"""
        code, _stdout, stderr = _run_cli(
            [str(self.midi_path), "--instrument", "missing", "--dry-run"]
        )
        self.assertEqual(code, 1)
        self.assertIn("未知乐器", stderr)

    def test_invalid_settings(self) -> None:
        """非法复音参数应被捕获而不是抛出 traceback。"""
        code, _stdout, stderr = _run_cli(
            [
                str(self.midi_path),
                "--dry-run",
                "--max-polyphony",
                "0",
            ]
        )
        self.assertEqual(code, 1)
        self.assertIn("max_polyphony", stderr)

    def test_invalid_track(self) -> None:
        """不存在的轨道编号应报错。"""
        code, _stdout, stderr = _run_cli(
            [str(self.midi_path), "--track", "99", "--dry-run"]
        )
        self.assertEqual(code, 1)
        self.assertIn("轨道编号超出范围", stderr)


if __name__ == "__main__":
    unittest.main()