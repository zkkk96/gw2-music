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
    from PySide6.QtCore import QLibraryInfo, QSettings, QTranslator
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication, QMessageBox

    from core.errors import SongLoadError
    from core.paths import resource_path
    from core.preview import PreviewError, build_preview_score, write_preview_midi
    from core.song_loader import load_song
    from ui.icon import app_icon
    from ui.main_window import MainWindow
    from ui.style import CLAUDE_STYLESHEET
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


def _sample_song_path() -> Path:
    """返回打包内置的第一首示例曲谱。

    Returns:
        ABC 曲谱路径。

    Raises:
        SongLoadError: 没有找到示例曲谱。
    """
    sample_dir = resource_path("songs/gw2mb")
    candidates = sorted(sample_dir.glob("*.abc")) if sample_dir.is_dir() else []
    if not candidates:
        raise SongLoadError(f"没有找到内置示例曲谱: {sample_dir}")
    return candidates[0]


def _run_self_test(application: QApplication) -> int:
    """在临时设置中构造主窗口，用于验证打包结果。

    Args:
        application: QApplication。

    Returns:
        退出码。
    """
    if application.windowIcon().isNull():
        print("SELF_TEST_FAILED: window icon not loaded", file=sys.stderr)
        return 1

    with tempfile.TemporaryDirectory() as temp_dir:
        settings = QSettings(
            str(Path(temp_dir) / "settings.ini"),
            QSettings.Format.IniFormat,
        )
        window = MainWindow(
            settings=settings,
            enable_global_hotkeys=False,
        )
        application.processEvents()

        try:
            song = load_song(_sample_song_path())
            if not song.notes:
                print("SELF_TEST_FAILED: sample ABC has no notes", file=sys.stderr)
                return 1
            preview_score = build_preview_score(song.notes, song.title)
            write_preview_midi(preview_score, Path(temp_dir) / "preview.mid")
        except (SongLoadError, PreviewError, OSError) as exc:
            print(f"SELF_TEST_FAILED: {exc}", file=sys.stderr)
            return 1

        window.close()
        application.processEvents()
    print("SELF_TEST_OK")
    return 0


def _set_taskbar_identity() -> None:
    """设置 Windows 任务栏应用 ID。

    Windows 通过 AppUserModelID 识别任务栏按钮。显式设置后，任务栏会使用
    本程序的图标，而不是按可执行文件路径缓存的其他图标。

    该调用失败不影响程序运行，只在标准错误输出提示。
    """
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "GW2Music.App"
        )
    except (AttributeError, OSError) as exc:
        print(f"提示: 无法设置任务栏应用 ID: {exc}", file=sys.stderr)


def _install_chinese_translations(application: QApplication) -> None:
    """加载 Qt 自带的中文翻译。

    让 QMessageBox 的“是/否/取消”等标准按钮显示为中文。
    翻译器挂在 application 上，保证安装后不会被回收。

    Args:
        application: QApplication。
    """
    translator = QTranslator(application)
    translations_dir = QLibraryInfo.path(
        QLibraryInfo.LibraryPath.TranslationsPath
    )
    if translator.load("qtbase_zh_CN", translations_dir):
        application.installTranslator(translator)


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
    _set_taskbar_identity()
    application = QApplication.instance() or QApplication([sys.argv[0]])
    application.setApplicationName("GW2 Music")
    application.setApplicationDisplayName("GW2 Music")
    application.setStyle("Fusion")
    application.setFont(QFont("Microsoft YaHei UI", 10))
    application.setStyleSheet(CLAUDE_STYLESHEET)
    application.setWindowIcon(app_icon())
    _install_chinese_translations(application)

    if args.self_test:
        return _run_self_test(application)

    try:
        window = MainWindow()
    except Exception as exc:  # noqa: BLE001 - 启动失败时给出可读提示
        QMessageBox.critical(None, "启动失败", str(exc))
        return 1
    window.show()
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())