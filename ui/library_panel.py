"""左侧曲谱、乐器和键位面板。"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class LibraryPanel(QWidget):
    """曲谱列表、乐器选择和键位状态。"""

    song_selected = Signal(str)
    playlist_changed = Signal()
    instrument_changed = Signal(str)
    add_requested = Signal()
    gw2mb_import_requested = Signal()
    edit_keybinds_requested = Signal()
    reload_keybinds_requested = Signal()
    log = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        """初始化面板。

        Args:
            parent: 父控件。
        """
        super().__init__(parent)
        self._build()

    def _build(self) -> None:
        """创建三个分组。"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        self._build_playlist_group(layout)
        self._build_instrument_group(layout)
        self._build_keybind_group(layout)
        layout.addStretch(1)

    def _build_playlist_group(self, layout: QVBoxLayout) -> None:
        """创建曲谱列表。

        Args:
            layout: 左侧布局。
        """
        group = QGroupBox("曲谱列表")
        inner = QVBoxLayout(group)
        inner.setSpacing(8)

        self.playlist = QListWidget()
        self.playlist.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self.playlist.setMinimumHeight(220)
        self.playlist.itemSelectionChanged.connect(self._on_selection_changed)
        inner.addWidget(self.playlist, 1)

        buttons = QHBoxLayout()
        add_button = QPushButton("添加")
        add_button.clicked.connect(self.add_requested.emit)
        gw2mb_button = QPushButton("GW2MB")
        gw2mb_button.setToolTip("从 gw2mb Music Box 归档页面选择导入曲谱")
        gw2mb_button.clicked.connect(self.gw2mb_import_requested.emit)
        remove_button = QPushButton("移除")
        remove_button.clicked.connect(self._on_remove_clicked)
        up_button = QPushButton("上移")
        up_button.clicked.connect(lambda: self._on_move_clicked(-1))
        down_button = QPushButton("下移")
        down_button.clicked.connect(lambda: self._on_move_clicked(1))
        buttons.addWidget(add_button)
        buttons.addWidget(gw2mb_button)
        buttons.addWidget(remove_button)
        buttons.addWidget(up_button)
        buttons.addWidget(down_button)
        inner.addLayout(buttons)

        layout.addWidget(group)
        self.playlist_group = group

    def _build_instrument_group(self, layout: QVBoxLayout) -> None:
        """创建乐器选择。

        Args:
            layout: 左侧布局。
        """
        group = QGroupBox("乐器")
        inner = QVBoxLayout(group)
        inner.setSpacing(6)

        self.instrument_combo = QComboBox()
        self.instrument_combo.currentIndexChanged.connect(
            self._on_instrument_changed
        )
        inner.addWidget(self.instrument_combo)

        self.instrument_info_label = QLabel("")
        self.instrument_info_label.setObjectName("muted")
        self.instrument_info_label.setWordWrap(True)
        inner.addWidget(self.instrument_info_label)

        layout.addWidget(group)
        self.instrument_group = group

    def _build_keybind_group(self, layout: QVBoxLayout) -> None:
        """创建键位状态。

        Args:
            layout: 左侧布局。
        """
        group = QGroupBox("键位")
        inner = QVBoxLayout(group)
        inner.setSpacing(6)

        self.keybind_path_label = QLabel("")
        self.keybind_path_label.setObjectName("muted")
        self.keybind_path_label.setWordWrap(True)
        self.keybind_path_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        inner.addWidget(self.keybind_path_label)

        self.keybind_status_label = QLabel("")
        self.keybind_status_label.setWordWrap(True)
        inner.addWidget(self.keybind_status_label)

        buttons = QHBoxLayout()
        edit_button = QPushButton("编辑键位")
        edit_button.clicked.connect(self.edit_keybinds_requested.emit)
        reload_button = QPushButton("重新加载")
        reload_button.clicked.connect(self.reload_keybinds_requested.emit)
        buttons.addWidget(edit_button)
        buttons.addWidget(reload_button)
        inner.addLayout(buttons)

        layout.addWidget(group)
        self.keybind_group = group

    # ------------------------------------------------------------------
    # 曲谱列表
    # ------------------------------------------------------------------

    def add_paths(self, paths: list[Path], announce: bool = True) -> int:
        """添加曲谱路径。

        Args:
            paths: 文件路径。
            announce: 是否记录添加日志。

        Returns:
            实际添加的数量。
        """
        existing = {
            str(self.playlist.item(index).data(Qt.ItemDataRole.UserRole))
            for index in range(self.playlist.count())
        }
        added = 0
        for raw_path in paths:
            path = raw_path.expanduser().resolve()
            if str(path) in existing:
                continue
            if not path.exists():
                self.log.emit(f"[警告] 文件不存在，已跳过: {path}")
                continue
            item = QListWidgetItem(path.name)
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            item.setToolTip(str(path))
            self.playlist.addItem(item)
            existing.add(str(path))
            added += 1

        if added and self.playlist.currentRow() < 0:
            self.playlist.setCurrentRow(0)
        if added:
            if announce:
                self.log.emit(f"已添加 {added} 个曲谱。")
            self.playlist_changed.emit()
        return added

    def load_paths(self, paths: list[Path]) -> None:
        """恢复曲谱列表。

        Args:
            paths: 文件路径。
        """
        added = self.add_paths(paths, announce=False)
        if added:
            self.log.emit(f"已恢复 {added} 个曲谱。")

    def playlist_paths(self) -> list[str]:
        """返回列表中的路径。

        Returns:
            路径字符串列表。
        """
        paths: list[str] = []
        for index in range(self.playlist.count()):
            item = self.playlist.item(index)
            value = item.data(Qt.ItemDataRole.UserRole)
            if value:
                paths.append(str(value))
        return paths

    def current_path(self) -> Path | None:
        """返回当前选中的曲谱路径。

        Returns:
            Path；未选择时返回 None。
        """
        item = self.playlist.currentItem()
        if item is None:
            return None
        value = item.data(Qt.ItemDataRole.UserRole)
        return Path(str(value)) if value else None

    def _on_selection_changed(self) -> None:
        """转发当前选择。"""
        path = self.current_path()
        self.song_selected.emit(str(path) if path is not None else "")

    def _on_remove_clicked(self) -> None:
        """移除当前曲谱。"""
        row = self.playlist.currentRow()
        if row < 0:
            return
        self.playlist.takeItem(row)
        if self.playlist.count() == 0:
            self.song_selected.emit("")
        elif row >= self.playlist.count():
            self.playlist.setCurrentRow(self.playlist.count() - 1)
        self.playlist_changed.emit()

    def _on_move_clicked(self, delta: int) -> None:
        """移动当前曲谱。

        Args:
            delta: -1 上移，1 下移。
        """
        row = self.playlist.currentRow()
        new_row = row + delta
        if row < 0 or new_row < 0 or new_row >= self.playlist.count():
            return
        item = self.playlist.takeItem(row)
        self.playlist.insertItem(new_row, item)
        self.playlist.setCurrentRow(new_row)
        self.playlist_changed.emit()

    # ------------------------------------------------------------------
    # 乐器与键位
    # ------------------------------------------------------------------

    def set_instrument_items(
        self,
        items: list[tuple[str, str, str]],
        selected_id: str,
    ) -> None:
        """填充乐器下拉框。

        Args:
            items: ``(ID, 名称, 提示)`` 列表。
            selected_id: 要选中的 ID。
        """
        self.instrument_combo.blockSignals(True)
        self.instrument_combo.clear()
        selected_index = 0
        for index, (instrument_id, name, tooltip) in enumerate(items):
            self.instrument_combo.addItem(name, instrument_id)
            self.instrument_combo.setItemData(
                index, tooltip, Qt.ItemDataRole.ToolTipRole
            )
            if instrument_id == selected_id:
                selected_index = index
        self.instrument_combo.setCurrentIndex(selected_index)
        self.instrument_combo.blockSignals(False)

    def select_instrument(self, instrument_id: str) -> None:
        """选中指定乐器。

        Args:
            instrument_id: 乐器 ID。
        """
        index = self.instrument_combo.findData(instrument_id)
        if index >= 0:
            self.instrument_combo.blockSignals(True)
            self.instrument_combo.setCurrentIndex(index)
            self.instrument_combo.blockSignals(False)

    def current_instrument_id(self) -> str:
        """返回当前乐器 ID。"""
        return str(self.instrument_combo.currentData() or "")

    def set_instrument_info(self, text: str, tooltip: str) -> None:
        """更新乐器说明。

        Args:
            text: 说明文本。
            tooltip: 悬停提示。
        """
        self.instrument_info_label.setText(text)
        self.instrument_info_label.setToolTip(tooltip)

    def set_keybind_texts(self, path_text: str, status_text: str, color: str) -> None:
        """更新键位状态。

        Args:
            path_text: 配置路径文本。
            status_text: 状态文本。
            color: 状态颜色。
        """
        self.keybind_path_label.setText(path_text)
        self.keybind_status_label.setText(status_text)
        self.keybind_status_label.setStyleSheet(f"color: {color};")

    def _on_instrument_changed(self, _index: int) -> None:
        """转发乐器变化。

        Args:
            _index: 下拉框索引。
        """
        instrument_id = self.current_instrument_id()
        if instrument_id:
            self.instrument_changed.emit(instrument_id)