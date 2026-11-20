"""PySide6 键位设置界面。

这是 M2 的正式界面实现。键位模型、校验与持久化仍由 ``core`` 提供，
界面只负责交互和展示。

运行方式:

    .venv\\Scripts\\python.exe ui/keybind_editor.py
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

try:
    from PySide6.QtCore import QEvent, QTimer, Qt
    from PySide6.QtGui import QFont, QKeyEvent
    from PySide6.QtWidgets import (
        QApplication,
        QFileDialog,
        QGridLayout,
        QGroupBox,
        QHBoxLayout,
        QLabel,
        QMainWindow,
        QMessageBox,
        QPushButton,
        QSizePolicy,
        QVBoxLayout,
        QWidget,
    )
except ImportError as _import_error:
    if __name__ == "__main__":
        print(
            "错误: 未安装 PySide6。\n"
            "请使用项目虚拟环境运行：.venv\\Scripts\\python.exe ui/keybind_editor.py\n"
            "或先安装依赖：py -3 -m pip install -r requirements.txt",
            file=sys.stderr,
        )
        raise SystemExit(1) from _import_error
    raise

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
    KeyChord,
    KeyChordError,
    key_name_from_vk,
)

COLOR_ERROR = "#B00020"
COLOR_WARNING = "#B26A00"
COLOR_MODIFIED = "#1565C0"
COLOR_DEFAULT = "#6B7280"
COLOR_TEXT = "#1F2937"

# 这些 Qt 键只是修饰键，单独按下时不完成绑定。
_MODIFIER_QT_KEYS: frozenset[int] = frozenset(
    {
        int(Qt.Key.Key_Shift),
        int(Qt.Key.Key_Control),
        int(Qt.Key.Key_Alt),
        int(Qt.Key.Key_Meta),
    }
)

# 特殊键的 Qt Key 到规范键名映射，作为 nativeVirtualKey 的兜底。
_QT_KEY_NAMES: dict[int, str] = {
    int(Qt.Key.Key_Escape): "Esc",
    int(Qt.Key.Key_Tab): "Tab",
    int(Qt.Key.Key_Backspace): "Backspace",
    int(Qt.Key.Key_Return): "Enter",
    int(Qt.Key.Key_Enter): "Enter",
    int(Qt.Key.Key_Space): "Space",
    int(Qt.Key.Key_Insert): "Insert",
    int(Qt.Key.Key_Delete): "Delete",
    int(Qt.Key.Key_Home): "Home",
    int(Qt.Key.Key_End): "End",
    int(Qt.Key.Key_PageUp): "PageUp",
    int(Qt.Key.Key_PageDown): "PageDown",
    int(Qt.Key.Key_Left): "Left",
    int(Qt.Key.Key_Up): "Up",
    int(Qt.Key.Key_Right): "Right",
    int(Qt.Key.Key_Down): "Down",
}

_SHIFTED_SYMBOLS: dict[str, str] = {
    "!": "1",
    "@": "2",
    "#": "3",
    "$": "4",
    "%": "5",
    "^": "6",
    "&": "7",
    "*": "8",
    "(": "9",
    ")": "0",
    "_": "-",
    "+": "=",
    "{": "[",
    "}": "]",
    "|": "\\",
    ":": ";",
    '"': "'",
    "<": ",",
    ">": ".",
    "?": "/",
    "~": "`",
}

_PUNCTUATION_KEYS: frozenset[str] = frozenset(";=,-./`[\\]'")


class KeybindEditorWindow(QMainWindow):
    """键位设置主窗口。"""

    def __init__(
        self,
        profile_path: Path,
        show_startup_dialogs: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        """初始化窗口并载入配置。

        Args:
            profile_path: 键位配置文件路径。
            show_startup_dialogs: 是否显示读取失败或补全提示。测试时关闭。
            parent: 父窗口。
        """
        super().__init__(parent)
        self.profile_path = profile_path
        self.load_error: str | None = None

        try:
            self.bindings = KeyBindings.load(profile_path)
        except KeyBindingsError as exc:
            self.bindings = KeyBindings.defaults()
            self.load_error = str(exc)

        self.original = self.bindings.snapshot()
        self.capturing: str | None = None
        self.dirty = False
        self.buttons: dict[str, QPushButton] = {}
        self.status_labels: dict[str, QLabel] = {}

        self._build_ui()
        self._refresh_all()

        if show_startup_dialogs:
            if self.load_error:
                QTimer.singleShot(0, self._show_load_error)
            elif self.bindings.load_warnings:
                QTimer.singleShot(0, self._show_load_warnings)

        application = QApplication.instance()
        if application is not None:
            application.installEventFilter(self)

    def _build_ui(self) -> None:
        """创建窗口骨架，分块构建界面。"""
        self.setWindowTitle("GW2 Music - 键位设置")
        self.resize(1000, 720)
        self.setMinimumSize(900, 620)

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(12)

        self._build_header(root)
        self._build_body(root)
        self._build_footer(root)
        self._apply_stylesheet()

    def _build_header(self, root: QVBoxLayout) -> None:
        """创建标题区域。

        Args:
            root: 根布局。
        """
        title = QLabel("键位设置")
        title.setObjectName("title")
        subtitle = QLabel(
            "请逐项设置为你游戏内的实际键位。默认值：音阶 1-8，变化音 F1-F5，八度 9/0。\n"
            "点击键位按钮后按下新键；Esc 取消。带修饰键的组合必须与游戏内设置完全一致。"
        )
        subtitle.setObjectName("subtitle")
        subtitle.setWordWrap(True)
        root.addWidget(title)
        root.addWidget(subtitle)

    def _build_body(self, root: QVBoxLayout) -> None:
        """创建键位分组与提示。

        Args:
            root: 根布局。
        """
        body = QHBoxLayout()
        body.setSpacing(16)
        root.addLayout(body, 1)

        scale_group = self._build_group("音阶", FUNCTION_GROUPS[0][1])
        body.addWidget(scale_group, 1)

        right_column = QVBoxLayout()
        right_column.setSpacing(12)
        body.addLayout(right_column, 1)

        right_column.addWidget(self._build_group("变化音", FUNCTION_GROUPS[1][1]))
        right_column.addWidget(self._build_group("八度", FUNCTION_GROUPS[2][1]))

        hint = QLabel(
            "标准乐器使用降/升八度；长笛使用八度切换和停止演奏。\n"
            "标准与长笛八度组之间可以共用键位；其他功能不可重复。"
        )
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        right_column.addWidget(hint)
        right_column.addStretch(1)

    def _build_footer(self, root: QVBoxLayout) -> None:
        """创建状态信息与操作按钮。

        Args:
            root: 根布局。
        """
        self.message_label = QLabel("点击任意键位按钮开始修改；鼠标悬停可查看说明。")
        self.message_label.setObjectName("message")
        self.message_label.setWordWrap(True)
        root.addWidget(self.message_label)

        self.issue_label = QLabel("")
        self.issue_label.setObjectName("issue")
        self.issue_label.setWordWrap(True)
        root.addWidget(self.issue_label)

        button_bar = QHBoxLayout()
        button_bar.setSpacing(8)
        root.addLayout(button_bar)

        reset_button = QPushButton("恢复默认")
        reset_button.clicked.connect(self._reset_to_defaults)
        import_button = QPushButton("导入")
        import_button.clicked.connect(self._import_profile)
        export_button = QPushButton("导出")
        export_button.clicked.connect(self._export_profile)

        button_bar.addWidget(reset_button)
        button_bar.addWidget(import_button)
        button_bar.addWidget(export_button)
        button_bar.addStretch(1)

        close_button = QPushButton("关闭")
        close_button.clicked.connect(self.close)
        self.save_button = QPushButton("保存")
        self.save_button.setObjectName("primaryButton")
        self.save_button.clicked.connect(self._save)

        button_bar.addWidget(self.save_button)
        button_bar.addWidget(close_button)

    def _apply_stylesheet(self) -> None:
        """应用界面样式。"""
        self.setStyleSheet(
            """
            QWidget {
                background-color: #F7F8FA;
                color: #1F2937;
                font-family: "Microsoft YaHei UI", "Segoe UI";
                font-size: 10pt;
            }
            QLabel {
                background: transparent;
            }
            QLabel#title {
                font-size: 20pt;
                font-weight: 600;
            }
            QLabel#subtitle {
                color: #4B5563;
                background: transparent;
            }
            QGroupBox {
                background-color: #FFFFFF;
                border: 1px solid #DDE1E7;
                border-radius: 8px;
                margin-top: 12px;
                padding: 12px;
                font-weight: 600;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 12px;
                padding: 0 5px;
                color: #374151;
                background-color: #FFFFFF;
            }
            QPushButton {
                background-color: #FFFFFF;
                border: 1px solid #CBD2DA;
                border-radius: 6px;
                padding: 7px 14px;
                color: #1F2937;
            }
            QPushButton:hover {
                background-color: #F0F4F8;
                border-color: #9AA7B4;
            }
            QPushButton:pressed {
                background-color: #E4EAF0;
            }
            QPushButton#bindingButton {
                font-weight: 600;
                padding: 7px 12px;
            }
            QPushButton#primaryButton {
                background-color: #2563EB;
                border: 1px solid #2563EB;
                color: #FFFFFF;
                font-weight: 600;
            }
            QPushButton#primaryButton:hover {
                background-color: #1D4ED8;
            }
            QPushButton#primaryButton:disabled {
                background-color: #A9B7CF;
                border-color: #A9B7CF;
                color: #F5F7FA;
            }
            QLabel#message {
                color: #4B5563;
                background: transparent;
            }
            QLabel#issue {
                background: transparent;
            }
            QLabel#hint {
                color: #6B7280;
                padding-top: 2px;
            }
            """
        )

    def _build_group(
        self,
        title: str,
        functions: tuple[BindingFunction, ...],
    ) -> QGroupBox:
        """创建一组功能键位。

        Args:
            title: 分组标题。
            functions: 该分组下的功能定义。

        Returns:
            配置完成的 QGroupBox。
        """
        group = QGroupBox(title)
        grid = QGridLayout(group)
        grid.setContentsMargins(14, 20, 14, 14)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        grid.setColumnMinimumWidth(0, 150)

        for row_index, function in enumerate(functions):
            label = QLabel(function.label)
            label.setToolTip(function.description)

            button = QPushButton()
            button.setObjectName("bindingButton")
            button.setMinimumWidth(170)
            button.setMinimumHeight(32)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.setToolTip(function.description)
            button.clicked.connect(
                lambda _checked=False, function_id=function.function_id: self._begin_capture(
                    function_id
                )
            )

            status = QLabel("")
            status.setFixedWidth(56)
            status.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

            grid.addWidget(label, row_index, 0)
            grid.addWidget(button, row_index, 1)
            grid.addWidget(status, row_index, 2)

            self.buttons[function.function_id] = button
            self.status_labels[function.function_id] = status

        grid.setColumnStretch(1, 1)
        return group

    # ------------------------------------------------------------------
    # 刷新
    # ------------------------------------------------------------------

    def _refresh_all(self) -> None:
        """刷新全部行、校验信息与未保存状态。"""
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
            button.setText("请按键… (Esc 取消)")
        else:
            button.setText(chord.display)

        has_error = any(issue.is_error for issue in issues)
        has_warning = any(not issue.is_error for issue in issues)

        if has_error:
            status_text, color = "错误", COLOR_ERROR
        elif has_warning:
            status_text, color = "警告", COLOR_WARNING
        elif chord == function.default_chord:
            status_text, color = "默认", COLOR_DEFAULT
        else:
            status_text, color = "已修改", COLOR_MODIFIED

        status.setText(status_text)
        status.setStyleSheet(f"color: {color}; background: transparent;")

    def _refresh_issue_summary(self, issues: list[ValidationIssue]) -> None:
        """刷新校验摘要与保存按钮状态。

        Args:
            issues: 全部校验结果。
        """
        errors = [issue for issue in issues if issue.is_error]
        warnings = [issue for issue in issues if not issue.is_error]

        if errors:
            text = "错误：" + "；".join(issue.message for issue in errors[:2])
            color = COLOR_ERROR
        elif warnings:
            text = "提示：" + "；".join(issue.message for issue in warnings[:2])
            color = COLOR_WARNING
        else:
            text = "键位配置正常。保存后可用 spike/send_profile_spike.py 测试实际发送。"
            color = COLOR_DEFAULT

        if len(errors) > 2:
            text += f"（另有 {len(errors) - 2} 条错误）"
        elif len(warnings) > 2:
            text += f"（另有 {len(warnings) - 2} 条提示）"

        self.issue_label.setText(text)
        self.issue_label.setStyleSheet(f"color: {color}; background: transparent;")
        self.save_button.setEnabled(not errors)

    def _refresh_dirty_state(self) -> None:
        """根据是否有未保存修改更新窗口标题。"""
        self.dirty = self.bindings.snapshot() != self.original
        suffix = " *" if self.dirty else ""
        self.setWindowTitle(f"GW2 Music - 键位设置{suffix}")

    def _set_message(self, text: str) -> None:
        """设置状态消息。

        Args:
            text: 消息内容。
        """
        self.message_label.setText(text)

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
        self.activateWindow()
        self.raise_()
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
        self._refresh_all()

        if not silent and previous is not None:
            function = FUNCTION_BY_ID[previous]
            self._set_message(f"已取消修改「{function.label}」。")

    def _modifiers_from_event(self, event: QKeyEvent) -> list[str]:
        """从 Qt 事件提取修饰键。

        Args:
            event: Qt 按键事件。

        Returns:
            按 Ctrl、Alt、Shift 排序的修饰键列表。
        """
        modifiers = event.modifiers()
        result: list[str] = []
        if modifiers & Qt.KeyboardModifier.ControlModifier:
            result.append("Ctrl")
        if modifiers & Qt.KeyboardModifier.AltModifier:
            result.append("Alt")
        if modifiers & Qt.KeyboardModifier.ShiftModifier:
            result.append("Shift")
        return result

    def _key_name_from_qt_event(self, event: QKeyEvent) -> str | None:
        """在没有 nativeVirtualKey 时从 Qt Key 推导键名。

        Args:
            event: Qt 按键事件。

        Returns:
            规范键名；无法识别时返回 None。
        """
        key = int(event.key())
        keypad = bool(event.modifiers() & Qt.KeyboardModifier.KeypadModifier)

        if int(Qt.Key.Key_A) <= key <= int(Qt.Key.Key_Z):
            return chr(ord("A") + key - int(Qt.Key.Key_A))

        if int(Qt.Key.Key_0) <= key <= int(Qt.Key.Key_9):
            digit = chr(ord("0") + key - int(Qt.Key.Key_0))
            return f"Num{digit}" if keypad else digit

        if int(Qt.Key.Key_F1) <= key <= int(Qt.Key.Key_F24):
            return f"F{key - int(Qt.Key.Key_F1) + 1}"

        mapped = _QT_KEY_NAMES.get(key)
        if mapped is not None:
            return mapped

        if keypad:
            keypad_names = {
                int(Qt.Key.Key_Plus): "NumAdd",
                int(Qt.Key.Key_Minus): "NumSubtract",
                int(Qt.Key.Key_Asterisk): "NumMultiply",
                int(Qt.Key.Key_Slash): "NumDivide",
                int(Qt.Key.Key_Period): "NumDecimal",
                int(Qt.Key.Key_Comma): "NumSeparator",
            }
            keypad_name = keypad_names.get(key)
            if keypad_name is not None:
                return keypad_name

        text = event.text()
        if len(text) == 1:
            if text.isalpha():
                return text.upper()
            if text.isdigit():
                return text
            if text in _PUNCTUATION_KEYS:
                return text
            shifted = _SHIFTED_SYMBOLS.get(text)
            if shifted is not None:
                return shifted

        return None

    def _handle_capture_key(self, event: QKeyEvent) -> bool:
        """处理捕获状态下的按键。

        Args:
            event: Qt 按键事件。

        Returns:
            始终返回 True，表示事件已被消费。
        """
        if event.isAutoRepeat():
            return True

        key = int(event.key())
        if key == int(Qt.Key.Key_Escape):
            self._cancel_capture()
            return True

        if key in _MODIFIER_QT_KEYS:
            self._set_message("已按住修饰键，继续按主键；Esc 取消。")
            return True

        native_vk = int(event.nativeVirtualKey())
        key_name = key_name_from_vk(native_vk) if native_vk else None
        if key_name is None:
            key_name = self._key_name_from_qt_event(event)

        if key_name is None:
            self._set_message("无法识别该按键，请换一个键；Esc 取消。")
            return True

        try:
            chord = KeyChord(key_name, tuple(self._modifiers_from_event(event)))
        except KeyChordError as exc:
            self._set_message(f"该键不可用：{exc}。请换一个键；Esc 取消。")
            return True

        function = FUNCTION_BY_ID[self.capturing]  # type: ignore[index]
        owner = self.bindings.find_conflicting_owner(
            chord, function.function_id
        )
        if owner is not None:
            owner_label = FUNCTION_BY_ID[owner].label
            self._set_message(
                f"{chord.display} 已被「{owner_label}」使用，请换一个键；Esc 取消。"
            )
            return True

        issues = validate_chord(chord, function.function_id)
        if has_errors(issues):
            self._set_message(f"{issues[0].message}。请换一个键；Esc 取消。")
            return True

        self.bindings.set_binding(function.function_id, chord)
        self.capturing = None
        self._refresh_all()

        warning_text = next((issue.message for issue in issues if not issue.is_error), "")
        message = f"「{function.label}」已设置为 {chord.display}。"
        if warning_text:
            message += f" 提示：{warning_text}"
        self._set_message(message)
        return True

    def eventFilter(self, watched: object, event: QEvent) -> bool:  # noqa: N802
        """拦截应用内的按键事件，用于键位捕获。

        Args:
            watched: 事件接收对象。
            event: Qt 事件。

        Returns:
            捕获状态下返回 True，消费事件。
        """
        if self.capturing is not None and event.type() == QEvent.Type.KeyPress:
            return self._handle_capture_key(event)  # type: ignore[arg-type]
        return super().eventFilter(watched, event)

    def changeEvent(self, event: QEvent) -> None:  # noqa: N802
        """窗口失去激活状态时取消捕获。

        Args:
            event: Qt 事件。
        """
        if (
            event.type() == QEvent.Type.ActivationChange
            and self.capturing is not None
            and not self.isActiveWindow()
        ):
            self._cancel_capture(silent=True)
        super().changeEvent(event)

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
            QMessageBox.critical(self, "保存失败", str(exc))
            self._set_message("保存失败，请检查错误信息。")
            return False

        self.original = self.bindings.snapshot()
        self._refresh_all()
        self._set_message(f"已保存到 {self.profile_path}")
        return True

    def _reset_to_defaults(self) -> None:
        """恢复默认键位，需要用户确认。"""
        self._cancel_capture(silent=True)
        answer = QMessageBox.question(
            self,
            "恢复默认",
            "确定要把所有键位恢复为默认值吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        self.bindings.reset_to_defaults()
        self._refresh_all()
        self._set_message("已恢复默认键位，尚未保存。")

    def _import_profile(self) -> None:
        """从其他 JSON 文件导入键位配置。"""
        self._cancel_capture(silent=True)
        filename, _selected_filter = QFileDialog.getOpenFileName(
            self,
            "导入键位配置",
            "",
            "JSON 配置 (*.json);;所有文件 (*)",
        )
        if not filename:
            return

        try:
            imported = KeyBindings.load(Path(filename))
        except KeyBindingsError as exc:
            QMessageBox.critical(self, "导入失败", str(exc))
            return

        self.bindings = imported
        self._refresh_all()
        self._set_message(f"已导入 {filename}，尚未保存到当前配置。")

    def _export_profile(self) -> None:
        """导出当前键位到其他 JSON 文件。"""
        self._cancel_capture(silent=True)
        filename, _selected_filter = QFileDialog.getSaveFileName(
            self,
            "导出键位配置",
            "keybinds.json",
            "JSON 配置 (*.json);;所有文件 (*)",
        )
        if not filename:
            return

        try:
            self.bindings.save(Path(filename), update_source=False)
        except KeyBindingsError as exc:
            QMessageBox.critical(self, "导出失败", str(exc))
            return

        self._set_message(f"已导出到 {filename}")

    def closeEvent(self, event: QEvent) -> None:  # noqa: N802
        """关闭窗口；存在未保存修改时询问用户。

        Args:
            event: 关闭事件。
        """
        if not self.dirty:
            event.accept()
            return

        box = QMessageBox(self)
        box.setWindowTitle("未保存的修改")
        box.setText("有未保存的修改，是否保存后再关闭？")
        box.setIcon(QMessageBox.Icon.Question)
        box.setStandardButtons(
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel
        )
        box.setDefaultButton(QMessageBox.StandardButton.Save)
        result = box.exec()

        if result == QMessageBox.StandardButton.Save:
            if self._save():
                event.accept()
            else:
                event.ignore()
        elif result == QMessageBox.StandardButton.Discard:
            event.accept()
        else:
            event.ignore()

    def _show_load_error(self) -> None:
        """显示配置读取失败提示。"""
        if self.load_error is None:
            return
        QMessageBox.critical(
            self,
            "配置读取失败",
            f"{self.load_error}\n\n已载入默认键位。保存后会覆盖原配置文件。",
        )

    def _show_load_warnings(self) -> None:
        """显示配置补全提示。"""
        if not self.bindings.load_warnings:
            return
        QMessageBox.warning(self, "配置已补全", "\n".join(self.bindings.load_warnings))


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
    application = QApplication([sys.argv[0]])
    application.setApplicationName("GW2 Music")
    application.setApplicationDisplayName("GW2 Music")
    application.setFont(QFont("Microsoft YaHei UI", 10))

    window = KeybindEditorWindow(args.profile)
    window.show()
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())