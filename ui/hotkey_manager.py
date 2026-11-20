"""主窗口快捷键管理。"""

from __future__ import annotations

import json

from PySide6.QtCore import QObject, QSettings, Signal
from PySide6.QtWidgets import QCheckBox, QDialog, QWidget

from core.hotkey_config import HotkeyConfig, HotkeyConfigError
from ui.hotkey_controller import HotkeyController
from ui.hotkey_dialog import HotkeyDialog


class HotkeyManager(QObject):
    """读取快捷键配置、注册全局热键并打开设置对话框。"""

    play_requested = Signal()
    pause_requested = Signal()
    stop_requested = Signal()
    log = Signal(str)

    def __init__(
        self,
        settings: QSettings,
        enabled_checkbox: QCheckBox,
        enable_global: bool,
        parent: QObject | None = None,
    ) -> None:
        """初始化快捷键管理。

        Args:
            settings: QSettings 实例。
            enabled_checkbox: 全局热键开关。
            enable_global: 是否允许注册真实全局热键；测试时关闭。
            parent: 父 QObject。
        """
        super().__init__(parent)
        self._settings = settings
        self._checkbox = enabled_checkbox
        self._enable_global = enable_global
        self._startup_warnings: list[str] = []
        self._config = self._load_config()
        self._controller = HotkeyController(parent=self)
        self._controller.play_requested.connect(self.play_requested.emit)
        self._controller.pause_requested.connect(self.pause_requested.emit)
        self._controller.stop_requested.connect(self.stop_requested.emit)
        self._controller.log.connect(self.log.emit)
        self._checkbox.toggled.connect(self._on_toggled)

    def start(self) -> None:
        """连接好日志后再应用快捷键配置。"""
        for warning in self._startup_warnings:
            self.log.emit(warning)
        self._startup_warnings.clear()
        self._apply()

    @property
    def config(self) -> HotkeyConfig:
        """返回当前快捷键配置。"""
        return self._config

    def set_config(self, config: HotkeyConfig) -> None:
        """设置当前快捷键配置。

        Args:
            config: 新配置。
        """
        self._config = config

    def save_settings(self) -> None:
        """把快捷键配置写入 QSettings。"""
        self._settings.setValue(
            "hotkeys/config",
            json.dumps(self._config.to_dict(), ensure_ascii=False),
        )
        self._settings.sync()

    def open_dialog(self, parent: QWidget | None = None) -> None:
        """打开快捷键设置对话框。

        Args:
            parent: 父窗口。
        """
        dialog = HotkeyDialog(self._config, parent)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self._config = dialog.config()
        self.save_settings()
        self._apply()
        self.log.emit(f"快捷键已更新：{self._config.summary()}")

    def shutdown(self) -> None:
        """注销全局热键。"""
        self._controller.stop()

    def _load_config(self) -> HotkeyConfig:
        """读取快捷键配置。

        Returns:
            快捷键配置；失败时返回默认值。
        """
        raw = str(self._settings.value("hotkeys/config", "") or "")
        if raw:
            try:
                return HotkeyConfig.from_dict(json.loads(raw))
            except (json.JSONDecodeError, HotkeyConfigError) as exc:
                self._startup_warnings.append(
                    f"[警告] 快捷键配置读取失败，使用默认值: {exc}"
                )
        return HotkeyConfig()

    def _apply(self) -> None:
        """根据开关应用快捷键。"""
        enabled = self._checkbox.isChecked()
        self._config = HotkeyConfig(
            play=self._config.play,
            pause=self._config.pause,
            stop=self._config.stop,
            enabled=enabled,
        )
        if not self._enable_global:
            return
        if enabled:
            self._controller.start(self._config)
        else:
            self._controller.stop()
            self.log.emit("全局热键已关闭。")

    def _on_toggled(self, checked: bool) -> None:
        """处理开关变化。

        Args:
            checked: 是否启用。
        """
        self._settings.setValue("options/hotkeys", checked)
        self._apply()