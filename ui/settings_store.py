"""主窗口设置的读写。"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QMainWindow, QSplitter

from ui.options_panel import OptionsPanel


class WindowSettings:
    """封装 QSettings 中与主窗口相关的键。"""

    def __init__(self, settings: QSettings) -> None:
        """初始化设置存储。

        Args:
            settings: QSettings 实例。
        """
        self._settings = settings

    def restore(
        self,
        window: QMainWindow,
        main_splitter: QSplitter,
        right_splitter: QSplitter,
        options: OptionsPanel,
    ) -> tuple[str, str]:
        """恢复窗口布局和参数。

        Args:
            window: 主窗口。
            main_splitter: 左右分割器。
            right_splitter: 右侧上下分割器。
            options: 参数面板。

        Returns:
            ``(上次目录, 保存的乐器 ID)``。
        """
        geometry = self._settings.value("window/geometry")
        if geometry is not None:
            try:
                window.restoreGeometry(geometry)
            except (TypeError, ValueError):
                pass
        for key, splitter in (
            ("window/main_splitter", main_splitter),
            ("window/right_splitter", right_splitter),
        ):
            state = self._settings.value(key)
            if state is not None:
                try:
                    splitter.restoreState(state)
                except (TypeError, ValueError):
                    pass

        options.tempo_spin.setValue(
            float(self._settings.value("options/tempo", 1.0))
        )
        options.transpose_spin.setValue(
            int(self._settings.value("options/transpose", 0))
        )
        options.min_interval_spin.setValue(
            int(self._settings.value("options/min_interval", 60))
        )
        options.hold_spin.setValue(
            int(self._settings.value("options/hold", 40))
        )
        options.polyphony_spin.setValue(
            int(self._settings.value("options/polyphony", 5))
        )
        options.countdown_spin.setValue(
            float(self._settings.value("options/countdown", 5.0))
        )
        options.latency_spin.setValue(
            int(self._settings.value("options/latency", 0))
        )
        options.auto_transpose_check.setChecked(
            self._read_bool("options/auto_transpose", True)
        )
        options.fold_check.setChecked(self._read_bool("options/fold", True))
        options.single_octave_check.setChecked(
            self._read_bool("options/single_octave", False)
        )
        options.melody_check.setChecked(
            self._read_bool("options/melody", False)
        )
        options.octave_reset_check.setChecked(
            self._read_bool("options/octave_reset", True)
        )
        options.allow_any_check.setChecked(
            self._read_bool("options/allow_any_window", False)
        )
        options.hotkeys_check.setChecked(
            self._read_bool("options/hotkeys", True)
        )

        last_dir = str(self._settings.value("files/last_dir", str(Path.home())))
        instrument_id = str(self._settings.value("instrument/id", "c_major"))
        return last_dir, instrument_id

    def save(
        self,
        window: QMainWindow,
        main_splitter: QSplitter,
        right_splitter: QSplitter,
        options: OptionsPanel,
        instrument_id: str,
        playlist_paths: list[str],
        last_dir: str,
    ) -> None:
        """保存窗口布局和参数。

        Args:
            window: 主窗口。
            main_splitter: 左右分割器。
            right_splitter: 右侧上下分割器。
            options: 参数面板。
            instrument_id: 当前乐器 ID。
            playlist_paths: 曲谱路径列表。
            last_dir: 文件对话框上次目录。
        """
        self._settings.setValue("window/geometry", window.saveGeometry())
        self._settings.setValue(
            "window/main_splitter", main_splitter.saveState()
        )
        self._settings.setValue(
            "window/right_splitter", right_splitter.saveState()
        )
        self._settings.setValue("instrument/id", instrument_id)
        self._settings.setValue("options/tempo", options.tempo_spin.value())
        self._settings.setValue(
            "options/transpose", options.transpose_spin.value()
        )
        self._settings.setValue(
            "options/min_interval", options.min_interval_spin.value()
        )
        self._settings.setValue("options/hold", options.hold_spin.value())
        self._settings.setValue(
            "options/polyphony", options.polyphony_spin.value()
        )
        self._settings.setValue(
            "options/countdown", options.countdown_spin.value()
        )
        self._settings.setValue(
            "options/latency", options.latency_spin.value()
        )
        self._settings.setValue(
            "options/auto_transpose", options.auto_transpose_check.isChecked()
        )
        self._settings.setValue("options/fold", options.fold_check.isChecked())
        self._settings.setValue(
            "options/single_octave", options.single_octave_check.isChecked()
        )
        self._settings.setValue(
            "options/melody", options.melody_check.isChecked()
        )
        self._settings.setValue(
            "options/octave_reset", options.octave_reset_check.isChecked()
        )
        self._settings.setValue(
            "options/allow_any_window", options.allow_any_check.isChecked()
        )
        self._settings.setValue(
            "options/hotkeys", options.hotkeys_check.isChecked()
        )
        self._settings.setValue("files/last_dir", last_dir)
        self._settings.setValue("playlist/paths", playlist_paths)
        self._settings.sync()

    def _read_bool(self, key: str, default: bool) -> bool:
        """读取布尔型设置。

        Args:
            key: 设置键。
            default: 默认值。

        Returns:
            布尔值。
        """
        value = self._settings.value(key, default)
        if isinstance(value, bool):
            return value
        return str(value).strip().lower() in {"1", "true", "yes", "on"}