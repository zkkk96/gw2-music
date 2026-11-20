"""日志面板。"""

from __future__ import annotations

import datetime

from PySide6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class LogPanel(QGroupBox):
    """带时间戳和清空按钮的只读日志面板。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        """初始化日志面板。

        Args:
            parent: 父控件。
        """
        super().__init__("日志", parent)
        layout = QVBoxLayout(self)
        layout.setSpacing(6)

        self.view = QPlainTextEdit()
        self.view.setObjectName("logView")
        self.view.setReadOnly(True)
        self.view.setMaximumBlockCount(2000)
        self.view.setMinimumHeight(120)
        layout.addWidget(self.view, 1)

        button_row = QHBoxLayout()
        clear_button = QPushButton("清空日志")
        clear_button.clicked.connect(self.clear)
        button_row.addStretch(1)
        button_row.addWidget(clear_button)
        layout.addLayout(button_row)

    def append(self, message: str) -> None:
        """追加带时间戳的日志。

        Args:
            message: 日志内容。
        """
        timestamp = datetime.datetime.now().strftime("%H:%M:%S")
        self.view.appendPlainText(f"{timestamp} {message}")
        scrollbar = self.view.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def clear(self) -> None:
        """清空日志。"""
        self.view.clear()