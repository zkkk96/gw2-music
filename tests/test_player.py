"""core.player 的单元测试。

使用记录型输入后端，不产生真实按键。测试只覆盖短时间表，避免拖慢测试套件。
"""

from __future__ import annotations

import sys
import threading
import time
import unittest
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from core.instrument import load_profiles  # noqa: E402
from core.keybinds import KeyBindings  # noqa: E402
from core.keys import KeyChord  # noqa: E402
from core.playback import PlaybackPlan, ScheduledNote  # noqa: E402
from core.player import Player, PlayerConfig, PlayerError  # noqa: E402
from input.backend import InputBackend  # noqa: E402
from input.sendinput import InputError  # noqa: E402


class RecordingBackend:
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


class FailingBackend(RecordingBackend):
    """按下时抛出异常的后端。"""

    def press(self, chord: KeyChord) -> None:
        """记录后抛出异常。"""
        super().press(chord)
        raise InputError("模拟发送失败")


def make_plan(notes: list[ScheduledNote]) -> PlaybackPlan:
    """构造测试时间表。

    Args:
        notes: 时间表音符。

    Returns:
        PlaybackPlan。
    """
    return PlaybackPlan(
        notes=tuple(notes),
        duration=max((note.time for note in notes), default=0.0) + 0.1,
        max_delay_ms=0.0,
        total_delay_ms=0.0,
        warnings=(),
    )


def scheduled(
    time_seconds: float,
    octave: int,
    functions: tuple[str, ...],
    hold_ms: int = 5,
) -> ScheduledNote:
    """构造测试音符。

    Args:
        time_seconds: 时间。
        octave: 八度。
        functions: 功能 ID。
        hold_ms: 按住时长。

    Returns:
        ScheduledNote。
    """
    return ScheduledNote(
        time=time_seconds,
        octave=octave,
        functions=functions,
        hold_ms=hold_ms,
        delay_ms=0.0,
    )


class PlayerTests(unittest.TestCase):
    """播放器测试。"""

    def setUp(self) -> None:
        """准备乐器、键位和播放器。"""
        self.profile = load_profiles()["c_major"]
        self.keybinds = KeyBindings.defaults()
        self.backend = RecordingBackend()
        self.config = PlayerConfig(
            countdown_seconds=0,
            startup_delay_ms=0,
            switch_hold_ms=5,
            switch_gap_ms=5,
            reset_octave=False,
            allow_any_window=True,
            verbose=False,
        )

    def make_player(
        self,
        backend: RecordingBackend | None = None,
        progress_callback=None,
    ) -> Player:
        """创建播放器。

        Args:
            backend: 可选的假后端。
            progress_callback: 可选的进度回调。

        Returns:
            Player。
        """
        return Player(
            backend or self.backend,
            self.keybinds,
            self.profile,
            self.config,
            progress_callback=progress_callback,
        )

    def test_recording_backend_matches_protocol(self) -> None:
        """假后端应满足输入后端协议。"""
        self.assertIsInstance(self.backend, InputBackend)

    def test_empty_plan(self) -> None:
        """空时间表应正常结束。"""
        player = self.make_player()
        report = player.play(make_plan([]))
        self.assertEqual(report.played, 0)
        self.assertIn(("release_all", ""), self.backend.calls)

    def test_single_note(self) -> None:
        """单音应按下并释放对应按键。"""
        player = self.make_player()
        report = player.play(
            make_plan([scheduled(0.0, 1, ("note_1",))])
        )
        self.assertEqual(report.played, 1)
        self.assertIn(("press", "1"), self.backend.calls)
        self.assertIn(("release", "1"), self.backend.calls)
        self.assertEqual(report.errors, [])
        self.assertGreater(report.elapsed, 0)

    def test_progress_callback(self) -> None:
        """每个音符后应回调进度。"""
        progress: list[tuple[float, float, int]] = []
        player = self.make_player(
            progress_callback=lambda current, total, played: progress.append(
                (current, total, played)
            )
        )
        plan = make_plan(
            [
                scheduled(0.0, 1, ("note_1",)),
                scheduled(0.05, 1, ("note_2",)),
            ]
        )
        report = player.play(plan)

        self.assertEqual(report.played, 2)
        self.assertTrue(progress)
        self.assertEqual(progress[0][0], 0.0)
        self.assertEqual(progress[0][2], 0)
        self.assertEqual(progress[-1][2], 2)
        self.assertAlmostEqual(progress[-1][1], plan.duration)

    def test_octave_switch_before_note(self) -> None:
        """跨八度时应先发送升八度按键。"""
        player = self.make_player()
        report = player.play(
            make_plan(
                [
                    scheduled(0.0, 1, ("note_1",)),
                    scheduled(0.03, 2, ("note_3",)),
                ]
            )
        )
        self.assertEqual(report.played, 2)
        tap_index = self.backend.calls.index(("tap", "0"))
        press_index = self.backend.calls.index(("press", "3"))
        self.assertLess(tap_index, press_index)

    def test_octave_reset(self) -> None:
        """启用重置时应按八度数发送降八度。"""
        config = PlayerConfig(
            countdown_seconds=0,
            startup_delay_ms=0,
            switch_hold_ms=5,
            switch_gap_ms=5,
            reset_octave=True,
            allow_any_window=True,
            verbose=False,
        )
        player = Player(self.backend, self.keybinds, self.profile, config)
        report = player.play(make_plan([scheduled(0.0, 0, ("note_1",))]))
        self.assertEqual(report.played, 1)
        down_taps = [call for call in self.backend.calls if call == ("tap", "9")]
        self.assertEqual(len(down_taps), self.profile.octave_count)

    def test_flute_octave_toggle_and_stop_key(self) -> None:
        """长笛应使用单键切换八度，并在结束时发送停止键。"""
        profile = load_profiles()["e_major_flute"]
        config = PlayerConfig(
            countdown_seconds=0,
            startup_delay_ms=0,
            switch_hold_ms=5,
            switch_gap_ms=5,
            reset_octave=True,
            allow_any_window=True,
            verbose=False,
        )
        player = Player(self.backend, self.keybinds, profile, config)
        plan = make_plan(
            [
                scheduled(0.0, 0, ("note_1",)),
                scheduled(0.03, 1, ("note_1",)),
            ]
        )
        report = player.play(plan)

        self.assertEqual(report.played, 2)
        toggle_index = self.backend.calls.index(("tap", "9"))
        second_press = self.backend.calls.index(("press", "1"), toggle_index)
        self.assertLess(toggle_index, second_press)
        self.assertEqual(self.backend.calls[-1], ("tap", "0"))
        self.assertEqual(report.errors, [])

    def test_piano_resets_with_configured_taps(self) -> None:
        """分层乐器应按 reset_taps 发送重置按键。"""
        profile = load_profiles()["gw2_piano"]
        config = PlayerConfig(
            countdown_seconds=0,
            startup_delay_ms=0,
            switch_hold_ms=5,
            switch_gap_ms=5,
            reset_octave=True,
            allow_any_window=True,
            verbose=False,
        )
        backend = RecordingBackend()
        player = Player(backend, self.keybinds, profile, config)
        report = player.play(make_plan([scheduled(0.0, 0, ("note_1",))]))
        self.assertEqual(report.played, 1)
        down_taps = [call for call in backend.calls if call == ("tap", "9")]
        self.assertEqual(len(down_taps), 4)

    def test_stop_during_countdown(self) -> None:
        """倒计时期间急停应尽快结束。"""
        config = PlayerConfig(
            countdown_seconds=1,
            startup_delay_ms=0,
            switch_hold_ms=5,
            switch_gap_ms=5,
            reset_octave=False,
            allow_any_window=True,
            verbose=False,
        )
        player = Player(self.backend, self.keybinds, self.profile, config)
        result: list[object] = []

        def run() -> None:
            result.append(player.play(make_plan([scheduled(0.0, 1, ("note_1",))])))

        thread = threading.Thread(target=run)
        thread.start()
        time.sleep(0.1)
        player.request_stop()
        thread.join(timeout=2)
        self.assertFalse(thread.is_alive())
        self.assertTrue(result)
        self.assertTrue(result[0].stopped)
        self.assertEqual(result[0].played, 0)

    def test_backend_error_is_reported(self) -> None:
        """按键失败应记录错误并释放按键。"""
        backend = FailingBackend()
        player = self.make_player(backend)
        report = player.play(
            make_plan([scheduled(0.0, 1, ("note_1",))])
        )
        self.assertTrue(report.errors)
        self.assertIn(("release_all", ""), backend.calls)

    def test_invalid_player_config(self) -> None:
        """非法播放参数应被拒绝。"""
        with self.assertRaises(PlayerError):
            PlayerConfig(countdown_seconds=-1)
        with self.assertRaises(PlayerError):
            PlayerConfig(switch_hold_ms=0)


if __name__ == "__main__":
    unittest.main()