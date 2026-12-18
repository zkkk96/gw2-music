"""ui.playback_worker 的测试。

直接调用 worker.run()，使用记录型后端，不启动真实线程和按键注入。
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

try:
    from PySide6.QtWidgets import QApplication

    from core.chords import GroupSettings
    from core.keybinds import KeyBindings
    from core.keys import KeyChord
    from core.pipeline import PipelineSettings
    from core.playback import PlaybackSettings
    from core.player import PlayerConfig
    from ui.playback_worker import (
        PlaybackRequest,
        PlaybackWorker,
        ScaleTestRequest,
        ScaleTestWorker,
    )

    _IMPORT_ERROR: Exception | None = None
except ImportError as exc:
    _IMPORT_ERROR = exc


class FakeBackend:
    """记录按键调用的后端。"""

    def __init__(self) -> None:
        """初始化记录。"""
        self.calls: list[tuple[str, str]] = []
        self.closed = False

    def press(self, chord: KeyChord) -> None:
        """记录按下。"""
        self.calls.append(("press", chord.display))

    def release(self, chord: KeyChord) -> None:
        """记录释放。"""
        self.calls.append(("release", chord.display))

    def release_all(self) -> None:
        """记录全量释放。"""
        self.calls.append(("release_all", ""))

    def tap(self, chord: KeyChord, hold_ms: int) -> None:
        """记录点按。"""
        self.calls.append(("tap", chord.display))

    def close(self) -> None:
        """记录关闭。"""
        self.closed = True


@unittest.skipIf(_IMPORT_ERROR is not None, f"依赖未安装: {_IMPORT_ERROR}")
class PlaybackWorkerTests(unittest.TestCase):
    """播放 worker 测试。"""

    @classmethod
    def setUpClass(cls) -> None:
        """创建 QApplication 和公共配置。"""
        cls.app = QApplication.instance() or QApplication([])
        cls.keybinds = KeyBindings.defaults()

    def setUp(self) -> None:
        """创建临时 ABC 和假后端。"""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.abc_path = Path(self.temp_dir.name) / "test.abc"
        self.abc_path.write_text(
            "X:1\nT:Test\nL:1/4\nQ:1/4=120\nK:C\nC E G c|\n",
            encoding="utf-8",
        )
        self.backend = FakeBackend()

    def tearDown(self) -> None:
        """清理临时目录。"""
        self.temp_dir.cleanup()

    def _player_config(self) -> PlayerConfig:
        """返回短测试用播放参数。"""
        return PlayerConfig(
            countdown_seconds=0,
            startup_delay_ms=0,
            switch_hold_ms=5,
            switch_gap_ms=5,
            reset_octave=False,
            allow_any_window=True,
            verbose=False,
        )

    def _playback_request(self, song_path: Path | None = None) -> PlaybackRequest:
        """构造播放请求。"""
        return PlaybackRequest(
            song_path=song_path or self.abc_path,
            keybinds=self.keybinds,
            pipeline_settings=PipelineSettings(
                group=GroupSettings(),
                initial_octave=1,
                playback=PlaybackSettings(min_interval_ms=20, hold_ms=5),
            ),
            player_config=self._player_config(),
            enable_hotkeys=False,
        )

    def test_playback_worker(self) -> None:
        """worker 应完成解析、进度和播放。"""
        worker = PlaybackWorker(
            self._playback_request(),
            backend_factory=lambda: self.backend,
        )
        prepared: list[object] = []
        progress: list[tuple[float, float, int]] = []
        finished: list[object] = []
        failures: list[str] = []
        logs: list[str] = []
        worker.prepared.connect(prepared.append)
        worker.progress.connect(
            lambda current, total, played: progress.append((current, total, played))
        )
        worker.finished.connect(finished.append)
        worker.failed.connect(failures.append)
        worker.log.connect(logs.append)

        worker.run()

        self.assertFalse(failures)
        self.assertTrue(prepared)
        self.assertTrue(progress)
        self.assertEqual(len(finished), 1)
        self.assertGreater(finished[0].played, 0)
        self.assertTrue(any(call[0] == "press" for call in self.backend.calls))
        self.assertTrue(self.backend.closed)
        self.assertTrue(logs)

    def test_invalid_song_reports_failure(self) -> None:
        """损坏文件应通过 failed 信号报告。"""
        broken_path = Path(self.temp_dir.name) / "broken.abc"
        broken_path.write_bytes(b"\xff\xfe\x00")
        worker = PlaybackWorker(
            self._playback_request(broken_path),
            backend_factory=lambda: self.backend,
        )
        failures: list[str] = []
        worker.failed.connect(failures.append)
        worker.run()
        self.assertTrue(failures)

    def test_scale_test_worker(self) -> None:
        """音阶测试应发送 8 个音阶音。"""
        request = ScaleTestRequest(
            keybinds=self.keybinds,
            player_config=self._player_config(),
            min_interval_ms=20,
            hold_ms=5,
            enable_hotkeys=False,
        )
        worker = ScaleTestWorker(request, backend_factory=lambda: self.backend)
        finished: list[object] = []
        failures: list[str] = []
        worker.finished.connect(finished.append)
        worker.failed.connect(failures.append)

        worker.run()

        self.assertFalse(failures)
        self.assertEqual(len(finished), 1)
        self.assertEqual(finished[0].played, 8)
        presses = [call for call in self.backend.calls if call[0] == "press"]
        self.assertEqual(len(presses), 8)


if __name__ == "__main__":
    unittest.main()