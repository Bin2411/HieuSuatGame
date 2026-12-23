"""Bảng điểm hiệu năng tương đối của CPU và GPU để so với yêu cầu của game.

ĐÂY LÀ SỐ ƯỚC LƯỢNG GẦN ĐÚNG, do người làm app soạn từ hiểu biết chung về hiệu năng chơi game
(không chép từ trang nào). GPU: RTX 3060 = 100. CPU: Core i5-13400F = 100.
Dùng để xếp hạng, không phải số FPS. Có thể sửa hoặc thêm trong file perf_scores.json ở thư mục
dữ liệu của app, ví dụ: {"gpu": {"RTX 3060": 100}, "cpu": {"13400": 100}}.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

# GPU: tên chuẩn -> (điểm, VRAM GB)
GPU_SCORES: dict[str, tuple[float, float]] = {
    # NVIDIA RTX 50 / 40 / 30 / 20
    "RTX 5090": (380, 32), "RTX 5080": (285, 16), "RTX 5070 Ti": (240, 16), "RTX 5070": (190, 12),
    "RTX 5060 Ti": (150, 16), "RTX 5060": (130, 8),
    "RTX 4090": (300, 24), "RTX 4080 Super": (255, 16), "RTX 4080": (250, 16), "RTX 4070 Ti Super": (215, 16),
    "RTX 4070 Ti": (200, 12), "RTX 4070 Super": (185, 12), "RTX 4070": (165, 12), "RTX 4060 Ti": (130, 8),
    "RTX 4060": (112, 8), "RTX 3090 Ti": (210, 24), "RTX 3090": (190, 24), "RTX 3080 Ti": (185, 12),
    "RTX 3080": (170, 10), "RTX 3070 Ti": (145, 8), "RTX 3070": (135, 8), "RTX 3060 Ti": (120, 8),
    "RTX 3060": (100, 12), "RTX 3050": (70, 8), "RTX 2080 Ti": (140, 11), "RTX 2080 Super": (125, 8),
    "RTX 2080": (118, 8), "RTX 2070 Super": (112, 8), "RTX 2070": (100, 8), "RTX 2060 Super": (95, 8),
    "RTX 2060": (85, 6),
    # NVIDIA GTX
    "GTX 1660 Ti": (72, 6), "GTX 1660 Super": (72, 6), "GTX 1660": (65, 6), "GTX 1650 Super": (55, 4),
    "GTX 1650": (42, 4), "GTX 1630": (25, 4), "GTX 1080 Ti": (105, 11), "GTX 1080": (82, 8),
    "GTX 1070 Ti": (76, 8), "GTX 1070": (70, 8), "GTX 1060 3GB": (50, 3), "GTX 1060": (55, 6),
    "GTX 1050 Ti": (35, 4), "GTX 1050": (28, 2), "GT 1030": (15, 2), "GTX 980 Ti": (68, 6),
    "GTX 980": (55, 4), "GTX 970": (48, 4), "GTX 960": (32, 2), "GTX 950": (26, 2), "GTX 780 Ti": (42, 3),
    "GTX 780": (36, 3), "GTX 770": (30, 2), "GTX 760": (24, 2), "GTX 750 Ti": (20, 2), "GTX 750": (17, 1),
    "GTX 690": (36, 2), "GTX 680": (28, 2), "GTX 670": (25, 2), "GTX 660 Ti": (22, 2), "GTX 660": (19, 2),
    "GTX 650 Ti": (15, 1), "GTX 650": (11, 1), "GTX 580": (18, 1.5), "GTX 570": (15, 1.25),
    "GTX 560 Ti": (13, 1), "GTX 560": (12, 1), "GTX 550 Ti": (9, 1), "GTX 480": (14, 1.5),
    "GTX 470": (12, 1.25), "GTX 460": (10, 1), "GT 730": (6, 2), "GT 710": (3, 2),
    # AMD
    "RX 9070 XT": (215, 16), "RX 9070": (190, 16), "RX 9060 XT": (125, 16),
    "RX 7900 XTX": (250, 24), "RX 7900 XT": (215, 20), "RX 7900 GRE": (180, 16), "RX 7800 XT": (165, 16),
    "RX 7700 XT": (140, 12), "RX 7600 XT": (110, 16), "RX 7600": (105, 8), "RX 6950 XT": (190, 16),
    "RX 6900 XT": (180, 16), "RX 6800 XT": (170, 16), "RX 6800": (150, 16), "RX 6750 XT": (130, 12),
    "RX 6700 XT": (123, 12), "RX 6700": (112, 10), "RX 6650 XT": (105, 8), "RX 6600 XT": (100, 8),
    "RX 6600": (90, 8), "RX 6500 XT": (50, 4), "RX 6400": (40, 4), "RX 5700 XT": (95, 8),
    "RX 5700": (85, 8), "RX 5600 XT": (78, 6), "RX 5500 XT": (55, 8), "Radeon VII": (90, 16),
    "RX Vega 64": (72, 8), "RX Vega 56": (64, 8), "RX 590": (55, 8), "RX 580": (50, 8), "RX 570": (43, 4),
    "RX 480": (48, 8), "RX 470": (40, 4), "RX 560": (25, 4), "RX 550": (18, 2), "RX 460": (22, 2),
    "R9 Fury X": (60, 4), "R9 Fury": (55, 4), "R9 390X": (47, 8), "R9 390": (44, 8), "R9 290X": (42, 4),
    "R9 290": (38, 4), "R9 380X": (35, 4), "R9 380": (32, 4), "R9 285": (28, 2), "R9 280X": (32, 3),
    "R9 280": (28, 3), "R9 270X": (24, 2), "R9 270": (21, 2), "R7 370": (20, 2), "R7 265": (17, 2),
    "R7 260X": (14, 2), "R7 250": (8, 2), "HD 7970": (30, 3), "HD 7950": (26, 3), "HD 7870": (21, 2),
    "HD 7850": (18, 2), "HD 7790": (14, 1), "HD 7770": (12, 1), "HD 6970": (17, 2), "HD 6870": (14, 1),
    "HD 5870": (13, 1),
    # Intel
    "Arc B580": (110, 12), "Arc B570": (95, 10), "Arc A770": (100, 16), "Arc A750": (92, 8),
    "Arc A580": (80, 8), "Arc A380": (38, 6),
    # Đồ họa tích hợp
    "Radeon 890M": (40, 0), "Radeon 780M": (35, 0), "Radeon 680M": (28, 0), "Radeon Vega 8": (10, 0),
    "Iris Xe": (10, 0), "UHD Graphics 770": (6, 0), "UHD Graphics 630": (5, 0), "HD Graphics 630": (5, 0),
    "HD Graphics 4600": (3, 0),
}

# CPU Intel Core (theo số model, bỏ hậu tố K/F/KF...) -> điểm
INTEL_CORE: dict[str, float] = {
    "14900": 145, "14700": 138, "14600": 125, "14500": 115, "14400": 105, "14100": 82,
    "13900": 142, "13700": 133, "13600": 122, "13500": 112, "13400": 100, "13100": 80,
    "12900": 125, "12700": 118, "12600": 108, "12500": 96, "12400": 92, "12100": 78,
    "11900": 85, "11700": 82, "11600": 78, "11500": 75, "11400": 72,
    "10900": 80, "10850": 79, "10700": 76, "10600": 70, "10500": 67, "10400": 64, "10300": 52, "10100": 50,
    "9900": 74, "9700": 70, "9600": 60, "9500": 57, "9400": 55, "9350": 44, "9100": 42,
    "8700": 66, "8600": 56, "8500": 54, "8400": 52, "8350": 40, "8300": 39, "8100": 38,
    "7700": 50, "7600": 44, "7500": 40, "7400": 37, "7350": 33, "7100": 29,
    "6950": 62, "6900": 58, "6850": 54, "6800": 50, "6700": 48, "6600": 40, "6500": 36, "6400": 33,
    "6300": 28, "6100": 27, "5960": 52, "5930": 48, "5820": 45, "5775": 40, "5675": 36,
    "4790": 42, "4770": 38, "4771": 38, "4690": 36, "4670": 34, "4590": 32, "4570": 31, "4460": 28,
    "4440": 27, "4430": 26, "4370": 24, "4330": 23, "4170": 21, "4160": 21, "4150": 20, "4130": 19,
    "3970": 40, "3960": 38, "3930": 36, "3820": 30, "3770": 34, "3570": 30, "3550": 29, "3470": 27,
    "3450": 26, "3350": 25, "3330": 24, "3240": 17, "3220": 16, "2700": 29, "2600": 28, "2500": 26,
    "2400": 23, "2320": 22, "2310": 21, "2300": 20, "2130": 15, "2120": 14, "2100": 12,
}
INTEL_ULTRA: dict[str, float] = {"285": 140, "265": 130, "245": 117, "235": 110, "225": 98}

AMD_RYZEN: dict[str, float] = {
    "9950x3d": 165, "9900x3d": 155, "9800x3d": 160, "9950x": 145, "9900x": 138, "9700x": 130, "9600x": 122,
    "9600": 118, "7950x3d": 158, "7900x3d": 145, "7800x3d": 150, "7950x": 140, "7900x": 132, "7900": 126,
    "7700x": 125, "7700": 121, "7600x": 118, "7600": 112, "8700g": 112, "8600g": 104, "8500g": 92,
    "5800x3d": 120, "5700x3d": 115, "5950x": 108, "5900x": 104, "5800x": 100, "5800": 98, "5700x": 95,
    "5700g": 88, "5700": 86, "5600x3d": 112, "5600x": 90, "5600g": 80, "5600": 87, "5500": 78,
    "5300g": 66, "4600g": 66, "4500": 64, "3950x": 85, "3900x": 82, "3900": 80, "3800x": 78, "3700x": 76,
    "3600x": 72, "3600": 70, "3500x": 60, "3400g": 50, "3300x": 62, "3200g": 42, "3100": 52,
    "2700x": 64, "2700": 60, "2600x": 58, "2600": 55, "2400g": 44, "2200g": 36, "1800x": 55, "1700x": 52,
    "1700": 50, "1600x": 49, "1600": 48, "1500x": 40, "1400": 37, "1300x": 35, "1200": 32,
}
AMD_FX: dict[str, float] = {"9590": 28, "9370": 27, "8370": 26, "8350": 25, "8320": 22, "8300": 21, "8150": 20,
                            "6350": 18, "6300": 17, "6100": 15, "4350": 13, "4300": 12, "4100": 10}


@dataclass
class Match:
    kind: str          # "gpu" / "cpu"
    name: str          # tên chuẩn đã nhận ra
    score: float
    vram: Optional[float] = None
    text: str = ""     # đoạn chữ gốc


def normalize(text: str) -> str:
    t = text.lower()
    t = re.sub(r"\(r\)|\(tm\)|®|™|©", " ", t)
    t = t.replace("geforce", " ").replace("nvidia", " ").replace("radeon(tm)", "radeon")
    t = re.sub(r"[_/|,;]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _gpu_regex(name: str) -> re.Pattern:
    tokens = name.lower().split()
    body = r"[\s-]*".join(re.escape(tok) for tok in tokens)
    return re.compile(r"(?<![a-z0-9])" + body + r"(?![a-z0-9])")


_GPU_PATTERNS: list[tuple[re.Pattern, str]] = []
_overrides_loaded: Path | None = None


def _build_gpu_patterns() -> None:
    _GPU_PATTERNS.clear()
    names = sorted(GPU_SCORES, key=lambda n: (-len(n.split()), -len(n)))
    for n in names:
        _GPU_PATTERNS.append((_gpu_regex(n), n))


_build_gpu_patterns()


def load_overrides(path: Path) -> int:
    """Đọc perf_scores.json của người dùng. Trả về số mục đã nạp."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    n = 0
    for name, val in (data.get("gpu") or {}).items():
        score, vram = (val if isinstance(val, (list, tuple)) else (val, GPU_SCORES.get(name, (0, 0))[1]))
        GPU_SCORES[str(name)] = (float(score), float(vram))
        n += 1
    for model, score in (data.get("cpu") or {}).items():
        key = str(model).lower()
        if key.isdigit() and len(key) in (4, 5):
            INTEL_CORE[key] = float(score)
        else:
            AMD_RYZEN[key] = float(score)
        n += 1
    _build_gpu_patterns()
    return n


def match_gpu(text: str) -> Optional[Match]:
    t = normalize(text)
    t = re.sub(r"(\d{3,4})\s*(ti|super|xt|xtx|gre)\b", r"\1 \2", t)
    vram = None
    mv = re.search(r"(\d+(?:\.\d+)?)\s*gb", t)
    if mv:
        vram = float(mv.group(1))
    for rx, name in _GPU_PATTERNS:
        if rx.search(t):
            score, default_vram = GPU_SCORES[name]
            if name == "GTX 1060" and vram == 3:
                name = "GTX 1060 3GB"
                score, default_vram = GPU_SCORES[name]
            return Match("gpu", name, score, vram if vram and vram <= 48 else (default_vram or None), text)
    return None


def match_cpu(text: str) -> Optional[Match]:
    t = normalize(text)
    m = re.search(r"ultra\s*[3579]\s*(\d{3})", t)
    if m and m.group(1) in INTEL_ULTRA:
        return Match("cpu", f"Core Ultra {m.group(1)}", INTEL_ULTRA[m.group(1)], text=text)
    m = re.search(r"\bi([3579])[\s-]*(\d{4,5})([a-z]*)", t)
    if m:
        num = m.group(2)
        if num in INTEL_CORE:
            return Match("cpu", f"Core i{m.group(1)}-{num}{m.group(3).upper()}", INTEL_CORE[num], text=text)
    m = re.search(r"ryzen\s*(?:[3579]|threadripper)?\s*(?:pro\s*)?(\d{4})\s*(x3d|xt|x|g|ge|f)?\b", t)
    if m:
        num, suf = m.group(1), (m.group(2) or "")
        for key in (num + suf, num + ("x" if suf == "xt" else ""), num):
            if key in AMD_RYZEN:
                return Match("cpu", f"Ryzen {num}{suf.upper()}", AMD_RYZEN[key], text=text)
    m = re.search(r"\bfx[\s-]*(\d{4})", t)
    if m and m.group(1) in AMD_FX:
        return Match("cpu", f"FX-{m.group(1)}", AMD_FX[m.group(1)], text=text)
    return None


def split_alternatives(text: str) -> list[str]:
    """'GTX 1060 6GB / RX 580 or Arc A380' -> ['GTX 1060 6GB', 'RX 580', 'Arc A380']"""
    parts = re.split(r"\s+or\s+|\s+hoặc\s+|/|\||;|,(?!\d)|\s+\+\s+", text, flags=re.I)
    return [p.strip() for p in parts if p and p.strip()]


def match_any(kind: str, text: str) -> list[Match]:
    fn = match_gpu if kind == "gpu" else match_cpu
    out = []
    for part in split_alternatives(text) or [text]:
        m = fn(part)
        if m:
            out.append(m)
    if not out:
        m = fn(text)
        if m:
            out.append(m)
    return out
