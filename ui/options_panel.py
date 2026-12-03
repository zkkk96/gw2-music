"""演奏参数面板。"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QDoubleSpinBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QWidget,
)


class OptionsPanel(QGroupBox):
    """速度、移调、间隔、复音和开关参数。"""

    test_scale_requested = Signal()
    hotkey_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        """初始化参数面板。

        Args:
            parent: 父控件。
        """
        super().__init__("演奏参数", parent)
        self._build()

    def _build(self) -> None:
        """创建参数控件。"""
        grid = QGridLayout(self)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        grid.setContentsMargins(12, 18, 12, 12)

        self._create_spins()
        self._add_options(grid)
        self._add_flags(grid)
        self._add_test_row(grid)
        for column in (1, 3, 5, 7):
            grid.setColumnStretch(column, 1)

    def _create_spins(self) -> None:
        """创建数值输入框。"""
        self.tempo_spin = QDoubleSpinBox()
        self.tempo_spin.setRange(0.25, 4.0)
        self.tempo_spin.setSingleStep(0.05)
        self.tempo_spin.setDecimals(2)
        self.tempo_spin.setValue(1.0)
        self.tempo_spin.setSuffix(" x")

        self.transpose_spin = QSpinBox()
        self.transpose_spin.setRange(-24, 24)
        self.transpose_spin.setValue(0)
        self.transpose_spin.setSuffix(" 半音")

        self.min_interval_spin = QSpinBox()
        self.min_interval_spin.setRange(20, 1000)
        self.min_interval_spin.setValue(60)
        self.min_interval_spin.setSuffix(" ms")

        self.hold_spin = QSpinBox()
        self.hold_spin.setRange(5, 500)
        self.hold_spin.setValue(40)
        self.hold_spin.setSuffix(" ms")

        self.polyphony_spin = QSpinBox()
        self.polyphony_spin.setRange(1, 10)
        self.polyphony_spin.setValue(5)

        self.countdown_spin = QDoubleSpinBox()
        self.countdown_spin.setRange(0.0, 30.0)
        self.countdown_spin.setSingleStep(0.5)
        self.countdown_spin.setDecimals(1)
        self.countdown_spin.setValue(5.0)
        self.countdown_spin.setSuffix(" s")

        self.latency_spin = QSpinBox()
        self.latency_spin.setRange(-500, 500)
        self.latency_spin.setValue(0)
        self.latency_spin.setSuffix(" ms")

        for spin in (
            self.tempo_spin,
            self.transpose_spin,
            self.min_interval_spin,
            self.hold_spin,
            self.polyphony_spin,
            self.countdown_spin,
            self.latency_spin,
        ):
            spin.setMinimumWidth(120)
            spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
            spin.setToolTip("可直接输入，或使用滚轮/方向键调整。")

    def _add_options(self, grid: QGridLayout) -> None:
        """把数值输入框放入网格。

        Args:
            grid: 参数网格。
        """
        self._add_option(grid, 0, 0, "速度", self.tempo_spin)
        self._add_option(grid, 0, 1, "移调", self.transpose_spin)
        self._add_option(grid, 0, 2, "最小间隔", self.min_interval_spin)
        self._add_option(grid, 0, 3, "按住时长", self.hold_spin)
        self._add_option(grid, 1, 0, "复音上限", self.polyphony_spin)
        self._add_option(grid, 1, 1, "倒计时", self.countdown_spin)
        self._add_option(grid, 1, 2, "延迟偏移", self.latency_spin)

    def _add_flags(self, grid: QGridLayout) -> None:
        """创建开关选项。

        Args:
            grid: 参数网格。
        """
        self.auto_transpose_check = QCheckBox("自动移调")
        self.auto_transpose_check.setChecked(True)
        self.fold_check = QCheckBox("音域折返")
        self.fold_check.setChecked(True)
        self.single_octave_check = QCheckBox("单八度")
        self.melody_check = QCheckBox("只保留旋律")
        self.melody_check.setToolTip(
            "合并多轨后每个时刻只保留最高音，适合钢琴等单音层乐器。"
        )
        self.octave_reset_check = QCheckBox("播放前重置八度")
        self.octave_reset_check.setChecked(True)
        self.octave_reset_check.setToolTip(
            "标准乐器会按配置次数发送降八度重置，分层乐器会多按一次进入音阶层；"
            "长笛使用 9 切换八度，请在播放前重新装备长笛。"
        )
        self.allow_any_check = QCheckBox("允许非游戏窗口")
        self.allow_any_check.setToolTip("测试用：按键会发送到当前前台窗口。")
        self.hotkeys_check = QCheckBox("全局热键")
        self.hotkeys_check.setChecked(True)

        flags = QHBoxLayout()
        for checkbox in (
            self.auto_transpose_check,
            self.fold_check,
            self.single_octave_check,
            self.melody_check,
            self.octave_reset_check,
            self.allow_any_check,
            self.hotkeys_check,
        ):
            flags.addWidget(checkbox)
        flags.addStretch(1)
        grid.addLayout(flags, 2, 0, 1, 8)

    def _add_test_row(self, grid: QGridLayout) -> None:
        """创建音阶测试按钮。

        Args:
            grid: 参数网格。
        """
        row = QHBoxLayout()
        self.test_scale_button = QPushButton("测试音阶")
        self.test_scale_button.clicked.connect(self.test_scale_requested.emit)
        self.hotkey_button = QPushButton("快捷键...")
        self.hotkey_button.clicked.connect(self.hotkey_requested.emit)
        hint = QLabel("用当前间隔发送 1-8，帮助判断漏音和卡键。")
        hint.setObjectName("muted")
        row.addWidget(self.test_scale_button)
        row.addWidget(self.hotkey_button)
        row.addWidget(hint)
        row.addStretch(1)
        grid.addLayout(row, 3, 0, 1, 8)

    @staticmethod
    def _add_option(
        grid: QGridLayout,
        row: int,
        column: int,
        label_text: str,
        widget: QWidget,
    ) -> None:
        """向参数网格添加一组标签和控件。

        Args:
            grid: 参数网格。
            row: 行号。
            column: 列组号（0-3）。
            label_text: 标签文本。
            widget: 输入控件。
        """
        grid.addWidget(QLabel(label_text), row, column * 2)
        grid.addWidget(widget, row, column * 2 + 1)