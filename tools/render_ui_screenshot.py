"""离屏渲染界面截图，用于文档。

运行:
    .venv\\Scripts\\python.exe tools/render_ui_screenshot.py
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

# 使用 Windows 平台插件以加载系统中文字体；截图由 QWidget.grab() 完成，
# 不依赖窗口是否在前台。
os.environ.setdefault("QT_QPA_PLATFORM", "windows")

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from core.instrument import load_profiles  # noqa: E402
from core.keybinds import KeyBindings, default_profile_path  # noqa: E402
from ui.keybind_editor import KeybindEditorWindow  # noqa: E402
from ui.main_window import MainWindow  # noqa: E402


def _save_pixmap(window: object, output_path: Path) -> bool:
    """保存控件截图。

    Args:
        window: 需要渲染的窗口。
        output_path: 输出路径。

    Returns:
        保存成功返回 True。
    """
    pixmap = window.grab()
    if not pixmap.save(str(output_path)):
        print(f"错误: 无法保存截图到 {output_path}", file=sys.stderr)
        return False
    print(f"已保存 {output_path} ({pixmap.width()}x{pixmap.height()})")
    return True


def render_keybind_editor(app: QApplication) -> bool:
    """渲染键位设置界面。

    Args:
        app: QApplication。

    Returns:
        成功返回 True。
    """
    window = KeybindEditorWindow(default_profile_path(), show_startup_dialogs=False)
    window.resize(1000, 720)
    window.show()
    app.processEvents()
    success = _save_pixmap(
        window, _PROJECT_ROOT / "docs" / "ui-keybind-editor.png"
    )
    window.close()
    app.processEvents()
    return success


def render_main_window(app: QApplication) -> bool:
    """渲染主窗口。

    Args:
        app: QApplication。

    Returns:
        成功返回 True。
    """
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        settings = QSettings(
            str(temp_path / "settings.ini"), QSettings.Format.IniFormat
        )
        keybinds_path = _PROJECT_ROOT / "profiles" / "keybinds.json"
        created_keybinds = not keybinds_path.exists()
        if created_keybinds:
            KeyBindings.defaults().save(keybinds_path)

        window = MainWindow(
            load_profiles(),
            keybinds_path=keybinds_path,
            settings=settings,
            enable_global_hotkeys=False,
        )
        window.resize(1240, 860)
        demo_paths = [
            _PROJECT_ROOT / "examples" / "demo_scale.mid",
            _PROJECT_ROOT / "examples" / "demo_twinkle.mid",
        ]
        window._add_playlist_paths(  # noqa: SLF001 - 文档截图工具
            [path for path in demo_paths if path.exists()],
            save=False,
        )
        window.show()
        app.processEvents()
        success = _save_pixmap(
            window, _PROJECT_ROOT / "docs" / "ui-main-window.png"
        )
        window.close()
        app.processEvents()
        if created_keybinds:
            keybinds_path.unlink(missing_ok=True)
        return success


def main() -> int:
    """渲染并保存界面截图。

    Returns:
        进程退出码。
    """
    parser = argparse.ArgumentParser(description="渲染 GW2 Music 界面截图")
    parser.add_argument(
        "--window",
        choices=("all", "keybinds", "main"),
        default="all",
        help="要渲染的窗口，默认 all",
    )
    args = parser.parse_args()

    app = QApplication([sys.argv[0]])
    results: list[bool] = []
    if args.window in ("all", "keybinds"):
        results.append(render_keybind_editor(app))
    if args.window in ("all", "main"):
        results.append(render_main_window(app))
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())