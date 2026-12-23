"""Theme sáng / tối cho app. Màu đặt một chỗ, stylesheet sinh từ bảng màu."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication


@dataclass(frozen=True)
class Palette:
    name: str
    bg: str          # nền cửa sổ
    surface: str     # nền thẻ, bảng
    surface_alt: str # nền phụ (header bảng, tab chưa chọn)
    border: str
    text: str
    text_muted: str
    accent: str      # màu nhấn
    accent_text: str
    hover: str       # màu phủ khi trỏ chuột (vẽ có hiệu ứng)
    selection: str
    grid: str        # đường kẻ ô bảng
    row_alt: str     # nền dòng xen kẽ
    good: str = "#2e9d5b"
    warn: str = "#e8a317"
    bad: str = "#e53935"
    series: tuple = ("#4f6bed", "#13b5a6", "#f08c2e", "#d6457a", "#8a5cf6", "#5aa83f")


LIGHT = Palette(
    name="light", bg="#f3f5f9", surface="#ffffff", surface_alt="#eef1f6", border="#dde2ea",
    text="#1f2430", text_muted="#6b7385", accent="#4f6bed", accent_text="#ffffff",
    hover="#4f6bed", selection="#dfe6ff", grid="#c9d0dc", row_alt="#f7f9fc",
)
DARK = Palette(
    name="dark", bg="#15171c", surface="#1e2128", surface_alt="#262a33", border="#323743",
    text="#e7e9ee", text_muted="#9aa1b1", accent="#7088ff", accent_text="#ffffff",
    hover="#8ea0ff", selection="#2f3a66", grid="#3d4350", row_alt="#232730",
    good="#3fbf74", warn="#f2b035", bad="#ff5a52",
    series=("#7f95ff", "#2fd3c2", "#ffa14a", "#ff6b9e", "#a985ff", "#7ccf5c"),
)
THEMES = {"light": LIGHT, "dark": DARK}

_current: Palette = LIGHT


def current() -> Palette:
    return _current


def build_qss(p: Palette) -> str:
    return f"""
* {{ font-family: "Segoe UI", "Inter", "Noto Sans", sans-serif; font-size: 10pt; }}
QMainWindow, QDialog, QWidget#root {{ background: {p.bg}; color: {p.text}; }}
QWidget {{ color: {p.text}; }}
QLabel {{ background: transparent; }}
QLabel[hint="true"] {{ color: {p.text_muted}; }}
QLabel#appTitle {{ font-size: 15pt; font-weight: 600; }}
QLabel#pageTitle {{ font-size: 16pt; font-weight: 600; }}
QWidget#topBar {{ background: {p.surface}; border-bottom: 1px solid {p.border}; }}
QFrame#card {{ background: {p.surface}; border: 1px solid {p.border}; border-radius: 12px; }}
QLabel#cardValue {{ font-size: 22pt; font-weight: 700; }}
QLabel#cardLabel {{ color: {p.text_muted}; font-weight: 600; }}
QLabel#cardUnit {{ color: {p.text_muted}; font-size: 11pt; }}
QLabel#sectionTitle {{ font-size: 12pt; font-weight: 600; padding-top: 4px; }}
QPlainTextEdit#log {{ font-family: "Cascadia Mono", "Consolas", "DejaVu Sans Mono", monospace; font-size: 9pt; }}

QPushButton {{
    background: {p.surface}; border: 1px solid {p.border}; border-radius: 8px;
    padding: 6px 14px; color: {p.text};
}}
QPushButton:hover {{ border-color: {p.accent}; background: {p.surface_alt}; }}
QPushButton:pressed {{ background: {p.selection}; }}
QPushButton:disabled {{ color: {p.text_muted}; border-color: {p.border}; background: {p.surface_alt}; }}
QPushButton[primary="true"] {{ background: {p.accent}; color: {p.accent_text}; border: 1px solid {p.accent}; }}
QPushButton[primary="true"]:hover {{ background: {p.hover}; }}
QPushButton#iconButton {{ padding: 6px 10px; border-radius: 16px; }}

QLineEdit, QPlainTextEdit, QComboBox, QDateEdit, QDateTimeEdit, QSpinBox {{
    background: {p.surface}; border: 1px solid {p.border}; border-radius: 7px; padding: 5px 8px;
    selection-background-color: {p.accent}; selection-color: {p.accent_text};
}}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QDateEdit:focus, QSpinBox:focus {{
    border: 1px solid {p.accent};
}}
QComboBox QAbstractItemView {{ background: {p.surface}; border: 1px solid {p.border};
    selection-background-color: {p.selection}; selection-color: {p.text}; }}

QTabWidget::pane {{ border: 1px solid {p.border}; border-radius: 10px; background: {p.surface}; top: -1px; }}
QTabWidget#mainTabs::pane {{ border: none; background: {p.bg}; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{
    background: transparent; color: {p.text_muted}; padding: 8px 14px; margin-right: 2px;
    border: none; border-bottom: 2px solid transparent;
}}
QTabBar::tab:selected {{ color: {p.text}; border-bottom: 2px solid {p.accent}; font-weight: 600; }}

QListWidget, QTableWidget {{
    background: {p.surface}; border: 1px solid {p.grid}; border-radius: 6px;
    alternate-background-color: {p.row_alt}; gridline-color: {p.grid}; outline: 0;
}}
QListWidget::item {{ min-height: 34px; max-height: 34px; padding: 0 8px; border-bottom: 1px solid {p.grid}; }}
QListWidget::item:selected, QTableWidget::item:selected {{ background: {p.selection}; color: {p.text}; }}
QTableWidget::item {{ padding: 0 8px; }}
QHeaderView::section {{
    background: {p.surface_alt}; color: {p.text}; border: none;
    border-right: 1px solid {p.grid}; border-bottom: 1px solid {p.grid};
    padding: 0 11px; font-weight: 600;
}}
QTableCornerButton::section {{ background: {p.surface_alt}; border: none; }}

QMenuBar {{ background: {p.surface}; }}
QMenuBar::item:selected {{ background: {p.surface_alt}; border-radius: 6px; }}
QMenu {{ background: {p.surface}; border: 1px solid {p.border}; padding: 4px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: {p.selection}; }}
QStatusBar {{ background: {p.surface}; color: {p.text_muted}; border-top: 1px solid {p.border}; }}
QSplitter::handle {{ background: transparent; width: 6px; }}
QProgressBar {{ border: 1px solid {p.border}; border-radius: 6px; background: {p.surface_alt};
    text-align: center; height: 16px; }}
QProgressBar::chunk {{ background: {p.accent}; border-radius: 5px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {p.border}; border-radius: 4px; min-height: 24px; }}
QScrollBar::handle:vertical:hover {{ background: {p.text_muted}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {p.border}; border-radius: 4px; min-width: 24px; }}
QToolTip {{ background: {p.surface_alt}; color: {p.text}; border: 1px solid {p.border}; padding: 4px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; }}
"""


def apply_theme(app: QApplication, name: str) -> Palette:
    global _current
    p = THEMES.get(name, LIGHT)
    _current = p
    app.setStyle("Fusion")
    pal = QPalette()
    pal.setColor(QPalette.Window, QColor(p.bg))
    pal.setColor(QPalette.WindowText, QColor(p.text))
    pal.setColor(QPalette.Base, QColor(p.surface))
    pal.setColor(QPalette.AlternateBase, QColor(p.surface_alt))
    pal.setColor(QPalette.Text, QColor(p.text))
    pal.setColor(QPalette.Button, QColor(p.surface))
    pal.setColor(QPalette.ButtonText, QColor(p.text))
    pal.setColor(QPalette.Highlight, QColor(p.accent))
    pal.setColor(QPalette.HighlightedText, QColor(p.accent_text))
    pal.setColor(QPalette.ToolTipBase, QColor(p.surface_alt))
    pal.setColor(QPalette.ToolTipText, QColor(p.text))
    pal.setColor(QPalette.PlaceholderText, QColor(p.text_muted))
    app.setPalette(pal)
    app.setStyleSheet(build_qss(p))
    # Báo cho các widget tự vẽ (hiệu ứng) đổi màu.
    for w in app.allWidgets():
        w.update()
    return p
