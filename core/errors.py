"""曲谱加载相关的共享错误类型。"""

from __future__ import annotations


class SongLoadError(ValueError):
    """曲谱无法读取、格式不支持或没有可播放音符。"""