"""Tab Cấu hình game: nhập game vào bảng, so yêu cầu với máy, ước lượng chơi tốt ở mức nào."""

from __future__ import annotations

import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QMessageBox

from game_perf.core.games.requirements import Estimate, PartCheck, estimate
from game_perf.core.games.steam import SteamClient, benchmark_search_url, parse_appid, store_url
from game_perf.core.games.store import GameEntry
from game_perf.ui import theme
from game_perf.ui.context import AppContext
from game_perf.ui.effects import LoadingOverlay, run_task
from game_perf.ui.pages.common import ScrollPage, button, open_url
from game_perf.ui.pages.game_dialogs import GameEditDialog, PickSteamDialog
from game_perf.ui.widgets import KeyValueTable, fit_height, item, make_table, section_title, set_row


def _gb(v) -> str:
    return f"{v:g} GB" if v else "-"


class GamesPage(ScrollPage):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self.steam = SteamClient()
        self.estimates: dict[str, Estimate] = {}

        self.body.addWidget(section_title("Cấu hình máy này"))
        self.spec_kv = KeyValueTable(label_width=180)
        self.body.addWidget(self.spec_kv)

        self.body.addWidget(section_title("Bảng check game"))
        row = QHBoxLayout()
        self.input = QLineEdit()
        self.input.setPlaceholderText("Nhập tên game, link Steam hoặc ID Steam rồi bấm Enter")
        self.input.returnPressed.connect(self.search_steam)
        row.addWidget(self.input, 1)
        row.addWidget(button("🔍  Tìm trên Steam", self.search_steam, primary=True))
        row.addWidget(button("✎  Nhập tay", self.add_manual))
        self.body.addLayout(row)

        self.table = make_table(["Game", "Nguồn", "GPU đề nghị", "Đạt tối thiểu", "Đạt đề nghị", "Chơi tốt ở"], 5,
                                {0: 240, 1: 80, 2: 220, 3: 110, 4: 110})
        self.table.setMinimumHeight(220)
        self.table.itemSelectionChanged.connect(self.show_selected)
        self.body.addWidget(self.table)

        self.body.addWidget(section_title("Chi tiết game đã chọn"))
        self.detail_kv = KeyValueTable(label_width=180)
        self.body.addWidget(self.detail_kv)
        self.compare = make_table(["Linh kiện", "Tối thiểu", "Đề nghị", "Máy bạn", "Đạt tối thiểu", "Đạt đề nghị"], 1,
                                  {0: 90, 2: 260, 3: 230, 4: 110, 5: 110})
        self.body.addWidget(self.compare)
        acts = QHBoxLayout()
        self.btn_bench = button("🌐  Tìm benchmark trên web", self.open_benchmark,
                                tooltip="Mở trình duyệt tìm video/bài đo FPS của game với card của bạn")
        self.btn_store = button("Trang Steam", self.open_store)
        self.btn_refresh = button("⟳  Lấy lại từ Steam", self.refetch)
        self.btn_tune = button("⚙  Gợi ý tinh chỉnh", self.open_tuning, primary=True)
        self.btn_edit = button("✎  Sửa", self.edit_selected)
        self.btn_del = button("🗑  Xóa khỏi bảng", self.delete_selected)
        for b in (self.btn_bench, self.btn_store, self.btn_refresh, self.btn_tune, self.btn_edit, self.btn_del):
            acts.addWidget(b)
        acts.addStretch()
        self.body.addLayout(acts)
        self.body.addStretch()
        self.overlay = LoadingOverlay(self.inner)
        ctx.bridge.spec_changed.connect(self.refresh_all)
        self.refresh_all()

    # ----- hiển thị -----
    def refresh_all(self) -> None:
        spec = self.ctx.spec
        self.spec_kv.set_rows([
            ("CPU", f"{spec.cpu_name or 'Chưa nhận ra'}" + (f"   (điểm ước lượng {spec.cpu.score:.0f})" if spec.cpu else
                                                         "   (chưa có trong bảng điểm)")),
            ("GPU", f"{spec.gpu_name or 'Chưa nhận ra'}" + (f"   (điểm ước lượng {spec.gpu.score:.0f})" if spec.gpu else
                                                         "   (chưa có trong bảng điểm)")),
            ("RAM / VRAM", f"{spec.ram_gb:g} GB / {spec.vram_gb:g} GB"),
        ])
        self.reload_table()

    def reload_table(self, select_id: str | None = None) -> None:
        cur = select_id or self._selected_id()
        games = self.ctx.games.games
        self.table.setRowCount(len(games))
        p = theme.current()
        for r, g in enumerate(games):
            est = estimate(g.min_req, g.rec_req, self.ctx.spec)
            self.estimates[g.id] = est

            def yn(v):
                return item({True: "Đạt", False: "Chưa đạt", None: "Chưa rõ"}[v],
                            color={True: p.good, False: p.bad, None: None}[v], bold=v is not None)
            set_row(self.table, r, [item(g.name, bold=True, data=g.id), item(g.source),
                                    item(g.rec_req.gpu or g.min_req.gpu or "-", tooltip=g.rec_req.gpu),
                                    yn(est.meets_min), yn(est.meets_rec), item(est.tier, tooltip=est.tier)])
        if cur:
            for r in range(self.table.rowCount()):
                if self.table.item(r, 0).data(Qt.UserRole) == cur:
                    self.table.selectRow(r)
                    break
        elif games:
            self.table.selectRow(0)
        self.show_selected()

    def _selected_id(self) -> str | None:
        r = self.table.currentRow()
        if r < 0 or not self.table.item(r, 0):
            return None
        return self.table.item(r, 0).data(Qt.UserRole)

    def _selected(self) -> GameEntry | None:
        gid = self._selected_id()
        return self.ctx.games.get(gid) if gid else None

    def show_selected(self) -> None:
        g = self._selected()
        for b in (self.btn_bench, self.btn_refresh, self.btn_tune, self.btn_edit, self.btn_del, self.btn_store):
            b.setEnabled(g is not None)
        if g is None:
            self.detail_kv.set_rows([("Game", "Chưa chọn game")])
            self.compare.setRowCount(0)
            fit_height(self.compare)
            return
        self.btn_store.setEnabled(bool(g.appid))
        self.btn_refresh.setEnabled(bool(g.appid))
        est = self.estimates.get(g.id) or estimate(g.min_req, g.rec_req, self.ctx.spec)
        p = theme.current()
        color = p.good if est.meets_rec else (p.bad if est.meets_min is False else p.warn)
        rows = [
            ("Game", g.name + (f"   (Steam ID {g.appid})" if g.appid else "")),
            ("Chơi tốt ở", est.tier, color),
            ("Giải thích", est.detail),
            ("Độ tin cậy", f"{est.confidence}: dựa trên bảng điểm ước lượng, nên xem thêm benchmark thật"),
        ]
        if g.notes:
            rows.append(("Ghi chú của bạn", g.notes))
        if g.fetched:
            rows.append(("Lấy từ Steam lúc", time.strftime("%d/%m/%Y %H:%M", time.localtime(g.fetched))))
        self.detail_kv.set_rows(rows)
        self._fill_compare(g, est)

    def _fill_compare(self, g: GameEntry, est: Estimate) -> None:
        spec = self.ctx.spec
        p = theme.current()
        mins = {c.part: c for c in est.checks_min}
        recs = {c.part: c for c in est.checks_rec}
        parts = [("CPU", g.min_req.cpu, g.rec_req.cpu, spec.cpu_name),
                 ("GPU", g.min_req.gpu, g.rec_req.gpu, spec.gpu_name),
                 ("RAM", _gb(g.min_req.ram_gb), _gb(g.rec_req.ram_gb), _gb(spec.ram_gb)),
                 ("VRAM", _gb(g.min_req.vram_gb or (mins.get("VRAM").req_score if mins.get("VRAM") else None)),
                  _gb(g.rec_req.vram_gb or (recs.get("VRAM").req_score if recs.get("VRAM") else None)), _gb(spec.vram_gb)),
                 ("Ổ cứng", _gb(g.min_req.storage_gb), _gb(g.rec_req.storage_gb), "")]

        def mark(c: PartCheck | None):
            if c is None or c.ok is None:
                return item("Chưa rõ" if c and c.required else "-",
                            tooltip="Không nhận ra linh kiện trong bảng điểm" if c and c.required else "")
            return item("Đạt" if c.ok else "Chưa đạt", color=p.good if c.ok else p.bad, bold=True,
                        tooltip=f"Nhận ra: {c.matched}" if c.matched else "")
        self.compare.setRowCount(len(parts))
        for r, (part, mn, rc, mine) in enumerate(parts):
            set_row(self.compare, r, [item(part, bold=True), item(mn or "-", tooltip=mn), item(rc or "-", tooltip=rc),
                                      item(mine or "-", tooltip=mine), mark(mins.get(part)), mark(recs.get(part))])
        fit_height(self.compare)

    # ----- thêm game -----
    def search_steam(self) -> None:
        text = self.input.text().strip()
        if not text:
            return
        appid = parse_appid(text)
        if appid:
            self._fetch(appid)
            return
        run_task(lambda: self.steam.search(text), self._on_hits, self._on_error,
                 overlay=self.overlay, message="Đang tìm trên Steam...")

    def _on_hits(self, hits) -> None:
        if not hits:
            QMessageBox.information(self, "Không thấy", "Steam không có game nào khớp. Thử tên tiếng Anh, "
                                    "hoặc bấm Nhập tay.")
            return
        dlg = PickSteamDialog(hits, self)
        if dlg.exec() and dlg.appid():
            self._fetch(dlg.appid())

    def _fetch(self, appid: int) -> None:
        run_task(lambda: self.steam.details(appid), self._on_details, self._on_error,
                 overlay=self.overlay, message="Đang lấy cấu hình từ Steam...")

    def _on_details(self, sg) -> None:
        entry = GameEntry(sg.name, sg.min_req, sg.rec_req, appid=sg.appid, source="Steam",
                          genres=sg.genres or [], fetched=time.time())
        if sg.min_req.is_empty() and sg.rec_req.is_empty():
            QMessageBox.information(self, "Thiếu thông tin", "Steam không ghi cấu hình cho game này. Bấm Sửa để nhập tay.")
        entry = self.ctx.games.add(entry)
        self.input.clear()
        self.reload_table(entry.id)

    def _on_error(self, msg: str) -> None:
        QMessageBox.warning(self, "Không lấy được", f"{msg}\n\nKiểm tra mạng, hoặc bấm Nhập tay.")

    def add_manual(self) -> None:
        dlg = GameEditDialog(parent=self)
        if self.input.text().strip() and not parse_appid(self.input.text()):
            dlg.name.setText(self.input.text().strip())
        if dlg.exec():
            g = self.ctx.games.add(dlg.game)
            self.input.clear()
            self.reload_table(g.id)

    # ----- nút chi tiết -----
    def edit_selected(self) -> None:
        g = self._selected()
        if g and GameEditDialog(g, self).exec():
            self.ctx.games.update(g)
            self.reload_table(g.id)

    def delete_selected(self) -> None:
        g = self._selected()
        if g and QMessageBox.question(self, "Xóa", f"Xóa '{g.name}' khỏi bảng check?") == QMessageBox.Yes:
            self.ctx.games.remove(g.id)
            self.reload_table()

    def refetch(self) -> None:
        g = self._selected()
        if g and g.appid:
            self._fetch(g.appid)

    def open_benchmark(self) -> None:
        g = self._selected()
        if g:
            spec = self.ctx.spec
            open_url(benchmark_search_url(g.name, spec.gpu.name if spec.gpu else spec.gpu_name,
                                          spec.cpu.name if spec.cpu else ""))

    def open_store(self) -> None:
        g = self._selected()
        if g and g.appid:
            open_url(store_url(g.appid))

    def open_tuning(self) -> None:
        g = self._selected()
        if g:
            self.ctx.bridge.open_tuning_for.emit(g.id)
