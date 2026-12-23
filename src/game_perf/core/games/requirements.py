"""Yêu cầu cấu hình của game: đọc chữ (từ Steam hoặc nhập tay), so với máy, ước lượng mức chơi được."""

from __future__ import annotations

import html
import re
from dataclasses import asdict, dataclass, field
from typing import Optional

from game_perf.core.games.hardware import PCSpec
from game_perf.core.games.perfdb import Match, match_any


@dataclass
class Requirement:
    cpu: str = ""
    gpu: str = ""
    ram_gb: Optional[float] = None
    vram_gb: Optional[float] = None
    storage_gb: Optional[float] = None
    os: str = ""
    directx: str = ""
    raw: str = ""

    def is_empty(self) -> bool:
        return not (self.cpu or self.gpu or self.ram_gb)

    def as_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict | None) -> "Requirement":
        d = d or {}
        return cls(**{k: d.get(k) for k in cls.__dataclass_fields__ if k in d})


_LABELS = {
    "cpu": ("processor", "cpu", "bộ xử lý"),
    "gpu": ("graphics", "video card", "video", "gpu", "đồ họa", "card đồ họa"),
    "ram": ("memory", "ram", "bộ nhớ"),
    "storage": ("storage", "hard drive", "hard disk space", "disk space", "lưu trữ", "ổ cứng"),
    "os": ("os", "operating system", "hệ điều hành"),
    "directx": ("directx",),
}


def html_to_lines(text: str) -> list[str]:
    t = re.sub(r"(?i)<br\s*/?>|</li>|</p>|</ul>", "\n", text or "")
    t = re.sub(r"<[^>]+>", " ", t)
    t = html.unescape(t)
    lines = [re.sub(r"\s+", " ", ln).strip(" \t-•*") for ln in t.splitlines()]
    return [ln for ln in lines if ln]


def _gb(text: str) -> Optional[float]:
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(gb|g\b|mb|tb)", text, re.I)
    if not m:
        return None
    v = float(m.group(1).replace(",", "."))
    unit = m.group(2).lower()
    if unit == "mb":
        v /= 1024
    elif unit == "tb":
        v *= 1024
    return round(v, 1)


def parse_requirement(text: str) -> Requirement:
    """Đọc khối chữ yêu cầu cấu hình (HTML của Steam hoặc chữ dán vào)."""
    req = Requirement(raw="\n".join(html_to_lines(text)))
    for line in html_to_lines(text):
        if ":" not in line:
            continue
        label, _, value = line.partition(":")
        label = label.strip().lower()
        value = value.strip()
        if not value:
            continue
        if label in _LABELS["cpu"]:
            req.cpu = value
        elif label in _LABELS["gpu"]:
            req.gpu = value
            v = re.search(r"(\d+)\s*gb\s*(?:vram|video|of vram)?", value, re.I)
            if v:
                req.vram_gb = float(v.group(1))
        elif label in _LABELS["ram"]:
            req.ram_gb = _gb(value)
        elif label in _LABELS["storage"]:
            req.storage_gb = _gb(value)
        elif label in _LABELS["os"] or label.startswith("os"):
            req.os = value
        elif label in _LABELS["directx"]:
            req.directx = value
    return req


def split_steam_requirements(pc_requirements: dict | list | None) -> tuple[Requirement, Requirement]:
    """Steam appdetails trả pc_requirements = {"minimum": html, "recommended": html}."""
    if not isinstance(pc_requirements, dict):
        return Requirement(), Requirement()
    mn = parse_requirement(pc_requirements.get("minimum", ""))
    rc = parse_requirement(pc_requirements.get("recommended", ""))
    return mn, rc


# ---------------- so sánh với máy ----------------

@dataclass
class PartCheck:
    part: str                 # "CPU", "GPU", "RAM", "VRAM"
    required: str             # chữ yêu cầu
    matched: str = ""         # tên đã nhận ra
    req_score: Optional[float] = None
    pc_score: Optional[float] = None
    ok: Optional[bool] = None  # None = không so được

    @property
    def ratio(self) -> Optional[float]:
        if self.req_score and self.pc_score:
            return self.pc_score / self.req_score
        return None


@dataclass
class Estimate:
    meets_min: Optional[bool]
    meets_rec: Optional[bool]
    ratio: Optional[float]          # máy / mức đề nghị (lấy phần yếu nhất)
    tier: str                       # câu ngắn: chơi tốt ở mức nào
    detail: str                     # giải thích
    checks_min: list[PartCheck] = field(default_factory=list)
    checks_rec: list[PartCheck] = field(default_factory=list)
    bottleneck: str = ""
    confidence: str = ""            # Vừa / Thấp
    notes: list[tuple[str, str]] = field(default_factory=list)  # (nhãn, câu) để hiện thành từng dòng


def _check_part(kind: str, text: str, pc_match: Optional[Match]) -> PartCheck:
    label = kind.upper()
    pc = PartCheck(label, text or "")
    if not text:
        return pc
    alts = match_any(kind, text)
    if not alts:
        return pc
    # Yêu cầu thường ghi "NVIDIA ... / AMD ...": đạt một trong các lựa chọn là đạt.
    easiest = min(alts, key=lambda m: m.score)
    pc.matched = " / ".join(m.name for m in alts)
    pc.req_score = easiest.score
    if pc_match:
        pc.pc_score = pc_match.score
        pc.ok = pc_match.score >= easiest.score * 0.97
    return pc


def _check_amount(label: str, need: Optional[float], have: Optional[float]) -> PartCheck:
    pc = PartCheck(label, f"{need:g} GB" if need else "")
    if need and have:
        pc.req_score, pc.pc_score, pc.ok = need, have, have >= need * 0.95
    return pc


def compare(req: Requirement, spec: PCSpec) -> list[PartCheck]:
    vram_need = req.vram_gb
    gpu_check = _check_part("gpu", req.gpu, spec.gpu)
    if vram_need is None and req.gpu:
        alts = match_any("gpu", req.gpu)
        if alts:
            vram_need = min((m.vram for m in alts if m.vram), default=None)
    return [
        _check_part("cpu", req.cpu, spec.cpu),
        gpu_check,
        _check_amount("RAM", req.ram_gb, spec.ram_gb or None),
        _check_amount("VRAM", vram_need, spec.vram_gb or None),
    ]


def _all_ok(checks: list[PartCheck]) -> Optional[bool]:
    known = [c.ok for c in checks if c.ok is not None]
    if not known:
        return None
    return all(known)


# Giả định: mức "Đề nghị" của nhà phát hành ~ 1080p thiết lập Cao, khoảng 60 FPS.
TIERS = [
    (2.2, "4K Cao / 2K Max, khoảng 60 FPS trở lên"),
    (1.6, "2K (1440p) Cao đến Max khoảng 60 FPS, 1080p Max trên 90 FPS"),
    (1.25, "1080p Max khoảng 60-75 FPS, 2K Trung bình đến Cao"),
    (1.0, "1080p Cao khoảng 60 FPS"),
    (0.75, "1080p Trung bình khoảng 60 FPS"),
]


def estimate(min_req: Requirement, rec_req: Requirement, spec: PCSpec) -> Estimate:
    cmin = compare(min_req, spec) if not min_req.is_empty() else []
    crec = compare(rec_req, spec) if not rec_req.is_empty() else []
    meets_min = _all_ok(cmin)
    meets_rec = _all_ok(crec)

    def ratio_of(checks: list[PartCheck], part: str) -> Optional[float]:
        for c in checks:
            if c.part == part:
                return c.ratio
        return None

    gpu_r = ratio_of(crec, "GPU")
    cpu_r = ratio_of(crec, "CPU")
    # Không có mức đề nghị: coi đề nghị ~ 1.7 lần tối thiểu (thói quen phổ biến của nhà phát hành)
    if gpu_r is None and ratio_of(cmin, "GPU") is not None:
        gpu_r = ratio_of(cmin, "GPU") / 1.7
    if cpu_r is None and ratio_of(cmin, "CPU") is not None:
        cpu_r = ratio_of(cmin, "CPU") / 1.7
    # CPU ít quyết định FPS hơn GPU ở 1440p trở lên: tính nhẹ hơn một chút
    parts = [(gpu_r, "GPU"), ((cpu_r * 1.15) if cpu_r is not None else None, "CPU")]
    known = [(r, n) for r, n in parts if r is not None]
    ratio, bottleneck = (min(known) if known else (None, ""))

    ram_low = any(c.part == "RAM" and c.ok is False for c in crec)
    vram_low = any(c.part == "VRAM" and c.ok is False for c in crec)

    notes: list[tuple[str, str]] = []
    if ratio is None:
        tier = "Chưa ước lượng được"
        notes.append(("Vì sao", "Không nhận ra CPU/GPU trong yêu cầu. Sửa tên linh kiện cho rõ (VD: GTX 1060)."))
    elif meets_min is False:
        tier = "Dưới mức tối thiểu"
        weak = ", ".join(c.part for c in cmin if c.ok is False)
        notes.append(("Vì sao", f"Máy chưa đạt mức tối thiểu ở: {weak}. Game có thể không chạy hoặc rất giật."))
    else:
        tier = "1080p Thấp khoảng 30-45 FPS"
        for limit, text in TIERS:
            if ratio >= limit:
                tier = text
                break
        strength = (f"Mạnh gấp khoảng {ratio:.1f} lần" if ratio >= 1.05 else
                    f"Bằng khoảng {ratio * 100:.0f}%")
        notes.append(("So với mức đề nghị", f"{strength} mức đề nghị, phần yếu nhất là {bottleneck}"))
        notes.append(("Giả định", "Mức đề nghị của nhà phát hành tương đương 1080p Cao, 60 FPS"))
        if spec.is_rtx:
            notes.append(("Mẹo", "Game có DLSS thì bật DLSS Chất lượng, thường lên thêm khoảng một bậc"))
    if ram_low:
        notes.append(("RAM", "Thấp hơn mức đề nghị: có thể khựng khi tải màn"))
    if vram_low:
        notes.append(("VRAM", "Thấp hơn mức đề nghị: hạ chất lượng texture"))
    detail = ". ".join(t for _l, t in notes) + ("." if notes else "")
    matched = sum(1 for c in cmin + crec if c.part in ("CPU", "GPU") and c.req_score)
    # Bảng điểm là ước lượng nên độ tin cậy cao nhất chỉ là "Vừa".
    confidence = "Vừa" if matched and spec.gpu and spec.cpu else "Thấp"
    return Estimate(meets_min, meets_rec, ratio, tier, detail, cmin, crec, bottleneck, confidence, notes)
