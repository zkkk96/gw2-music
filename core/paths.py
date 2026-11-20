"""运行时路径。

开发环境下资源位于项目目录；PyInstaller 打包后：
    - 只读资源从 ``sys._MEIPASS`` 读取；
    - 用户配置优先放在 exe 同级的 profiles 目录，不可写时回退到 APPDATA。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def is_frozen() -> bool:
    """返回当前是否运行在 PyInstaller 打包环境中。"""
    return bool(getattr(sys, "frozen", False))


def project_root() -> Path:
    """返回项目根目录（开发环境）。"""
    return Path(__file__).resolve().parent.parent


def app_dir() -> Path:
    """返回可执行文件所在目录；开发环境返回项目根目录。"""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return project_root()


def bundle_dir() -> Path:
    """返回只读资源目录。

    Returns:
        onefile/onedir 打包后为 ``sys._MEIPASS``，开发环境为项目根目录。
    """
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS", app_dir()))
    return project_root()


def resource_path(relative: str | Path) -> Path:
    """返回打包内只读资源的路径。

    Args:
        relative: 相对资源目录的路径。

    Returns:
        资源路径。
    """
    return bundle_dir() / Path(relative)


def user_data_path(relative: str | Path) -> Path:
    """返回用户可写文件路径。

    Args:
        relative: 相对用户配置目录的路径。

    Returns:
        可写路径；打包后优先使用 exe 同级目录，失败时回退 APPDATA。
    """
    if not is_frozen():
        return project_root() / Path(relative)

    relative_path = Path(relative)
    candidate = app_dir() / relative_path
    try:
        candidate.parent.mkdir(parents=True, exist_ok=True)
        return candidate
    except OSError:
        appdata = os.environ.get("APPDATA")
        if appdata:
            fallback = Path(appdata) / "GW2Music" / relative_path
            try:
                fallback.parent.mkdir(parents=True, exist_ok=True)
                return fallback
            except OSError:
                pass
        return candidate