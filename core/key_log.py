"""按键级日志。

记录播放器实际发送的每个按键，以及播放器认为的八度状态变化，用于播放后
回放比对。它能回答两个问题：

    - 程序发送的按键序列是否符合映射预期（计划层是否正确）；
    - 实际发送时间与时间表相差多少（时序是否异常）。

日志为纯文本，一行一个事件：

    <相对秒>  <墙钟时间>  <类型>  <详情>

相对时间以日志创建时刻为 0。播放开始时会写入 ``PLAY_START`` 事件，
用它换算到时间表的计划时间。
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterable
from pathlib import Path

from core.keybinds import FUNCTIONS, KeyBindings
from core.keys import KeyChord
from core.paths import user_data_path
from input.backend import InputBackend


class KeyLogError(RuntimeError):
    """按键日志无法写入。"""


class KeyLogWriter:
    """线程安全的按键日志写入器。

    每次写入都立即 flush，即使播放中途被强制结束，也能保留已经发送的按键。
    """

    def __init__(self, path: Path, header: Iterable[str] = ()) -> None:
        """打开日志文件。

        Args:
            path: 日志文件路径；父目录不存在时自动创建。
            header: 写入文件开头的说明行，自动加上 ``# `` 前缀。

        Raises:
            KeyLogError: 目录或文件无法创建、写入。
        """
        self.path = Path(path)
        self._lock = threading.Lock()
        self._started = time.perf_counter()
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._file = self.path.open("w", encoding="utf-8", newline="\n")
        except OSError as exc:
            raise KeyLogError(f"无法创建按键日志 {self.path}: {exc}") from exc

        try:
            self._file.write("# GW2 Music 按键日志\n")
            self._file.write(f"# 生成时间: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
            self._file.write("# 格式: <相对秒> <墙钟时间> <类型> <详情>\n")
            for line in header:
                self._file.write(f"# {line}\n")
            self._file.write("#\n")
            self._file.flush()
        except OSError as exc:
            self.close()
            raise KeyLogError(f"无法写入按键日志 {self.path}: {exc}") from exc

    def log(self, category: str, detail: str = "") -> None:
        """追加一条事件。

        Args:
            category: 事件类型，如 ``NOTE``、``PRESS``、``OCTAVE``。
            detail: 事件详情。
        """
        with self._lock:
            elapsed = time.perf_counter() - self._started
            wall = _wall_clock()
            line = f"{elapsed:9.3f}  {wall}  {category:<12}  {detail}\n"
            try:
                self._file.write(line)
                self._file.flush()
            except OSError as exc:
                raise KeyLogError(f"写入按键日志失败: {exc}") from exc

    def close(self) -> None:
        """关闭日志文件；重复调用安全。"""
        with self._lock:
            if self._file.closed:
                return
            try:
                self._file.close()
            except OSError:
                # 关闭失败不影响播放收尾。
                pass

    def __enter__(self) -> "KeyLogWriter":
        """支持上下文管理器。"""
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        """退出上下文时关闭文件。"""
        self.close()


def _wall_clock() -> str:
    """返回带毫秒的墙钟时间。

    Returns:
        ``HH:MM:SS.mmm`` 格式的时间。
    """
    now = time.time()
    millis = int((now % 1) * 1000)
    return f"{time.strftime('%H:%M:%S', time.localtime(now))}.{millis:03d}"


def describe_chord(bindings: KeyBindings, chord: KeyChord) -> str:
    """把组合键描述成可读文本。

    Args:
        bindings: 键位配置，用于反查功能名。
        chord: 组合键。

    Returns:
        形如 ``9 [octave_toggle/octave_down]`` 的文本；没有匹配时标注 unknown。
    """
    owners = [
        function.function_id
        for function in FUNCTIONS
        if bindings.get(function.function_id) == chord
    ]
    label = "/".join(owners) if owners else "unknown"
    return f"{chord.display} [{label}]"


class LoggingBackend:
    """包装输入后端，转发按键并写入日志。

    只记录真实发送的物理按键；八度状态等语义事件由播放器写入同一份日志。
    """

    def __init__(
        self,
        backend: InputBackend,
        writer: KeyLogWriter,
        describe: Callable[[KeyChord], str] | None = None,
    ) -> None:
        """初始化包装后端。

        Args:
            backend: 真实输入后端。
            writer: 日志写入器。
            describe: 组合键到可读文本的转换函数；为 None 时直接使用 ``display``。
        """
        self._backend = backend
        self._writer = writer
        self._describe = describe or (lambda chord: chord.display)

    def _log(self, action: str, chord: KeyChord, extra: str = "") -> None:
        """安全写入一条按键日志。

        Args:
            action: 动作名称，如 PRESS。
            chord: 组合键。
            extra: 附加信息，如 hold 时长。
        """
        detail = self._describe(chord)
        if extra:
            detail = f"{detail} {extra}"
        try:
            self._writer.log(action, detail)
        except KeyLogError:
            # 日志失败不能影响演奏。
            pass

    def press(self, chord: KeyChord) -> None:
        """按下组合键并记录。

        Args:
            chord: 组合键。
        """
        self._log("PRESS", chord)
        self._backend.press(chord)

    def release(self, chord: KeyChord) -> None:
        """释放组合键并记录。

        Args:
            chord: 组合键。
        """
        self._log("RELEASE", chord)
        self._backend.release(chord)

    def release_all(self) -> None:
        """释放全部按键并记录。"""
        try:
            self._writer.log("RELEASE_ALL", "")
        except KeyLogError:
            pass
        self._backend.release_all()

    def tap(self, chord: KeyChord, hold_ms: int) -> None:
        """点按组合键并记录。

        Args:
            chord: 组合键。
            hold_ms: 按住时长。
        """
        self._log("TAP", chord, f"hold={hold_ms}ms")
        self._backend.tap(chord, hold_ms)

    def close(self) -> None:
        """关闭底层后端（若支持）。"""
        close = getattr(self._backend, "close", None)
        if close is not None:
            close()


def default_key_log_path() -> Path:
    """返回默认按键日志路径。

    Returns:
        用户数据目录下 ``logs/play-YYYYmmdd-HHMMSS.log``。
    """
    stamp = time.strftime("%Y%m%d-%H%M%S")
    return user_data_path(Path("logs") / f"play-{stamp}.log")