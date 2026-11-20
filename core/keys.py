"""按键名称、虚拟键码与组合键模型。

本模块不依赖任何 UI，供键位设置界面、命令行播放器和测试共用。

约定:

- 键名使用 Windows 习惯的英文名称，例如 ``1``、``A``、``F1``、``Num1``、``PageUp``。
- 修饰键固定按 ``Ctrl``、``Alt``、``Shift`` 的顺序保存和显示。
- JSON 中保存规范键名，不保存本地化显示名。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

MODIFIER_ORDER: tuple[str, ...] = ("Ctrl", "Alt", "Shift")

# 发送修饰键时使用左右通用的虚拟键码，MapVirtualKey 会映射到左侧按键。
MODIFIER_VK: dict[str, int] = {
    "Ctrl": 0x11,
    "Alt": 0x12,
    "Shift": 0x10,
}

_MODIFIER_ALIASES: dict[str, str] = {
    "CTRL": "Ctrl",
    "CONTROL": "Ctrl",
    "ALT": "Alt",
    "SHIFT": "Shift",
}


class KeyChordError(ValueError):
    """按键名称或组合键不合法。"""


def _build_key_name_to_vk() -> dict[str, int]:
    """构建规范键名到虚拟键码的映射。

    Returns:
        键名到虚拟键码的字典。
    """
    mapping: dict[str, int] = {}

    for digit in "0123456789":
        mapping[digit] = ord(digit)

    for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        mapping[letter] = ord(letter)

    for index in range(1, 25):
        # VK_F1 = 0x70
        mapping[f"F{index}"] = 0x6F + index

    mapping.update(
        {
            "Backspace": 0x08,
            "Tab": 0x09,
            "Enter": 0x0D,
            "Esc": 0x1B,
            "Space": 0x20,
            "PageUp": 0x21,
            "PageDown": 0x22,
            "End": 0x23,
            "Home": 0x24,
            "Left": 0x25,
            "Up": 0x26,
            "Right": 0x27,
            "Down": 0x28,
            "Insert": 0x2D,
            "Delete": 0x2E,
            "CapsLock": 0x14,
            "NumLock": 0x90,
            "ScrollLock": 0x91,
            "Num0": 0x60,
            "Num1": 0x61,
            "Num2": 0x62,
            "Num3": 0x63,
            "Num4": 0x64,
            "Num5": 0x65,
            "Num6": 0x66,
            "Num7": 0x67,
            "Num8": 0x68,
            "Num9": 0x69,
            "NumMultiply": 0x6A,
            "NumAdd": 0x6B,
            "NumSeparator": 0x6C,
            "NumSubtract": 0x6D,
            "NumDecimal": 0x6E,
            "NumDivide": 0x6F,
            ";": 0xBA,
            "=": 0xBB,
            ",": 0xBC,
            "-": 0xBD,
            ".": 0xBE,
            "/": 0xBF,
            "`": 0xC0,
            "[": 0xDB,
            "\\": 0xDC,
            "]": 0xDD,
            "'": 0xDE,
        }
    )
    return mapping


KEY_NAME_TO_VK: dict[str, int] = _build_key_name_to_vk()
VK_TO_KEY_NAME: dict[int, str] = {vk: name for name, vk in KEY_NAME_TO_VK.items()}

# 需要同时带 KEYEVENTF_EXTENDEDKEY 的按键。
EXTENDED_VKS: frozenset[int] = frozenset(
    {
        0x21,  # PageUp
        0x22,  # PageDown
        0x23,  # End
        0x24,  # Home
        0x25,  # Left
        0x26,  # Up
        0x27,  # Right
        0x28,  # Down
        0x2D,  # Insert
        0x2E,  # Delete
        0x6F,  # NumDivide
        0x90,  # NumLock
    }
)

_KEY_ALIASES: dict[str, str] = {name.upper(): name for name in KEY_NAME_TO_VK}
_KEY_ALIASES.update(
    {
        "ESCAPE": "Esc",
        "RETURN": "Enter",
        "DEL": "Delete",
        "INS": "Insert",
        "PRIOR": "PageUp",
        "PGUP": "PageUp",
        "NEXT": "PageDown",
        "PGDN": "PageDown",
        "SPACEBAR": "Space",
        "BACKSPACE": "Backspace",
        "NUMPAD0": "Num0",
        "NUMPAD1": "Num1",
        "NUMPAD2": "Num2",
        "NUMPAD3": "Num3",
        "NUMPAD4": "Num4",
        "NUMPAD5": "Num5",
        "NUMPAD6": "Num6",
        "NUMPAD7": "Num7",
        "NUMPAD8": "Num8",
        "NUMPAD9": "Num9",
        "NUMPADMULTIPLY": "NumMultiply",
        "NUMPADADD": "NumAdd",
        "NUMPADSUBTRACT": "NumSubtract",
        "NUMPADDECIMAL": "NumDecimal",
        "NUMPADDIVIDE": "NumDivide",
        "SEMICOLON": ";",
        "EQUALS": "=",
        "COMMA": ",",
        "MINUS": "-",
        "PERIOD": ".",
        "SLASH": "/",
        "BACKTICK": "`",
        "BRACKETLEFT": "[",
        "BACKSLASH": "\\",
        "BRACKETRIGHT": "]",
        "QUOTE": "'",
    }
)

_DISPLAY_KEY_NAMES: dict[str, str] = {
    "Space": "空格",
    "Enter": "回车",
    "Backspace": "退格",
    "Tab": "Tab",
    "Esc": "Esc",
    "Left": "左方向",
    "Up": "上方向",
    "Right": "右方向",
    "Down": "下方向",
    "PageUp": "PageUp",
    "PageDown": "PageDown",
    "Insert": "Insert",
    "Delete": "Delete",
    "Home": "Home",
    "End": "End",
    "Num0": "小键盘0",
    "Num1": "小键盘1",
    "Num2": "小键盘2",
    "Num3": "小键盘3",
    "Num4": "小键盘4",
    "Num5": "小键盘5",
    "Num6": "小键盘6",
    "Num7": "小键盘7",
    "Num8": "小键盘8",
    "Num9": "小键盘9",
    "NumMultiply": "小键盘*",
    "NumAdd": "小键盘+",
    "NumSeparator": "小键盘分隔符",
    "NumSubtract": "小键盘-",
    "NumDecimal": "小键盘.",
    "NumDivide": "小键盘/",
}


def canonicalize_modifier(name: str) -> str:
    """把修饰键名称转换为规范写法。

    Args:
        name: 用户输入或配置中的修饰键名称。

    Returns:
        ``Ctrl``、``Alt`` 或 ``Shift``。

    Raises:
        KeyChordError: 名称不是受支持的修饰键。
    """
    canonical = _MODIFIER_ALIASES.get(name.strip().upper())
    if canonical is None:
        raise KeyChordError(f"不支持的修饰键: {name!r}")
    return canonical


def canonicalize_key_name(name: str) -> str:
    """把按键名称转换为规范写法。

    Args:
        name: 用户输入或配置中的按键名称，大小写不敏感。

    Returns:
        规范键名，例如 ``A``、``F1``、``Num1``。

    Raises:
        KeyChordError: 无法识别的按键名称。
    """
    text = name.strip()
    if not text:
        raise KeyChordError("按键名称不能为空")

    if text in KEY_NAME_TO_VK:
        return text

    canonical = _KEY_ALIASES.get(text.upper())
    if canonical is None:
        raise KeyChordError(f"不支持的按键: {name!r}")
    return canonical


def key_name_from_vk(vk: int) -> str | None:
    """把虚拟键码转换为规范键名。

    Args:
        vk: Windows 虚拟键码。

    Returns:
        规范键名；未知键码返回 None。
    """
    return VK_TO_KEY_NAME.get(vk)


def display_key_name(name: str) -> str:
    """把规范键名转换为适合界面显示的文本。

    Args:
        name: 规范键名。

    Returns:
        本地化显示名；没有特殊显示名时返回原键名。
    """
    return _DISPLAY_KEY_NAMES.get(name, name)


@dataclass(frozen=True)
class KeyChord:
    """一个按键组合，例如 ``1`` 或 ``Ctrl+Shift+F1``。"""

    key: str
    modifiers: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """规范化键名与修饰键顺序。

        Raises:
            KeyChordError: 键名或修饰键不合法。
        """
        canonical_key = canonicalize_key_name(self.key)
        canonical_modifiers: list[str] = []
        for modifier in self.modifiers:
            canonical_modifier = canonicalize_modifier(modifier)
            if canonical_modifier in canonical_modifiers:
                raise KeyChordError(f"重复的修饰键: {canonical_modifier}")
            canonical_modifiers.append(canonical_modifier)
        canonical_modifiers.sort(key=MODIFIER_ORDER.index)

        object.__setattr__(self, "key", canonical_key)
        object.__setattr__(self, "modifiers", tuple(canonical_modifiers))

    @property
    def vk(self) -> int:
        """返回主键的虚拟键码。"""
        return KEY_NAME_TO_VK[self.key]

    @property
    def is_extended(self) -> bool:
        """主键是否需要扩展键标志。"""
        return self.vk in EXTENDED_VKS

    @property
    def display(self) -> str:
        """返回适合界面显示的文本。"""
        parts = [*self.modifiers, display_key_name(self.key)]
        return "+".join(parts)

    @property
    def modifier_vks(self) -> tuple[int, ...]:
        """返回需要按下的修饰键虚拟键码。"""
        return tuple(MODIFIER_VK[modifier] for modifier in self.modifiers)

    def press_plan(self) -> tuple[tuple[int, bool], ...]:
        """返回按下顺序，格式为 ``(虚拟键码, 是否扩展键)``。

        Returns:
            先修饰键、后主键的按下计划。
        """
        plan: list[tuple[int, bool]] = [
            (MODIFIER_VK[modifier], False) for modifier in self.modifiers
        ]
        plan.append((self.vk, self.is_extended))
        return tuple(plan)

    def release_plan(self) -> tuple[tuple[int, bool], ...]:
        """返回释放顺序，格式为 ``(虚拟键码, 是否扩展键)``。

        Returns:
            先主键、后修饰键（逆序）的释放计划。
        """
        plan: list[tuple[int, bool]] = [(self.vk, self.is_extended)]
        plan.extend((MODIFIER_VK[modifier], False) for modifier in reversed(self.modifiers))
        return tuple(plan)

    def to_dict(self) -> dict[str, object]:
        """转换为可写入 JSON 的字典。

        Returns:
            包含 ``key`` 与 ``modifiers`` 的字典。
        """
        return {"key": self.key, "modifiers": list(self.modifiers)}

    @classmethod
    def from_dict(cls, data: object) -> "KeyChord":
        """从 JSON 字典创建组合键。

        Args:
            data: 包含 ``key`` 与可选 ``modifiers`` 的字典。

        Returns:
            解析后的组合键。

        Raises:
            KeyChordError: 数据结构或内容不合法。
        """
        if not isinstance(data, dict):
            raise KeyChordError("组合键必须是 JSON 对象")

        key = data.get("key")
        if not isinstance(key, str):
            raise KeyChordError("组合键缺少字符串字段 key")

        modifiers_raw = data.get("modifiers", [])
        if not isinstance(modifiers_raw, list) or any(
            not isinstance(item, str) for item in modifiers_raw
        ):
            raise KeyChordError("modifiers 必须是字符串数组")

        return cls(key=key, modifiers=tuple(modifiers_raw))


def parse_chord(text: str) -> KeyChord:
    """解析文本形式的组合键，例如 ``Ctrl+Shift+1``。

    Args:
        text: 组合键文本。

    Returns:
        解析后的 KeyChord。

    Raises:
        KeyChordError: 文本为空、格式错误或包含未知按键。
    """
    stripped = text.strip()
    if not stripped:
        raise KeyChordError("组合键不能为空")

    parts = [part.strip() for part in stripped.split("+")]
    if any(not part for part in parts):
        raise KeyChordError(f"组合键格式错误: {text!r}")

    *modifier_parts, key_part = parts
    return KeyChord(key=key_part, modifiers=tuple(modifier_parts))


def format_chords(chords: Iterable[KeyChord]) -> str:
    """把多个组合键格式化为一行文本。

    Args:
        chords: 组合键序列。

    Returns:
        以逗号分隔的显示文本。
    """
    return ", ".join(chord.display for chord in chords)