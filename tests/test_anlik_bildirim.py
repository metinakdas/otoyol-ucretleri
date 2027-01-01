"""Zam bir sonraki turda bildirilir; radar göremiyorsa ya da durduysa bu da bildirilir."""

from datetime import timedelta

import pytest

from conftest import FIX
from radar import collectors, notify
from radar.store import Store
from radar.timeutil import to_iso
from test_ucret_gecmisi import belge  # noqa: F401 (fixture)
from test_ucret_tablosu import FSM, IZMIR, KGM_LIST, KMO, _setup
from test_yeni_tarife import Y27, _tur, t

GOCEK = "https://www.bing.com/news/search?q=%22G%C3%B6cek+T%C3%BCneli%22&format=rss&mkt=tr-TR"


@pytest.fixture
def kgm(cfg, web, telegram):
    for s in cfg.sources:
        s.enabled = s.id == "kgm-tarifeler"
    _setup(cfg, web)
    _tur(cfg, web, telegram, t(2026, 12, 31, 22, 45))
    telegram.take()
    return Store(cfg.data_dir)


def test_parca_parca_yenilenen_belgeler_ayri_ayri_ve_bir_kez_bildirilir(cfg, web, telegram, belge, kgm, monkeypatch):  # noqa: F811
    """31 Aralık 23:03'te yazılan dosyalar ilk turda görülür; KGM kalanları sonra yenilerse ikinci mesaj gider."""
    assert cfg.settings.doc_recheck_hours == 0
    asil = collectors.parse_tariff_pdf

    def oku(data, now):   # "belge" yalnızca dosyanın sonunu değiştirir; gerçek zamda belgenin metni de değişir
        p = asil(data, now)
        if b"%deneme" in data:
            p.text_hash, p.effective_from = "yeni" + p.text_hash, Y27
        return p
    monkeypatch.setattr(collectors, "parse_tariff_pdf", oku)
    web.pdf(FSM, FIX / "1-15Temmuz-FSM-2027.pdf")
    _tur(cfg, web, telegram, t(2026, 12, 31, 23, 5))
    [ilk] = [m for m in telegram.take() if "GİŞE KAYDI" not in m]   # deneme verisindeki kayıtsız gişe
    assert "KARAR ÇIKTI" in ilk and "59,00 TL → <b>72,00 TL</b>" in ilk and "1 Ocak 2027" in ilk
    _tur(cfg, web, telegram, t(2026, 12, 31, 23, 15))
    assert telegram.take() == []
    belge(IZMIR, 1.25, Y27)
    belge(KMO, 1.1, Y27)
    _tur(cfg, web, telegram, t(2026, 12, 31, 23, 25))
    metin = "\n".join(telegram.take())
    assert metin.count("KGM geçiş ücreti tarifeleri güncellendi (2 belge)") == 1, metin
    _tur(cfg, web, telegram, t(2026, 12, 31, 23, 35))
    assert telegram.take() == []
    # Site de aynı turda yenilenir, son tablo okumasından bu yana 1 saat geçmesi beklenmez
    tablo = kgm.read("ucret-tablosu.json", {})
    assert sum(str(o.get("gecerlilik") or "").startswith("2027-01-01") for o in tablo["otoyollar"]) >= 2


def test_hicbir_dosya_acilamiyorsa_kaynak_sorunludur_ve_2_saatte_uyarir(cfg, web, telegram, kgm):
    for u in (FSM, IZMIR, KMO):
        web.error(u, 500)
    rep = _tur(cfg, web, telegram, t(2026, 12, 31, 23))
    assert rep.sources[0][1] == "HATA" and "3 dosyanın hiçbiri açılamadı" in rep.sources[0][2]
    _tur(cfg, web, telegram, t(2027, 1, 1, 0, 50))
    assert not any("KAYNAK HATASI" in m for m in telegram.take())
    _tur(cfg, web, telegram, t(2027, 1, 1, 1))
    assert sum("KAYNAK HATASI" in m for m in telegram.take()) == 1


def test_kgm_kesintisi_epostayla_da_gider(cfg, web, telegram, kgm):
    web.error(KGM_LIST, 522)
    _tur(cfg, web, telegram, t(2026, 12, 31, 23))
    health = kgm.read("health.json", {})
    [m] = [m for m in notify.plan(cfg, {}, [], [], health, {"ozet:2027-01-01": "x"}, t(2027, 1, 1, 1, 10))
           if m.key.startswith("kaynak:")]
    assert m.channels == ("tech", "email")


def test_radar_durmussa_donunce_soyler(cfg, web, telegram, kgm):
    cfg.settings.stall_hours = 2
    _tur(cfg, web, telegram, t(2027, 1, 1, 0, 30))
    assert not any("ÇALIŞMAMIŞ" in m for m in telegram.take())
    _tur(cfg, web, telegram, t(2027, 1, 1, 5, 30))
    [m] = [m for m in telegram.take() if "ÇALIŞMAMIŞ" in m]
    assert "5 saat" in m and "1 Ocak 2027 00:30" in m
    _tur(cfg, web, telegram, t(2027, 1, 1, 5, 40))
    assert not any("ÇALIŞMAMIŞ" in m for m in telegram.take())


def test_degisiklik_yokken_her_tur_kayit_yazmaz(cfg, web, telegram, kgm):
    _tur(cfg, web, telegram, t(2026, 12, 31, 22, 55))
    onceki = {p.name: p.read_bytes() for p in kgm.root.glob("*.json")}
    rep = _tur(cfg, web, telegram, t(2026, 12, 31, 23, 5))
    assert "3 dosya açıldı" in rep.sources[0][2] and rep.written == []
    assert {p.name: p.read_bytes() for p in kgm.root.glob("*.json")} == onceki
    _tur(cfg, web, telegram, t(2026, 12, 31, 23, 30))
    assert to_iso(t(2026, 12, 31, 23, 30)) in (kgm.root / "state.json").read_text(encoding="utf-8")


def _rss(*haber):
    return ("<rss version='2.0'><channel><title>x</title>" + "".join(
        f"<item><title>{b}</title><link>https://{site}/{i}</link><guid>{site}{i}</guid></item>"
        for i, (b, site) in enumerate(haber)) + "</channel></rss>")


def test_gocek_zam_haberi_hemen_ve_bir_kez_bildirilir(cfg, web, telegram):
    for s in cfg.sources:
        s.enabled = s.id == "haber-gocek-bing"
    an = t(2027, 1, 1, 9)
    eski = ("Göcek Tüneli'nde bakım çalışması", "a.com")
    web.html(GOCEK, _rss(eski))
    _tur(cfg, web, telegram, an)
    telegram.take()
    web.html(GOCEK, _rss(eski, ("Göcek Tüneli 20 yaşında: 30 milyon saat zaman kazancı", "b.com")))
    _tur(cfg, web, telegram, an + timedelta(minutes=10))
    assert telegram.take() == []
    zam = ("Göcek Tüneli'ne zam! Geçiş ücreti ne kadar oldu?", "c.com")
    web.html(GOCEK, _rss(eski, eski, zam))
    _tur(cfg, web, telegram, an + timedelta(minutes=20))
    [m] = telegram.take()
    assert "ZAM HABERİ · DOĞRULANMADI" in m and "https://c.com/2" in m
    web.html(GOCEK, _rss(eski, eski, zam, ("Göcek Tüneli zamlandı: yeni tarife", "d.com")))
    _tur(cfg, web, telegram, an + timedelta(minutes=30))
    assert telegram.take() == []


def test_bildirilen_kararin_ucreti_duzeltilirse_yeniden_bildirilir(cfg, web, telegram, kgm, monkeypatch):
    web.pdf(FSM, FIX / "1-15Temmuz-FSM-2027.pdf")
    _tur(cfg, web, telegram, t(2026, 12, 31, 23, 5))
    telegram.take()
    asil = collectors.parse_tariff_pdf

    def oku(data, now):
        p = asil(data, now)
        if b"%duzeltme" in data:
            p.text_hash = "duzeltme"
            p.prices = {**p.prices, next(iter(p.prices)): type(next(iter(p.prices.values())))("75.00")}
        return p
    monkeypatch.setattr(collectors, "parse_tariff_pdf", oku)
    durum, govde, tur = web.routes[FSM]
    web.routes[FSM] = (durum, govde + b"\n%duzeltme", tur)
    _tur(cfg, web, telegram, t(2026, 12, 31, 23, 15))
    [m] = [m for m in telegram.take() if "GİŞE KAYDI" not in m]
    assert "TARİFE YENİDEN GÜNCELLENDİ" in m and "75,00 TL" in m
    assert kgm.read("crossings.json", {})["15-temmuz-sehitler"]["prices"][-1]["classes"]["1"] == "75.00"
    _tur(cfg, web, telegram, t(2026, 12, 31, 23, 25))
    assert telegram.take() == []
