"""Hộp thoại Kiểm tra cập nhật và cài token GitHub."""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QProcess, Qt
from PySide6.QtWidgets import (
    QApplication, QDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QProgressBar,
    QTextBrowser, QVBoxLayout,
)

from game_perf import UPDATE_REPO, __version__
from game_perf.core import updater
from game_perf.ui import theme
from game_perf.ui.effects import LoadingOverlay, MotionButton, run_task

TOKEN_HELP = (
    "<b>Không bắt buộc.</b> App kiểm tra cập nhật được mà không cần token. Chỉ nên cài nếu hay gặp lỗi "
    "\"GitHub từ chối\" (GitHub giới hạn 60 lần hỏi mỗi giờ cho một mạng khi không có token).<br>"
    "Cách tạo: github.com → ảnh đại diện → Settings → Developer settings → Personal access tokens → "
    "<b>Fine-grained tokens</b> → Generate new token.<br>"
    "Repository access: <b>Public repositories</b>. Không bật quyền nào.<br>"
    "Token lưu trong file github_token.txt ở thư mục dữ liệu của app, không nằm trong mã nguồn."
)


class TokenDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Token GitHub cho cập nhật")
        self.setMinimumWidth(520)
        lay = QVBoxLayout(self)
        info = QLabel(TOKEN_HELP)
        info.setWordWrap(True)
        info.setTextFormat(Qt.RichText)
        lay.addWidget(info)
        self.edit = QLineEdit()
        self.edit.setEchoMode(QLineEdit.Password)
        self.edit.setPlaceholderText("Dán token (github_pat_...)")
        lay.addWidget(self.edit)
        self.state = QLabel("Đã có token." if updater.read_token() else "Chưa có token.")
        self.state.setProperty("hint", True)
        lay.addWidget(self.state)
        row = QHBoxLayout()
        clear = MotionButton("Xóa token")
        clear.clicked.connect(self._clear)
        row.addWidget(clear)
        row.addStretch()
        cancel = MotionButton("Hủy")
        cancel.clicked.connect(self.reject)
        save = MotionButton("Lưu token")
        save.setProperty("primary", True)
        save.clicked.connect(self._save)
        row.addWidget(cancel)
        row.addWidget(save)
        lay.addLayout(row)

    def _save(self) -> None:
        tok = self.edit.text().strip()
        if not tok:
            QMessageBox.warning(self, "Trống", "Hãy dán token vào ô.")
            return
        updater.save_token(tok)
        self.accept()

    def _clear(self) -> None:
        updater.clear_token()
        self.state.setText("Đã xóa token.")


class UpdateDialog(QDialog):
    def __init__(self, parent=None, auto_check: bool = True, repo: str = UPDATE_REPO):
        super().__init__(parent)
        self.repo = repo
        self.release: updater.ReleaseInfo | None = None
        self.install_dir = updater.find_install_dir()
        self.setWindowTitle("Kiểm tra cập nhật")
        self.setMinimumSize(560, 420)
        lay = QVBoxLayout(self)
        title = QLabel("Cập nhật app")
        title.setObjectName("pageTitle")
        lay.addWidget(title)
        self.current = QLabel(f"Bản đang dùng: <b>v{__version__}</b>")
        lay.addWidget(self.current)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        self.notes = QTextBrowser()
        self.notes.setOpenExternalLinks(False)
        self.notes.setPlaceholderText("Ghi chú thay đổi của bản mới sẽ hiện ở đây.")
        lay.addWidget(self.notes, 1)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.hide()
        lay.addWidget(self.bar)
        keep = QLabel("Dữ liệu và cài đặt của bạn được giữ nguyên. Bản cũ được sao lưu trong thư mục backup.")
        keep.setWordWrap(True)
        lay.addWidget(keep)
        row = QHBoxLayout()
        self.btn_token = MotionButton("Token GitHub...")
        self.btn_token.clicked.connect(self._token)
        row.addWidget(self.btn_token)
        row.addStretch()
        self.btn_check = MotionButton("Kiểm tra lại")
        self.btn_check.clicked.connect(self.check)
        self.btn_update = MotionButton("Cập nhật")
        self.btn_update.setProperty("primary", True)
        self.btn_update.setEnabled(False)
        self.btn_update.clicked.connect(self.start_update)
        close = MotionButton("Đóng")
        close.clicked.connect(self.reject)
        for b in (self.btn_check, self.btn_update, close):
            row.addWidget(b)
        lay.addLayout(row)
        self.overlay = LoadingOverlay(self)
        if auto_check:
            self.check()

    # --- kiểm tra ---
    def _updater(self) -> updater.GitHubUpdater:
        return updater.GitHubUpdater(self.repo, updater.read_token())

    def check(self) -> None:
        self.btn_update.setEnabled(False)
        self.status.setText("Đang hỏi GitHub...")
        run_task(lambda: self._updater().latest_release(), self._on_release, self._on_error,
                 overlay=self.overlay, message="Đang kiểm tra bản mới...")

    def _on_release(self, rel: updater.ReleaseInfo) -> None:
        self.release = rel
        self.btn_update.setEnabled(False)
        self.notes.setMarkdown(f"## {rel.name}\n\n{rel.notes or '(Không có ghi chú)'}")
        if updater.is_newer(rel.version, __version__):
            ok, why = updater.can_self_update(self.install_dir)
            if ok:
                self.status.setText(f"Có bản mới <b>v{rel.version}</b>. Bấm Cập nhật để cài.")
                self.btn_update.setEnabled(True)
            else:
                self.status.setText(f"Có bản mới v{rel.version}, nhưng không tự cập nhật được: {why}")
        else:
            self.status.setText(f"Bạn đang dùng bản mới nhất (v{__version__}).")

    def _on_error(self, msg: str) -> None:
        self.status.setText(f"<span style='color:{theme.current().bad}'>{msg}</span>")

    # --- cập nhật ---
    def start_update(self) -> None:
        rel = self.release
        if rel is None:
            return
        if QMessageBox.question(self, "Cập nhật",
                                f"Tải và cài v{rel.version}? App sẽ khởi động lại sau khi xong.") != QMessageBox.Yes:
            return
        self.btn_update.setEnabled(False)
        self.btn_check.setEnabled(False)
        self.bar.setValue(0)
        self.bar.show()
        token = updater.read_token()
        install_dir = self.install_dir

        def work(progress):
            tmp = Path(tempfile.mkdtemp(prefix="hsg-update-"))
            gh = updater.GitHubUpdater(self.repo, token)
            zip_path = gh.download(rel, tmp / "update.zip", progress)
            backup = updater.apply_update(zip_path, install_dir, __version__, progress)
            return backup

        run_task(work, self._on_installed, self._on_install_error, overlay=self.overlay,
                 message="Đang cập nhật...", with_progress=True,
                 on_progress=lambda pct, _m: self.bar.setValue(pct))

    def _on_install_error(self, msg: str) -> None:
        self.bar.hide()
        self.btn_check.setEnabled(True)
        self.btn_update.setEnabled(self.release is not None)
        QMessageBox.critical(self, "Cập nhật thất bại", f"{msg}\n\nBản đang chạy không bị thay đổi.")

    def _on_installed(self, backup: Path) -> None:
        self.bar.setValue(100)
        if updater.requirements_changed(backup, self.install_dir):
            self.status.setText("Đang cài thư viện mới...")
            run_task(self._pip_install, lambda _r: self._restart(), self._on_pip_error,
                     overlay=self.overlay, message="Đang cài thư viện mới...")
        else:
            self._restart()

    def _pip_install(self):
        subprocess.run([sys.executable, "-m", "pip", "install", "-r",
                        str(self.install_dir / "requirements.txt")], check=True)

    def _on_pip_error(self, msg: str) -> None:
        QMessageBox.warning(self, "Cài thư viện", f"Cài thư viện mới bị lỗi: {msg}\nApp vẫn khởi động lại, "
                            "nếu lỗi hãy chạy lại run.bat.")
        self._restart()

    def _restart(self) -> None:
        QMessageBox.information(self, "Đã cập nhật",
                                f"Đã cập nhật lên v{self.release.version}. App sẽ khởi động lại.")
        args = ["-m", "game_perf"] + [a for a in sys.argv[1:] if a == "--demo"]
        if sys.platform == "win32" and Path(sys.executable).name.lower() == "python.exe":
            pyw = Path(sys.executable).with_name("pythonw.exe")
            exe = str(pyw) if pyw.exists() else sys.executable
        else:
            exe = sys.executable
        QProcess.startDetached(exe, args, str(self.install_dir / "src"))
        QApplication.quit()

    def _token(self) -> None:
        if TokenDialog(self).exec():
            self.check()
