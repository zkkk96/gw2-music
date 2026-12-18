"""ui.paste_import_dialog 的测试。"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

try:
    from PySide6.QtWidgets import QApplication

    from ui.paste_import_dialog import PasteImportDialog

    _IMPORT_ERROR: Exception | None = None
except ImportError as exc:
    _IMPORT_ERROR = exc

_SAMPLE_XML = """<?xml version="1.0" encoding="utf-8"?>
<song>
    <title>XML Song</title>
    <user>Tester</user>
    <instrument>harp</instrument>
    <tempo>120</tempo>
    <meter>1/4</meter>
    <melody>C D E F</melody>
</song>
"""


@unittest.skipIf(_IMPORT_ERROR is not None, f"依赖未安装: {_IMPORT_ERROR}")
class PasteImportDialogTests(unittest.TestCase):
    """粘贴导入对话框测试。"""

    @classmethod
    def setUpClass(cls) -> None:
        """创建 QApplication。"""
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        """创建临时输出目录和对话框。"""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.dialog = PasteImportDialog(output_dir=self.root)

    def tearDown(self) -> None:
        """关闭对话框并清理目录。"""
        self.dialog.close()
        self.dialog.deleteLater()
        self.app.processEvents()
        self.temp_dir.cleanup()

    def test_parse_pasted_notation(self) -> None:
        """记谱模式应使用填写的元数据。"""
        self.dialog.content_edit.setPlainText("C D E F")
        self.dialog.title_edit.setText("Pasted Song")
        self.dialog.meter_combo.setCurrentText("1/2")
        self.dialog.tempo_spin.setValue(90)

        self.dialog._on_parse_clicked()

        self.assertIsNotNone(self.dialog._parsed)
        self.assertEqual(self.dialog._parsed.title, "Pasted Song")
        self.assertEqual(self.dialog._parsed.meter, "1/2")
        self.assertEqual(self.dialog._parsed.tempo, 90)
        self.assertTrue(self.dialog.import_button.isEnabled())
        self.assertIn("音符：4", self.dialog.preview_label.text())

    def test_parse_blishhud_xml(self) -> None:
        """XML 模式应自动读取元数据并禁用输入框。"""
        self.dialog.content_edit.setPlainText(_SAMPLE_XML)

        self.dialog._on_parse_clicked()

        self.assertIsNotNone(self.dialog._parsed)
        self.assertEqual(self.dialog._parsed.title, "XML Song")
        self.assertEqual(self.dialog._parsed.transcriber, "Tester")
        self.assertFalse(self.dialog.title_edit.isEnabled())
        self.assertEqual(self.dialog.title_edit.text(), "XML Song")
        self.assertIn("已识别为 BlishHUD XML", self.dialog.format_label.text())

    def test_import_writes_file(self) -> None:
        """导入应写出 ABC 并发出路径信号。"""
        paths: list[str] = []
        self.dialog.song_imported.connect(paths.append)
        self.dialog.content_edit.setPlainText("C D E F")
        self.dialog.title_edit.setText("Imported Song")
        self.dialog._on_parse_clicked()

        self.dialog._on_import_clicked()

        self.assertEqual(len(paths), 1)
        path = Path(paths[0])
        self.assertTrue(path.exists())
        self.assertEqual(path.suffix, ".abc")
        self.assertIn("T:Imported Song", path.read_text(encoding="utf-8"))

    def test_invalid_content_shows_error(self) -> None:
        """无法解析的内容应显示错误并禁用导入。"""
        self.dialog.content_edit.setPlainText("   ")
        self.dialog._on_parse_clicked()

        self.assertIsNone(self.dialog._parsed)
        self.assertFalse(self.dialog.import_button.isEnabled())
        self.assertIn("解析失败", self.dialog.preview_label.text())

    def test_non_harp_xml_is_rejected(self) -> None:
        """非竖琴 XML 应在预览阶段被拒绝。"""
        text = _SAMPLE_XML.replace("<instrument>harp</instrument>", "<instrument>lute</instrument>")
        self.dialog.content_edit.setPlainText(text)
        self.dialog._on_parse_clicked()

        self.assertIsNone(self.dialog._parsed)
        self.assertIn("只支持竖琴", self.dialog.preview_label.text())


if __name__ == "__main__":
    unittest.main()