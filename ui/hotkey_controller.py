"""主窗口级全局热键控制器。

热键线程只发出 Qt 信号，真正的播放控制仍在界面线程执行。
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import QObject, Signal

from core.hotkey_config import HotkeyConfig
from win.hotkeys import HotkeyBinding, HotkeyListener

ListenerFactory = Callable[[Sequence[HotkeyBinding]], HotkeyListener]


def _default_listener_factory(
    bindings: Sequence[HotkeyBinding],
) -> HotkeyListener:
    """创建默认热键监听器。

    Args:
        bindings: 热键绑定。

    Returns:
        HotkeyListener 实例（尚未启动）。
    """
    return HotkeyListener(bindings)


class HotkeyController(QObject):
    """注册播放/暂停/停止全局热键并转发为信号。"""

    play_requested = Signal()
    pause_requested = Signal()
    stop_requested = Signal()
    log = Signal(str)

    def __init__(
        self,
        listener_factory: ListenerFactory | None = None,
        parent: QObject | None = None,
    ) -> None:
        """初始化控制器。

        Args:
            listener_factory: 监听器工厂，测试时可注入假实现。
            parent: 父 QObject。
        """
        super().__init__(parent)
        self._listener_factory = listener_factory or _default_listener_factory
        self._listener: HotkeyListener | None = None

    @property
    def is_active(self) -> bool:
        """返回热键是否已注册。"""
        return self._listener is not None

    def start(self, config: HotkeyConfig) -> bool:
        """注册快捷键。

        Args:
            config: 快捷键配置。

        Returns:
            注册成功返回 True。
        """
        self.stop()
        if not config.enabled:
            self.log.emit("全局热键已关闭。")
            return False
        errors = [issue.message for issue in config.validate() if issue.is_error]
        if errors:
            self.log.emit("全局热键未注册：" + "；".join(errors))
            return False

        bindings = [
            HotkeyBinding(1, "播放", config.play, self._on_play),
            HotkeyBinding(2, "暂停/继续", config.pause, self._on_pause),
            HotkeyBinding(3, "停止", config.stop, self._on_stop),
        ]
        try:
            listener = self._listener_factory(bindings)
            listener.start()
        except Exception as exc:  # noqa: BLE001 - 热键注册失败不应崩溃界面
            self.log.emit(f"全局热键注册失败: {exc}")
            self._listener = None
            return False

        self._listener = listener
        self.log.emit(f"全局热键已注册：{config.summary()}")
        return True

    def stop(self) -> None:
        """注销全局热键。"""
        listener = self._listener
        self._listener = None
        if listener is None:
            return
        try:
            listener.stop()
        except Exception as exc:  # noqa: BLE001
            self.log.emit(f"停止全局热键失败: {exc}")

    def _on_play(self) -> None:
        """转发播放热键。"""
        self.play_requested.emit()

    def _on_pause(self) -> None:
        """转发暂停热键。"""
        self.pause_requested.emit()

    def _on_stop(self) -> None:
        """转发停止热键。"""
        self.stop_requested.emit()