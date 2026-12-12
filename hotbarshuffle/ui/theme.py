"""Colors, the Qt style sheet and the app icon."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPalette, QPixmap
from PySide6.QtWidgets import QApplication

BG = "#15161a"
PANEL = "#1c1e23"
CARD = "#23262c"
CARD_HI = "#2b2f37"
FIELD = "#17191d"
BORDER = "#343842"
TEXT = "#e9eaee"
MUTED = "#8d93a0"
ACCENT = "#6cc04a"
ACCENT_HOVER = "#80d35f"
ACCENT_TEXT = "#0e1a09"
WARN = "#e7a83e"
DANGER = "#e25b4f"

# Colors for slots whose icon is unknown.
FALLBACK_COLORS = [
    "#d9774b",
    "#5fa8d3",
    "#b07cd8",
    "#e0c04f",
    "#62c08a",
    "#e06b8b",
    "#7f8fa6",
    "#c9a27e",
    "#4fbfbf",
]

QSS = f"""
* {{
    font-family: "Segoe UI", "Inter", "Noto Sans", sans-serif;
    font-size: 13px;
    color: {TEXT};
}}
QMainWindow, QDialog, QWidget#central {{ background: {BG}; }}
QToolTip {{
    background: {CARD_HI}; color: {TEXT}; border: 1px solid {BORDER};
    padding: 6px 8px; border-radius: 6px;
}}
QLabel#title {{ font-size: 21px; font-weight: 700; }}
QLabel#subtitle {{ color: {MUTED}; }}
QLabel#sectionTitle {{ font-size: 14px; font-weight: 600; }}
QLabel#hint {{ color: {MUTED}; font-size: 12px; }}
QLabel#chip {{
    background: {PANEL}; border: 1px solid {BORDER}; border-radius: 12px;
    padding: 4px 11px; color: {MUTED};
}}
QLabel#chip[state="ok"] {{ color: {TEXT}; border-color: #3d5a32; }}
QLabel#chip[state="warn"] {{ color: {WARN}; border-color: #6a5326; }}
QLabel#notice {{
    background: #2a2416; border: 1px solid #6a5326; border-radius: 8px;
    color: #f3d9a4; padding: 8px 12px;
}}
QFrame#panel {{
    background: {PANEL}; border: 1px solid {BORDER}; border-radius: 12px;
}}

QPushButton {{
    background: {CARD_HI}; border: 1px solid {BORDER}; border-radius: 8px;
    padding: 7px 14px;
}}
QPushButton:hover {{ background: #353a44; }}
QPushButton:pressed {{ background: #24272d; }}
QPushButton:disabled {{ color: #5b606b; background: {CARD}; }}
QPushButton#primary {{
    background: {ACCENT}; color: {ACCENT_TEXT}; border: none; font-weight: 600;
}}
QPushButton#primary:hover {{ background: {ACCENT_HOVER}; }}
QPushButton#primary:disabled {{ background: #3b5530; color: #1d2a17; }}
QPushButton#flat {{ background: transparent; border: none; color: {MUTED}; padding: 4px 8px; }}
QPushButton#flat:hover {{ color: {TEXT}; }}
QPushButton#toggle {{
    min-width: 168px; min-height: 42px; border-radius: 21px;
    font-size: 15px; font-weight: 700;
    background: #2c3038; color: {MUTED}; border: 1px solid {BORDER};
}}
QPushButton#toggle:hover {{ background: #343944; }}
QPushButton#toggle:checked {{ background: {ACCENT}; color: {ACCENT_TEXT}; border: none; }}
QPushButton#toggle:checked:hover {{ background: {ACCENT_HOVER}; }}

QFrame#slotCard {{
    background: {CARD}; border: 1px solid {BORDER}; border-radius: 12px;
}}
QFrame#slotCard[active="true"] {{ background: #222a20; border: 1px solid #4f8a37; }}
QFrame#slotCard[current="true"] {{ border: 2px solid #f2f2f2; }}
QLabel#slotNum {{ font-size: 15px; font-weight: 700; color: {TEXT}; }}
QLabel#slotKey {{ color: {MUTED}; font-size: 11px; }}
QLabel#slotShare {{ font-size: 15px; font-weight: 700; color: {TEXT}; }}
QLabel#slotShare[off="true"] {{ color: #5d626d; font-weight: 400; font-size: 12px; }}
QToolButton#slotIcon {{
    background: #2f333b; border: 2px solid #3d424c; border-radius: 6px;
    color: {MUTED}; font-size: 11px;
}}
QToolButton#slotIcon:hover {{ border-color: #6c7380; }}
QFrame#slotCard[active="true"] QToolButton#slotIcon {{ border-color: {ACCENT}; }}
QLineEdit#slotName {{
    background: transparent; border: 1px solid transparent; border-radius: 6px;
    padding: 3px 1px; font-size: 11px;
}}
QLineEdit#slotName:hover {{ border-color: {BORDER}; }}
QLineEdit#slotName:focus {{ border-color: {ACCENT}; background: {FIELD}; }}

QLineEdit, QSpinBox, QComboBox {{
    background: {FIELD}; border: 1px solid {BORDER}; border-radius: 6px;
    padding: 4px 6px; selection-background-color: #3f6a2c;
}}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{ border-color: {ACCENT}; }}
QSpinBox:disabled {{ color: #5b606b; }}
QComboBox::drop-down {{ border: none; width: 18px; }}
QComboBox QAbstractItemView {{
    background: {CARD_HI}; border: 1px solid {BORDER}; selection-background-color: #3f6a2c;
}}

QCheckBox {{ spacing: 7px; }}
QCheckBox::indicator {{
    width: 15px; height: 15px; border-radius: 4px;
    border: 1px solid #4a505b; background: {FIELD};
}}
QCheckBox::indicator:hover {{ border-color: #6c7380; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border: 1px solid {ACCENT}; }}

QSlider::groove:vertical {{ background: {FIELD}; width: 8px; border-radius: 4px; }}
QSlider::add-page:vertical {{ background: {ACCENT}; width: 8px; border-radius: 4px; }}
QSlider::sub-page:vertical {{ background: {FIELD}; width: 8px; border-radius: 4px; }}
QSlider::handle:vertical {{
    background: #f1f2f4; height: 16px; width: 16px; margin: 0 -4px; border-radius: 8px;
}}
QSlider::groove:horizontal {{ background: {FIELD}; height: 6px; border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; height: 6px; border-radius: 3px; }}
QSlider::add-page:horizontal {{ background: {FIELD}; height: 6px; border-radius: 3px; }}
QSlider::handle:horizontal {{
    background: #f1f2f4; width: 14px; height: 14px; margin: -4px 0; border-radius: 7px;
}}
QSlider::add-page:vertical:disabled {{ background: #3a3f48; }}
QSlider::handle:vertical:disabled {{ background: #5b606b; }}
QSlider[auto="true"]::add-page:vertical:disabled {{ background: #5aa03d; }}
QSlider[auto="true"]::handle:vertical:disabled {{ background: #dfe2e6; }}
QLabel#slotRole {{
    font-size: 10px; font-weight: 700; color: #5d626d; padding: 1px 9px; border-radius: 9px;
}}
QLabel#slotRole[stop="true"] {{ color: {ACCENT_TEXT}; background: {ACCENT}; }}
QPushButton#seg {{
    background: {PANEL}; border: 1px solid {BORDER}; border-radius: 0; padding: 8px 18px;
    color: {MUTED}; font-weight: 600;
}}
QPushButton#seg[pos="left"] {{ border-top-left-radius: 9px; border-bottom-left-radius: 9px; }}
QPushButton#seg[pos="right"] {{
    border-top-right-radius: 9px; border-bottom-right-radius: 9px; border-left: none;
}}
QPushButton#seg:hover {{ color: {TEXT}; }}
QPushButton#seg:checked {{ background: #2f4626; color: {TEXT}; border-color: #4f8a37; }}
QPushButton#step {{
    min-width: 36px; max-width: 36px; min-height: 36px; max-height: 36px; padding: 0;
    border-radius: 18px; font-size: 18px; font-weight: 700;
}}
QLabel#layerValue {{ font-size: 24px; font-weight: 700; }}
QLabel#layerOf {{ color: {MUTED}; font-size: 13px; }}

QGroupBox {{
    border: 1px solid {BORDER}; border-radius: 10px; margin-top: 14px; padding: 12px 10px 8px 10px;
    font-weight: 600;
}}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 4px; color: {TEXT}; }}
QListWidget {{
    background: {FIELD}; border: 1px solid {BORDER}; border-radius: 8px; padding: 4px;
}}
QListWidget::item {{ padding: 4px; border-radius: 6px; }}
QListWidget::item:selected {{ background: #2f4626; }}
QStatusBar {{ background: {PANEL}; color: {MUTED}; border-top: 1px solid {BORDER}; }}
QStatusBar::item {{ border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: #3a3f48; border-radius: 5px; min-height: 24px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
"""


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor(BG))
    pal.setColor(QPalette.ColorRole.Base, QColor(FIELD))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor(CARD))
    pal.setColor(QPalette.ColorRole.Text, QColor(TEXT))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(TEXT))
    pal.setColor(QPalette.ColorRole.Button, QColor(CARD_HI))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor(TEXT))
    pal.setColor(QPalette.ColorRole.Highlight, QColor("#3f6a2c"))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor(TEXT))
    pal.setColor(QPalette.ColorRole.ToolTipBase, QColor(CARD_HI))
    pal.setColor(QPalette.ColorRole.ToolTipText, QColor(TEXT))
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor("#636976"))
    app.setPalette(pal)
    app.setStyleSheet(QSS)


ICON_GRID = [
    ["#8a8a8c", "#6f8f4e", "#a0a0a2"],
    ["#77777a", "#9c9c9e", "#5f7d43"],
    ["#a7a7a9", "#808083", "#6cc04a"],
]


def app_icon() -> QIcon:
    """A 3 x 3 grid of stone and moss blocks: a mixed texture."""
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        pix = QPixmap(size, size)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        bg = QPainterPath()
        bg.addRoundedRect(QRectF(0, 0, size, size), size * 0.2, size * 0.2)
        p.fillPath(bg, QColor(PANEL))
        pad = size * 0.14
        gap = max(1.0, size * 0.04)
        cell = (size - 2 * pad - 2 * gap) / 3
        for r in range(3):
            for c in range(3):
                x = pad + c * (cell + gap)
                y = pad + r * (cell + gap)
                p.fillRect(QRectF(x, y, cell, cell), QColor(ICON_GRID[r][c]))
        p.end()
        icon.addPixmap(pix)
    return icon
