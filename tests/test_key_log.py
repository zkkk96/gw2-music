"""core.key_log 的单元测试。

覆盖日志写入、后端包装转发和播放器语义事件记录。
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from core.instrument import load_profiles  # noqa: E402
from core.key_log import (  # noqa: E402
    KeyLogWriter,
    LoggingBackend,
    describe_chord,
)
from core.keybinds import KeyBindings  # noqa: E402
from core.keys import KeyChord  # noqa: E402
from core.playback import PlaybackPlan, ScheduledNote  # noqa: E402
from core.player import Player, PlayerConfig  # noqa: E402


class _RecordingBackend:
    """记录按键调用的假后端。"""

    def __init__(self) -> None:
        """初始化记录列表。"""
        self.calls: list[tuple[str, str]] = []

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


class KeyLogWriterTests(unittest.TestCase):
    """日志写入器测试。"""

    def setUp(self) -> None:
        """创建临时目录。"""
        self._temp = tempfile.TemporaryDirectory()
        self.path = Path(self._temp.name) / "keys.log"

    def tearDown(self) -> None:
        """清理临时目录。"""
        self._temp.cleanup()

    def test_writes_header_and_events(self) -> None:
        """日志应包含头部和按类型写入的事件。"""
        writer = KeyLogWriter(self.path, header=("乐器: 测试",))
        writer.log("PRESS", "1 [note_1]")
        writer.log("NOTE", "octave=0 keys=note_1 pitch=60")
        writer.close()

        text = self.path.read_text(encoding="utf-8")
        self.assertIn("# GW2 Music 按键日志", text)
        self.assertIn("# 乐器: 测试", text)
        self.assertIn("PRESS", text)
        self.assertIn("NOTE", text)
        self.assertIn("1 [note_1]", text)
        self.assertIn("pitch=60", text)

    def test_reopen_creates_parent_dirs(self) -> None:
        """父目录不存在时应自动创建。"""
        nested = Path(self._temp.name) / "logs" / "play.log"
        writer = KeyLogWriter(nested)
        writer.log("TEST", "")
        writer.close()
        self.assertTrue(nested.exists())


class LoggingBackendTests(unittest.TestCase):
    """后端包装测试。"""

    def setUp(self) -> None:
        """创建临时日志和后端。"""
        self._temp = tempfile.TemporaryDirectory()
        self.path = Path(self._temp.name) / "keys.log"
        self.writer = KeyLogWriter(self.path)
        self.inner = _RecordingBackend()
        self.bindings = KeyBindings.defaults()
        self.backend = LoggingBackend(
            self.inner,
            self.writer,
            describe=lambda chord: describe_chord(self.bindings, chord),
        )

    def tearDown(self) -> None:
        """清理资源。"""
        self.writer.close()
        self._temp.cleanup()

    def test_forwards_and_logs_tap(self) -> None:
        """点按应转发到底层并写入日志。"""
        self.backend.tap(KeyChord("9"), 30)
        self.assertEqual(self.inner.calls, [("tap", "9")])

        text = self.path.read_text(encoding="utf-8")
        self.assertIn("TAP", text)
        self.assertIn("9 [octave_down/octave_toggle]", text)
        self.assertIn("hold=30ms", text)

    def test_forwards_release_all(self) -> None:
        """全量释放应转发并记录。"""
        self.backend.release_all()
        self.assertEqual(self.inner.calls, [("release_all", "")])
        self.assertIn("RELEASE_ALL", self.path.read_text(encoding="utf-8"))

    def test_describe_chord_unknown(self) -> None:
        """未绑定的组合键应标记为 unknown。"""
        self.assertEqual(describe_chord(self.bindings, KeyChord("F8")), "F8 [unknown]")


class PlayerKeyLogTests(unittest.TestCase):
    """播放器语义事件日志测试。"""

    def setUp(self) -> None:
        """准备乐器、键位和参数。"""
        self._temp = tempfile.TemporaryDirectory()
        self.path = Path(self._temp.name) / "play.log"
        self.profile = load_profiles()["c_major"]
        self.keybinds = KeyBindings.defaults()
        self.backend = _RecordingBackend()
        self.config = PlayerConfig(
            countdown_seconds=0,
            startup_delay_ms=0,
            switch_hold_ms=5,
            switch_gap_ms=5,
            reset_octave=False,
            allow_any_window=True,
            verbose=False,
        )

    def tearDown(self) -> None:
        """清理临时目录。"""
        self._temp.cleanup()

    def test_note_and_octave_events(self) -> None:
        """播放应记录开始、音符、八度与结束事件。"""
        writer = KeyLogWriter(self.path)
        player = Player(
            self.backend,
            self.keybinds,
            self.profile,
            self.config,
            key_log=writer,
        )
        plan = PlaybackPlan(
            notes=(
                ScheduledNote(
                    time=0.0,
                    octave=1,
                    functions=("note_1",),
                    hold_ms=5,
                    delay_ms=0.0,
                ),
            ),
            duration=0.01,
            max_delay_ms=0.0,
            total_delay_ms=0.0,
            warnings=(),
        )
        player.play(plan)
        writer.close()

        text = self.path.read_text(encoding="utf-8")
        self.assertIn("PLAY_START", text)
        self.assertIn("NOTE", text)
        self.assertIn("octave=1", text)
        self.assertIn("keys=note_1", text)
        # C 大调根音 48，八度 1 的第 1 级音为 60。
        self.assertIn("pitch=60", text)
        self.assertIn("PLAY_END", text)

    def test_octave_switch_event(self) -> None:
        """跨八度时应记录 OCTAVE 事件和切换按键。"""
        writer = KeyLogWriter(self.path)
        player = Player(
            self.backend,
            self.keybinds,
            self.profile,
            self.config,
            key_log=writer,
        )
        plan = PlaybackPlan(
            notes=(
                ScheduledNote(
                    time=0.0,
                    octave=2,
                    functions=("note_1",),
                    hold_ms=5,
                    delay_ms=0.0,
                ),
            ),
            duration=0.01,
            max_delay_ms=0.0,
            total_delay_ms=0.0,
            warnings=(),
        )
        player.play(plan)
        writer.close()

        text = self.path.read_text(encoding="utf-8")
        self.assertIn("OCTAVE", text)
        self.assertIn("via=octave_up", text)


if __name__ == "__main__":
    unittest.main()