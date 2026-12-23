import struct

from game_perf.core.monitor import rtss
from game_perf.core.monitor.models import Snapshot
from game_perf.core.monitor.rtss import (
    OFF_BUSY, OFF_OSD_FRAME, OSD_OWNER, OSD_TEXT, OSD_TEXT_EX, AppStat, RtssMemory, osd_text, pick_app,
)

APP_OFF, APP_SIZE, APP_N = 256, 512, 4
OSD_OFF, OSD_SIZE, OSD_N = APP_OFF + APP_SIZE * APP_N, 512 + 4096, 4


def fake(version=0x0002000E, sig=rtss.SIGNATURE):
    buf = bytearray(OSD_OFF + OSD_SIZE * OSD_N)
    struct.pack_into("<9I", buf, 0, sig, version, APP_SIZE, APP_OFF, APP_N, OSD_SIZE, OSD_OFF, OSD_N, 7)
    return buf


def add_app(buf, i, pid, name, t0, t1, frames, ft_us):
    off = APP_OFF + i * APP_SIZE
    struct.pack_into("<I", buf, off, pid)
    buf[off + 4:off + 4 + len(name)] = name.encode()
    struct.pack_into("<5I", buf, off + 268, t0, t1, frames, ft_us, 0)


def owner_of(buf, i):
    off = OSD_OFF + i * OSD_SIZE
    return bytes(buf[off + OSD_OWNER:off + OSD_OWNER + 256]).split(b"\0")[0]


def test_write_claims_free_slot_skipping_slot0_and_bumps_frame():
    buf = fake()
    # ô 1 đã có chủ khác (ví dụ MSI Afterburner dùng thêm ô)
    buf[OSD_OFF + OSD_SIZE + OSD_OWNER:OSD_OFF + OSD_SIZE + OSD_OWNER + 4] = b"Abcd"
    mem = RtssMemory(buf)
    assert mem.write_osd("FPS 120")
    assert owner_of(buf, 0) == b"" and owner_of(buf, 1) == b"Abcd" and owner_of(buf, 2) == b"HieuSuatGame"
    off = OSD_OFF + 2 * OSD_SIZE
    assert bytes(buf[off + OSD_TEXT_EX:off + OSD_TEXT_EX + 8]) == b"FPS 120\0"
    assert struct.unpack_from("<I", buf, OFF_OSD_FRAME)[0] == 8
    assert struct.unpack_from("<I", buf, OFF_BUSY)[0] & 1 == 0       # đã nhả khóa
    # ghi lần hai dùng lại đúng ô cũ
    assert mem.write_osd("FPS 90")
    assert owner_of(buf, 3) == b""
    assert bytes(buf[off + OSD_TEXT_EX:off + OSD_TEXT_EX + 7]) == b"FPS 90\0"


def test_busy_bit_skips_write():
    buf = fake()
    struct.pack_into("<I", buf, OFF_BUSY, 1)
    assert not RtssMemory(buf).write_osd("x")
    assert struct.unpack_from("<I", buf, OFF_BUSY)[0] == 1


def test_old_version_uses_short_text_and_no_busy():
    buf = fake(version=0x00020005)
    struct.pack_into("<I", buf, OFF_BUSY, 1)   # trường này chưa có ở bản cũ: bỏ qua
    assert RtssMemory(buf).write_osd("A" * 400)
    off = OSD_OFF + OSD_SIZE
    assert bytes(buf[off + OSD_TEXT:off + OSD_TEXT + 256]) == b"A" * 255 + b"\0"


def test_release_clears_slot():
    buf = fake()
    mem = RtssMemory(buf)
    mem.write_osd("hello")
    assert mem.release_osd()
    assert owner_of(buf, 1) == b""
    assert not mem.release_osd()


def test_invalid_signature():
    mem = RtssMemory(fake(sig=0xDEAD))
    assert not mem.write_osd("x") and mem.apps() == []


def test_apps_fps_and_pick():
    buf = fake()
    add_app(buf, 0, 100, r"C:\Games\cs2.exe", 1000, 2000, 240, 4166)
    add_app(buf, 1, 200, r"C:\Windows\explorer.exe", 0, 0, 0, 0)
    add_app(buf, 2, 300, r"D:\Steam\eldenring.exe", 5000, 5500, 30, 16666)
    apps = RtssMemory(buf).apps()
    assert [a.pid for a in apps] == [100, 200, 300]
    assert apps[0].fps == 240.0 and abs(apps[0].frametime_ms - 4.166) < 1e-6
    assert apps[1].fps is None and apps[2].fps == 60.0
    assert pick_app(apps, foreground_pid=100).pid == 100
    assert pick_app(apps).pid == 300
    assert pick_app(apps, preferred="cs2.exe").pid == 100
    assert pick_app([AppStat(1, "a", None, None)]) is None


def test_osd_text_ascii_and_colors():
    lines = [("FPS", "120  (1%: 90)"), ("CPU °C", "65 °C"), ("Khung hình", "8.3 ms")]
    t = osd_text(lines)
    assert t.isascii() and "<C=7CFC9A>120" in t and "CPU C" in t and "Khung hinh" in t
    assert osd_text(lines, colors=False).splitlines()[0].startswith("FPS ")


def test_rtss_overlay_text_from_snapshot():
    from game_perf.ui.overlay import overlay_lines
    s = Snapshot(fps=144, cpu_temp=60, gpu_load=97)
    text = osd_text(overlay_lines(s, ["fps", "cpu_temp", "gpu"]), colors=False)
    assert text.splitlines() == ["FPS    144", "CPU C  60 C", "GPU    97 %"]
