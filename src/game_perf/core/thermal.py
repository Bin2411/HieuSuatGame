"""Theo dõi nhiệt độ và gợi ý cách xử lý khi máy quá nóng."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum
from typing import Iterable, Optional

from game_perf.core.monitor.models import Snapshot


class Level(IntEnum):
    UNKNOWN = -1
    OK = 0
    WARN = 1
    CRIT = 2

    @property
    def label(self) -> str:
        return {Level.UNKNOWN: "Chưa có số đo", Level.OK: "Bình thường", Level.WARN: "Nóng",
                Level.CRIT: "Quá nóng"}[self]

    @property
    def color(self) -> str:
        return {Level.UNKNOWN: "#8a93a6", Level.OK: "#2e9d5b", Level.WARN: "#e8a317",
                Level.CRIT: "#e53935"}[self]


@dataclass
class Suggestion:
    title: str
    detail: str
    priority: int  # 1 = làm trước


@dataclass
class PartReport:
    part: str                      # "CPU" / "GPU"
    level: Level
    current: Optional[float]
    avg_load_temp: Optional[float]  # trung bình khi tải cao
    avg_idle_temp: Optional[float]  # trung bình khi rảnh
    peak: Optional[float]
    reasons: list[str] = field(default_factory=list)
    suggestions: list[Suggestion] = field(default_factory=list)


@dataclass
class Thresholds:
    cpu_warn: float = 85
    cpu_crit: float = 95
    gpu_warn: float = 80
    gpu_crit: float = 87
    cpu_idle_warn: float = 60
    gpu_idle_warn: float = 55

    @classmethod
    def from_settings(cls, s) -> "Thresholds":
        return cls(**{k: float(s.get(k)) for k in cls.__dataclass_fields__})


IDLE_LOAD = 15.0   # tải dưới mức này coi là rảnh
HIGH_LOAD = 60.0   # tải trên mức này coi là đang chơi/nặng
MIN_SAMPLES = 10   # cần ít nhất chừng này lần đo mới kết luận


def _avg(vals: list[float]) -> Optional[float]:
    return sum(vals) / len(vals) if vals else None


def _sugg_common(part: str) -> list[Suggestion]:
    case = Suggestion(
        "Kiểm tra luồng gió trong case",
        "Quạt trước hút gió vào, quạt sau và trên thổi ra. Không để máy sát tường hay trong hộc kín; "
        "gom gọn dây để gió đi thông.", 3)
    room = Suggestion("Hạ nhiệt độ phòng", "Mỗi độ nóng hơn trong phòng làm linh kiện nóng thêm chừng ấy. "
                      "Bật quạt hoặc điều hòa khi chơi lâu.", 5)
    fps = Suggestion("Giới hạn FPS", "Khóa FPS bằng tần số quét màn hình (trong game hoặc NVIDIA Control Panel > "
                     "Max Frame Rate) để GPU và CPU không chạy hết công suất vô ích.", 4)
    return [case, room, fps]


def _sugg(part: str, idle_hot: bool, load_hot: bool, crit: bool) -> list[Suggestion]:
    out: list[Suggestion] = []
    dust = Suggestion(
        "Vệ sinh bụi",
        f"Thổi bụi quạt, lá tản nhiệt {'CPU' if part == 'CPU' else 'card đồ họa'} và lưới lọc case bằng bình khí nén. "
        "Nên làm 6-12 tháng một lần. Giữ cánh quạt đứng yên khi thổi.", 1)
    out.append(dust)
    if part == "CPU":
        paste = Suggestion(
            "Thay keo tản nhiệt CPU",
            "Keo khô sau 2-3 năm làm nhiệt tăng rõ, nhất là khi máy rảnh mà vẫn nóng. Lau keo cũ bằng cồn, "
            "bôi một lượng bằng hạt đậu rồi lắp lại tản, siết ốc chéo đều tay.", 1 if idle_hot else 2)
        mount = Suggestion("Kiểm tra tản nhiệt đã lắp chặt", "Nhiệt cao ngay cả khi rảnh thường do tản lắp lệch, "
                           "quên bóc miếng nhựa dưới đế tản, hoặc quạt tản không quay.", 1)
        fan = Suggestion("Chỉnh đường cong quạt trong BIOS", "Cho quạt CPU quay nhanh hơn từ 70°C. Trong BIOS tìm "
                         "mục Fan / Smart Fan.", 3)
        upgrade = Suggestion("Cân nhắc tản tốt hơn", "Tản đi kèm của i5 dòng F khá nhỏ. Một tản tháp 4 ống đồng "
                             "giá vừa phải thường giảm 10-15°C khi chơi game.", 4)
        power = Suggestion("Kiểm tra giới hạn công suất trong BIOS", "Một số bo mạch để CPU chạy không giới hạn "
                           "công suất (PL1/PL2). Đặt về mặc định của Intel giúp mát hơn mà gần như không giảm FPS.", 4)
        if idle_hot:
            out.insert(0, mount)
        out += [paste, fan, power, upgrade]
    else:
        paste = Suggestion(
            "Thay keo và pad tản nhiệt GPU",
            "Card dùng 3-4 năm thường khô keo, điểm nóng (hot spot) cao hơn nhiệt GPU trên 20°C là dấu hiệu rõ. "
            "Việc này phải tháo card, có thể mất bảo hành: nên nhờ tiệm uy tín nếu chưa làm bao giờ.", 2)
        fan = Suggestion("Chỉnh đường cong quạt GPU", "Dùng MSI Afterburner để quạt card quay mạnh hơn từ 65°C.", 3)
        undervolt = Suggestion("Undervolt GPU (nâng cao)", "Giảm điện áp bằng Curve Editor của MSI Afterburner, "
                               "ví dụ khóa 1850 MHz ở 0.875 V. Card mát hơn 5-10°C, FPS gần như giữ nguyên. "
                               "Thử từng bước nhỏ, nếu game lỗi thì tăng điện áp lại.", 4)
        power = Suggestion("Giảm Power Limit", "Trong MSI Afterburner kéo Power Limit xuống 85-90%: mát hơn, "
                           "mất chừng 3-5% FPS.", 4)
        out += [paste, fan, undervolt, power]
    out += _sugg_common(part)
    if crit:
        out.insert(0, Suggestion("Dừng chơi nếu nhiệt vẫn tăng",
                                 "Ở mức này linh kiện tự giảm xung để bảo vệ, FPS sẽ tụt. Nếu máy tự tắt, "
                                 "hãy vệ sinh trước khi chơi tiếp.", 0))
    out.sort(key=lambda s: s.priority)
    seen, uniq = set(), []
    for s in out:
        if s.title not in seen:
            uniq.append(s)
            seen.add(s.title)
    return uniq


def analyze_part(part: str, samples: Iterable[tuple[Optional[float], Optional[float]]],
                 warn: float, crit: float, idle_warn: float,
                 hotspot_delta: Optional[float] = None) -> PartReport:
    """samples: [(nhiệt độ, tải %)] theo thời gian, mới nhất ở cuối."""
    data = [(t, l) for t, l in samples if t is not None]
    if not data:
        return PartReport(part, Level.UNKNOWN, None, None, None, None)
    temps = [t for t, _ in data]
    current = temps[-1]
    recent = temps[-30:]
    load_temps = [t for t, l in data if l is not None and l >= HIGH_LOAD]
    idle_temps = [t for t, l in data if l is not None and l <= IDLE_LOAD]
    avg_load = _avg(load_temps)
    avg_idle = _avg(idle_temps)
    peak = max(temps)
    reasons: list[str] = []
    level = Level.OK
    sustained = _avg(recent) if len(recent) >= min(MIN_SAMPLES, len(temps)) else None
    if sustained is not None and sustained >= crit:
        level = Level.CRIT
        reasons.append(f"Nhiệt độ trung bình gần đây {sustained:.0f}°C, từ {crit:.0f}°C trở lên là quá nóng.")
    elif sustained is not None and sustained >= warn:
        level = Level.WARN
        reasons.append(f"Nhiệt độ trung bình gần đây {sustained:.0f}°C, vượt mức nóng {warn:.0f}°C.")
    elif avg_load is not None and len(load_temps) >= MIN_SAMPLES and avg_load >= warn:
        level = Level.WARN
        reasons.append(f"Khi tải nặng, trung bình {avg_load:.0f}°C (mức nóng {warn:.0f}°C).")
    idle_hot = avg_idle is not None and len(idle_temps) >= MIN_SAMPLES and avg_idle >= idle_warn
    if idle_hot:
        level = max(level, Level.WARN)
        reasons.append(f"Máy rảnh mà vẫn {avg_idle:.0f}°C (nên dưới {idle_warn:.0f}°C): "
                       "thường do bụi, keo khô hoặc tản lắp chưa chặt.")
    if hotspot_delta is not None and hotspot_delta >= 20:
        level = max(level, Level.WARN)
        reasons.append(f"Điểm nóng GPU cao hơn nhiệt GPU {hotspot_delta:.0f}°C: có thể keo hoặc pad đã khô.")
    suggestions = _sugg(part, idle_hot, level >= Level.WARN, level == Level.CRIT) if level >= Level.WARN else []
    return PartReport(part, level, current, avg_load, avg_idle, peak, reasons, suggestions)


def analyze(history: Iterable[Snapshot], th: Thresholds) -> tuple[PartReport, PartReport]:
    hist = list(history)
    cpu = analyze_part("CPU", [(s.cpu_temp, s.cpu_load) for s in hist], th.cpu_warn, th.cpu_crit, th.cpu_idle_warn)
    deltas = [s.gpu_hotspot - s.gpu_temp for s in hist[-30:] if s.gpu_hotspot is not None and s.gpu_temp is not None]
    gpu = analyze_part("GPU", [(s.gpu_temp, s.gpu_load) for s in hist], th.gpu_warn, th.gpu_crit, th.gpu_idle_warn,
                       _avg(deltas))
    return cpu, gpu


MAINTENANCE_TIPS: list[tuple[str, str, str]] = [
    ("Vệ sinh bụi case và tản nhiệt", "6-12 tháng", "Bình khí nén, chổi mềm. Giữ cánh quạt khi thổi."),
    ("Thay keo tản nhiệt CPU", "2-3 năm", "Hoặc khi máy rảnh mà CPU trên 60°C."),
    ("Thay keo, pad GPU", "3-4 năm", "Khi điểm nóng cao hơn nhiệt GPU trên 20°C. Nên nhờ tiệm."),
    ("Kiểm tra quạt", "Mỗi lần vệ sinh", "Quạt kêu to, rung hoặc không quay thì thay."),
    ("Cập nhật driver GPU", "1-2 tháng", "Qua NVIDIA App hoặc trang của NVIDIA."),
]
