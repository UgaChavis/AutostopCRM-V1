"""Shared Qt styling for the desktop host and integration windows."""

APP_STYLES = """
QWidget {
    color: #f2f0e6;
    font-family: "Segoe UI";
    font-size: 13px;
    selection-background-color: #d4cbb0;
    selection-color: #222118;
}
QMainWindow, QDialog, QScrollArea, QScrollArea > QWidget > QWidget {
    background-color: #171d18;
}
QFrame#Panel, QFrame#StatusPanel, QFrame#SettingsSection {
    background-color: #222a24;
    border: 1px solid #536052;
    border-radius: 6px;
}
QLabel[role="label"], QLabel#StatusLead, QLabel#SectionTitle {
    color: #d4cbb0;
    font-family: Consolas;
    font-weight: 700;
}
QLabel#SectionTitle {
    font-size: 15px;
}
QLabel[role="value"] {
    font-family: Consolas;
    font-size: 14px;
}
QLabel#StatusText {
    font-size: 14px;
}
QLabel#SectionHint, QLabel#StatusMessage, QLineEdit[readOnly="true"], QPlainTextEdit[readOnly="true"] {
    color: #c8c6bb;
}
QLabel#SectionHint[variant="warning"], QLabel#StatusMessage[tone="warning"] {
    color: #e4ca86;
}
QLabel#SectionHint[variant="error"], QLabel#StatusMessage[tone="error"] {
    color: #ffa79c;
}
QLabel#StatusMessage[tone="success"] {
    color: #9ed593;
}
QPushButton {
    background-color: #2b342d;
    border: 1px solid #536052;
    border-radius: 4px;
    padding: 8px 12px;
    font-family: Consolas;
    font-size: 12px;
    font-weight: 600;
}
QMainWindow > .QWidget QPushButton {
    padding: 10px 14px;
}
QPushButton:enabled:hover {
    background-color: #374338;
}
QPushButton[role="primary"]:enabled {
    color: #222118;
    background-color: #d4cbb0;
    border-color: #c9bd9e;
}
QPushButton[role="primary"]:enabled:hover {
    background-color: #e3dac0;
}
QPushButton:disabled, QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled {
    color: #90998f;
    border-color: #3d463d;
}
QLineEdit, QSpinBox, QComboBox, QPlainTextEdit {
    background-color: #151c17;
    border: 1px solid #536052;
    border-radius: 4px;
    padding: 8px;
}
QComboBox QAbstractItemView {
    background-color: #222a24;
    border: 1px solid #536052;
}
QScrollBar:vertical {
    margin: 14px 0;
    background-color: #151c17;
}
QScrollBar::handle:vertical {
    background-color: #687659;
    border-radius: 4px;
}
QScrollBar::handle:vertical:hover {
    background-color: #a7b284;
}
QScrollBar::sub-line:vertical, QScrollBar::add-line:vertical {
    subcontrol-origin: margin;
    height: 14px;
}
QSpinBox::up-button, QSpinBox::down-button {
    width: 18px;
}
QCheckBox {
    spacing: 8px;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    background-color: #151c17;
    border: 1px solid #536052;
    border-radius: 4px;
}
QCheckBox::indicator:checked {
    background-color: #72b66b;
    border-color: #9ed593;
}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus,
QPushButton:focus, QPushButton[role="primary"]:focus, QCheckBox::indicator:focus {
    border-color: #a7b284;
}
QLineEdit[invalid="true"], QSpinBox[invalid="true"], QComboBox[invalid="true"] {
    border-color: #cf5b4b;
}
"""
