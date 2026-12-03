"""演奏状态机与调度执行。

播放器负责:
    - 倒计时和前台窗口检查。
    - 八度重置/切换。
    - 按时间表按下和释放功能键。
    - 暂停、继续、急停和异常释放。

它不解析 MIDI，也不做音高映射；这些由 core.midi_parser、core.arranger、
core.mapper 和 core.playback 完成。
"""

from __future__ import annotations

import math
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from core.instrument import InstrumentProfile
from core.key_log import KeyLogError, KeyLogWriter
from core.keybinds import FUNCTIONS, KeyBindings
from core.playback import PlaybackPlan, ScheduledNote
from input.backend import InputBackend
from win.window import WindowFocusError, ensure_gw2_foreground


ProgressCallback = Callable[[float, float, int], None]
"""进度回调: ``(当前时间, 总时长, 已演奏音符数)``。"""

LogCallback = Callable[[str], None]
"""日志回调。"""


class PlayerError(RuntimeError):
    """播放器状态或参数错误。"""


@dataclass(frozen=True)
class PlayerConfig:
    """播放器参数。"""

    countdown_seconds: float = 5.0
    startup_delay_ms: int = 300
    switch_hold_ms: int = 30
    switch_gap_ms: int = 40
    reset_octave: bool = True
    allow_any_window: bool = False
    verbose: bool = True

    def __post_init__(self) -> None:
        """校验参数。

        Raises:
            PlayerError: 参数为负数或时长不合理。
        """
        if self.countdown_seconds < 0:
            raise PlayerError("countdown_seconds 不能为负数")
        if self.startup_delay_ms < 0:
            raise PlayerError("startup_delay_ms 不能为负数")
        if self.switch_hold_ms <= 0:
            raise PlayerError("switch_hold_ms 必须大于 0")
        if self.switch_gap_ms < 0:
            raise PlayerError("switch_gap_ms 不能为负数")


@dataclass
class PlaybackReport:
    """播放结果。"""

    played: int = 0
    stopped: bool = False
    paused_count: int = 0
    max_late_ms: float = 0.0
    elapsed: float = 0.0
    errors: list[str] = field(default_factory=list)


class Player:
    """按时间表演奏的播放器。"""

    def __init__(
        self,
        backend: InputBackend,
        keybinds: KeyBindings,
        profile: InstrumentProfile,
        config: PlayerConfig | None = None,
        progress_callback: ProgressCallback | None = None,
        log_callback: LogCallback | None = None,
        key_log: KeyLogWriter | None = None,
    ) -> None:
        """初始化播放器。

        Args:
            backend: 键盘输入后端。
            keybinds: 用户键位配置。
            profile: 乐器配置。
            config: 播放参数。
            progress_callback: 每个音符后的进度回调。
            log_callback: 日志回调；提供时替代控制台输出。
            key_log: 按键级日志写入器；为 None 时不记录。

        Raises:
            PlayerError: 键位配置缺少功能。
        """
        self._backend = backend
        self._keybinds = keybinds
        self._profile = profile
        self._config = config or PlayerConfig()
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._state_lock = threading.Lock()
        self._paused_total = 0.0
        self._pause_started_at: float | None = None
        self._pause_count = 0
        self._current_octave = profile.start_octave
        self._playing = False
        self._report = PlaybackReport()
        self._progress_callback = progress_callback
        self._log_callback = log_callback
        self._key_log = key_log
        self._plan_duration = 0.0

        try:
            self._chords = {
                function.function_id: keybinds.get(function.function_id)
                for function in FUNCTIONS
            }
        except Exception as exc:  # noqa: BLE001 - 转换为播放器错误
            raise PlayerError(f"键位配置不完整: {exc}") from exc

    @property
    def is_playing(self) -> bool:
        """返回是否正在播放。"""
        return self._playing

    @property
    def is_paused(self) -> bool:
        """返回是否处于暂停状态。"""
        return self._pause_event.is_set()

    def request_pause_toggle(self) -> None:
        """切换暂停/继续状态，供热键线程调用。"""
        with self._state_lock:
            if not self._playing or self._stop_event.is_set():
                return
            if self._pause_event.is_set():
                self._pause_event.clear()
            else:
                self._pause_event.set()

    def request_stop(self) -> None:
        """请求停止演奏，供热键线程调用。"""
        with self._state_lock:
            self._stop_event.set()

    def play(self, plan: PlaybackPlan) -> PlaybackReport:
        """执行演奏时间表。

        Args:
            plan: 演奏时间表。

        Returns:
            播放结果。

        Raises:
            PlayerError: 播放器已在运行。
        """
        with self._state_lock:
            if self._playing:
                raise PlayerError("播放器已在运行")
            self._playing = True

        self._reset_state()
        started_at = time.perf_counter()
        timeline_start = 0.0

        try:
            if not plan.notes:
                return self._report

            self._log(
                f"准备播放 {len(plan.notes)} 个音符，预计 {plan.duration:.1f} 秒"
            )
            if not self._run_countdown():
                self._report.stopped = True
                return self._report

            if not self._config.allow_any_window:
                try:
                    info = ensure_gw2_foreground()
                    self._log(f"目标窗口: {info.describe()}")
                except WindowFocusError as exc:
                    self._report.errors.append(str(exc))
                    self._log(f"错误: {exc}")
                    return self._report

            if not self._prepare_octave():
                self._report.stopped = True
                return self._report

            if not self._sleep_with_stop(self._config.startup_delay_ms / 1000.0):
                self._report.stopped = True
                return self._report

            timeline_start = time.perf_counter()
            self._plan_duration = plan.duration
            self._trace(
                "PLAY_START",
                f"notes={len(plan.notes)} duration={plan.duration:.3f}s "
                f"instrument={self._profile.instrument_id} "
                f"octave_mode={self._profile.octave_mode} "
                f"start_octave={self._profile.start_octave}",
            )
            self._emit_progress(0.0, plan.duration, 0)
            for note in plan.notes:
                if not self._play_note(note, timeline_start):
                    break
        except Exception as exc:  # noqa: BLE001 - 记录后统一收尾
            self._report.errors.append(str(exc))
            self._log(f"错误: {exc}")
        finally:
            try:
                self._backend.release_all()
            except Exception as exc:  # noqa: BLE001
                self._report.errors.append(f"释放按键失败: {exc}")
            if self._report.played > 0:
                self._send_stop_key()
            self._report.stopped = self._stop_event.is_set()
            self._report.paused_count = self._pause_count
            self._report.elapsed = time.perf_counter() - started_at
            self._trace(
                "PLAY_END",
                f"played={self._report.played} stopped={self._report.stopped} "
                f"max_late={self._report.max_late_ms:.1f}ms "
                f"errors={len(self._report.errors)}",
            )
            with self._state_lock:
                self._playing = False
            self._log(
                f"演奏结束：{self._report.played} 个音符，"
                f"用时 {self._report.elapsed:.1f} 秒"
            )

        return self._report

    def _reset_state(self) -> None:
        """重置播放状态。"""
        with self._state_lock:
            self._stop_event.clear()
            self._pause_event.clear()
        self._paused_total = 0.0
        self._pause_started_at = None
        self._pause_count = 0
        self._current_octave = self._profile.start_octave
        self._report = PlaybackReport()

    def _run_countdown(self) -> bool:
        """执行倒计时。

        Returns:
            未被停止时返回 True。
        """
        seconds = int(math.ceil(self._config.countdown_seconds))
        for remaining in range(seconds, 0, -1):
            if self._stop_event.is_set():
                return False
            self._log(f"{remaining} 秒后开始...")
            if not self._sleep_with_stop(1.0):
                return False
        return True

    def _prepare_octave(self) -> bool:
        """重置或假设起始八度。

        Returns:
            未被停止时返回 True。
        """
        if self._profile.octave_mode == "toggle":
            self._current_octave = self._profile.start_octave
            self._trace(
                "PREPARE_OCTAVE",
                f"assume={self._current_octave} reason=toggle_no_reset",
            )
            self._log(
                "长笛使用单键切换八度，跳过八度重置；"
                f"假设当前为八度 {self._current_octave}。"
                "播放前请重新装备长笛，确保八度状态正确。"
            )
            return True

        if self._config.reset_octave:
            down_chord = self._chords["octave_down"]
            reset_taps = (
                self._profile.reset_taps
                if self._profile.reset_taps is not None
                else self._profile.octave_count
            )
            for _index in range(max(1, reset_taps)):
                if self._stop_event.is_set():
                    return False
                self._backend.tap(down_chord, self._config.switch_hold_ms)
                if not self._sleep_with_stop(self._config.switch_gap_ms / 1000.0):
                    return False
            self._current_octave = 0
            self._trace("PREPARE_OCTAVE", "reset_to=0")
            self._log("八度重置到 0")
        else:
            self._current_octave = self._profile.start_octave
            self._trace(
                "PREPARE_OCTAVE",
                f"assume={self._current_octave} reason=no_reset",
            )
            self._log(
                f"假设乐器处于八度 {self._current_octave}；"
                "如果手动切换过八度，请重新装备乐器或启用八度重置"
            )
        return True

    def _play_note(self, note: ScheduledNote, timeline_start: float) -> bool:
        """等待并演奏一个音符组。

        八度切换在等待计划时间之前完成：切换本身要按住按键再留出间隔，
        约需 70ms，若放在计划时间之后执行会让音符整体迟到。进入本方法时
        上一个音符已经释放，提前切换不会打断它，也能给游戏留出足够的
        响应时间。

        Args:
            note: 时间表音符。
            timeline_start: 时间表基准时间。

        Returns:
            未被停止时返回 True。
        """
        base_deadline = timeline_start + note.time

        # 先确认前台窗口并完成八度切换，再等待音符计划时间。
        if not self._ensure_focus_or_pause():
            return False
        if not self._set_octave(note.octave):
            return False

        if not self._wait_for_deadline(base_deadline):
            return False

        # 等待期间窗口可能失焦，发送前再确认一次。
        if not self._ensure_focus_or_pause():
            return False

        self._trace(
            "NOTE",
            f"plan={note.time:.3f}s octave={note.octave} "
            f"keys={','.join(note.functions)} "
            f"pitch={','.join(map(str, self._pitches_for(note)))}",
        )

        desired = base_deadline + self._paused_total
        late_ms = max(0.0, (time.perf_counter() - desired) * 1000.0)
        self._report.max_late_ms = max(self._report.max_late_ms, late_ms)

        chords = [self._chords[function_id] for function_id in note.functions]
        pressed = []
        try:
            for chord in chords:
                self._backend.press(chord)
                pressed.append(chord)
            time.sleep(note.hold_ms / 1000.0)
        finally:
            for chord in reversed(pressed):
                self._backend.release(chord)

        self._report.played += 1
        self._emit_progress(
            note.time + note.hold_ms / 1000.0,
            self._plan_duration,
            self._report.played,
        )
        return True

    def _wait_for_deadline(self, base_deadline: float) -> bool:
        """等待到目标时间，处理暂停和停止。

        Args:
            base_deadline: 不含暂停时长的目标时间。

        Returns:
            未被停止时返回 True。
        """
        while True:
            if self._stop_event.is_set():
                return False
            if self._pause_event.is_set():
                if not self._handle_pause():
                    return False
                continue

            remaining = base_deadline + self._paused_total - time.perf_counter()
            if remaining <= 0:
                return True
            if remaining > 0.002:
                time.sleep(min(0.01, remaining - 0.002))
            else:
                # 最后约 2 毫秒让出时间片，降低 sleep 粒度造成的抖动。
                time.sleep(0)

    def _ensure_focus_or_pause(self) -> bool:
        """检查前台窗口；失焦时暂停等待。

        Returns:
            未停止时返回 True。
        """
        if self._config.allow_any_window:
            return True
        try:
            ensure_gw2_foreground()
            return True
        except WindowFocusError as exc:
            self._log(f"{exc}。已暂停，切回游戏后按暂停热键继续。")
            self._pause_event.set()
            return self._handle_pause()

    def _set_octave(self, target: int) -> bool:
        """切换当前八度。

        Args:
            target: 目标八度。

        Returns:
            未被停止时返回 True。
        """
        target = max(0, min(target, self._profile.octave_count - 1))
        if target == self._current_octave:
            return True

        if self._profile.octave_mode == "toggle":
            return self._set_octave_toggle(target)

        function_id = "octave_up" if target > self._current_octave else "octave_down"
        chord = self._chords[function_id]
        step = 1 if target > self._current_octave else -1

        while self._current_octave != target:
            if self._stop_event.is_set():
                return False
            if self._pause_event.is_set() and not self._handle_pause():
                return False
            previous_octave = self._current_octave
            self._backend.tap(chord, self._config.switch_hold_ms)
            self._current_octave += step
            self._trace(
                "OCTAVE",
                f"{previous_octave}->{self._current_octave} "
                f"via={function_id} target={target}",
            )
            if not self._sleep_with_stop(self._config.switch_gap_ms / 1000.0):
                return False
        return True

    def _set_octave_toggle(self, target: int) -> bool:
        """使用单键切换八度（长笛模式）。

        Args:
            target: 目标八度。

        Returns:
            未被停止时返回 True。
        """
        chord = self._chords["octave_toggle"]
        steps = abs(target - self._current_octave)
        for _index in range(steps):
            if self._stop_event.is_set():
                return False
            if self._pause_event.is_set() and not self._handle_pause():
                return False
            previous_octave = self._current_octave
            self._backend.tap(chord, self._config.switch_hold_ms)
            # 当前只支持两个八度的长笛，单次按键翻转八度。
            self._current_octave = 1 - self._current_octave
            self._trace(
                "OCTAVE",
                f"{previous_octave}->{self._current_octave} "
                f"via=octave_toggle target={target}",
            )
            if not self._sleep_with_stop(self._config.switch_gap_ms / 1000.0):
                return False
        if self._current_octave != target:
            self._log(f"[警告] 单键八度切换未达到目标八度 {target}")
            self._trace(
                "OCTAVE_WARN",
                f"actual={self._current_octave} target={target}",
            )
            self._current_octave = target
        return True

    def _send_stop_key(self) -> None:
        """发送长笛的停止演奏键。"""
        if not self._profile.has_stop_key:
            return
        chord = self._chords.get("stop_playing")
        if chord is None:
            return
        self._trace("STOP_KEY", "stop_playing")
        try:
            self._backend.tap(chord, self._config.switch_hold_ms)
        except Exception as exc:  # noqa: BLE001 - 收尾阶段不能中断
            self._report.errors.append(f"发送停止演奏键失败: {exc}")

    def _handle_pause(self) -> bool:
        """处理暂停，直到继续或停止。

        Returns:
            继续播放返回 True，停止返回 False。
        """
        if self._pause_started_at is None:
            self._pause_started_at = time.perf_counter()
            self._pause_count += 1
            self._trace("PAUSE", f"count={self._pause_count}")
            self._backend.release_all()
            self._send_stop_key()
            self._log("已暂停。按暂停热键继续，按急停热键停止。")

        while self._pause_event.is_set():
            if self._stop_event.is_set():
                self._finish_pause()
                return False
            time.sleep(0.02)

        self._finish_pause()
        return not self._stop_event.is_set()

    def _finish_pause(self) -> None:
        """结束暂停并累计暂停时长。"""
        if self._pause_started_at is None:
            return
        paused_for = time.perf_counter() - self._pause_started_at
        self._paused_total += paused_for
        self._pause_started_at = None
        self._trace("RESUME", f"paused_for={paused_for:.3f}s")
        self._log("继续播放")

    def _sleep_with_stop(self, seconds: float) -> bool:
        """可被停止/暂停中断的等待。

        Args:
            seconds: 等待时长。

        Returns:
            未被停止时返回 True。
        """
        deadline = time.perf_counter() + max(0.0, seconds)
        while True:
            if self._stop_event.is_set():
                return False
            if self._pause_event.is_set():
                if not self._handle_pause():
                    return False
            remaining = deadline - time.perf_counter()
            if remaining <= 0:
                return True
            time.sleep(min(0.01, remaining))

    def _trace(self, category: str, detail: str = "") -> None:
        """写入按键日志。

        日志写入失败时停用日志并警告，绝不能中断演奏。

        Args:
            category: 事件类型。
            detail: 事件详情。
        """
        if self._key_log is None:
            return
        try:
            self._key_log.log(category, detail)
        except KeyLogError as exc:
            self._key_log = None
            self._log(f"[警告] 按键日志写入失败，已停用: {exc}")

    def _pitches_for(self, note: ScheduledNote) -> list[int]:
        """根据功能键反推时间表音符对应的 MIDI 音高。

        时间表只保存功能键和八度，日志带上音高便于和原曲逐音对照。

        Args:
            note: 时间表音符。

        Returns:
            音高列表；无法识别的功能键会被跳过。
        """
        pitches: list[int] = []
        for function_id in note.functions:
            try:
                if function_id.startswith("note_"):
                    degree = int(function_id.split("_", 1)[1]) - 1
                    offset = self._profile.scale_offsets[degree]
                elif function_id.startswith("accidental_"):
                    index = int(function_id.split("_", 1)[1]) - 1
                    offset = self._profile.accidental_offsets[index]
                else:
                    continue
            except (IndexError, ValueError):
                continue
            pitches.append(
                self._profile.root_midi_note + note.octave * 12 + offset
            )
        return pitches

    def _emit_progress(self, current: float, total: float, played: int) -> None:
        """安全地调用进度回调。

        Args:
            current: 当前时间。
            total: 总时长。
            played: 已演奏音符数。
        """
        if self._progress_callback is None:
            return
        try:
            self._progress_callback(
                max(0.0, min(current, total)),
                max(total, 0.0),
                played,
            )
        except Exception as exc:  # noqa: BLE001 - 进度回调不能中断演奏
            print(f"[警告] 进度回调失败: {exc}", flush=True)

    def _log(self, message: str) -> None:
        """输出播放器日志。

        Args:
            message: 日志内容。
        """
        if self._log_callback is not None:
            self._log_callback(message)
        elif self._config.verbose:
            print(message, flush=True)