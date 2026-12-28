"""Hộp thoại của tab Cấu hình game: chọn kết quả Steam, nhập/sửa yêu cầu cấu hình."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog, QDoubleSpinBox, QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMessageBox, QPlainTextEdit, QVBoxLayout,
)

from game_perf.core.games.requirements import Requirement, parse_requirement
from game_perf.core.games.steam import SteamHit
from game_perf.core.games.store import GameEntry
from game_perf.ui.effects import MotionButton, install_hover


class PickSteamDialog(QDialog):
    def __init__(self, hits: list[SteamHit], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Chọn game trên Steam")
        self.setMinimumSize(460, 360)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Steam tìm thấy các game sau. Chọn đúng game:"))
        self.list = QListWidget()
        install_hover(self.list)
        for h in hits:
            it = QListWidgetItem(f"{h.name}   (ID {h.appid})")
            it.setData(256, h.appid)
            self.list.addItem(it)
        if hits:
            self.list.setCurrentRow(0)
        self.list.itemDoubleClicked.connect(lambda _i: self.accept())
        lay.addWidget(self.list, 1)
        row = QHBoxLayout()
        row.addStretch()
        cancel = MotionButton("Hủy")
        cancel.clicked.connect(self.reject)
        ok = MotionButton("Lấy cấu hình")
        ok.setProperty("primary", True)
        ok.clicked.connect(self.accept)
        row.addWidget(cancel)
        row.addWidget(ok)
        lay.addLayout(row)

    def appid(self) -> int | None:
        it = self.list.currentItem()
        return int(it.data(256)) if it else None


class _ReqBox(QGroupBox):
    def __init__(self, title: str):
        super().__init__(title)
        form = QFormLayout(self)
        self.cpu = QLineEdit()
        self.cpu.setPlaceholderText("VD: Intel Core i5-8400 / AMD Ryzen 5 2600")
        self.gpu = QLineEdit()
        self.gpu.setPlaceholderText("VD: GTX 1060 6GB / RX 580")
        self.ram = QDoubleSpinBox()
        self.ram.setRange(0, 256)
        self.ram.setSuffix(" GB")
        self.ram.setDecimals(0)
        self.vram = QDoubleSpinBox()
        self.vram.setRange(0, 48)
        self.vram.setSuffix(" GB")
        self.vram.setDecimals(0)
        self.vram.setSpecialValueText("Tự đoán")
        self.storage = QDoubleSpinBox()
        self.storage.setRange(0, 2000)
        self.storage.setSuffix(" GB")
        self.storage.setDecimals(0)
        form.addRow("CPU", self.cpu)
        form.addRow("GPU", self.gpu)
        form.addRow("RAM", self.ram)
        form.addRow("VRAM", self.vram)
        form.addRow("Dung lượng", self.storage)

    def set(self, r: Requirement) -> None:
        self.cpu.setText(r.cpu or "")
        self.gpu.setText(r.gpu or "")
        self.ram.setValue(r.ram_gb or 0)
        self.vram.setValue(r.vram_gb or 0)
        self.storage.setValue(r.storage_gb or 0)

    def get(self, old: Requirement) -> Requirement:
        return Requirement(cpu=self.cpu.text().strip(), gpu=self.gpu.text().strip(),
                           ram_gb=self.ram.value() or None, vram_gb=self.vram.value() or None,
                           storage_gb=self.storage.value() or None, os=old.os, directx=old.directx, raw=old.raw)


class GameEditDialog(QDialog):
    def __init__(self, game: GameEntry | None = None, parent=None):
        super().__init__(parent)
        self.game = game or GameEntry("")
        self.setWindowTitle("Sửa game" if game else "Thêm game (nhập tay)")
        self.setMinimumWidth(760)
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.name = QLineEdit(self.game.name)
        form.addRow("Tên game", self.name)
        lay.addLayout(form)
        grid = QGridLayout()
        self.min_box = _ReqBox("Cấu hình tối thiểu")
        self.rec_box = _ReqBox("Cấu hình đề nghị")
        self.min_box.set(self.game.min_req)
        self.rec_box.set(self.game.rec_req)
        grid.addWidget(self.min_box, 0, 0)
        grid.addWidget(self.rec_box, 0, 1)
        lay.addLayout(grid)
        paste = QGroupBox("Dán yêu cầu cấu hình (từ trang game, tùy chọn)")
        pl = QVBoxLayout(paste)
        self.paste = QPlainTextEdit()
        self.paste.setPlaceholderText("Processor: ...\nGraphics: ...\nMemory: 8 GB RAM")
        self.paste.setFixedHeight(90)
        pl.addWidget(self.paste)
        prow = QHBoxLayout()
        b_min = MotionButton("Điền vào Tối thiểu")
        b_min.clicked.connect(lambda: self._parse_into(self.min_box))
        b_rec = MotionButton("Điền vào Đề nghị")
        b_rec.clicked.connect(lambda: self._parse_into(self.rec_box))
        prow.addWidget(b_min)
        prow.addWidget(b_rec)
        prow.addStretch()
        pl.addLayout(prow)
        lay.addWidget(paste)
        nform = QFormLayout()
        self.notes = QPlainTextEdit(self.game.notes)
        self.notes.setPlaceholderText("Thiết lập bạn thấy chạy tốt nhất, ví dụ: 1440p, preset Cao, DLSS Quality, khóa 120 FPS")
        self.notes.setFixedHeight(70)
        nform.addRow("Ghi chú của bạn", self.notes)
        lay.addLayout(nform)
        row = QHBoxLayout()
        row.addStretch()
        cancel = MotionButton("Hủy")
        cancel.clicked.connect(self.reject)
        ok = MotionButton("Lưu")
        ok.setProperty("primary", True)
        ok.clicked.connect(self._save)
        row.addWidget(cancel)
        row.addWidget(ok)
        lay.addLayout(row)

    def _parse_into(self, box: _ReqBox) -> None:
        req = parse_requirement(self.paste.toPlainText())
        if req.is_empty():
            QMessageBox.information(self, "Không đọc được", "Không thấy dòng Processor/Graphics/Memory trong đoạn đã dán.")
            return
        box.set(req)

    def _save(self) -> None:
        if not self.name.text().strip():
            QMessageBox.warning(self, "Thiếu tên", "Hãy nhập tên game.")
            return
        self.game.name = self.name.text().strip()
        self.game.min_req = self.min_box.get(self.game.min_req)
        self.game.rec_req = self.rec_box.get(self.game.rec_req)
        self.game.notes = self.notes.toPlainText().strip()
        self.accept()
