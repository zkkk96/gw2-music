"""gw2mb 导入对话框的表格模型与过滤测试。"""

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
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from core.gw2mb_parser import Gw2mbSong
    from ui.gw2mb_import_dialog import (
        Gw2mbFilterProxyModel,
        Gw2mbSongTableModel,
    )

    _IMPORT_ERROR: Exception | None = None
except ImportError as exc:
    _IMPORT_ERROR = exc


def _song(
    archive_id: str,
    instrument: str,
    title: str,
    transcriber: str = "tester",
) -> "Gw2mbSong":
    """构造测试歌曲。

    Args:
        archive_id: 归档 id。
        instrument: 来源乐器。
        title: 标题。
        transcriber: 转录者。

    Returns:
        歌曲对象。
    """
    return Gw2mbSong(
        archive_id=archive_id,
        instrument=instrument,
        title=title,
        transcriber=transcriber,
        updated="2026-12-01 00:00",
        meter="1/4",
        tempo=100,
        body="C D E",
    )


@unittest.skipIf(_IMPORT_ERROR is not None, f"缺少 Qt 依赖: {_IMPORT_ERROR}")
class Gw2mbTableModelTests(unittest.TestCase):
    """表格模型与过滤代理测试。"""

    @classmethod
    def setUpClass(cls) -> None:
        """创建 QApplication。"""
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        """准备模型和代理。"""
        self.model = Gw2mbSongTableModel()
        self.model.set_songs(
            [
                _song("1", "harp", "Harp Song"),
                _song("2", "flute", "Flute Song", "flutist"),
                _song("3", "bell2", "Bell Song"),
            ]
        )
        self.proxy = Gw2mbFilterProxyModel()
        self.proxy.setSourceModel(self.model)

    def test_columns_and_display(self) -> None:
        """列数、表头和单元格文本正确。"""
        self.assertEqual(self.model.rowCount(), 3)
        self.assertEqual(self.model.columnCount(), 6)
        self.assertEqual(
            self.model.headerData(
                2,
                Qt.Orientation.Horizontal,
                Qt.ItemDataRole.DisplayRole,
            ),
            "来源乐器",
        )
        self.assertEqual(
            self.model.data(
                self.model.index(0, 1),
                Qt.ItemDataRole.DisplayRole,
            ),
            "Harp Song",
        )
        self.assertEqual(
            self.model.data(
                self.model.index(0, 2),
                Qt.ItemDataRole.DisplayRole,
            ),
            "竖琴",
        )

    def test_check_state_and_selection(self) -> None:
        """勾选状态可修改并返回选中歌曲。"""
        index = self.model.index(1, 0)
        changed = self.model.setData(
            index,
            Qt.CheckState.Checked,
            Qt.ItemDataRole.CheckStateRole,
        )
        self.assertTrue(changed)
        self.assertEqual(self.model.checked_count(), 1)
        selected = self.model.checked_songs()
        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0].archive_id, "2")

        self.model.clear_checks()
        self.assertEqual(self.model.checked_count(), 0)

    def test_filter_by_instrument_and_keyword(self) -> None:
        """按乐器和关键字过滤。"""
        self.proxy.set_instrument("flute")
        self.assertEqual(self.proxy.rowCount(), 1)
        source = self.proxy.mapToSource(self.proxy.index(0, 0))
        self.assertEqual(self.model.song_at(source.row()).archive_id, "2")

        self.proxy.set_instrument("")
        self.proxy.set_keyword("bell")
        self.assertEqual(self.proxy.rowCount(), 1)
        source = self.proxy.mapToSource(self.proxy.index(0, 0))
        self.assertEqual(self.model.song_at(source.row()).archive_id, "3")


if __name__ == "__main__":
    unittest.main()