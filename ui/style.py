"""全局界面样式（Claude 风格）。

暖米色背景、陶土橙强调色、衬线标题、低对比边框，尽量减少视觉噪音。
"""

from __future__ import annotations

CLAUDE_STYLESHEET = """
QMainWindow, QDialog, QWidget {
    background-color: #F7F3EC;
    color: #26231F;
    font-family: "Segoe UI", "Microsoft YaHei UI", "PingFang SC", sans-serif;
    font-size: 10pt;
}

QLabel {
    background: transparent;
}

QLabel#appTitle {
    font-family: "Georgia", "Songti SC", "SimSun", serif;
    font-size: 22pt;
    font-weight: 600;
    color: #26231F;
}

QLabel#title {
    font-family: "Georgia", "Songti SC", "SimSun", serif;
    font-size: 21pt;
    font-weight: 600;
    color: #26231F;
}

QLabel#badge {
    background-color: #F1E1D6;
    color: #8C3F25;
    border: 1px solid #E4C9B9;
    border-radius: 11px;
    padding: 3px 11px;
    font-size: 9pt;
    font-weight: 600;
}

QFrame#rule {
    background-color: #E2D9CC;
    border: none;
    max-height: 1px;
}

QLabel#songTitle {
    font-family: "Georgia", "Songti SC", "SimSun", serif;
    font-size: 15pt;
    font-weight: 600;
    color: #26231F;
}

QLabel#subtitle {
    color: #6F6A61;
    font-size: 10pt;
}

QLabel#muted {
    color: #6F6A61;
}

QLabel#hint {
    color: #6F6A61;
    padding-top: 2px;
}

QLabel#message {
    color: #4A453E;
}

QLabel#issue {
    color: #8C3F25;
}

QGroupBox {
    background-color: #FFFCF7;
    border: 1px solid #E2D9CC;
    border-radius: 12px;
    margin-top: 12px;
    padding: 12px 12px 10px 12px;
    font-weight: 600;
    color: #3A352E;
}

QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 7px;
    color: #6F6A61;
    background-color: #FFFCF7;
    font-size: 9pt;
    letter-spacing: 0.4px;
}

QPushButton {
    background-color: #FFFCF7;
    border: 1px solid #D9CFC1;
    border-radius: 8px;
    padding: 8px 16px;
    color: #332F29;
}

QPushButton:hover {
    background-color: #F3ECE2;
    border-color: #C9BCAA;
}

QPushButton:pressed {
    background-color: #EBE2D5;
    border-color: #B9AA96;
}

QPushButton:focus {
    border-color: #C96442;
}

QPushButton:disabled {
    color: #A8A196;
    background-color: #F4EEE5;
    border-color: #E7DED1;
}

QPushButton#primaryButton {
    background-color: #C96442;
    border: 1px solid #C96442;
    color: #FFFBF5;
    font-weight: 600;
    padding: 9px 20px;
}

QPushButton#primaryButton:hover {
    background-color: #B55435;
    border-color: #B55435;
}

QPushButton#primaryButton:pressed {
    background-color: #A2482C;
    border-color: #A2482C;
}

QPushButton#primaryButton:disabled {
    background-color: #E3C9BC;
    border-color: #E3C9BC;
    color: #FBF3ED;
}

QPushButton#accentButton {
    background-color: #F3E3D9;
    border: 1px solid #E4C9B9;
    color: #8C3F25;
    font-weight: 600;
}

QPushButton#accentButton:hover {
    background-color: #EDD6C8;
    border-color: #D7B29D;
}

QPushButton#accentButton:pressed {
    background-color: #E5C8B7;
}

QPushButton#dangerButton {
    background-color: #FFFCF7;
    border: 1px solid #D9A99B;
    color: #A33A2B;
    font-weight: 600;
}

QPushButton#dangerButton:hover {
    background-color: #F8E8E3;
    border-color: #C18A79;
}

QPushButton#dangerButton:disabled {
    color: #C9A79D;
    border-color: #EBD8D0;
    background-color: #FAF4EF;
}

QPushButton#transportButton {
    padding: 8px 18px;
}

QPushButton#bindingButton {
    font-family: "Cascadia Mono", "Consolas", "Courier New", monospace;
    font-weight: 600;
    padding: 7px 12px;
    background-color: #FBF7F0;
}

QPushButton#bindingButton:hover {
    background-color: #F3EADF;
    border-color: #C96442;
}

QListWidget {
    background-color: #FFFCF7;
    border: 1px solid #E2D9CC;
    border-radius: 10px;
    outline: none;
    padding: 6px;
}

QListWidget::item {
    padding: 7px 9px;
    border-radius: 7px;
    color: #3A352E;
}

QListWidget::item:selected {
    background-color: #F1E1D6;
    color: #8C3F25;
}

QListWidget::item:hover {
    background-color: #F6EFE5;
}

QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit {
    background-color: #FFFCF7;
    border: 1px solid #D9CFC1;
    border-radius: 8px;
    padding: 6px 10px;
    min-height: 24px;
    color: #26231F;
    selection-background-color: #F1E1D6;
    selection-color: #8C3F25;
}

QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover, QLineEdit:hover {
    border-color: #C9BCAA;
}

QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QLineEdit:focus {
    border-color: #C96442;
    background-color: #FFFDFA;
}

QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QLineEdit:disabled {
    color: #A8A196;
    background-color: #F4EEE5;
    border-color: #E7DED1;
}

QComboBox::drop-down {
    border: none;
    width: 22px;
}

/* 数字框不显示原生上下按钮，保持与输入框一致的简洁外观；
   仍支持键盘方向键、鼠标滚轮和直接输入。 */
QSpinBox::up-button, QDoubleSpinBox::up-button,
QSpinBox::down-button, QDoubleSpinBox::down-button {
    width: 0;
    border: none;
    background: transparent;
}

QComboBox QAbstractItemView {
    background-color: #FFFCF7;
    border: 1px solid #E2D9CC;
    border-radius: 8px;
    padding: 4px;
    selection-background-color: #F1E1D6;
    selection-color: #8C3F25;
    outline: none;
}

QCheckBox {
    spacing: 7px;
    background: transparent;
    color: #3A352E;
}

QCheckBox:disabled {
    color: #A8A196;
}

QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border: 1px solid #CFC4B4;
    border-radius: 5px;
    background-color: #FFFCF7;
}

QCheckBox::indicator:hover {
    border-color: #C96442;
}

QCheckBox::indicator:checked {
    background-color: #C96442;
    border: 1px solid #C96442;
}

QCheckBox::indicator:disabled {
    background-color: #F0EAE1;
    border-color: #E2D9CC;
}

QProgressBar {
    background-color: #EDE5D9;
    border: none;
    border-radius: 4px;
    height: 8px;
    text-align: center;
    color: transparent;
}

QProgressBar::chunk {
    background-color: #C96442;
    border-radius: 4px;
}

QPlainTextEdit, QTextEdit {
    background-color: #FFFCF7;
    border: 1px solid #E2D9CC;
    border-radius: 10px;
    color: #3A352E;
    padding: 8px;
    selection-background-color: #F1E1D6;
    selection-color: #8C3F25;
}

QPlainTextEdit:focus, QTextEdit:focus {
    border-color: #C96442;
}

QPlainTextEdit#logView {
    background-color: #FBF7F0;
    border: 1px solid #E7DED1;
    border-radius: 10px;
    font-family: "Cascadia Mono", "Consolas", "Courier New", monospace;
    font-size: 9pt;
    color: #5A554D;
    padding: 8px;
}

QPlainTextEdit#contentEdit {
    font-family: "Cascadia Mono", "Consolas", "Courier New", monospace;
    font-size: 9pt;
    background-color: #FBF7F0;
    border: 1px solid #E7DED1;
}

QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 2px;
}

QScrollBar::handle:vertical {
    background-color: #D8CFC2;
    border-radius: 4px;
    min-height: 28px;
}

QScrollBar::handle:vertical:hover {
    background-color: #C4B8A7;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}

QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: transparent;
}

QScrollBar:horizontal {
    background: transparent;
    height: 10px;
    margin: 2px;
}

QScrollBar::handle:horizontal {
    background-color: #D8CFC2;
    border-radius: 4px;
    min-width: 28px;
}

QScrollBar::handle:horizontal:hover {
    background-color: #C4B8A7;
}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0;
}

QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {
    background: transparent;
}

QSplitter::handle {
    background-color: transparent;
}

QSplitter::handle:horizontal {
    width: 6px;
}

QSplitter::handle:vertical {
    height: 6px;
}

QSplitter::handle:hover {
    background-color: #EADFD1;
}

QMenuBar {
    background-color: #F7F3EC;
    border-bottom: 1px solid #E2D9CC;
    padding: 2px 4px;
}

QMenuBar::item {
    padding: 6px 11px;
    background: transparent;
    border-radius: 7px;
    color: #3A352E;
}

QMenuBar::item:selected {
    background-color: #F1E8DC;
}

QMenu {
    background-color: #FFFCF7;
    border: 1px solid #E2D9CC;
    border-radius: 9px;
    padding: 5px;
}

QMenu::item {
    padding: 7px 26px 7px 14px;
    border-radius: 6px;
    color: #3A352E;
}

QMenu::item:selected {
    background-color: #F1E1D6;
    color: #8C3F25;
}

QMenu::separator {
    height: 1px;
    background-color: #E7DED1;
    margin: 5px 8px;
}

QStatusBar {
    background-color: #F7F3EC;
    border-top: 1px solid #E2D9CC;
    color: #6F6A61;
}

QStatusBar::item {
    border: none;
}

QToolTip {
    background-color: #2B2926;
    color: #F7F3EA;
    border: 1px solid #3A3733;
    border-radius: 6px;
    padding: 6px 8px;
}

QMessageBox {
    background-color: #F7F3EC;
}

QMessageBox QLabel {
    color: #26231F;
}
"""

MAIN_WINDOW_STYLESHEET = CLAUDE_STYLESHEET