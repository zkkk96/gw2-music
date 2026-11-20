"""主窗口样式。"""

from __future__ import annotations

MAIN_WINDOW_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #F7F8FA;
    color: #1F2937;
    font-family: "Microsoft YaHei UI", "Segoe UI";
    font-size: 10pt;
}
QLabel {
    background: transparent;
}
QLabel#appTitle {
    font-size: 18pt;
    font-weight: 600;
}
QLabel#songTitle {
    font-size: 13pt;
    font-weight: 600;
}
QLabel#muted {
    color: #6B7280;
}
QGroupBox {
    background-color: #FFFFFF;
    border: 1px solid #DDE1E7;
    border-radius: 8px;
    margin-top: 12px;
    padding: 10px;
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
QPushButton:disabled {
    color: #9CA3AF;
    background-color: #F3F4F6;
    border-color: #E5E7EB;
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
QPushButton#dangerButton {
    background-color: #FFFFFF;
    border: 1px solid #E0A2A2;
    color: #B00020;
    font-weight: 600;
}
QPushButton#dangerButton:hover {
    background-color: #FFF1F1;
    border-color: #C62828;
}
QPushButton#dangerButton:disabled {
    color: #D1A3A3;
    border-color: #EAD3D3;
    background-color: #FAF5F5;
}
QPushButton#transportButton {
    min-height: 34px;
    padding: 7px 18px;
}
QListWidget {
    background-color: #FFFFFF;
    border: 1px solid #DDE1E7;
    border-radius: 6px;
    outline: none;
    padding: 4px;
}
QListWidget::item {
    padding: 6px 8px;
    border-radius: 4px;
}
QListWidget::item:selected {
    background-color: #DBEAFE;
    color: #1D4ED8;
}
QListWidget::item:hover {
    background-color: #F0F4F8;
}
QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit {
    background-color: #FFFFFF;
    border: 1px solid #CBD2DA;
    border-radius: 5px;
    padding: 5px 7px;
    min-height: 22px;
}
QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QLineEdit:focus {
    border-color: #2563EB;
}
QComboBox::drop-down {
    border: none;
    width: 20px;
}
QCheckBox {
    spacing: 6px;
    background: transparent;
}
QProgressBar {
    background-color: #E5E7EB;
    border: none;
    border-radius: 5px;
    height: 14px;
    text-align: center;
    color: #374151;
}
QProgressBar::chunk {
    background-color: #2563EB;
    border-radius: 5px;
}
QPlainTextEdit#logView {
    background-color: #FFFFFF;
    border: 1px solid #DDE1E7;
    border-radius: 6px;
    font-family: "Consolas", "Courier New";
    font-size: 9pt;
    color: #374151;
    padding: 6px;
}
QSplitter::handle {
    background-color: #E5E7EB;
}
QSplitter::handle:horizontal {
    width: 4px;
}
QSplitter::handle:vertical {
    height: 4px;
}
QMenuBar {
    background-color: #FFFFFF;
    border-bottom: 1px solid #E5E7EB;
}
QMenuBar::item {
    padding: 5px 10px;
    background: transparent;
}
QMenuBar::item:selected {
    background-color: #EEF3F9;
}
QMenu {
    background-color: #FFFFFF;
    border: 1px solid #DDE1E7;
}
QMenu::item {
    padding: 6px 24px;
}
QMenu::item:selected {
    background-color: #E8F0FE;
}
QStatusBar {
    background-color: #FFFFFF;
    border-top: 1px solid #E5E7EB;
    color: #4B5563;
}
QToolTip {
    background-color: #1F2937;
    color: #FFFFFF;
    border: none;
    padding: 5px;
}
"""