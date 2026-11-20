"""ui.hotkey_controller 的测试（使用假监听器，不注册真实热键）。"""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

try:
    from PySide6.QtWidgets import QApplication

    from core.hotkey_config import HotkeyConfig
    from core.keys import parse_chord
    from ui.hotkey_controller import HotkeyController

    _IMPORT_ERROR: Exception | None = None
except ImportError as exc:
    _IMPORT_ERROR = exc


class FakeListener:
    """记录生命周期的假热键监听器。"""

    def __init__(self, bindings: object) -> None:
        """保存绑定。"""
        self.bindings = list(bindings)
        self.started = False
        self.stopped = False

    def start(self) -> None:
        """记录启动。"""
        self.started = True

    def stop(self) -> None:
        """记录停止。"""
        self.stopped = True


@unittest.skipIf(_IMPORT_ERROR is not None, f"依赖未安装: {_IMPORT_ERROR}")
class HotkeyControllerTests(unittest.TestCase):
    """热键控制器测试。"""

    @classmethod
    def setUpClass(cls) -> None:
        """创建 QApplication。"""
        cls.app = QApplication.instance() or QApplication([])

    def test_start_and_forward_signals(self) -> None:
        """启动后应转发三个热键信号。"""
        listeners: list[FakeListener] = []

        def factory(bindings: object) -> FakeListener:
            listener = FakeListener(bindings)
            listeners.append(listener)
            return listener

        controller = HotkeyController(listener_factory=factory)
        events: list[str] = []
        logs: list[str] = []
        controller.play_requested.connect(lambda: events.append("play"))
        controller.pause_requested.connect(lambda: events.append("pause"))
        controller.stop_requested.connect(lambda: events.append("stop"))
        controller.log.connect(logs.append)

        self.assertTrue(controller.start(HotkeyConfig()))
        self.assertTrue(controller.is_active)
        self.assertTrue(listeners[0].started)
        self.assertEqual(len(listeners[0].bindings), 3)

        for binding in listeners[0].bindings:
            binding.callback()
        self.assertEqual(events, ["play", "pause", "stop"])
        self.assertTrue(any("已注册" in message for message in logs))

        controller.stop()
        self.assertTrue(listeners[0].stopped)
        self.assertFalse(controller.is_active)

    def test_invalid_config_is_not_registered(self) -> None:
        """重复或保留快捷键不应注册。"""
        controller = HotkeyController(
            listener_factory=lambda bindings: FakeListener(bindings)
        )
        config = HotkeyConfig(
            play=parse_chord("Alt+Tab"),
            pause=parse_chord("Alt+Tab"),
        )
        self.assertFalse(controller.start(config))
        self.assertFalse(controller.is_active)

    def test_disabled_config_is_not_registered(self) -> None:
        """禁用状态不应注册。"""
        controller = HotkeyController(
            listener_factory=lambda bindings: FakeListener(bindings)
        )
        self.assertFalse(controller.start(HotkeyConfig(enabled=False)))
        self.assertFalse(controller.is_active)


if __name__ == "__main__":
    unittest.main()