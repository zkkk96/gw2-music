"""ui.main_window 的界面测试（offscreen，不启动真实播放）。"""

from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

try:
    import mido
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication

    from core.hotkey_config import HotkeyConfig
    from core.instrument import load_profiles
    from core.keys import parse_chord
    from ui.main_window import MainWindow

    _IMPORT_ERROR: Exception | None = None
except ImportError as exc:
    _IMPORT_ERROR = exc


class FakeBackend:
    """记录按键调用的输入后端。"""

    def __init__(self) -> None:
        """初始化记录。"""
        self.calls: list[tuple[str, str]] = []
        self.closed = False

    def press(self, chord: object) -> None:
        """记录按下。"""
        self.calls.append(("press", str(getattr(chord, "display", chord))))

    def release(self, chord: object) -> None:
        """记录释放。"""
        self.calls.append(("release", str(getattr(chord, "display", chord))))

    def release_all(self) -> None:
        """记录全量释放。"""
        self.calls.append(("release_all", ""))

    def tap(self, chord: object, hold_ms: int) -> None:
        """记录点按。"""
        self.calls.append(("tap", str(getattr(chord, "display", chord))))

    def close(self) -> None:
        """记录关闭。"""
        self.closed = True


class FakePreview:
    """记录本地试听调用的假播放器。"""

    def __init__(self) -> None:
        """初始化状态。"""
        self.score = None
        self.playing = False
        self.stopped = False
        self.closed = False

    def play_score(self, score: object) -> None:
        """记录试听。"""
        self.score = score
        self.playing = True
        self.stopped = False

    def is_playing(self) -> bool:
        """返回是否在播放。"""
        return self.playing

    def stop(self) -> None:
        """记录停止。"""
        self.playing = False
        self.stopped = True

    def close(self) -> None:
        """记录关闭。"""
        self.playing = False
        self.closed = True
        self.stopped = True


def _write_midi(path: Path) -> None:
    """写入测试 MIDI。

    Args:
        path: 输出路径。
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
    for pitch in (60, 64, 67):
        melody.append(
            mido.Message("note_on", note=pitch, velocity=100, channel=0, time=0)
        )
        melody.append(
            mido.Message("note_off", note=pitch, velocity=0, channel=0, time=480)
        )
    midi.tracks.append(melody)

    bass = mido.MidiTrack()
    bass.append(mido.MetaMessage("track_name", name="Bass", time=0))
    bass.append(
        mido.Message("note_on", note=48, velocity=90, channel=1, time=0)
    )
    bass.append(
        mido.Message("note_off", note=48, velocity=0, channel=1, time=1440)
    )
    midi.tracks.append(bass)
    midi.save(path)


@unittest.skipIf(_IMPORT_ERROR is not None, f"依赖未安装: {_IMPORT_ERROR}")
class MainWindowTests(unittest.TestCase):
    """主窗口测试。"""

    @classmethod
    def setUpClass(cls) -> None:
        """创建 QApplication。"""
        cls.app = QApplication.instance() or QApplication([])
        cls.profiles = load_profiles()

    def setUp(self) -> None:
        """创建临时配置和窗口。"""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.settings_path = self.root / "settings.ini"
        self.keybinds_path = self.root / "keybinds.json"
        self.midi_path = self.root / "song.mid"
        _write_midi(self.midi_path)
        self.settings = QSettings(
            str(self.settings_path), QSettings.Format.IniFormat
        )
        self.backend = FakeBackend()
        self.preview = FakePreview()
        self.window = MainWindow(
            self.profiles,
            keybinds_path=self.keybinds_path,
            settings=self.settings,
            backend_factory=lambda: self.backend,
            enable_global_hotkeys=False,
            preview_factory=lambda: self.preview,
        )

    def tearDown(self) -> None:
        """关闭窗口并清理临时目录。"""
        if self.window._session_active and self.window._worker is not None:
            self.window._worker.request_stop()
            if self.window._thread is not None:
                self.window._thread.quit()
                self.window._thread.wait(3000)
            self.app.processEvents()
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()
        self.temp_dir.cleanup()

    def test_initial_state(self) -> None:
        """初始状态应显示全部乐器且播放不可用。"""
        self.assertEqual(
            self.window._instrument_combo.count(), len(self.profiles)
        )
        self.assertEqual(self.window._playlist.count(), 0)
        self.assertFalse(self.window._play_button.isEnabled())
        self.assertTrue(self.window._keybind_status_label.text())

    def test_add_song_populates_tracks(self) -> None:
        """添加曲谱后应解析并填充轨道。"""
        self.window._add_playlist_paths([self.midi_path])
        self.app.processEvents()

        self.assertEqual(self.window._playlist.count(), 1)
        self.assertIsNotNone(self.window._parsed_info)
        self.assertEqual(self.window._track_combo.count(), 4)
        self.assertTrue(self.window._play_button.isEnabled())

    def test_build_playback_request(self) -> None:
        """播放请求应包含当前曲谱、轨道和参数。"""
        self.window._add_playlist_paths([self.midi_path])
        self.app.processEvents()
        self.window._track_combo.setCurrentIndex(2)

        request = self.window._build_playback_request()
        self.assertEqual(request.midi_path, self.midi_path)
        self.assertEqual(request.pipeline_settings.track, 1)
        self.assertEqual(request.profile.instrument_id, "c_major")
        # 主窗口自己管理全局热键，worker 不再重复注册。
        self.assertFalse(request.enable_hotkeys)
        self.assertEqual(request.player_config.countdown_seconds, 5.0)

    def test_instrument_change_is_saved(self) -> None:
        """切换乐器应更新当前配置并写入设置。"""
        index = self.window._instrument_combo.findData("e_major_flute")
        self.window._instrument_combo.setCurrentIndex(index)
        self.app.processEvents()

        self.assertEqual(self.window._current_profile().instrument_id, "e_major_flute")
        self.assertEqual(self.settings.value("instrument/id"), "e_major_flute")

    def test_settings_roundtrip(self) -> None:
        """关闭后重新打开应恢复乐器、参数和曲谱列表。"""
        self.window._tempo_spin.setValue(1.25)
        index = self.window._instrument_combo.findData("e_major_flute")
        self.window._instrument_combo.setCurrentIndex(index)
        self.window._add_playlist_paths([self.midi_path])
        self.window._save_settings()
        self.window.close()

        settings = QSettings(
            str(self.settings_path), QSettings.Format.IniFormat
        )
        second = MainWindow(
            self.profiles,
            keybinds_path=self.keybinds_path,
            settings=settings,
            backend_factory=lambda: FakeBackend(),
            enable_global_hotkeys=False,
            preview_factory=lambda: FakePreview(),
        )
        try:
            self.assertAlmostEqual(second._tempo_spin.value(), 1.25)
            self.assertEqual(
                second._instrument_combo.currentData(), "e_major_flute"
            )
            self.assertEqual(second._playlist.count(), 1)
        finally:
            second.close()
            second.deleteLater()
            self.app.processEvents()

    def test_abc_song_can_be_loaded(self) -> None:
        """ABC 曲谱应能添加到列表并加载。"""
        abc_path = self.root / "tune.abc"
        abc_path.write_text(
            "X:1\nT:ABC Song\nL:1/4\nQ:1/4=120\nK:C\nC D E F|\n",
            encoding="utf-8",
        )
        self.window._add_playlist_paths([abc_path])
        self.app.processEvents()

        self.assertIsNotNone(self.window._parsed_info)
        self.assertEqual(len(self.window._parsed_info.notes), 4)
        self.assertEqual(self.window._track_combo.count(), 2)
        self.assertTrue(self.window._play_button.isEnabled())
        self.assertIn("ABC Song", self.window._log_panel.view.toPlainText())

    def test_flute_request_uses_start_octave(self) -> None:
        """长笛没有独立降八度键，映射应从乐器默认八度开始。"""
        index = self.window._instrument_combo.findData("e_major_flute")
        self.window._instrument_combo.setCurrentIndex(index)
        self.window._add_playlist_paths([self.midi_path])
        self.app.processEvents()

        request = self.window._build_playback_request()
        self.assertEqual(request.profile.octave_mode, "toggle")
        self.assertEqual(
            request.pipeline_settings.initial_octave,
            request.profile.start_octave,
        )

    def test_local_preview(self) -> None:
        """本地试听应把当前曲谱交给试听播放器，不发送按键。"""
        self.window._add_playlist_paths([self.midi_path])
        self.app.processEvents()

        self.window._on_preview_clicked()
        self.assertTrue(self.window._preview_active)
        self.assertIsNotNone(self.preview.score)
        self.assertGreater(len(self.preview.score.notes), 0)
        self.assertFalse(any(call[0] == "press" for call in self.backend.calls))

        self.window._on_preview_stop_clicked()
        self.assertFalse(self.window._preview_active)
        self.assertTrue(self.preview.stopped)

    def test_playback_session(self) -> None:
        """通过 QThread 完整执行一次短播放。"""
        self.window._add_playlist_paths([self.midi_path])
        self.app.processEvents()
        self.window._countdown_spin.setValue(0)
        self.window._allow_any_check.setChecked(True)
        self.window._octave_reset_check.setChecked(False)
        self.window._hotkeys_check.setChecked(False)
        self.window._min_interval_spin.setValue(20)
        self.window._hold_spin.setValue(5)
        self.window._tempo_spin.setValue(4.0)

        self.window._start_playback()
        self.assertTrue(self.window._session_active)

        deadline = time.monotonic() + 10
        while self.window._session_active and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.01)

        if self.window._session_active and self.window._worker is not None:
            self.window._worker.request_stop()
            if self.window._thread is not None:
                self.window._thread.quit()
                self.window._thread.wait(3000)
        self.app.processEvents()

        self.assertFalse(self.window._session_active)
        self.assertTrue(any(call[0] == "press" for call in self.backend.calls))
        self.assertIn("结束", self.window._log_panel.view.toPlainText())

    def test_hotkey_settings_roundtrip(self) -> None:
        """自定义快捷键应保存并恢复。"""
        self.window._hotkey_manager.set_config(
            HotkeyConfig(
                play=parse_chord("Ctrl+F7"),
                pause=parse_chord("Shift+F8"),
                stop=parse_chord("Alt+F10"),
            )
        )
        self.window._save_settings()
        self.window.close()

        settings = QSettings(
            str(self.settings_path), QSettings.Format.IniFormat
        )
        second = MainWindow(
            self.profiles,
            keybinds_path=self.keybinds_path,
            settings=settings,
            backend_factory=lambda: FakeBackend(),
            enable_global_hotkeys=False,
            preview_factory=lambda: FakePreview(),
        )
        try:
            config = second._hotkey_manager.config
            self.assertEqual(config.play, parse_chord("Ctrl+F7"))
            self.assertEqual(config.pause, parse_chord("Shift+F8"))
            self.assertEqual(config.stop, parse_chord("Alt+F10"))
        finally:
            second.close()
            second.deleteLater()
            self.app.processEvents()

    def test_broken_midi_is_reported(self) -> None:
        """损坏 MIDI 应显示解析失败且不启用播放。"""
        broken = self.root / "broken.mid"
        broken.write_text("not midi", encoding="utf-8")
        self.window._add_playlist_paths([broken])
        self.app.processEvents()

        self.assertIsNone(self.window._parsed_info)
        self.assertFalse(self.window._play_button.isEnabled())
        self.assertIn("解析失败", self.window._song_info_label.text())


if __name__ == "__main__":
    unittest.main()