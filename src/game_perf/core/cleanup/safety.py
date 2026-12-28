"""Chặn mọi thao tác xóa vào chỗ quan trọng của hệ thống.

Mọi lệnh xóa của app đều đi qua check_deletable(). Dọn rác chỉ được xóa trong các thư mục
của mục dọn tương ứng (allowed_roots); quét ổ đĩa không được xóa trong thư mục hệ thống.
Thư viện game và phần mềm đã cài cũng bị chặn, xem installed.py."""

from __future__ import annotations

import os
import sys
from pathlib import Path, PureWindowsPath

from game_perf.core.cleanup import installed
from game_perf.core.util import expand

IS_WINDOWS = sys.platform == "win32"

# Tên file hệ thống ở gốc ổ đĩa, không bao giờ xóa.
PROTECTED_NAMES = {
    "pagefile.sys", "hiberfil.sys", "swapfile.sys", "dumpstack.log", "dumpstack.log.tmp",
    "bootmgr", "bootnxt", "ntldr", "boot.ini", "desktop.ini", "ntuser.dat", "ntuser.dat.log1",
    "ntuser.dat.log2", "usrclass.dat",
}
# Tên thư mục hệ thống (ở bất kỳ ổ nào).
PROTECTED_DIR_NAMES = {
    "windows", "program files", "program files (x86)", "programdata", "$recycle.bin",
    "system volume information", "recovery", "$windows.~bt", "$windows.~ws", "boot", "efi",
    "$winreagent", "config.msi", "msocache", "perflogs", "windowsapps",
}


class UnsafePath(ValueError):
    pass


_norm = installed.norm


def _is_under(path: str, root: str) -> bool:
    root = _norm(root)
    return path == root or path.startswith(root + os.sep)


def protected_roots() -> list[str]:
    roots = []
    if IS_WINDOWS:
        for var in ("WINDIR", "SYSTEMROOT", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432",
                    "PROGRAMDATA", "COMMONPROGRAMFILES"):
            v = os.environ.get(var)
            if v:
                roots.append(v)
    else:
        roots += ["/bin", "/boot", "/etc", "/lib", "/lib64", "/proc", "/sbin", "/sys", "/usr", "/dev", "/var/lib"]
    try:
        import game_perf
        roots.append(str(Path(game_perf.__file__).resolve().parents[2]))  # thư mục của chính app
    except Exception:
        pass
    return roots


# Ngoại lệ bên trong vùng hệ thống mà mục dọn rác được phép (chỉ khi mục dọn cho phép).
SYSTEM_EXCEPTIONS = [
    r"%WINDIR%\Temp",
    r"%WINDIR%\SoftwareDistribution\Download",
    r"%PROGRAMDATA%\Microsoft\Windows\WER\ReportArchive",
    r"%PROGRAMDATA%\Microsoft\Windows\WER\ReportQueue",
]


def _is_drive_root(p: str) -> bool:
    if IS_WINDOWS:
        pw = PureWindowsPath(p)
        return str(pw) == pw.anchor
    return p == "/"


def check_deletable(path: str | Path, allowed_roots: list[str] | None = None) -> None:
    """Ném UnsafePath nếu không được xóa path.

    allowed_roots: nếu có, path phải nằm TRONG (không phải bằng) một trong các thư mục này."""
    p = _norm(path)
    name = os.path.basename(p).lower()
    if not name or _is_drive_root(p):
        raise UnsafePath(f"Không xóa gốc ổ đĩa: {path}")
    if name in PROTECTED_NAMES:
        raise UnsafePath(f"File hệ thống, không xóa: {path}")
    home = _norm(Path.home())
    if p == home or (os.path.dirname(p) == os.path.dirname(home) and IS_WINDOWS):
        raise UnsafePath(f"Không xóa thư mục người dùng: {path}")
    if allowed_roots is not None:
        roots = [_norm(expand(r)) for r in allowed_roots]
        if not any(p != r and _is_under(p, r) for r in roots):
            raise UnsafePath(f"Nằm ngoài thư mục được phép dọn: {path}")
        exceptions = [_norm(expand(e)) for e in SYSTEM_EXCEPTIONS if "%" not in expand(e)]
        if any(_is_under(p, e) for e in exceptions):
            return
    for root in protected_roots():
        if _is_under(p, root):
            raise UnsafePath(f"Thư mục hệ thống, không xóa: {path}")
    parts = [x.lower() for x in Path(p).parts]
    if any(x in PROTECTED_DIR_NAMES for x in parts[1:2]):
        raise UnsafePath(f"Thư mục hệ thống, không xóa: {path}")
    # Xét cả đường dẫn thật, phòng khi đi qua junction trỏ vào thư mục game.
    for q in dict.fromkeys((p, installed.real_path(p))):
        # Mục dọn rác chỉ dọn thư mục bộ nhớ đệm đã biết, nên không cần đoán theo dấu hiệu
        # (bộ cài giải nén trong %TEMP% trông rất giống phần mềm đã cài).
        why = installed.protected_reason(q) if allowed_roots is None else installed.library_reason(q)
        if why:
            raise UnsafePath(f"{why}, không xóa: {path}")
        if installed.contains_library(q):
            raise UnsafePath(f"Bên trong có game hoặc phần mềm đã cài, không xóa: {path}")


def is_deletable(path: str | Path, allowed_roots: list[str] | None = None) -> bool:
    try:
        check_deletable(path, allowed_roots)
        return True
    except UnsafePath:
        return False


def skip_dir_in_scan(path: str) -> bool:
    """Thư mục bỏ qua khi quét ổ đĩa (hệ thống, dữ liệu app)."""
    p = _norm(path)
    parts = [x.lower() for x in Path(p).parts]
    if len(parts) >= 2 and parts[1] in PROTECTED_DIR_NAMES:
        return True
    if any(_is_under(p, r) for r in protected_roots()):
        return True
    # Thư mục ".tên" trong thư mục người dùng là dữ liệu riêng của app. <ổ>\Javis là kho model của Javis.
    if parts[-1].startswith(".") and os.path.dirname(p) == _norm(Path.home()) or len(parts) == 2 and parts[1] == "javis":
        return True
    return parts[-1] in ("appdata", ".git", "node_modules")
