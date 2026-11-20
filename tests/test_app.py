"""ui.app 入口自检测试。"""

from __future__ import annotations

import io
import os
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

try:
    from PySide6.QtWidgets import QApplication

    from ui.app import main

    _IMPORT_ERROR: Exception | None = None
except ImportError as exc:
    _IMPORT_ERROR = exc


@unittest.skipIf(_IMPORT_ERROR is not None, f"依赖未安装: {_IMPORT_ERROR}")
class AppSelfTest(unittest.TestCase):
    """打包入口自检。"""

    @classmethod
    def setUpClass(cls) -> None:
        """创建 QApplication。"""
        cls.app = QApplication.instance() or QApplication([])

    def test_self_test(self) -> None:
        """入口自检应构造主窗口并正常退出。"""
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main(["--self-test"])
        self.assertEqual(code, 0, stderr.getvalue())
        self.assertIn("SELF_TEST_OK", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()