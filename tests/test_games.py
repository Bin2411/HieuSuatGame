import json

from game_perf.core.games import perfdb
from game_perf.core.games.hardware import PCSpec
from game_perf.core.games.requirements import (
    Requirement, estimate, parse_requirement, split_steam_requirements,
)
from game_perf.core.games.steam import SteamClient, benchmark_search_url, parse_appid
from game_perf.core.games.store import GameEntry, GameStore, demo_games


def spec():
    return PCSpec("13th Gen Intel(R) Core(TM) i5-13400F", "NVIDIA GeForce RTX 3060", 32, 12).resolve()


def test_match_gpu_variants():
    assert perfdb.match_gpu("NVIDIA GeForce RTX 3060").name == "RTX 3060"
    assert perfdb.match_gpu("NVIDIA GeForce RTX 3060 Ti").name == "RTX 3060 Ti"
    assert perfdb.match_gpu("rtx3060ti 8gb").name == "RTX 3060 Ti"
    assert perfdb.match_gpu("GTX 1060 3GB").name == "GTX 1060 3GB"
    assert perfdb.match_gpu("GeForce GTX 1060 6GB").name == "GTX 1060"
    assert perfdb.match_gpu("AMD Radeon RX 6700 XT").name == "RX 6700 XT"
    assert perfdb.match_gpu("Radeon R9 280X").name == "R9 280X"
    assert perfdb.match_gpu("Intel Arc A750").name == "Arc A750"
    assert perfdb.match_gpu("RX 5800") is None


def test_match_cpu_variants():
    assert perfdb.match_cpu("13th Gen Intel(R) Core(TM) i5-13400F").score == 100
    assert perfdb.match_cpu("Intel Core i7-4770K @ 3.5 GHz").name.startswith("Core i7-4770")
    assert perfdb.match_cpu("AMD Ryzen 7 5800X3D").name == "Ryzen 5800X3D"
    assert perfdb.match_cpu("AMD Ryzen 5 3600").score == 70
    assert perfdb.match_cpu("AMD FX-8350").score == 25
    assert perfdb.match_cpu("Intel Core Ultra 7 265K").score == 130
    assert perfdb.match_cpu("Quad core 3 GHz") is None


def test_alternatives():
    names = [m.name for m in perfdb.match_any("gpu", "NVIDIA GTX 1060 6GB / AMD RX 580 8GB or Intel Arc A380")]
    assert names == ["GTX 1060", "RX 580", "Arc A380"]


STEAM_MIN = ("<strong>Minimum:</strong><br><ul class=\"bb_ul\"><li>Requires a 64-bit processor and operating system<br></li>"
             "<li><strong>OS:</strong> Windows 10 64-bit<br></li><li><strong>Processor:</strong> Intel Core i5-8400 / "
             "AMD Ryzen 5 2600<br></li><li><strong>Memory:</strong> 12 GB RAM<br></li><li><strong>Graphics:</strong> "
             "NVIDIA GeForce GTX 1060 6GB / AMD Radeon RX 580 8GB<br></li><li><strong>DirectX:</strong> Version 12<br></li>"
             "<li><strong>Storage:</strong> 70 GB available space</li></ul>")
STEAM_REC = ("<strong>Recommended:</strong><br><ul class=\"bb_ul\"><li><strong>Processor:</strong> Intel Core i7-12700 / "
             "AMD Ryzen 7 7800X3D<br></li><li><strong>Memory:</strong> 16 GB RAM<br></li><li><strong>Graphics:</strong> "
             "NVIDIA GeForce RTX 3080 / AMD Radeon RX 6800 XT<br></li><li><strong>Storage:</strong> 70 GB SSD</li></ul>")


def test_parse_steam_html():
    mn, rc = split_steam_requirements({"minimum": STEAM_MIN, "recommended": STEAM_REC})
    assert mn.cpu.startswith("Intel Core i5-8400") and mn.ram_gb == 12 and mn.storage_gb == 70
    assert mn.vram_gb == 6 and mn.os == "Windows 10 64-bit" and mn.directx == "Version 12"
    assert rc.gpu.startswith("NVIDIA GeForce RTX 3080")


def test_parse_pasted_text():
    r = parse_requirement("Processor: i5-4460\nGraphics: GTX 960 2GB\nMemory: 8192 MB RAM")
    assert r.cpu == "i5-4460" and r.ram_gb == 8 and r.vram_gb == 2


def test_estimate_tiers():
    s = spec()
    easy = estimate(Requirement(cpu="i3-2100", gpu="GTX 750 Ti", ram_gb=4),
                    Requirement(cpu="i5-4460", gpu="GTX 960", ram_gb=8), s)
    assert easy.meets_min and easy.meets_rec and easy.tier.startswith("4K")
    mn, rc = split_steam_requirements({"minimum": STEAM_MIN, "recommended": STEAM_REC})
    heavy = estimate(mn, rc, s)
    assert heavy.meets_min is True and heavy.meets_rec is False
    assert heavy.bottleneck == "GPU" and "1080p" in heavy.tier
    assert "DLSS" in heavy.detail


def test_estimate_below_min_and_unknown():
    s = spec()
    hard = estimate(Requirement(gpu="RTX 4090"), Requirement(), s)
    assert hard.meets_min is False and hard.tier == "Dưới mức tối thiểu"
    unknown = estimate(Requirement(cpu="Quad core", gpu="DirectX 11 card"), Requirement(), s)
    assert unknown.tier == "Chưa ước lượng được" and unknown.confidence == "Thấp"


def test_store_roundtrip(tmp_path):
    st = GameStore(tmp_path / "g.json")
    g = st.add(GameEntry("A", Requirement(gpu="GTX 960"), appid=10, source="Steam"))
    g.notes = "1440p cao"
    st.update(g)
    again = GameStore(tmp_path / "g.json")
    assert again.games[0].notes == "1440p cao" and again.games[0].min_req.gpu == "GTX 960"
    # thêm lại cùng appid: thay dữ liệu, giữ ghi chú
    st.add(GameEntry("A2", Requirement(gpu="GTX 970"), appid=10))
    assert len(st.games) == 1 and st.games[0].notes == "1440p cao" and st.games[0].name == "A2"
    st.remove(st.games[0].id)
    assert not GameStore(tmp_path / "g.json").games
    assert len(demo_games()) == 4


def test_steam_client_with_fake_opener():
    def opener(url, timeout):
        if "storesearch" in url:
            return json.dumps({"items": [{"id": 1091500, "name": "Cyberpunk 2077", "type": "app"}]}).encode()
        return json.dumps({"1091500": {"success": True, "data": {"name": "Cyberpunk 2077", "pc_requirements": {
            "minimum": STEAM_MIN, "recommended": STEAM_REC}, "genres": [{"description": "RPG"}]}}}).encode()
    c = SteamClient(opener)
    hits = c.search("cyberpunk")
    assert hits[0].appid == 1091500
    g = c.details(1091500)
    assert g.min_req.ram_gb == 12 and g.genres == ["RPG"]


def test_parse_appid_and_urls():
    assert parse_appid("https://store.steampowered.com/app/730/CounterStrike_2/") == 730
    assert parse_appid("1091500") == 1091500
    assert parse_appid("elden ring") is None
    assert "RTX+3060" in benchmark_search_url("Elden Ring", "RTX 3060")


def test_overrides(tmp_path):
    p = tmp_path / "perf_scores.json"
    p.write_text(json.dumps({"gpu": {"RTX 9999": [999, 48]}, "cpu": {"99999": 300}}), encoding="utf-8")
    assert perfdb.load_overrides(p) == 2
    assert perfdb.match_gpu("RTX 9999").score == 999
    assert perfdb.match_cpu("Intel Core i9-99999K").score == 300
