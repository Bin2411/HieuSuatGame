"""Cập nhật app từ bản phát hành (release) trên GitHub.

Luồng: hỏi GitHub bản mới nhất -> so với phiên bản đang chạy -> tải file zip mã nguồn
-> sao lưu bản cũ -> thay các thư mục/file của app -> khởi động lại.
Dữ liệu người dùng nằm ở %APPDATA%\\HieuSuatGame nên không bị đụng tới.
Nếu thay file giữa chừng bị lỗi, app tự chép lại bản cũ.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

from game_perf.core.paths import data_dir

API = "https://api.github.com"
# Những thứ thuộc về app sẽ được thay khi cập nhật. .venv và dữ liệu không nằm trong đây.
MANAGED_ITEMS = (
    "src", "tests", "README.md", "CHANGELOG.md", "requirements.txt",
    "requirements-dev.txt", "run.bat", "run_demo.bat", "run_admin.bat",
)
TOKEN_FILE = "github_token.txt"


class UpdateError(RuntimeError):
    pass


def parse_version(text: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", text.strip().lstrip("vV").split("-")[0])
    if not nums:
        raise ValueError(f"Phiên bản không hợp lệ: {text!r}")
    return tuple(int(n) for n in nums[:3]) + (0,) * (3 - min(3, len(nums)))


def is_newer(remote: str, local: str) -> bool:
    return parse_version(remote) > parse_version(local)


@dataclass
class ReleaseInfo:
    tag: str
    version: str
    name: str
    notes: str
    zip_url: str
    published: str = ""


# ---------- Token (chỉ cần khi repo riêng tư) ----------

def token_path() -> Path:
    return data_dir() / TOKEN_FILE


def read_token() -> str | None:
    env = os.environ.get("HIEUSUATGAME_GITHUB_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if env:
        return env.strip()
    path = token_path()
    if path.exists():
        text = path.read_text(encoding="utf-8").strip()
        return text or None
    return None


def save_token(token: str) -> None:
    path = token_path()
    path.write_text(token.strip(), encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def clear_token() -> None:
    token_path().unlink(missing_ok=True)


# ---------- Nói chuyện với GitHub ----------

Opener = Callable[[urllib.request.Request, float], object]


def _default_open(req: urllib.request.Request, timeout: float):
    return urllib.request.urlopen(req, timeout=timeout)  # noqa: S310 (chỉ gọi api.github.com)


class GitHubUpdater:
    def __init__(self, repo: str, token: str | None = None, opener: Opener | None = None):
        if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
            raise ValueError(f"Tên repo không hợp lệ: {repo!r}")
        self.repo = repo
        self.token = token
        self.open = opener or _default_open

    def _request(self, url: str, accept: str = "application/vnd.github+json") -> urllib.request.Request:
        headers = {
            "Accept": accept,
            "User-Agent": "HieuSuatGame-updater",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return urllib.request.Request(url, headers=headers)

    def _explain(self, exc: Exception) -> UpdateError:
        if isinstance(exc, urllib.error.HTTPError):
            if exc.code == 401:
                return UpdateError("Token GitHub sai hoặc đã hết hạn. Hãy cài lại token.")
            if exc.code == 403:
                return UpdateError("GitHub từ chối (có thể do hỏi quá nhiều lần). Thử lại sau ít phút.")
            if exc.code == 404:
                hint = "" if self.token else " Repo riêng tư cần cài token GitHub trước."
                return UpdateError("Không thấy repo hoặc chưa có bản phát hành nào." + hint)
            return UpdateError(f"GitHub báo lỗi {exc.code}.")
        if isinstance(exc, urllib.error.URLError):
            return UpdateError("Không kết nối được GitHub. Kiểm tra mạng rồi thử lại.")
        return UpdateError(str(exc))

    def latest_release(self, timeout: float = 15) -> ReleaseInfo:
        url = f"{API}/repos/{self.repo}/releases/latest"
        try:
            with self.open(self._request(url), timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, OSError) as exc:
            raise self._explain(exc) from exc
        tag = data.get("tag_name", "")
        return ReleaseInfo(
            tag=tag,
            version=tag.lstrip("vV"),
            name=data.get("name") or tag,
            notes=data.get("body") or "",
            zip_url=data.get("zipball_url") or f"{API}/repos/{self.repo}/zipball/{tag}",
            published=data.get("published_at", ""),
        )

    def download(self, release: ReleaseInfo, dest: Path,
                 progress: Callable[[int, str], None] | None = None, timeout: float = 60) -> Path:
        try:
            with self.open(self._request(release.zip_url, "application/vnd.github+json"), timeout) as resp:
                total = int(resp.headers.get("Content-Length") or 0) if hasattr(resp, "headers") else 0
                got = 0
                with open(dest, "wb") as fh:
                    while True:
                        chunk = resp.read(64 * 1024)
                        if not chunk:
                            break
                        fh.write(chunk)
                        got += len(chunk)
                        if progress:
                            pct = int(got * 100 / total) if total else min(95, got // 20000)
                            progress(pct, f"Đang tải {got // 1024} KB")
        except (urllib.error.URLError, OSError) as exc:
            raise self._explain(exc) from exc
        if not zipfile.is_zipfile(dest):
            raise UpdateError("File tải về không phải zip hợp lệ.")
        return dest


# ---------- Thay bản cũ bằng bản mới ----------

def find_install_dir() -> Path:
    """Thư mục gốc của app (chứa src/)."""
    import game_perf
    return Path(game_perf.__file__).resolve().parents[2]


def can_self_update(install_dir: Path) -> tuple[bool, str]:
    if (install_dir / ".git").exists():
        return False, "Thư mục app là bản git clone. Hãy cập nhật bằng lệnh: git pull"
    if not (install_dir / "src" / "game_perf").is_dir():
        return False, "Không tìm thấy thư mục src của app."
    if not os.access(install_dir, os.W_OK):
        return False, "Không có quyền ghi vào thư mục app."
    return True, ""


def _zip_root(zf: zipfile.ZipFile) -> str:
    names = zf.namelist()
    for n in names:
        p = Path(n)
        if p.is_absolute() or ".." in p.parts:
            raise UpdateError("File zip có đường dẫn không an toàn.")
    tops = {n.split("/", 1)[0] for n in names if n.strip("/")}
    root = tops.pop() + "/" if len(tops) == 1 else ""
    if root + "src/game_perf/__init__.py" not in names:
        raise UpdateError("File zip không chứa mã nguồn app (thiếu src/game_perf).")
    return root


def read_version_from_init(text: str) -> str:
    m = re.search(r'__version__\s*=\s*["\']([^"\']+)["\']', text)
    if not m:
        raise UpdateError("Không đọc được phiên bản trong bản mới.")
    return m.group(1)


def apply_update(zip_path: Path, install_dir: Path, current_version: str,
                 progress: Callable[[int, str], None] | None = None) -> Path:
    """Giải nén bản mới và thay các mục trong MANAGED_ITEMS. Trả về thư mục sao lưu."""
    install_dir = Path(install_dir)
    ok, why = can_self_update(install_dir)
    if not ok:
        raise UpdateError(why)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = install_dir / "backup" / f"v{current_version}-{stamp}"
    staging = Path(tempfile.mkdtemp(prefix=".update-", dir=install_dir))
    try:
        with zipfile.ZipFile(zip_path) as zf:
            root = _zip_root(zf)
            zf.extractall(staging)
        new_root = staging / root.rstrip("/") if root else staging
        if progress:
            progress(96, "Đang sao lưu bản cũ")
        backup.mkdir(parents=True)
        replaced: list[str] = []
        for item in MANAGED_ITEMS:
            old = install_dir / item
            if old.is_dir():
                shutil.copytree(old, backup / item, ignore=shutil.ignore_patterns("__pycache__"))
            elif old.exists():
                shutil.copy2(old, backup / item)
        if progress:
            progress(98, "Đang thay bản mới")
        try:
            for item in MANAGED_ITEMS:
                new = new_root / item
                if not new.exists():
                    continue
                old = install_dir / item
                if old.is_dir():
                    shutil.rmtree(old)
                elif old.exists():
                    old.unlink()
                shutil.move(str(new), str(old))
                replaced.append(item)
        except Exception as exc:
            _restore(backup, install_dir, replaced)
            raise UpdateError(f"Thay bản mới bị lỗi, đã khôi phục bản cũ: {exc}") from exc
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    prune_backups(install_dir / "backup")
    if progress:
        progress(100, "Xong")
    return backup


def prune_backups(folder: Path, keep: int = 3) -> None:
    """Chỉ giữ vài bản sao lưu gần nhất."""
    if not folder.is_dir():
        return
    dirs = sorted((d for d in folder.iterdir() if d.is_dir()), key=lambda d: d.stat().st_mtime, reverse=True)
    for d in dirs[keep:]:
        shutil.rmtree(d, ignore_errors=True)


def _restore(backup: Path, install_dir: Path, items: list[str]) -> None:
    for item in items + [i for i in MANAGED_ITEMS if i not in items]:
        src = backup / item
        dst = install_dir / item
        if not src.exists():
            continue
        if dst.is_dir():
            shutil.rmtree(dst, ignore_errors=True)
        elif dst.exists():
            dst.unlink()
        if src.is_dir():
            shutil.copytree(src, dst)
        else:
            shutil.copy2(src, dst)


def requirements_changed(backup: Path, install_dir: Path) -> bool:
    old = backup / "requirements.txt"
    new = install_dir / "requirements.txt"
    read = lambda p: p.read_text(encoding="utf-8").strip() if p.exists() else ""  # noqa: E731
    return read(old) != read(new)
