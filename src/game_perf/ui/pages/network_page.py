"""Tab Mạng: đo đường truyền, chỉ ra lỗi, sửa khi người dùng bấm, và bật tắt VPN."""

from __future__ import annotations

from PySide6.QtWidgets import QFileDialog, QGridLayout, QHBoxLayout, QLabel, QMessageBox

from game_perf.core.net import fix, health, probe, vpn
from game_perf.ui import theme
from game_perf.ui.context import AppContext
from game_perf.ui.effects import LoadingOverlay, run_task
from game_perf.ui.pages.common import ScrollPage, button, hrow, open_url
from game_perf.ui.widgets import MetricCard, fit_height, item, make_table, section_title, set_row

COUNTRY = {"VN": "Việt Nam", "SG": "Singapore", "HK": "Hồng Kông", "JP": "Nhật Bản", "KR": "Hàn Quốc", "US": "Mỹ", "DE": "Đức", "NL": "Hà Lan", "TH": "Thái Lan", "TW": "Đài Loan"}
WARN = ("Đổi vùng có thể trái quy định của một số game và cửa hàng. Steam cấm dùng VPN để đổi vùng mua hàng, tài khoản có thể bị khóa. "
        "Chỉ nên dùng để vào khi bị chặn hoặc chơi máy chủ vùng khác, đừng thanh toán lúc đang đổi vùng.")


class NetworkPage(ScrollPage):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx, self.loaded, self.report = ctx, False, None
        head = QHBoxLayout()
        self.title = section_title("Đường truyền")
        head.addWidget(self.title)
        head.addStretch()
        head.addWidget(button("Đo tốc độ", self.run_speed, tooltip="Tải và gửi dữ liệu trong khoảng 12 giây. Mạng nhanh có thể tốn vài trăm MB."))
        head.addWidget(button("Đo lại", self.measure, primary=True))
        self.body.addLayout(head)
        grid = QGridLayout()
        grid.setSpacing(10)
        self.cards = {}
        for i, (key, label, unit) in enumerate((("ping", "Ping", "ms"), ("jitter", "Jitter", "ms"), ("loss", "Mất gói", "%"), ("down", "Tải xuống", "Mbps"), ("up", "Tải lên", "Mbps"))):
            self.cards[key] = MetricCard(label, unit)
            grid.addWidget(self.cards[key], 0, i)
        self.body.addLayout(grid)
        self.table = make_table(["Mục", "Kết quả", "Đánh giá", "Nên làm gì", ""], 3, {0: 230, 1: 220, 2: 100, 4: 170})
        self.table.itemSelectionChanged.connect(self._advice)
        self.body.addWidget(self.table)
        self.advice = QLabel("Bấm vào một dòng để xem đầy đủ gợi ý.")
        self.advice.setWordWrap(True)
        self.body.addWidget(self.advice)
        self.restore = button("Trả DNS về như cũ", lambda: self.do("net:restore"))
        self.body.addLayout(hrow(button("Xóa bộ nhớ DNS", lambda: self.do("net:flush")), self.restore, button("Đặt lại mạng Windows", lambda: self.do("net:reset"))))

        self.body.addWidget(section_title("Độ trễ tới các vùng"))
        self.regions = make_table(["Vùng máy chủ", "Độ trễ", "Chơi game thế nào"], 2, {0: 230, 1: 220})
        self.body.addWidget(self.regions)

        self.body.addWidget(section_title("VPN"))
        self.state = QLabel("Đang xem...")
        self.state.setWordWrap(True)
        self.body.addWidget(self.state)
        self.vpns = make_table(["Đường VPN", "Dùng để", "Trạng thái", ""], 1, {0: 230, 2: 140, 3: 190})
        self.body.addWidget(self.vpns)
        self.body.addLayout(hrow(button("Thêm file WireGuard (.conf)", self.add_conf), button("Cách lấy file miễn phí từ Proton VPN", lambda: open_url(vpn.PROTON_PAGE))))
        note = QLabel(WARN)
        note.setProperty("hint", True)
        note.setWordWrap(True)
        self.body.addWidget(note)
        self.body.addStretch()
        self.overlay = LoadingOverlay(self.inner)

    def on_show(self) -> None:
        if not self.loaded:
            self.loaded = True
            if not self.ctx.demo:
                self.measure()

    def _fail(self, text: str) -> None:
        QMessageBox.warning(self, "Mạng", text)

    # ----- đo -----
    def measure(self) -> None:
        def work(progress):
            return health.measure(progress), self._vpn_rows()
        run_task(work, self._measured, self._fail, overlay=self.overlay, message="Đang đo", with_progress=True)

    def _measured(self, got) -> None:
        r, vpns = got
        self.report = r
        p = theme.current()
        for key, v, bad in (("ping", r.internet.avg, 80), ("jitter", r.internet.jitter, 15), ("loss", r.internet.loss, health.LOSS)):
            self.cards[key].set_value("-" if v is None else f"{v:.1f}" if key == "loss" and 0 < v < 10 else f"{v:.0f}", None if v is None else p.bad if v >= bad else p.good, r.adapter.name if key == "ping" and r.adapter else "")
        self.checks = health.checks(r)
        self.title.setText(health.score(self.checks)[0])
        self.table.setRowCount(len(self.checks))
        for i, c in enumerate(self.checks):
            word, color = {True: ("Tốt", p.good), False: ("Cần sửa", p.bad), None: ("Tham khảo", None)}[c.ok]
            set_row(self.table, i, [item(c.name, bold=True), item(c.value, tooltip=c.value), item(word, color, bold=c.ok is not None), item(c.advice, tooltip=c.advice), item("")])
            self.table.setCellWidget(i, 4, button(c.action_label, lambda _=False, a=c.action: self.do(a)) if c.action else None)
        fit_height(self.table)
        self.regions.setRowCount(len(r.regions))
        for i, (name, ms) in enumerate(sorted(r.regions.items(), key=lambda x: x[1] or 1e9)):
            word, color = (("Không nối được", p.bad) if ms is None else ("Chơi tốt mọi thể loại", p.good) if ms < 60 else ("Chơi được, game đối kháng hơi trễ", p.warn) if ms < 120 else ("Trễ rõ, hợp game chơi chậm", p.bad))
            set_row(self.regions, i, [item(name, bold=True), item("-" if ms is None else f"{ms:.0f} ms", align_right=True), item(word, color)])
        fit_height(self.regions)
        self.restore.setVisible(fix.can_restore())
        self._show_vpns(vpns)

    def _advice(self) -> None:
        r = self.table.currentRow()
        if self.report and 0 <= r < len(self.checks):
            self.advice.setText(f"<b>{self.checks[r].name}:</b> {self.checks[r].advice}")

    def run_speed(self) -> None:
        def done(got):
            down, up, busy = got
            self.cards["down"].set_value("-" if down is None else f"{down:.0f}")
            self.cards["up"].set_value("-" if up is None else f"{up:.0f}", sub=f"Ping lúc đang tải: {busy:.0f} ms" if busy else "")
        run_task(lambda progress: probe.speed(progress), done, self._fail, overlay=self.overlay, message="Đang đo tốc độ", with_progress=True)

    # ----- sửa -----
    def do(self, action: str) -> None:
        kind, _, arg = action.removeprefix("net:").partition(":")
        if action.startswith("ms-settings:"):
            return open_url(action)
        if kind == "vpn":
            return self.ensureWidgetVisible(self.vpns)
        card = self.report.adapter if self.report else None
        if kind == "dns" and card is None:
            return self._fail("Đo mạng trước đã.")
        jobs = {"flush": ("", fix.flush),
                "dns": (f"Đổi DNS của {card.name if card else ''} sang {arg} và bật mã hóa DNS?\nDNS cũ được nhớ lại, trả về được bằng một nút.", lambda: fix.set_dns(card, arg)),
                "restore": ("Trả DNS về như trước khi đổi?", fix.restore_dns),
                "renew": ("Xin lại địa chỉ mạng? Mạng sẽ ngắt vài giây, đang chơi online thì bị văng.", fix.renew),
                "reset": ("Đặt lại phần mạng của Windows? Chỉ dùng khi mạng lỗi mà cách khác không được.\nIP bạn tự đặt sẽ mất, VPN có thể phải mở lại. Cần khởi động lại máy.", fix.reset_stack)}
        ask, work = jobs[kind]
        if ask and QMessageBox.question(self, "Mạng", ask) != QMessageBox.Yes:
            return
        self._run(work)

    def _run(self, work) -> None:
        def done(text):
            self.ctx.bridge.status_message.emit(text)
            self.measure()
        run_task(work, done, self._fail, overlay=self.overlay, message="Đang làm, Windows có thể hỏi quyền quản trị")

    # ----- VPN -----
    def _vpn_rows(self) -> tuple[str, str, list[str], bool, list[vpn.Conf]]:
        return vpn.region(), vpn.warp_state(), vpn.running(), vpn.wg_exe() is not None, [vpn.read_conf(p) for p in self.ctx.settings.get("wg_confs")]

    def _show_vpns(self, got) -> None:
        loc, warp, live, has_wg, confs = got
        p = theme.current()
        where = COUNTRY.get(loc, loc) if loc else "không rõ"
        self.state.setText(f"Các trang web đang thấy bạn ở: <b>{where}</b>.")
        rows = [("Cloudflare WARP", "Vào Steam và trang bị chặn. Miễn phí, không đổi được vùng.", {"on": "Đang bật", "busy": "Đang nối", "off": "Đang tắt", "none": "Chưa cài"}[warp], warp == "on",
                 ("Tải trang chính thức", lambda: open_url(vpn.WARP_PAGE)) if warp == "none" else ("Tắt", lambda: self._warp(False)) if warp == "on" else ("Bật", lambda: self._warp(True)))]
        for c in confs:
            on = c.name in live
            act = ("Bỏ khỏi danh sách", lambda c=c: self._forget(c)) if not c.ok else ("Tải WireGuard", lambda: open_url(vpn.WG_PAGE)) if not has_wg else \
                  ("Tắt", lambda c=c: self._run(lambda: vpn.down(c.name))) if on else ("Bật", lambda c=c: self._up(c))
            rows.append((c.name, f"Đi qua máy chủ {c.server}. Đổi vùng theo máy chủ." if c.ok else c.why, "Đang bật" if on else "Đang tắt" if c.ok else "Không dùng được", on, act))
        if not confs:
            rows.append(("WireGuard", "Chơi ở vùng khác. Cần file .conf của nhà cung cấp VPN bạn chọn.", "Chưa có file" if has_wg else "Chưa cài", False,
                         ("Thêm file", self.add_conf) if has_wg else ("Tải WireGuard", lambda: open_url(vpn.WG_PAGE))))
        self.vpns.setRowCount(len(rows))
        for i, (name, use, state, on, (label, act)) in enumerate(rows):
            set_row(self.vpns, i, [item(name, bold=True), item(use, tooltip=use), item(state, p.good if on else None, bold=on), item("")])
            self.vpns.setCellWidget(i, 3, button(label, lambda _=False, a=act: a()))
        fit_height(self.vpns)

    def _warp(self, on: bool) -> None:
        if not on and QMessageBox.question(self, "WARP", "Tắt WARP? Steam và một số trang có thể bị chặn lại.") != QMessageBox.Yes:
            return
        if on and vpn.running():
            return self._fail("Đang bật WireGuard. Tắt nó trước, hai VPN chạy cùng lúc sẽ mất mạng.")
        self._run(lambda: vpn.warp(on))

    def _up(self, c: vpn.Conf) -> None:
        if QMessageBox.question(self, "VPN", f"Bật {c.name}?\n\n{WARN}") != QMessageBox.Yes:
            return

        def work():
            if vpn.warp_state() == "on":
                vpn.warp(False)
                try:
                    return vpn.up(c)
                except OSError:         # không bật được thì trả WARP lại như cũ
                    vpn.warp(True)
                    raise
            return vpn.up(c)
        self._run(work)

    def add_conf(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Chọn file cấu hình WireGuard", "", "WireGuard (*.conf)")
        if not path:
            return
        c = vpn.read_conf(path)
        if not c.ok:
            return self._fail(c.why)
        now = self.ctx.settings.get("wg_confs")
        if path not in now:
            self.ctx.settings.set("wg_confs", [*now, path])
        run_task(self._vpn_rows, self._show_vpns, self._fail)

    def _forget(self, c: vpn.Conf) -> None:
        self.ctx.settings.set("wg_confs", [p for p in self.ctx.settings.get("wg_confs") if p != c.path])
        run_task(self._vpn_rows, self._show_vpns, self._fail)
