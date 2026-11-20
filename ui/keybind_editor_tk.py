"""自定义键位设置界面（Tkinter 原型）。

界面用于把游戏内实际使用的乐器按键录入工具。点击某个键位按钮后按下新键
即可重新绑定，Esc 取消。配置保存到 ``profiles/keybinds.json``。

运行方式:

    py -3 ui/keybind_editor.py

本模块只负责交互，键位模型与校验位于 ``core.keybinds``，便于后续迁移到
PySide6 而不改动核心逻辑。
"""

from __future__ import annotations

import argparse
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from core.keybinds import (  # noqa: E402
    FUNCTION_BY_ID,
    FUNCTION_GROUPS,
    BindingFunction,
    KeyBindings,
    KeyBindingsError,
    ValidationIssue,
    default_profile_path,
    has_errors,
    validate_chord,
)
from core.keys import (  # noqa: E402
    MODIFIER_ORDER,
    KeyChord,
    KeyChordError,
    key_name_from_vk,
)

# Tk 修饰键 keysym 到内部修饰键名称的映射。
MODIFIER_KEYSYMS: dict[str, str] = {
    "Shift_L": "Shift",
    "Shift_R": "Shift",
    "Control_L": "Ctrl",
    "Control_R": "Ctrl",
    "Alt_L": "Alt",
    "Alt_R": "Alt",
}

# Tk keysym 到规范键名的兜底映射。Windows 下优先使用 event.keycode。
KEYSYM_MAP: dict[str, str] = {
    "Return": "Enter",
    "Escape": "Esc",
    "BackSpace": "Backspace",
    "space": "Space",
    "Tab": "Tab",
    "Delete": "Delete",
    "Insert": "Insert",
    "Home": "Home",
    "End": "End",
    "Prior": "PageUp",
    "Next": "PageDown",
    "Left": "Left",
    "Up": "Up",
    "Right": "Right",
    "Down": "Down",
    "KP_0": "Num0",
    "KP_1": "Num1",
    "KP_2": "Num2",
    "KP_3": "Num3",
    "KP_4": "Num4",
    "KP_5": "Num5",
    "KP_6": "Num6",
    "KP_7": "Num7",
    "KP_8": "Num8",
    "KP_9": "Num9",
    "KP_Add": "NumAdd",
    "KP_Subtract": "NumSubtract",
    "KP_Multiply": "NumMultiply",
    "KP_Divide": "NumDivide",
    "KP_Decimal": "NumDecimal",
    "KP_Separator": "NumSeparator",
    "KP_Enter": "Enter",
    "semicolon": ";",
    "equal": "=",
    "comma": ",",
    "minus": "-",
    "period": ".",
    "slash": "/",
    "grave": "`",
    "bracketleft": "[",
    "backslash": "\\",
    "bracketright": "]",
    "apostrophe": "'",
}

# 按住 Shift 时 Tk 会给出符号 keysym，需要还原到物理键。
SHIFTED_SYMBOLS: dict[str, str] = {
    "exclam": "1",
    "at": "2",
    "numbersign": "3",
    "dollar": "4",
    "percent": "5",
    "asciicircum": "6",
    "ampersand": "7",
    "asterisk": "8",
    "parenleft": "9",
    "parenright": "0",
    "underscore": "-",
    "plus": "=",
    "braceleft": "[",
    "braceright": "]",
    "bar": "\\",
    "colon": ";",
    "quotedbl": "'",
    "less": ",",
    "greater": ".",
    "question": "/",
    "asciitilde": "`",
}

COLOR_ERROR = "#B00020"
COLOR_WARNING = "#B26A00"
COLOR_MODIFIED = "#1565C0"
COLOR_DEFAULT = "#666666"


def key_name_from_event(event: tk.Event) -> str | None:
    """从 Tk 按键事件提取规范键名。

    Args:
        event: Tk KeyPress 事件。

    Returns:
        规范键名；无法识别时返回 None。
    """
    vk_name = key_name_from_vk(event.keycode)
    if vk_name is not None:
        return vk_name

    keysym = event.keysym
    mapped = KEYSYM_MAP.get(keysym)
    if mapped is not None:
        return mapped

    if len(keysym) == 1:
        if keysym.isalpha():
            return keysym.upper()
        if keysym.isdigit():
            return keysym
        shifted = SHIFTED_SYMBOLS.get(keysym)
        if shifted is not None:
            return shifted

    return None


class KeybindEditorApp:
    """键位设置窗口。"""

    def __init__(self, root: tk.Tk, profile_path: Path) -> None:
        """初始化窗口并载入配置。

        Args:
            root: Tk 根窗口。
            profile_path: 键位配置文件路径。
        """
        self.root = root
        self.profile_path = profile_path
        self.load_error: str | None = None

        try:
            self.bindings = KeyBindings.load(profile_path)
        except KeyBindingsError as exc:
            self.bindings = KeyBindings.defaults()
            self.load_error = str(exc)

        self.original = self.bindings.snapshot()
        self.capturing: str | None = None
        self.held_modifiers: set[str] = set()
        self.buttons: dict[str, ttk.Button] = {}
        self.status_labels: dict[str, tk.Label] = {}
        self.dirty = False

        self._configure_window()
        self._build_ui()
        self._refresh_all()

        if self.load_error:
            self.root.after(150, self._show_load_error)
        elif self.bindings.load_warnings:
            self.root.after(150, self._show_load_warnings)

    def _configure_window(self) -> None:
        """设置窗口标题、尺寸与主题。"""
        self.root.title("GW2 Music - 键位设置")
        self.root.geometry("980x780")
        self.root.minsize(900, 620)
        try:
            ttk.Style().theme_use("vista")
        except tk.TclError:
            # 非 Windows 或主题不可用时保持默认主题。
            pass
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        """创建全部界面控件。"""
        self._build_header()
        self._build_content()
        self._build_footer()
        self.root.bind("<KeyPress>", self._on_key_press)
        self.root.bind("<KeyRelease>", self._on_key_release)

    def _build_header(self) -> None:
        """创建标题区域。"""
        header = ttk.Frame(self.root, padding=(16, 14, 16, 6))
        header.pack(fill=tk.X)

        ttk.Label(
            header,
            text="键位设置",
            font=("Microsoft YaHei UI", 15, "bold"),
        ).pack(anchor=tk.W)

        ttk.Label(
            header,
            text="请逐项设置为你游戏内的实际键位。默认值：音阶 1-8，变化音 F1-F5，八度 9/0。\n"
            "点击键位按钮后按下新键；Esc 取消。带修饰键的组合必须与游戏内设置完全一致。",
            justify=tk.LEFT,
        ).pack(anchor=tk.W, pady=(4, 0))

    def _build_content(self) -> None:
        """创建键位分组与操作提示。"""
        content = ttk.Frame(self.root, padding=(16, 6))
        content.pack(fill=tk.BOTH, expand=True)
        content.columnconfigure(0, weight=1, uniform="group")
        content.columnconfigure(1, weight=1, uniform="group")
        content.rowconfigure(0, weight=1)

        scale_frame = ttk.LabelFrame(content, text="音阶", padding=(12, 8))
        scale_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        right_frame = ttk.Frame(content)
        right_frame.grid(row=0, column=1, sticky="nsew", padx=(8, 0))

        accidental_frame = ttk.LabelFrame(right_frame, text="变化音", padding=(12, 8))
        accidental_frame.pack(fill=tk.X)

        octave_frame = ttk.LabelFrame(right_frame, text="八度", padding=(12, 8))
        octave_frame.pack(fill=tk.X, pady=(10, 0))

        help_frame = ttk.LabelFrame(right_frame, text="操作提示", padding=(12, 8))
        help_frame.pack(fill=tk.BOTH, expand=True, pady=(10, 0))
        ttk.Label(
            help_frame,
            text="1. 先在游戏设置中确认乐器按键。\n"
            "2. 点击对应键位按钮，按下游戏中使用的键。\n"
            "3. Esc 取消；标准/长笛八度组之外不可重复。\n"
            "4. 保存后运行以下命令测试：\n"
            "   py -3 spike/send_profile_spike.py --functions notes",
            justify=tk.LEFT,
            anchor=tk.NW,
        ).pack(fill=tk.BOTH, expand=True)

        frame_by_group = {
            "音阶": scale_frame,
            "变化音": accidental_frame,
            "八度": octave_frame,
        }
        for group_name, functions in FUNCTION_GROUPS:
            self._build_group(frame_by_group[group_name], group_name, functions)

    def _build_footer(self) -> None:
        """创建状态信息与操作按钮。"""
        footer = ttk.Frame(self.root, padding=(16, 8, 16, 14))
        footer.pack(fill=tk.X)

        self.message_var = tk.StringVar(value="点击任意键位按钮开始修改；鼠标悬停可查看说明。")
        tk.Label(
            footer,
            textvariable=self.message_var,
            anchor=tk.W,
            justify=tk.LEFT,
            fg=COLOR_DEFAULT,
            wraplength=920,
        ).pack(fill=tk.X)

        self.issue_var = tk.StringVar(value="")
        self.issue_label = tk.Label(
            footer,
            textvariable=self.issue_var,
            anchor=tk.W,
            justify=tk.LEFT,
            fg=COLOR_DEFAULT,
            wraplength=920,
        )
        self.issue_label.pack(fill=tk.X, pady=(3, 8))

        button_bar = ttk.Frame(footer)
        button_bar.pack(fill=tk.X)

        ttk.Button(
            button_bar,
            text="恢复默认",
            command=self._reset_to_defaults,
            takefocus=False,
        ).pack(side=tk.LEFT)
        ttk.Button(
            button_bar,
            text="导入",
            command=self._import_profile,
            takefocus=False,
        ).pack(side=tk.LEFT, padx=(8, 0))
        ttk.Button(
            button_bar,
            text="导出",
            command=self._export_profile,
            takefocus=False,
        ).pack(side=tk.LEFT, padx=(8, 0))

        ttk.Button(
            button_bar,
            text="关闭",
            command=self._on_close,
            takefocus=False,
        ).pack(side=tk.RIGHT)
        self.save_button = ttk.Button(
            button_bar,
            text="保存",
            command=self._save,
            takefocus=False,
        )
        self.save_button.pack(side=tk.RIGHT, padx=(0, 8))

    def _build_group(
        self,
        parent: ttk.LabelFrame,
        group_name: str,
        functions: tuple[BindingFunction, ...],
    ) -> None:
        """在分组容器中创建功能行。

        Args:
            parent: 分组容器。
            group_name: 分组名称。
            functions: 该分组下的功能定义。
        """
        for row_index, function in enumerate(functions):
            label = ttk.Label(
                parent,
                text=function.label,
                width=20,
                anchor=tk.W,
            )
            label.grid(row=row_index, column=0, sticky="w", pady=3)

            button = ttk.Button(
                parent,
                text="",
                width=22,
                takefocus=False,
                command=lambda function_id=function.function_id: self._begin_capture(function_id),
            )
            button.grid(row=row_index, column=1, sticky="w", padx=(10, 8), pady=3)

            status = tk.Label(
                parent,
                text="",
                width=8,
                anchor=tk.W,
                fg=COLOR_DEFAULT,
            )
            status.grid(row=row_index, column=2, sticky="w", pady=3)

            self.buttons[function.function_id] = button
            self.status_labels[function.function_id] = status

            # 鼠标悬停时在底部显示功能说明。
            label.bind(
                "<Enter>",
                lambda _event, description=function.description: self._set_message(description),
            )
            button.bind(
                "<Enter>",
                lambda _event, description=function.description: self._set_message(description),
            )

    # ------------------------------------------------------------------
    # 刷新
    # ------------------------------------------------------------------

    def _refresh_all(self) -> None:
        """刷新全部行、校验信息和未保存状态。"""
        issues = self.bindings.validate()
        issues_by_function: dict[str, list[ValidationIssue]] = {}
        for issue in issues:
            if issue.function_id is not None:
                issues_by_function.setdefault(issue.function_id, []).append(issue)

        for function, chord in self.bindings.items():
            self._refresh_row(function, chord, issues_by_function.get(function.function_id, []))

        self._refresh_issue_summary(issues)
        self._refresh_dirty_state()

    def _refresh_row(
        self,
        function: BindingFunction,
        chord: KeyChord,
        issues: list[ValidationIssue],
    ) -> None:
        """刷新单个功能行。

        Args:
            function: 功能定义。
            chord: 当前键位。
            issues: 该功能的校验结果。
        """
        button = self.buttons[function.function_id]
        status = self.status_labels[function.function_id]

        if self.capturing == function.function_id:
            button.configure(text="请按键… (Esc 取消)")
        else:
            button.configure(text=chord.display)

        has_error = any(issue.is_error for issue in issues)
        has_warning = any(not issue.is_error for issue in issues)

        if has_error:
            status.configure(text="错误", fg=COLOR_ERROR)
        elif has_warning:
            status.configure(text="警告", fg=COLOR_WARNING)
        elif chord == function.default_chord:
            status.configure(text="默认", fg=COLOR_DEFAULT)
        else:
            status.configure(text="已修改", fg=COLOR_MODIFIED)

    def _refresh_issue_summary(self, issues: list[ValidationIssue]) -> None:
        """刷新底部校验摘要与保存按钮状态。

        Args:
            issues: 全部校验结果。
        """
        errors = [issue for issue in issues if issue.is_error]
        warnings = [issue for issue in issues if not issue.is_error]

        if errors:
            text = "错误：" + "；".join(issue.message for issue in errors[:2])
            self.issue_label.configure(fg=COLOR_ERROR)
        elif warnings:
            text = "提示：" + "；".join(issue.message for issue in warnings[:2])
            self.issue_label.configure(fg=COLOR_WARNING)
        else:
            text = "键位配置正常。保存后可用 spike/send_profile_spike.py 测试实际发送。"
            self.issue_label.configure(fg=COLOR_DEFAULT)

        if len(errors) > 2:
            text += f"（另有 {len(errors) - 2} 条错误）"
        elif len(warnings) > 2:
            text += f"（另有 {len(warnings) - 2} 条提示）"

        self.issue_var.set(text)
        self.save_button.configure(state="disabled" if errors else "normal")

    def _refresh_dirty_state(self) -> None:
        """根据是否有未保存修改更新窗口标题。"""
        self.dirty = self.bindings.snapshot() != self.original
        suffix = " *" if self.dirty else ""
        self.root.title(f"GW2 Music - 键位设置{suffix}")

    def _set_message(self, text: str) -> None:
        """设置底部状态消息。

        Args:
            text: 消息内容。
        """
        self.message_var.set(text)

    # ------------------------------------------------------------------
    # 按键捕获
    # ------------------------------------------------------------------

    def _begin_capture(self, function_id: str) -> None:
        """进入指定功能的按键捕获状态。

        Args:
            function_id: 要修改的功能 ID。
        """
        if self.capturing == function_id:
            self._cancel_capture()
            return

        if self.capturing is not None:
            self._cancel_capture(silent=True)

        self.capturing = function_id
        self.held_modifiers.clear()
        self.root.focus_force()
        self._refresh_all()

        function = FUNCTION_BY_ID[function_id]
        self._set_message(f"等待按键：{function.label}。按下新键，Esc 取消。")

    def _cancel_capture(self, silent: bool = False) -> None:
        """取消按键捕获。

        Args:
            silent: 为 True 时不更新状态消息。
        """
        previous = self.capturing
        self.capturing = None
        self.held_modifiers.clear()
        self._refresh_all()

        if not silent and previous is not None:
            function = FUNCTION_BY_ID[previous]
            self._set_message(f"已取消修改「{function.label}」。")

    def _modifiers_for_event(self, event: tk.Event) -> list[str]:
        """从事件状态和已按住的修饰键推导修饰键列表。

        Args:
            event: Tk 按键事件。

        Returns:
            按 Ctrl、Alt、Shift 排序的修饰键列表。
        """
        modifiers = set(self.held_modifiers)
        state = event.state
        if state & 0x0001:
            modifiers.add("Shift")
        if state & 0x0004:
            modifiers.add("Ctrl")
        # Windows 下 Alt 常见位是 0x20000；0x0008 兼顾部分 Tk 构建。
        if state & (0x0008 | 0x20000):
            modifiers.add("Alt")
        return [modifier for modifier in MODIFIER_ORDER if modifier in modifiers]

    def _on_key_press(self, event: tk.Event) -> str | None:
        """处理按键按下事件，完成键位捕获。

        Args:
            event: Tk 按键事件。

        Returns:
            捕获状态下返回 ``"break"``，避免按键继续传播。
        """
        if self.capturing is None:
            return None

        if event.keysym == "Escape":
            self._cancel_capture()
            return "break"

        modifier = MODIFIER_KEYSYMS.get(event.keysym)
        if modifier is not None:
            self.held_modifiers.add(modifier)
            self._set_message(f"已按住 {modifier}，继续按主键；Esc 取消。")
            return "break"

        key_name = key_name_from_event(event)
        if key_name is None:
            self._set_message("无法识别该按键，请换一个键；Esc 取消。")
            return "break"

        try:
            chord = KeyChord(key_name, tuple(self._modifiers_for_event(event)))
        except KeyChordError as exc:
            self._set_message(f"该键不可用：{exc}。请换一个键；Esc 取消。")
            return "break"

        function = FUNCTION_BY_ID[self.capturing]
        owner = self.bindings.find_conflicting_owner(
            chord, function.function_id
        )
        if owner is not None:
            owner_label = FUNCTION_BY_ID[owner].label
            self._set_message(
                f"{chord.display} 已被「{owner_label}」使用，请换一个键；Esc 取消。"
            )
            return "break"

        issues = validate_chord(chord, function.function_id)
        if has_errors(issues):
            self._set_message(f"{issues[0].message}。请换一个键；Esc 取消。")
            return "break"

        self.bindings.set_binding(function.function_id, chord)
        self.capturing = None
        self.held_modifiers.clear()
        self._refresh_all()

        warning_text = next((issue.message for issue in issues if not issue.is_error), "")
        message = f"「{function.label}」已设置为 {chord.display}。"
        if warning_text:
            message += f" 提示：{warning_text}"
        self._set_message(message)
        return "break"

    def _on_key_release(self, event: tk.Event) -> None:
        """维护修饰键按住状态。

        Args:
            event: Tk 按键事件。
        """
        modifier = MODIFIER_KEYSYMS.get(event.keysym)
        if modifier is None:
            return

        self.held_modifiers.discard(modifier)
        if self.capturing is not None:
            if self.held_modifiers:
                held = "、".join(
                    item for item in MODIFIER_ORDER if item in self.held_modifiers
                )
                self._set_message(f"已按住 {held}，继续按主键；Esc 取消。")
            else:
                function = FUNCTION_BY_ID[self.capturing]
                self._set_message(f"等待按键：{function.label}。按下新键，Esc 取消。")

    # ------------------------------------------------------------------
    # 文件操作
    # ------------------------------------------------------------------

    def _save(self) -> bool:
        """保存键位配置。

        Returns:
            保存成功返回 True。
        """
        try:
            self.bindings.save(self.profile_path)
        except KeyBindingsError as exc:
            messagebox.showerror("保存失败", str(exc))
            self._set_message("保存失败，请检查底部错误信息。")
            return False

        self.original = self.bindings.snapshot()
        self._refresh_all()
        self._set_message(f"已保存到 {self.profile_path}")
        return True

    def _reset_to_defaults(self) -> None:
        """恢复默认键位，需要用户确认。"""
        if not messagebox.askyesno("恢复默认", "确定要把所有键位恢复为默认值吗？"):
            return

        self.capturing = None
        self.held_modifiers.clear()
        self.bindings.reset_to_defaults()
        self._refresh_all()
        self._set_message("已恢复默认键位，尚未保存。")

    def _import_profile(self) -> None:
        """从其他 JSON 文件导入键位配置。"""
        filename = filedialog.askopenfilename(
            title="导入键位配置",
            filetypes=(("JSON 配置", "*.json"), ("所有文件", "*.*")),
        )
        if not filename:
            return

        try:
            imported = KeyBindings.load(Path(filename))
        except KeyBindingsError as exc:
            messagebox.showerror("导入失败", str(exc))
            return

        self.capturing = None
        self.held_modifiers.clear()
        self.bindings = imported
        self._refresh_all()
        self._set_message(f"已导入 {filename}，尚未保存到当前配置。")

    def _export_profile(self) -> None:
        """导出当前键位到其他 JSON 文件。"""
        filename = filedialog.asksaveasfilename(
            title="导出键位配置",
            defaultextension=".json",
            initialfile="keybinds.json",
            filetypes=(("JSON 配置", "*.json"), ("所有文件", "*.*")),
        )
        if not filename:
            return

        try:
            self.bindings.save(Path(filename), update_source=False)
        except KeyBindingsError as exc:
            messagebox.showerror("导出失败", str(exc))
            return

        self._set_message(f"已导出到 {filename}")

    def _on_close(self) -> None:
        """关闭窗口；存在未保存修改时询问用户。"""
        if not self.dirty:
            self.root.destroy()
            return

        answer = messagebox.askyesnocancel(
            "未保存的修改",
            "有未保存的修改，是否保存后再关闭？",
        )
        if answer is None:
            return
        if answer:
            if self._save():
                self.root.destroy()
            return
        self.root.destroy()

    def _show_load_error(self) -> None:
        """显示配置读取失败提示。"""
        if self.load_error is None:
            return
        messagebox.showerror(
            "配置读取失败",
            f"{self.load_error}\n\n已载入默认键位。保存后会覆盖原配置文件。",
        )

    def _show_load_warnings(self) -> None:
        """显示配置补全提示。"""
        if not self.bindings.load_warnings:
            return
        messagebox.showwarning("配置已补全", "\n".join(self.bindings.load_warnings))


def build_argument_parser() -> argparse.ArgumentParser:
    """创建命令行参数解析器。

    Returns:
        配置完成的 ArgumentParser。
    """
    parser = argparse.ArgumentParser(description="GW2 Music 键位设置")
    parser.add_argument(
        "--profile",
        type=Path,
        default=default_profile_path(),
        help="键位配置文件路径，默认 profiles/keybinds.json",
    )
    return parser


def main() -> int:
    """脚本入口。

    Returns:
        进程退出码。
    """
    if sys.platform != "win32":
        print("错误: 本工具只支持 Windows。", file=sys.stderr)
        return 1

    args = build_argument_parser().parse_args()
    root = tk.Tk()
    KeybindEditorApp(root, args.profile)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())