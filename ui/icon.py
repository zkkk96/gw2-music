"""应用图标加载。

打包后图标位于 PyInstaller 的临时资源目录，这里统一通过
``core.paths.resource_path`` 定位，开发环境和打包环境共用同一套代码。
"""

from __future__ import annotations

from PySide6.QtGui import QIcon

from core.paths import resource_path

_ICON_CANDIDATES = ("assets/icon.ico", "assets/icon.png")


def app_icon() -> QIcon:
    """返回应用图标。

    优先使用多尺寸 ICO，读取失败时退回 PNG；都不可用时返回空图标。

    Returns:
        QIcon 实例。
    """
    for relative in _ICON_CANDIDATES:
        path = resource_path(relative)
        if not path.exists():
            continue
        icon = QIcon(str(path))
        if not icon.isNull():
            return icon
    return QIcon()