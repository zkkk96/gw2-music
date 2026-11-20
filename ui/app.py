"""GW2 Music 图形界面入口。

运行:
    .venv\\Scripts\\python.exe ui/app.py
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

try:
    from PySide6.QtCore import QSettings
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication, QMessageBox

    from core.errors import SongLoadError
    from core.instrument import (
        InstrumentProfile,
        InstrumentProfileError,
        load_profiles,
    )
    from core.paths import resource_path
    from core.preview import PreviewError, build_preview_score, write_preview_midi
    from core.song_loader import load_song
    from ui.main_window import MainWindow
except ImportError as _import_error:
    if __name__ == "__main__":
        print(
            "错误: 缺少 PySide6 或项目依赖。请使用项目虚拟环境：\n"
            "  .venv\\Scripts\\python.exe -m pip install -r requirements.txt",
            file=sys.stderr,
        )
        raise SystemExit(1) from _import_error
    raise


def build_argument_parser() -> argparse.ArgumentParser:
    """创建入口参数解析器。

    Returns:
        参数解析器。
    """
    parser = argparse.ArgumentParser(description="GW2 Music")
    parser.add_argument(
        "--self-test",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    return parser


def _run_self_test(
    application: QApplication,
    profiles: dict[str, InstrumentProfile],
) -> int:
    """在临时设置中构造主窗口，用于验证打包结果。

    Args:
        application: QApplication。
        profiles: 乐器配置。

    Returns:
        退出码。
    """
    with tempfile.TemporaryDirectory() as temp_dir:
        settings = QSettings(
            str(Path(temp_dir) / "settings.ini"),
            QSettings.Format.IniFormat,
        )
        window = MainWindow(
            profiles,
            settings=settings,
            enable_global_hotkeys=False,
        )
        application.processEvents()

        try:
            demo_path = resource_path("examples/demo_scale.mid")
            parsed = load_song(demo_path)
            if not parsed.notes:
                print("SELF_TEST_FAILED: demo MIDI has no notes", file=sys.stderr)
                return 1
            preview_score = build_preview_score(parsed.notes, "Self Test")
            write_preview_midi(preview_score, Path(temp_dir) / "preview.mid")
        except (SongLoadError, PreviewError, OSError) as exc:
            print(f"SELF_TEST_FAILED: {exc}", file=sys.stderr)
            return 1

        window.close()
        application.processEvents()
    print("SELF_TEST_OK")
    return 0


def main(argv: list[str] | None = None) -> int:
    """启动图形界面。

    Args:
        argv: 参数列表；为 None 时使用 sys.argv。

    Returns:
        进程退出码。
    """
    if sys.platform != "win32":
        print("错误: 本工具只支持 Windows。", file=sys.stderr)
        return 1

    args = build_argument_parser().parse_args(argv)
    application = QApplication.instance() or QApplication([sys.argv[0]])
    application.setApplicationName("GW2 Music")
    application.setApplicationDisplayName("GW2 Music")
    application.setStyle("Fusion")
    application.setFont(QFont("Microsoft YaHei UI", 10))

    try:
        profiles = load_profiles()
    except InstrumentProfileError as exc:
        if args.self_test:
            print(f"SELF_TEST_FAILED: {exc}", file=sys.stderr)
        else:
            QMessageBox.critical(None, "乐器配置错误", str(exc))
        return 1

    if args.self_test:
        return _run_self_test(application, profiles)

    window = MainWindow(profiles)
    window.show()
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())