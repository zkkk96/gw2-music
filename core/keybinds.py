"""乐器功能键位的默认值、校验与 JSON 持久化。

功能键位指游戏内乐器实际使用的按键，而不是谱面里的音高。用户可以在游戏
设置里修改这些按键，因此工具必须允许逐项配置。

配置文件默认为项目下的 ``profiles/keybinds.json``，格式见 ``KeyBindings.save``。
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Literal

from core.keys import KeyChord, KeyChordError
from core.paths import user_data_path

Severity = Literal["error", "warning"]


class KeyBindingsError(ValueError):
    """键位配置读取、校验或保存失败。"""


@dataclass(frozen=True)
class BindingFunction:
    """一个可配置的乐器功能。"""

    function_id: str
    group: str
    label: str
    description: str
    default_key: str

    @property
    def default_chord(self) -> KeyChord:
        """返回默认按键组合。"""
        return KeyChord(self.default_key)


@dataclass(frozen=True)
class ValidationIssue:
    """一条键位校验结果。"""

    severity: Severity
    function_id: str | None
    message: str

    @property
    def is_error(self) -> bool:
        """是否为错误级别的问题。"""
        return self.severity == "error"


FUNCTIONS: tuple[BindingFunction, ...] = (
    BindingFunction("note_1", "音阶", "音阶 1 (Do)", "音阶第 1 级，默认对应游戏内按键 1", "1"),
    BindingFunction("note_2", "音阶", "音阶 2 (Re)", "音阶第 2 级，默认对应游戏内按键 2", "2"),
    BindingFunction("note_3", "音阶", "音阶 3 (Mi)", "音阶第 3 级，默认对应游戏内按键 3", "3"),
    BindingFunction("note_4", "音阶", "音阶 4 (Fa)", "音阶第 4 级，默认对应游戏内按键 4", "4"),
    BindingFunction("note_5", "音阶", "音阶 5 (Sol)", "音阶第 5 级，默认对应游戏内按键 5", "5"),
    BindingFunction("note_6", "音阶", "音阶 6 (La)", "音阶第 6 级，默认对应游戏内按键 6", "6"),
    BindingFunction("note_7", "音阶", "音阶 7 (Si)", "音阶第 7 级，默认对应游戏内按键 7", "7"),
    BindingFunction("note_8", "音阶", "音阶 8 (高音 Do)", "音阶第 8 级，默认对应游戏内按键 8", "8"),
    BindingFunction("accidental_1", "变化音", "变化音 1", "第 1 个变化音，默认对应游戏内按键 F1", "F1"),
    BindingFunction("accidental_2", "变化音", "变化音 2", "第 2 个变化音，默认对应游戏内按键 F2", "F2"),
    BindingFunction("accidental_3", "变化音", "变化音 3", "第 3 个变化音，默认对应游戏内按键 F3", "F3"),
    BindingFunction("accidental_4", "变化音", "变化音 4", "第 4 个变化音，默认对应游戏内按键 F4", "F4"),
    BindingFunction("accidental_5", "变化音", "变化音 5", "第 5 个变化音，默认对应游戏内按键 F5", "F5"),
    BindingFunction(
        "octave_down",
        "八度",
        "降八度（标准）",
        "标准乐器：切换到低一个八度，默认 9",
        "9",
    ),
    BindingFunction(
        "octave_up",
        "八度",
        "升八度（标准）",
        "标准乐器：切换到高一个八度，默认 0",
        "0",
    ),
    BindingFunction(
        "octave_toggle",
        "八度",
        "八度切换（长笛）",
        "长笛：用同一个键在八度之间切换，默认 9",
        "9",
    ),
    BindingFunction(
        "stop_playing",
        "八度",
        "停止演奏（长笛）",
        "长笛：停止持续音，默认 0",
        "0",
    ),
)

FUNCTION_BY_ID: dict[str, BindingFunction] = {
    function.function_id: function for function in FUNCTIONS
}

# 标准乐器和长笛使用互斥的八度键位组，这两组之间允许重复键位。
OCTAVE_MODE_BY_FUNCTION: dict[str, str] = {
    "octave_down": "separate",
    "octave_up": "separate",
    "octave_toggle": "toggle",
    "stop_playing": "toggle",
}


def can_share_chord(function_a: str, function_b: str) -> bool:
    """判断两个功能是否可以共用同一个键位。

    标准八度组和长笛八度组互斥，因此跨组重复是允许的；
    其他功能之间不允许重复。

    Args:
        function_a: 功能 ID。
        function_b: 功能 ID。

    Returns:
        允许共用时返回 True。
    """
    group_a = OCTAVE_MODE_BY_FUNCTION.get(function_a)
    group_b = OCTAVE_MODE_BY_FUNCTION.get(function_b)
    return group_a is not None and group_b is not None and group_a != group_b


def _conflict_is_allowed(function_ids: tuple[str, ...]) -> bool:
    """判断一组重复键位是否只是标准/长笛八度组之间的正常重复。

    Args:
        function_ids: 共用同一个键位的功能 ID。

    Returns:
        允许时返回 True。
    """
    groups: list[str] = []
    for function_id in function_ids:
        group = OCTAVE_MODE_BY_FUNCTION.get(function_id)
        if group is None:
            return False
        groups.append(group)
    return len(groups) == len(set(groups))

FUNCTION_GROUPS: tuple[tuple[str, tuple[BindingFunction, ...]], ...] = (
    ("音阶", tuple(function for function in FUNCTIONS if function.group == "音阶")),
    ("变化音", tuple(function for function in FUNCTIONS if function.group == "变化音")),
    ("八度", tuple(function for function in FUNCTIONS if function.group == "八度")),
)

# 这些组合会被系统或游戏优先处理，工具不应发送。
RESERVED_CHORDS: dict[KeyChord, str] = {
    KeyChord("F4", ("Alt",)): "Alt+F4 会关闭窗口",
    KeyChord("Tab", ("Alt",)): "Alt+Tab 会切换窗口",
    KeyChord("Esc", ("Alt",)): "Alt+Esc 会切换窗口",
    KeyChord("Esc", ("Ctrl",)): "Ctrl+Esc 会打开开始菜单",
    KeyChord("Esc", ("Ctrl", "Shift")): "Ctrl+Shift+Esc 会打开任务管理器",
    KeyChord("Space", ("Alt",)): "Alt+Space 会打开窗口菜单",
    KeyChord("Enter", ("Alt",)): "Alt+Enter 常用于切换全屏",
    KeyChord("Delete", ("Ctrl", "Alt")): "Ctrl+Alt+Delete 由系统保留",
}

# 不阻止保存，但提示用户谨慎使用。
SINGLE_KEY_WARNINGS: dict[KeyChord, str] = {
    KeyChord("F10"): "F10 预留给播放急停，建议更换",
    KeyChord("F11"): "F11 常用于切换全屏",
    KeyChord("F12"): "F12 常用于截图",
    KeyChord("Enter"): "回车在游戏中可能打开聊天框",
    KeyChord("Space"): "空格在游戏中通常用于跳跃",
    KeyChord("Tab"): "Tab 在游戏中通常用于切换目标",
    KeyChord("Esc"): "Esc 在游戏中通常用于取消或关闭界面",
}


def validate_chord(chord: KeyChord, function_id: str | None = None) -> list[ValidationIssue]:
    """校验单个组合键是否适合作为乐器键位。

    Args:
        chord: 待校验的组合键。
        function_id: 该组合键所属的功能 ID，仅用于错误信息。

    Returns:
        校验结果列表，可能为空。
    """
    issues: list[ValidationIssue] = []

    reserved_reason = RESERVED_CHORDS.get(chord)
    if reserved_reason is not None:
        issues.append(
            ValidationIssue(
                "error",
                function_id,
                f"键位 {chord.display} 被系统保留：{reserved_reason}",
            )
        )

    if chord.modifiers:
        issues.append(
            ValidationIssue(
                "warning",
                function_id,
                f"键位 {chord.display} 包含修饰键，必须与游戏内设置完全一致，"
                "且可能触发系统快捷键",
            )
        )

    if not chord.modifiers:
        warning = SINGLE_KEY_WARNINGS.get(chord)
        if warning is not None:
            issues.append(ValidationIssue("warning", function_id, f"{chord.display}：{warning}"))

    return issues


def has_errors(issues: Iterable[ValidationIssue]) -> bool:
    """判断校验结果中是否包含错误。

    Args:
        issues: 校验结果。

    Returns:
        存在至少一个错误时返回 True。
    """
    return any(issue.is_error for issue in issues)


class KeyBindings:
    """一组乐器功能键位配置。"""

    SCHEMA_VERSION = 1

    def __init__(
        self,
        bindings: dict[str, KeyChord],
        profile_name: str = "default",
        source_path: Path | None = None,
        load_warnings: Iterable[str] = (),
    ) -> None:
        """初始化键位配置。

        Args:
            bindings: 功能 ID 到组合键的映射。
            profile_name: 配置名称，写入 JSON。
            source_path: 配置来源文件路径。
            load_warnings: 读取阶段产生的非致命警告。

        Raises:
            KeyBindingsError: 存在未知功能 ID。
        """
        unknown_ids = sorted(set(bindings) - set(FUNCTION_BY_ID))
        if unknown_ids:
            raise KeyBindingsError(f"未知功能 ID: {', '.join(unknown_ids)}")

        self._bindings: dict[str, KeyChord] = dict(bindings)
        self.profile_name = profile_name
        self.source_path = source_path
        self.load_warnings = list(load_warnings)

        # 新增功能时，旧配置自动补默认值。
        for function in FUNCTIONS:
            if function.function_id not in self._bindings:
                self._bindings[function.function_id] = function.default_chord

    @classmethod
    def defaults(cls) -> "KeyBindings":
        """创建默认键位配置。

        Returns:
            使用默认键位的 KeyBindings。
        """
        return cls({function.function_id: function.default_chord for function in FUNCTIONS})

    @classmethod
    def load(cls, path: Path) -> "KeyBindings":
        """从 JSON 文件读取键位配置。

        文件不存在时返回默认配置。

        Args:
            path: 配置文件路径。

        Returns:
            读取后的配置。

        Raises:
            KeyBindingsError: 文件无法读取或内容不合法。
        """
        if not path.exists():
            return cls.defaults()

        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise KeyBindingsError(f"无法读取配置文件 {path}: {exc}") from exc

        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise KeyBindingsError(f"配置文件不是合法 JSON: {exc}") from exc

        return cls.from_dict(data, source_path=path)

    @classmethod
    def from_dict(cls, data: object, source_path: Path | None = None) -> "KeyBindings":
        """从 JSON 字典创建配置。

        Args:
            data: JSON 解析后的数据。
            source_path: 配置来源路径。

        Returns:
            构建后的配置。

        Raises:
            KeyBindingsError: 数据结构或内容不合法。
        """
        if not isinstance(data, dict):
            raise KeyBindingsError("配置根节点必须是 JSON 对象")

        schema_version = data.get("schema_version", cls.SCHEMA_VERSION)
        if schema_version != cls.SCHEMA_VERSION:
            raise KeyBindingsError(
                f"不支持的配置版本: {schema_version!r}，当前支持 {cls.SCHEMA_VERSION}"
            )

        raw_bindings = data.get("bindings")
        if not isinstance(raw_bindings, dict) or not raw_bindings:
            raise KeyBindingsError("配置缺少非空的 bindings 对象")

        unknown_ids = sorted(set(raw_bindings) - set(FUNCTION_BY_ID))
        if unknown_ids:
            raise KeyBindingsError(f"配置包含未知功能 ID: {', '.join(unknown_ids)}")

        bindings: dict[str, KeyChord] = {}
        for function_id, raw_chord in raw_bindings.items():
            try:
                bindings[function_id] = KeyChord.from_dict(raw_chord)
            except KeyChordError as exc:
                label = FUNCTION_BY_ID[function_id].label
                raise KeyBindingsError(f"功能「{label}」的键位无效: {exc}") from exc

        warnings: list[str] = []
        for function in FUNCTIONS:
            if function.function_id not in bindings:
                warnings.append(f"配置缺少「{function.label}」，已使用默认键位 {function.default_key}")

        profile_name_raw = data.get("profile_name", "default")
        profile_name = profile_name_raw if isinstance(profile_name_raw, str) else "default"

        return cls(
            bindings=bindings,
            profile_name=profile_name,
            source_path=source_path,
            load_warnings=warnings,
        )

    def get(self, function_id: str) -> KeyChord:
        """获取指定功能的组合键。

        Args:
            function_id: 功能 ID。

        Returns:
            对应的组合键。

        Raises:
            KeyBindingsError: 功能 ID 不存在。
        """
        try:
            return self._bindings[function_id]
        except KeyError as exc:
            raise KeyBindingsError(f"未知功能 ID: {function_id}") from exc

    def set_binding(self, function_id: str, chord: KeyChord) -> None:
        """设置指定功能的组合键。

        Args:
            function_id: 功能 ID。
            chord: 新的组合键。

        Raises:
            KeyBindingsError: 功能 ID 不存在。
        """
        if function_id not in FUNCTION_BY_ID:
            raise KeyBindingsError(f"未知功能 ID: {function_id}")
        self._bindings[function_id] = chord

    def reset_to_defaults(self) -> None:
        """把所有键位恢复为默认值。"""
        for function in FUNCTIONS:
            self._bindings[function.function_id] = function.default_chord

    def items(self) -> tuple[tuple[BindingFunction, KeyChord], ...]:
        """按界面顺序返回功能与键位。

        Returns:
            功能定义与当前组合键的元组序列。
        """
        return tuple((function, self._bindings[function.function_id]) for function in FUNCTIONS)

    def conflicts(self) -> dict[KeyChord, tuple[str, ...]]:
        """找出被多个功能占用的组合键。

        Returns:
            组合键到功能 ID 列表的映射，仅包含冲突项。
        """
        grouped: dict[KeyChord, list[str]] = {}
        for function in FUNCTIONS:
            chord = self._bindings[function.function_id]
            grouped.setdefault(chord, []).append(function.function_id)

        return {
            chord: tuple(function_ids)
            for chord, function_ids in grouped.items()
            if len(function_ids) > 1
        }

    def find_owner(self, chord: KeyChord, exclude: str | None = None) -> str | None:
        """查找已使用指定组合键的功能。

        Args:
            chord: 待查找的组合键。
            exclude: 排除的功能 ID，通常为正在编辑的功能。

        Returns:
            占用该组合键的功能 ID；没有冲突时返回 None。
        """
        for function in FUNCTIONS:
            if function.function_id == exclude:
                continue
            if self._bindings[function.function_id] == chord:
                return function.function_id
        return None

    def find_conflicting_owner(
        self,
        chord: KeyChord,
        function_id: str,
    ) -> str | None:
        """查找与指定功能不能共用键位的占用者。

        标准八度键和长笛八度键之间允许重复，因此不会被视为冲突。

        Args:
            chord: 待查找的组合键。
            function_id: 正在编辑的功能 ID。

        Returns:
            冲突功能 ID；没有冲突时返回 None。
        """
        for function in FUNCTIONS:
            if function.function_id == function_id:
                continue
            if self._bindings[function.function_id] != chord:
                continue
            if not can_share_chord(function_id, function.function_id):
                return function.function_id
        return None

    def validate(self) -> list[ValidationIssue]:
        """校验全部键位。

        Returns:
            所有错误和警告，错误排在前面。
        """
        issues: list[ValidationIssue] = []

        for function in FUNCTIONS:
            issues.extend(validate_chord(self._bindings[function.function_id], function.function_id))

        for chord, function_ids in self.conflicts().items():
            if _conflict_is_allowed(function_ids):
                continue
            names = "、".join(FUNCTION_BY_ID[function_id].label for function_id in function_ids)
            for function_id in function_ids:
                issues.append(
                    ValidationIssue(
                        "error",
                        function_id,
                        f"键位 {chord.display} 被多个功能占用：{names}",
                    )
                )

        errors = [issue for issue in issues if issue.is_error]
        warnings = [issue for issue in issues if not issue.is_error]
        return errors + warnings

    def to_dict(self) -> dict[str, object]:
        """转换为可写入 JSON 的字典。

        Returns:
            包含版本、配置名和全部键位的字典。
        """
        return {
            "schema_version": self.SCHEMA_VERSION,
            "profile_name": self.profile_name,
            "bindings": {
                function.function_id: self._bindings[function.function_id].to_dict()
                for function in FUNCTIONS
            },
        }

    def snapshot(self) -> dict[str, object]:
        """返回用于比较是否有未保存修改的快照。

        Returns:
            与 ``to_dict`` 内容一致的字典。
        """
        return self.to_dict()

    def save(self, path: Path, update_source: bool = True) -> None:
        """把配置原子写入 JSON 文件。

        Args:
            path: 目标文件路径。
            update_source: 保存成功后是否更新 source_path。

        Raises:
            KeyBindingsError: 存在错误级校验问题或写入失败。
        """
        issues = self.validate()
        if has_errors(issues):
            first_errors = [issue.message for issue in issues if issue.is_error][:3]
            raise KeyBindingsError("键位配置存在错误：\n" + "\n".join(first_errors))

        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(self.to_dict(), ensure_ascii=False, indent=2) + "\n"
            temp_path = path.with_name(path.name + ".tmp")
            temp_path.write_text(payload, encoding="utf-8")
            os.replace(temp_path, path)
        except OSError as exc:
            raise KeyBindingsError(f"无法写入配置文件 {path}: {exc}") from exc

        if update_source:
            self.source_path = path


def default_profile_path() -> Path:
    """返回默认键位配置文件路径。

    Returns:
        项目目录下的 ``profiles/keybinds.json``。
    """
    return user_data_path("profiles/keybinds.json")