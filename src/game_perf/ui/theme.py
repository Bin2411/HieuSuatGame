"""Theme sáng / tối cho app. Màu đặt một chỗ, stylesheet sinh từ bảng màu."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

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
    line: str        # viền ô tích, ô nhập: phải nhìn ra được nên tương phản ít nhất 3 với nền
    good: str = "#2e9d5b"
    warn: str = "#e8a317"
    bad: str = "#e53935"
    series: tuple = ("#4f6bed", "#13b5a6", "#f08c2e", "#d6457a", "#8a5cf6", "#5aa83f")


# Gam trầm ấm: nâu cà phê, nhấn màu đồng. Mọi cặp chữ / nền đã tính, chữ thường đạt ít nhất 4,5.
LIGHT = Palette(
    name="light", bg="#f6f0e8", surface="#fffbf6", surface_alt="#efe6db", border="#ddd0c1",
    text="#2a201a", text_muted="#66584d", accent="#9c4723", accent_text="#ffffff",
    hover="#b8623a", selection="#f5dac8", grid="#d6c8b8", row_alt="#faf4ec", line="#95826f",
    good="#286a3b", warn="#7a5400", bad="#a9322a",
    series=("#9c4723", "#2d7f78", "#a87410", "#a83e63", "#6d55a8", "#4c7d2e"),
)
DARK = Palette(
    name="dark", bg="#15110e", surface="#1f1915", surface_alt="#2a221d", border="#3a2f28",
    text="#f4ece3", text_muted="#b8a799", accent="#e0915c", accent_text="#21130a",
    hover="#f0ad7e", selection="#4b3223", grid="#46392f", row_alt="#251e19", line="#806d5f",
    good="#86c58c", warn="#ecc257", bad="#f5827a",
    series=("#e0915c", "#6fc2b4", "#ecc257", "#e58aa4", "#b59ae0", "#9cc46a"),
)
THEMES = {"light": LIGHT, "dark": DARK}

_current: Palette = LIGHT


def current() -> Palette:
    return _current


def build_qss(p: Palette) -> str:
    here = Path(__file__).parent.as_posix()
    return f"""
* {{ font-family: "Segoe UI", "Inter", "Noto Sans", sans-serif; font-size: 10pt; }}
QMainWindow, QDialog, QWidget#root {{ background: {p.bg}; color: {p.text}; }}
QWidget {{ color: {p.text}; }}
QLabel {{ background: transparent; }}
QLabel[hint="true"] {{ color: {p.text_muted}; }}
QLabel#appTitle {{ font-size: 15pt; font-weight: 600; }}
QLabel#pageTitle {{ font-size: 16pt; font-weight: 600; }}
QWidget#topBar {{ background: {p.surface}; border-bottom: 1px solid {p.border}; }}
QFrame#card {{ background: {p.surface}; border: 1px solid {p.border}; border-radius: 14px; }}
QLabel#cardValue {{ font-size: 23pt; font-weight: 600; }}
QLabel#cardLabel {{ color: {p.text_muted}; font-weight: 600; }}
QLabel#cardUnit {{ color: {p.text_muted}; font-size: 11pt; }}
QLabel#sectionTitle {{ font-size: 12pt; font-weight: 600; padding-top: 4px; }}
QPlainTextEdit#log {{ font-family: "Cascadia Mono", "Consolas", "DejaVu Sans Mono", monospace; font-size: 9pt; }}

QPushButton {{
    background: {p.surface}; border: 1px solid {p.border}; border-radius: 8px;
    padding: 7px 16px; color: {p.text};
}}
QPushButton:hover {{ border-color: {p.accent}; background: {p.surface_alt}; }}
QPushButton:pressed {{ background: {p.selection}; }}
QPushButton:disabled {{ color: {p.text_muted}; border-color: {p.border}; background: {p.surface_alt}; }}
QPushButton[primary="true"] {{ color: {p.accent_text}; border: 1px solid {p.accent}; font-weight: 600;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {p.hover if p.name == "dark" else p.accent}, stop:1 {p.accent}); }}
QPushButton[primary="true"]:hover {{ background: {p.hover}; }}
QPushButton#iconButton {{ padding: 6px 10px; border-radius: 16px; }}

QLineEdit, QPlainTextEdit, QComboBox, QDateEdit, QDateTimeEdit, QSpinBox {{
    background: {p.surface}; border: 1px solid {p.line}; border-radius: 8px; padding: 6px 10px;
    selection-background-color: {p.accent}; selection-color: {p.accent_text};
}}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QDateEdit:focus, QSpinBox:focus {{
    border: 1px solid {p.accent};
}}
QSpinBox::up-button, QDoubleSpinBox::up-button, QDateEdit::up-button, QTimeEdit::up-button, QDateTimeEdit::up-button {{
    subcontrol-origin: border; subcontrol-position: top right; width: 24px; border: none; }}
QSpinBox::down-button, QDoubleSpinBox::down-button, QDateEdit::down-button, QTimeEdit::down-button, QDateTimeEdit::down-button {{
    subcontrol-origin: border; subcontrol-position: bottom right; width: 24px; border: none; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow, QDateEdit::up-arrow, QTimeEdit::up-arrow, QDateTimeEdit::up-arrow {{
    image: url("{here}/up_{p.name}.svg"); width: 10px; height: 10px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow, QDateEdit::down-arrow, QTimeEdit::down-arrow, QDateTimeEdit::down-arrow {{
    image: url("{here}/down_{p.name}.svg"); width: 10px; height: 10px; }}
QComboBox QAbstractItemView {{ background: {p.surface}; border: 1px solid {p.border};
    selection-background-color: {p.selection}; selection-color: {p.text}; }}

QTabWidget::pane {{ border: 1px solid {p.border}; border-radius: 10px; background: {p.surface}; top: -1px; }}
QTabWidget#mainTabs::pane {{ border: none; background: {p.bg}; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{
    background: transparent; color: {p.text_muted}; padding: 11px 16px 13px 16px; margin-right: 2px;
    border: none;
}}
QTabBar::tab:selected {{ color: {p.text}; }}

QListWidget, QTableWidget {{
    background: {p.surface}; border: 1px solid {p.grid}; border-radius: 10px;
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
QHeaderView {{ background: transparent; border: none; }}
QHeaderView::section:first {{ border-top-left-radius: 9px; }}
QHeaderView::section:last {{ border-top-right-radius: 9px; border-right: none; }}
QTableWidget QPushButton {{ margin: 4px 6px; padding: 2px 10px; border-radius: 7px; background: {p.surface_alt}; }}
QTableCornerButton::section {{ background: {p.surface_alt}; border: none; }}

QMenuBar {{ background: {p.surface}; }}
QMenuBar::item:selected {{ background: {p.surface_alt}; border-radius: 6px; }}
QMenu {{ background: {p.surface_alt}; border: 1px solid {p.border}; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: {p.selection}; }}
QStatusBar {{ background: {p.surface}; color: {p.text_muted}; border-top: 1px solid {p.border}; }}
QSplitter::handle {{ background: transparent; width: 6px; }}
QProgressBar {{ border: 1px solid {p.border}; border-radius: 8px; background: {p.surface_alt};
    text-align: center; height: 16px; }}
QProgressBar::chunk {{ background: {p.accent}; border-radius: 7px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {p.border}; border-radius: 4px; min-height: 24px; }}
QScrollBar::handle:vertical:hover {{ background: {p.text_muted}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {p.border}; border-radius: 4px; min-width: 24px; }}
QToolTip {{ background: {p.surface_alt}; color: {p.text}; border: 1px solid {p.border}; padding: 6px; }}
QCheckBox::indicator, QTableWidget::indicator, QListWidget::indicator {{ width: 16px; height: 16px;
    border: 1px solid {p.line}; border-radius: 5px; background: {p.surface_alt}; }}
QCheckBox::indicator:hover {{ border-color: {p.accent}; }}
QCheckBox::indicator:checked, QTableWidget::indicator:checked, QListWidget::indicator:checked {{
    background: {p.accent}; border-color: {p.accent}; image: url("{here}/check_{p.name}.svg"); }}
QTableWidget QProgressBar {{ margin: 8px; border: none; }}
QTableWidget QProgressBar::chunk {{ background: {p.selection}; }}
QComboBox {{ padding-right: 28px; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow {{ image: url("{here}/down_{p.name}.svg"); width: 12px; height: 12px; }}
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
