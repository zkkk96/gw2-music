"""播放控制全局热键配置。"""

from __future__ import annotations

from dataclasses import dataclass

from core.keys import KeyChord, KeyChordError

DEFAULT_PLAY_HOTKEY = KeyChord("F7", ("Ctrl", "Alt"))
DEFAULT_PAUSE_HOTKEY = KeyChord("F8", ("Ctrl", "Alt"))
DEFAULT_STOP_HOTKEY = KeyChord("F10", ("Ctrl", "Alt"))

RESERVED_GLOBAL_CHORDS: dict[KeyChord, str] = {
    KeyChord("Tab", ("Alt",)): "Alt+Tab 用于切换窗口",
    KeyChord("Esc", ("Alt",)): "Alt+Esc 用于切换窗口",
    KeyChord("F4", ("Alt",)): "Alt+F4 用于关闭窗口",
    KeyChord("Esc", ("Ctrl",)): "Ctrl+Esc 用于打开开始菜单",
    KeyChord("Esc", ("Ctrl", "Shift")): "Ctrl+Shift+Esc 用于打开任务管理器",
    KeyChord("Space", ("Alt",)): "Alt+Space 用于打开窗口菜单",
    KeyChord("Delete", ("Ctrl", "Alt")): "Ctrl+Alt+Delete 由系统保留",
}


class HotkeyConfigError(ValueError):
    """快捷键配置不合法。"""


@dataclass(frozen=True)
class HotkeyIssue:
    """一条快捷键校验结果。"""

    severity: str
    message: str

    @property
    def is_error(self) -> bool:
        """是否为错误级别。"""
        return self.severity == "error"


@dataclass(frozen=True)
class HotkeyConfig:
    """播放、暂停/继续和停止的全局热键。"""

    play: KeyChord = DEFAULT_PLAY_HOTKEY
    pause: KeyChord = DEFAULT_PAUSE_HOTKEY
    stop: KeyChord = DEFAULT_STOP_HOTKEY
    enabled: bool = True

    def validate(self) -> list[HotkeyIssue]:
        """校验快捷键组合。

        Returns:
            错误和警告列表。
        """
        issues: list[HotkeyIssue] = []
        entries = (("播放", self.play), ("暂停/继续", self.pause), ("停止", self.stop))

        for index, (name, chord) in enumerate(entries):
            reserved = RESERVED_GLOBAL_CHORDS.get(chord)
            if reserved is not None:
                issues.append(
                    HotkeyIssue("error", f"{name}热键 {chord.display} 不可用：{reserved}")
                )
            if not chord.modifiers:
                issues.append(
                    HotkeyIssue(
                        "warning",
                        f"{name}热键 {chord.display} 没有修饰键，会拦截游戏内同名按键",
                    )
                )
            for other_name, other_chord in entries[index + 1 :]:
                if chord == other_chord:
                    issues.append(
                        HotkeyIssue(
                            "error",
                            f"{name}和{other_name}不能使用同一快捷键 {chord.display}",
                        )
                    )
        return issues

    def to_dict(self) -> dict[str, object]:
        """转换为可序列化的字典。"""
        return {
            "play": self.play.to_dict(),
            "pause": self.pause.to_dict(),
            "stop": self.stop.to_dict(),
            "enabled": self.enabled,
        }

    @classmethod
    def from_dict(cls, data: object) -> "HotkeyConfig":
        """从字典恢复配置。

        Args:
            data: 包含 play、pause、stop 的字典。

        Returns:
            快捷键配置。

        Raises:
            HotkeyConfigError: 数据结构或按键不合法。
        """
        if not isinstance(data, dict):
            raise HotkeyConfigError("快捷键配置必须是 JSON 对象")
        try:
            play = KeyChord.from_dict(data["play"])
            pause = KeyChord.from_dict(data["pause"])
            stop = KeyChord.from_dict(data["stop"])
        except (KeyError, KeyChordError) as exc:
            raise HotkeyConfigError(f"快捷键配置无效: {exc}") from exc
        enabled = data.get("enabled", True)
        if not isinstance(enabled, bool):
            raise HotkeyConfigError("enabled 必须是布尔值")
        return cls(play=play, pause=pause, stop=stop, enabled=enabled)

    def summary(self) -> str:
        """返回适合日志输出的热键说明。"""
        return (
            f"{self.play.display} 播放，"
            f"{self.pause.display} 暂停/继续，"
            f"{self.stop.display} 停止"
        )