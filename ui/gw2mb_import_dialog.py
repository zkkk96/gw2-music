"""gw2mb 归档选择性导入对话框。

从用户本地保存的 gw2mb archive.php 页面中解析曲谱，按乐器过滤、
搜索和勾选后批量导入为 ABC 或 Score JSON，并在列表中标识来源乐器。
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from PySide6.QtCore import (
    QAbstractTableModel,
    QModelIndex,
    QSortFilterProxyModel,
    QThread,
    QTimer,
    Qt,
    Signal,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from core.gw2mb_parser import (
    GW2MB_INSTRUMENT_ORDER,
    Gw2mbImportError,
    Gw2mbParseError,
    Gw2mbSong,
    Gw2mbSongError,
    import_song,
    instrument_display_name,
    load_archive,
    suggest_profile_id,
)
from core.paths import user_data_path


class Gw2mbSongTableModel(QAbstractTableModel):
    """曲谱表格模型，第一列是勾选状态。"""

    HEADERS = ("选择", "标题", "来源乐器", "转录者", "更新时间", "ID")

    def __init__(self, parent: QWidget | None = None) -> None:
        """初始化模型。

        Args:
            parent: 父对象。
        """
        super().__init__(parent)
        self._songs: list[Gw2mbSong] = []
        self._checked: set[int] = set()

    def set_songs(self, songs: list[Gw2mbSong]) -> None:
        """替换全部歌曲。

        Args:
            songs: 歌曲列表。
        """
        self.beginResetModel()
        self._songs = list(songs)
        self._checked.clear()
        self.endResetModel()

    def song_at(self, row: int) -> Gw2mbSong | None:
        """返回指定行的歌曲。

        Args:
            row: 行号。

        Returns:
            歌曲；越界时返回 None。
        """
        if 0 <= row < len(self._songs):
            return self._songs[row]
        return None

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        """返回行数。

        Args:
            parent: 父索引；有效时表示子项查询。

        Returns:
            歌曲行数。
        """
        return 0 if parent.isValid() else len(self._songs)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        """返回列数。

        Args:
            parent: 父索引；有效时表示子项查询。

        Returns:
            列数。
        """
        return 0 if parent.isValid() else len(self.HEADERS)

    def headerData(
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> object:
        """返回表头文本。

        Args:
            section: 行列序号。
            orientation: 水平或垂直方向。
            role: 数据角色。

        Returns:
            表头文本；非表头角色返回 None。
        """
        if (
            orientation == Qt.Orientation.Horizontal
            and role == Qt.ItemDataRole.DisplayRole
            and 0 <= section < len(self.HEADERS)
        ):
            return self.HEADERS[section]
        return None

    def data(
        self,
        index: QModelIndex,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> object:
        """返回单元格数据。

        Args:
            index: 单元格索引。
            role: 数据角色。

        Returns:
            显示文本、勾选状态或提示文本；无数据时返回 None。
        """
        if not index.isValid():
            return None
        song = self.song_at(index.row())
        if song is None:
            return None
        column = index.column()

        if role == Qt.ItemDataRole.CheckStateRole and column == 0:
            if index.row() in self._checked:
                return Qt.CheckState.Checked
            return Qt.CheckState.Unchecked

        if role == Qt.ItemDataRole.DisplayRole:
            if column == 0:
                return ""
            if column == 1:
                return song.display_title
            if column == 2:
                return instrument_display_name(song.instrument)
            if column == 3:
                return song.transcriber
            if column == 4:
                return song.updated
            if column == 5:
                return song.archive_id

        if role == Qt.ItemDataRole.ToolTipRole:
            if column == 1:
                profile_id = suggest_profile_id(song.instrument) or "无"
                return (
                    f"{song.display_title}\n"
                    f"来源：gw2mb archive {song.archive_id}\n"
                    f"来源乐器：{instrument_display_name(song.instrument)}\n"
                    f"建议配置：{profile_id}"
                )
            if column == 2:
                return f"gw2mb 乐器名：{song.instrument}"

        if role == Qt.ItemDataRole.TextAlignmentRole and column in (0, 5):
            return Qt.AlignmentFlag.AlignCenter
        return None

    def flags(self, index: QModelIndex) -> Qt.ItemFlag:
        """返回单元格可操作标志。

        Args:
            index: 单元格索引。

        Returns:
            可选中、可勾选等标志。
        """
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        flags = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        if index.column() == 0:
            flags |= Qt.ItemFlag.ItemIsUserCheckable
        return flags

    def setData(
        self,
        index: QModelIndex,
        value: object,
        role: int = Qt.ItemDataRole.EditRole,
    ) -> bool:
        """更新勾选状态。

        Args:
            index: 单元格索引。
            value: 新的勾选状态。
            role: 数据角色。

        Returns:
            是否成功修改。
        """
        if (
            not index.isValid()
            or index.column() != 0
            or role != Qt.ItemDataRole.CheckStateRole
        ):
            return False
        checked = value in (Qt.CheckState.Checked, Qt.CheckState.Checked.value)
        if checked:
            self._checked.add(index.row())
        else:
            self._checked.discard(index.row())
        self.dataChanged.emit(
            index,
            index,
            [Qt.ItemDataRole.CheckStateRole],
        )
        return True

    def set_checked_rows(self, rows: list[int], checked: bool) -> None:
        """批量设置勾选状态。

        Args:
            rows: 源模型行号。
            checked: 是否勾选。
        """
        valid_rows = [row for row in rows if 0 <= row < len(self._songs)]
        if not valid_rows:
            return
        if checked:
            self._checked.update(valid_rows)
        else:
            self._checked.difference_update(valid_rows)
        first = self.index(min(valid_rows), 0)
        last = self.index(max(valid_rows), 0)
        self.dataChanged.emit(first, last, [Qt.ItemDataRole.CheckStateRole])

    def clear_checks(self) -> None:
        """清空全部勾选。"""
        if not self._checked:
            return
        self._checked.clear()
        if self._songs:
            self.dataChanged.emit(
                self.index(0, 0),
                self.index(len(self._songs) - 1, 0),
                [Qt.ItemDataRole.CheckStateRole],
            )

    def checked_songs(self) -> list[Gw2mbSong]:
        """返回按原顺序排列的已勾选歌曲。"""
        return [
            self._songs[row]
            for row in sorted(self._checked)
            if 0 <= row < len(self._songs)
        ]

    def checked_count(self) -> int:
        """返回已勾选数量。"""
        return len(self._checked)


class Gw2mbFilterProxyModel(QSortFilterProxyModel):
    """按乐器和关键字过滤曲谱。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        """初始化过滤器。

        Args:
            parent: 父对象。
        """
        super().__init__(parent)
        self._instrument = ""
        self._keyword = ""

    def set_instrument(self, instrument: str) -> None:
        """设置乐器过滤条件。

        Args:
            instrument: gw2mb 乐器名；空字符串表示全部。
        """
        self._instrument = instrument.strip().lower()
        self.invalidateFilter()

    def set_keyword(self, keyword: str) -> None:
        """设置关键字过滤条件。

        Args:
            keyword: 标题、作者、id 或乐器名中的关键字。
        """
        self._keyword = keyword.strip().lower()
        self.invalidateFilter()

    def filterAcceptsRow(
        self,
        source_row: int,
        source_parent: QModelIndex,
    ) -> bool:
        """判断某行是否通过过滤。

        Args:
            source_row: 源模型行号。
            source_parent: 源模型父索引。

        Returns:
            通过过滤返回 True。
        """
        model = self.sourceModel()
        if model is None:
            return True
        song = model.song_at(source_row)  # type: ignore[attr-defined]
        if song is None:
            return False
        if self._instrument and song.instrument != self._instrument:
            return False
        if not self._keyword:
            return True
        haystack = " ".join(
            (song.title, song.transcriber, song.archive_id, song.instrument)
        ).lower()
        return self._keyword in haystack


class _ArchiveLoadWorker(QThread):
    """后台解析 gw2mb 归档。"""

    loaded = Signal(object)
    failed = Signal(str)

    def __init__(self, archive_path: Path, parent: QWidget | None = None) -> None:
        """初始化 worker。

        Args:
            archive_path: 归档 HTML 路径。
            parent: 父对象。
        """
        super().__init__(parent)
        self._archive_path = archive_path

    def run(self) -> None:
        """解析归档并发送结果。"""
        try:
            songs = load_archive(self._archive_path)
        except Gw2mbParseError as exc:
            self.failed.emit(str(exc))
            return
        except Exception as exc:  # 线程边界必须兜住所有异常
            self.failed.emit(f"读取 gw2mb 归档失败: {exc}")
            return
        self.loaded.emit(list(songs))


class _ImportWorker(QThread):
    """后台批量导入曲谱。"""

    progress = Signal(int, int, str)
    finished_ok = Signal(object, object)

    def __init__(
        self,
        songs: list[Gw2mbSong],
        output_dir: Path,
        file_format: str,
        overwrite: bool,
        parent: QWidget | None = None,
    ) -> None:
        """初始化 worker。

        Args:
            songs: 要导入的歌曲。
            output_dir: 输出目录。
            file_format: ``abc`` 或 ``json``。
            overwrite: 是否覆盖已存在文件。
            parent: 父对象。
        """
        super().__init__(parent)
        self._songs = list(songs)
        self._output_dir = output_dir
        self._file_format = file_format
        self._overwrite = overwrite

    def run(self) -> None:
        """逐首导入并发送进度。"""
        paths: list[Path] = []
        failures: list[tuple[Gw2mbSong, str]] = []
        total = len(self._songs)
        for index, song in enumerate(self._songs, 1):
            if self.isInterruptionRequested():
                break
            try:
                path = import_song(
                    song,
                    self._output_dir,
                    self._file_format,
                    self._overwrite,
                )
            except (Gw2mbImportError, Gw2mbSongError, OSError) as exc:
                failures.append((song, str(exc)))
            except Exception as exc:  # 线程边界必须兜住所有异常
                failures.append((song, f"未预期错误: {exc}"))
            else:
                paths.append(path)
            self.progress.emit(index, total, song.display_title)
        self.finished_ok.emit(paths, failures)


class Gw2mbImportDialog(QDialog):
    """gw2mb 归档选择性导入对话框。"""

    songs_imported = Signal(object, str)

    def __init__(
        self,
        archive_path: Path,
        parent: QWidget | None = None,
    ) -> None:
        """初始化对话框并开始解析归档。

        Args:
            archive_path: 本地 gw2mb 归档页面路径。
            parent: 父窗口。
        """
        super().__init__(parent)
        self._archive_path = Path(archive_path)
        self._songs: list[Gw2mbSong] = []
        self._pending_songs: list[Gw2mbSong] = []
        self._load_worker: _ArchiveLoadWorker | None = None
        self._import_worker: _ImportWorker | None = None
        self._cancel_requested = False
        self._close_after_import = False
        self._output_dir = user_data_path("songs/gw2mb")
        self._build_ui()
        self._set_controls_enabled(False)
        QTimer.singleShot(0, self._start_load)

    def _build_ui(self) -> None:
        """创建界面。"""
        self.setWindowTitle("导入 GW2MB 曲谱")
        self.resize(1000, 680)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        title = QLabel("从 GW2MB 归档选择曲谱")
        title.setObjectName("sectionTitle")
        subtitle = QLabel(f"归档：{self._archive_path}")
        subtitle.setObjectName("muted")
        subtitle.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(subtitle)

        filters = QHBoxLayout()
        self._instrument_combo = QComboBox()
        self._instrument_combo.setMinimumWidth(180)
        self._instrument_combo.currentIndexChanged.connect(self._on_filter_changed)
        self._search_edit = QLineEdit()
        self._search_edit.setPlaceholderText("搜索标题、转录者、ID 或乐器")
        self._search_edit.textChanged.connect(self._on_filter_changed)
        self._count_label = QLabel("正在解析归档...")
        self._count_label.setObjectName("muted")
        filters.addWidget(QLabel("乐器"))
        filters.addWidget(self._instrument_combo)
        filters.addWidget(self._search_edit, 1)
        filters.addWidget(self._count_label)
        layout.addLayout(filters)

        self._model = Gw2mbSongTableModel(self)
        self._model.dataChanged.connect(lambda *_: self._update_counts())
        self._proxy = Gw2mbFilterProxyModel(self)
        self._proxy.setSourceModel(self._model)

        self._table = QTableView()
        self._table.setModel(self._proxy)
        self._table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self._table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self._table.setAlternatingRowColors(True)
        self._table.setWordWrap(False)
        self._table.verticalHeader().setVisible(False)
        self._table.verticalHeader().setDefaultSectionSize(24)
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self._table, 1)

        select_row = QHBoxLayout()
        self._select_all_button = QPushButton("全选可见")
        self._select_all_button.clicked.connect(self._select_visible)
        self._clear_button = QPushButton("清空选择")
        self._clear_button.clicked.connect(self._clear_selection)
        self._import_button = QPushButton("导入选中")
        self._import_button.setDefault(True)
        self._import_button.clicked.connect(self._start_import)
        self._cancel_button = QPushButton("取消")
        self._cancel_button.clicked.connect(self._on_cancel_clicked)
        select_row.addWidget(self._select_all_button)
        select_row.addWidget(self._clear_button)
        select_row.addStretch(1)
        select_row.addWidget(self._import_button)
        select_row.addWidget(self._cancel_button)
        layout.addLayout(select_row)

        output_row = QHBoxLayout()
        self._output_edit = QLineEdit(str(self._output_dir))
        self._output_edit.setPlaceholderText("导入目录")
        browse_button = QPushButton("浏览...")
        browse_button.clicked.connect(self._choose_output_dir)
        self._format_combo = QComboBox()
        self._format_combo.addItem("ABC（推荐，可直接播放）", "abc")
        self._format_combo.addItem("Score JSON（带来源元数据）", "json")
        self._overwrite_check = QCheckBox("覆盖同名文件")
        output_row.addWidget(QLabel("输出"))
        output_row.addWidget(self._output_edit, 1)
        output_row.addWidget(browse_button)
        output_row.addWidget(self._format_combo)
        output_row.addWidget(self._overwrite_check)
        layout.addLayout(output_row)

        self._progress = QProgressBar()
        self._progress.setVisible(False)
        self._status_label = QLabel("正在解析归档...")
        self._status_label.setObjectName("muted")
        self._status_label.setWordWrap(True)
        layout.addWidget(self._progress)
        layout.addWidget(self._status_label)

    def _start_load(self) -> None:
        """启动归档解析线程。"""
        self._load_worker = _ArchiveLoadWorker(self._archive_path, self)
        self._load_worker.loaded.connect(self._on_archive_loaded)
        self._load_worker.failed.connect(self._on_archive_failed)
        self._load_worker.start()

    def _on_archive_loaded(self, songs: object) -> None:
        """归档解析完成。

        Args:
            songs: 歌曲列表。
        """
        self._songs = [song for song in songs if isinstance(song, Gw2mbSong)]
        self._model.set_songs(self._songs)
        self._populate_instruments()
        self._set_controls_enabled(True)
        self._status_label.setText(
            f"共 {len(self._songs)} 首曲谱，勾选后点击“导入选中”。"
            "导入文件会标注来源乐器；若来源乐器一致，主界面会自动切换配置。"
        )
        self._update_counts()

    def _on_archive_failed(self, message: str) -> None:
        """归档解析失败。

        Args:
            message: 错误信息。
        """
        self._status_label.setText(message)
        self._set_controls_enabled(False)
        QMessageBox.critical(self, "无法解析 gw2mb 归档", message)

    def _populate_instruments(self) -> None:
        """填充乐器过滤下拉框。"""
        counts = Counter(song.instrument for song in self._songs)
        self._instrument_combo.blockSignals(True)
        self._instrument_combo.clear()
        self._instrument_combo.addItem(f"全部乐器（{len(self._songs)}）", "")
        ordered = [
            instrument
            for instrument in GW2MB_INSTRUMENT_ORDER
            if instrument in counts
        ]
        ordered.extend(
            sorted(
                instrument
                for instrument in counts
                if instrument not in GW2MB_INSTRUMENT_ORDER
            )
        )
        for instrument in ordered:
            self._instrument_combo.addItem(
                f"{instrument_display_name(instrument)}（{counts[instrument]}）",
                instrument,
            )
        self._instrument_combo.setCurrentIndex(0)
        self._instrument_combo.blockSignals(False)

    def _on_filter_changed(self, *_args: object) -> None:
        """过滤条件变化。"""
        self._proxy.set_instrument(
            str(self._instrument_combo.currentData() or "")
        )
        self._proxy.set_keyword(self._search_edit.text())
        self._update_counts()

    def _update_counts(self) -> None:
        """刷新数量提示。"""
        if not self._songs:
            return
        visible = self._proxy.rowCount()
        checked = self._model.checked_count()
        self._count_label.setText(
            f"显示 {visible} / {len(self._songs)} 首，已选 {checked} 首"
        )

    def _select_visible(self, _checked: bool = False) -> None:
        """勾选当前过滤结果中的全部曲谱。"""
        rows = [
            self._proxy.mapToSource(self._proxy.index(row, 0)).row()
            for row in range(self._proxy.rowCount())
        ]
        self._model.set_checked_rows(rows, True)
        self._update_counts()

    def _clear_selection(self, _checked: bool = False) -> None:
        """清空全部勾选。"""
        self._model.clear_checks()
        self._update_counts()

    def _choose_output_dir(self) -> None:
        """选择输出目录。"""
        selected = QFileDialog.getExistingDirectory(
            self,
            "选择导入目录",
            str(self._output_dir),
        )
        if selected:
            self._output_dir = Path(selected)
            self._output_edit.setText(selected)

    def _start_import(self, _checked: bool = False) -> None:
        """启动批量导入。"""
        songs = self._model.checked_songs()
        if not songs:
            QMessageBox.information(
                self,
                "未选择曲谱",
                "请先勾选要导入的曲谱。",
            )
            return

        output_text = self._output_edit.text().strip()
        if not output_text:
            QMessageBox.warning(self, "输出目录为空", "请选择导入目录。")
            return
        output_dir = Path(output_text).expanduser()
        if len(songs) > 50:
            answer = QMessageBox.question(
                self,
                "确认导入",
                f"将导入 {len(songs)} 首曲谱，可能需要一些时间。是否继续？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return

        self._pending_songs = songs
        self._cancel_requested = False
        self._close_after_import = False
        self._set_importing(True, len(songs))
        self._import_worker = _ImportWorker(
            songs,
            output_dir,
            str(self._format_combo.currentData() or "abc"),
            self._overwrite_check.isChecked(),
            self,
        )
        self._import_worker.progress.connect(self._on_import_progress)
        self._import_worker.finished_ok.connect(self._on_import_finished)
        self._import_worker.start()

    def _on_import_progress(
        self,
        current: int,
        total: int,
        title: str,
    ) -> None:
        """刷新导入进度。

        Args:
            current: 已完成数量。
            total: 总数。
            title: 当前曲谱标题。
        """
        self._progress.setRange(0, total)
        self._progress.setValue(current)
        self._status_label.setText(f"正在导入 {current}/{total}：{title}")

    def _on_import_finished(self, paths: object, failures: object) -> None:
        """导入线程结束。

        Args:
            paths: 成功写入的路径列表。
            failures: ``(歌曲, 原因)`` 列表。
        """
        imported_paths = [Path(path) for path in paths]  # type: ignore[union-attr]
        issues = list(failures)  # type: ignore[arg-type]
        worker = self._import_worker
        if worker is not None:
            worker.wait(5000)
        self._import_worker = None
        self._set_importing(False, 0)

        if self._close_after_import:
            super().reject()
            return

        if imported_paths:
            common_instrument = ""
            if not self._cancel_requested:
                instruments = {song.instrument for song in self._pending_songs}
                if len(instruments) == 1:
                    common_instrument = next(iter(instruments))
            self.songs_imported.emit(imported_paths, common_instrument)
            self._show_summary(imported_paths, issues)
            self.accept()
            return

        self._show_summary(imported_paths, issues)

    def _show_summary(
        self,
        imported_paths: list[Path],
        issues: list[tuple[Gw2mbSong, str]],
    ) -> None:
        """显示导入结果。

        Args:
            imported_paths: 成功路径。
            issues: 失败或跳过原因。
        """
        lines = [f"成功导入：{len(imported_paths)} 首"]
        if issues:
            lines.append(f"跳过或失败：{len(issues)} 首")
            for song, reason in issues[:5]:
                lines.append(f"- {song.display_title}：{reason}")
            if len(issues) > 5:
                lines.append(f"- 其余 {len(issues) - 5} 首已省略")
        message = "\n".join(lines)
        if issues and not imported_paths:
            QMessageBox.warning(self, "导入失败", message)
        elif issues:
            QMessageBox.warning(self, "部分曲谱未导入", message)
        else:
            QMessageBox.information(self, "导入完成", message)

    def _set_controls_enabled(self, enabled: bool) -> None:
        """启用或禁用普通操作控件。

        Args:
            enabled: 是否启用。
        """
        for widget in (
            self._instrument_combo,
            self._search_edit,
            self._table,
            self._select_all_button,
            self._clear_button,
            self._output_edit,
            self._format_combo,
            self._overwrite_check,
            self._import_button,
        ):
            widget.setEnabled(enabled)

    def _set_importing(self, importing: bool, total: int) -> None:
        """切换导入中状态。

        Args:
            importing: 是否正在导入。
            total: 本次导入总数。
        """
        self._set_controls_enabled(not importing)
        self._cancel_button.setEnabled(True)
        self._progress.setVisible(importing)
        if importing:
            self._progress.setRange(0, total)
            self._progress.setValue(0)
            self._import_button.setText("导入中...")
            self._cancel_button.setText("取消导入")
        else:
            self._import_button.setText("导入选中")
            self._cancel_button.setText("取消")

    def _on_cancel_clicked(self, _checked: bool = False) -> None:
        """取消导入或关闭对话框。"""
        if self._import_worker is not None and self._import_worker.isRunning():
            self._cancel_requested = True
            self._import_worker.requestInterruption()
            self._status_label.setText("正在取消导入...")
            self._cancel_button.setEnabled(False)
            return
        self.reject()

    def reject(self) -> None:
        """关闭前确保后台线程已经结束。"""
        if self._load_worker is not None and self._load_worker.isRunning():
            self._status_label.setText("正在解析归档，请稍候...")
            return
        if self._import_worker is not None and self._import_worker.isRunning():
            self._close_after_import = True
            self._cancel_requested = True
            self._import_worker.requestInterruption()
            self._status_label.setText("正在取消导入...")
            return
        super().reject()

    def closeEvent(self, event: object) -> None:
        """防止在后台任务运行时销毁窗口。

        Args:
            event: 关闭事件。
        """
        if self._load_worker is not None and self._load_worker.isRunning():
            self._status_label.setText("正在解析归档，请稍候...")
            event.ignore()  # type: ignore[attr-defined]
            return
        if self._import_worker is not None and self._import_worker.isRunning():
            self._close_after_import = True
            self._cancel_requested = True
            self._import_worker.requestInterruption()
            self._status_label.setText("正在取消导入...")
            event.ignore()  # type: ignore[attr-defined]
            return
        super().closeEvent(event)  # type: ignore[arg-type]