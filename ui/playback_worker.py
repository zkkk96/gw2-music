"""PySide6 后台播放 worker。

MIDI 解析、编曲和映射全部在工作线程中完成，避免阻塞界面。
播放器继续使用 core.player，本身已经是线程安全的暂停/停止模型。
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from core.instrument import InstrumentProfile
from core.keybinds import KeyBindings
from core.keys import KeyChordError, parse_chord
from core.pipeline import PipelineResult, PipelineSettings, load_and_build
from core.playback import PlaybackPlan, ScheduledNote
from core.player import PlaybackReport, Player, PlayerConfig
from input.backend import InputBackend
from input.sendinput import SendInputBackend
from win.hotkeys import HotkeyBinding, HotkeyListener

BackendFactory = Callable[[], InputBackend]


@dataclass(frozen=True)
class PlaybackRequest:
    """一次 MIDI 播放请求。"""

    midi_path: Path
    profile: InstrumentProfile
    keybinds: KeyBindings
    pipeline_settings: PipelineSettings
    player_config: PlayerConfig
    enable_hotkeys: bool = True
    pause_hotkey: str = "Ctrl+Alt+F8"
    stop_hotkey: str = "Ctrl+Alt+F10"


@dataclass(frozen=True)
class ScaleTestRequest:
    """音阶测试请求，用于校准最小间隔和按住时长。"""

    profile: InstrumentProfile
    keybinds: KeyBindings
    player_config: PlayerConfig
    min_interval_ms: int = 60
    hold_ms: int = 40
    enable_hotkeys: bool = True
    pause_hotkey: str = "Ctrl+Alt+F8"
    stop_hotkey: str = "Ctrl+Alt+F10"


class _PlayerWorker(QObject):
    """播放类 worker 的公共逻辑。"""

    progress = Signal(float, float, int)
    log = Signal(str)
    finished = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        profile: InstrumentProfile,
        keybinds: KeyBindings,
        player_config: PlayerConfig,
        enable_hotkeys: bool,
        pause_hotkey: str,
        stop_hotkey: str,
        backend_factory: BackendFactory,
    ) -> None:
        """初始化 worker。

        Args:
            profile: 乐器配置。
            keybinds: 键位配置。
            player_config: 播放器参数。
            enable_hotkeys: 是否注册全局热键。
            pause_hotkey: 暂停/继续热键。
            stop_hotkey: 急停热键。
            backend_factory: 输入后端工厂，测试时可注入假后端。
        """
        super().__init__()
        self._profile = profile
        self._keybinds = keybinds
        self._player_config = player_config
        self._enable_hotkeys = enable_hotkeys
        self._pause_hotkey = pause_hotkey
        self._stop_hotkey = stop_hotkey
        self._backend_factory = backend_factory
        self._player: Player | None = None
        self._lock = threading.Lock()
        self._stop_requested = False

    @property
    def is_paused(self) -> bool:
        """返回当前是否暂停。"""
        with self._lock:
            player = self._player
        return bool(player and player.is_paused)

    @property
    def is_playing(self) -> bool:
        """返回当前是否正在播放。"""
        with self._lock:
            player = self._player
        return bool(player and player.is_playing)

    def request_stop(self) -> None:
        """请求停止播放。"""
        with self._lock:
            self._stop_requested = True
            player = self._player
        if player is not None:
            player.request_stop()

    def request_pause_toggle(self) -> None:
        """切换暂停/继续。"""
        with self._lock:
            player = self._player
        if player is not None:
            player.request_pause_toggle()

    def _execute(self, plan: PlaybackPlan, label: str) -> None:
        """执行时间表并发送 Qt 信号。

        Args:
            plan: 演奏时间表。
            label: 日志中的动作名称。
        """
        if self._stop_requested:
            self.finished.emit(PlaybackReport(stopped=True))
            return

        backend: InputBackend | None = None
        listener: HotkeyListener | None = None
        try:
            backend = self._backend_factory()
            player = Player(
                backend,
                self._keybinds,
                self._profile,
                self._player_config,
                progress_callback=lambda current, total, played: self.progress.emit(
                    current, total, played
                ),
                log_callback=self.log.emit,
            )
            with self._lock:
                self._player = player
            if self._stop_requested:
                self.finished.emit(PlaybackReport(stopped=True))
                return
            listener = self._create_hotkey_listener(player)
            self.log.emit(f"开始{label}。")
            report = player.play(plan)
            self.finished.emit(report)
        except Exception as exc:  # noqa: BLE001 - 工作线程边界统一上报
            self.failed.emit(str(exc))
        finally:
            if listener is not None:
                listener.stop()
            if backend is not None:
                close = getattr(backend, "close", None)
                if close is not None:
                    try:
                        close()
                    except Exception as exc:  # noqa: BLE001
                        self.log.emit(f"关闭输入后端失败: {exc}")
            with self._lock:
                self._player = None

    def _create_hotkey_listener(self, player: Player) -> HotkeyListener | None:
        """创建并启动全局热键监听。

        Args:
            player: 当前播放器。

        Returns:
            已启动的监听器；禁用或配置无效时返回 None。
        """
        if not self._enable_hotkeys:
            self.log.emit("全局热键已禁用。")
            return None
        try:
            pause_chord = parse_chord(self._pause_hotkey)
            stop_chord = parse_chord(self._stop_hotkey)
        except KeyChordError as exc:
            self.log.emit(f"热键配置无效，已禁用热键: {exc}")
            return None
        if pause_chord == stop_chord:
            self.log.emit("暂停和急停热键相同，已禁用热键。")
            return None

        bindings = [
            HotkeyBinding(1, "暂停/继续", pause_chord, player.request_pause_toggle),
            HotkeyBinding(2, "急停", stop_chord, player.request_stop),
        ]
        listener = HotkeyListener(bindings)
        listener.start()
        self.log.emit(
            f"热键：{pause_chord.display} 暂停/继续，{stop_chord.display} 停止"
        )
        return listener


class PlaybackWorker(_PlayerWorker):
    """解析 MIDI 并播放的 worker。"""

    prepared = Signal(object)

    def __init__(
        self,
        request: PlaybackRequest,
        backend_factory: BackendFactory = SendInputBackend,
    ) -> None:
        """初始化播放 worker。

        Args:
            request: 播放请求。
            backend_factory: 输入后端工厂。
        """
        super().__init__(
            request.profile,
            request.keybinds,
            request.player_config,
            request.enable_hotkeys,
            request.pause_hotkey,
            request.stop_hotkey,
            backend_factory,
        )
        self._request = request

    def run(self) -> None:
        """在工作线程中执行解析、映射和播放。"""
        try:
            self.log.emit(f"正在解析 {self._request.midi_path}...")
            result: PipelineResult = load_and_build(
                self._request.midi_path,
                self._request.profile,
                self._request.pipeline_settings,
            )
            self.prepared.emit(result)
            if self._stop_requested:
                self.finished.emit(PlaybackReport(stopped=True))
                return
            self._execute(result.plan, "播放")
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class ScaleTestWorker(_PlayerWorker):
    """播放 8 个音阶音，用于手动校准间隔和按住时长。"""

    def __init__(
        self,
        request: ScaleTestRequest,
        backend_factory: BackendFactory = SendInputBackend,
    ) -> None:
        """初始化音阶测试 worker。

        Args:
            request: 测试请求。
            backend_factory: 输入后端工厂。
        """
        super().__init__(
            request.profile,
            request.keybinds,
            request.player_config,
            request.enable_hotkeys,
            request.pause_hotkey,
            request.stop_hotkey,
            backend_factory,
        )
        self._request = request

    def run(self) -> None:
        """在工作线程中播放音阶测试。"""
        try:
            plan = self._build_plan()
            if self._stop_requested:
                self.finished.emit(PlaybackReport(stopped=True))
                return
            self._execute(plan, "音阶测试")
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))

    def _build_plan(self) -> PlaybackPlan:
        """生成 8 个音阶音的时间表。

        Returns:
            音阶测试时间表。
        """
        interval_ms = max(self._request.min_interval_ms, self._request.hold_ms + 1)
        interval = interval_ms / 1000.0
        octave = self._profile.start_octave
        notes = tuple(
            ScheduledNote(
                time=round(index * interval, 6),
                octave=octave,
                functions=(f"note_{index + 1}",),
                hold_ms=self._request.hold_ms,
                delay_ms=0.0,
            )
            for index in range(8)
        )
        duration = (len(notes) - 1) * interval + self._request.hold_ms / 1000.0
        return PlaybackPlan(
            notes=notes,
            duration=duration,
            max_delay_ms=0.0,
            total_delay_ms=0.0,
            warnings=(),
        )