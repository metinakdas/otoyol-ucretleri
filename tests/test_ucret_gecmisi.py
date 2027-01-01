"""Otoyol ücretlerinin geçmişi (radar/ucret_gecmisi.py → data/ucret-gecmisi.json): eski ücretler hangi tarihte kaçtı."""

from __future__ import annotations

import copy
import json
import re
import shutil
import subprocess
from datetime import datetime, timedelta

import pytest

from conftest import ROOT
from radar import cli
from radar import ucret_gecmisi as ug
from radar import ucret_tablosu as ut
from radar.pipeline import run_once
from radar.store import Store
from radar.timeutil import TZ, from_iso, to_iso
from test_ucret_tablosu import IZMIR, KMO, T0, _setup, _teknik


def t(*a) -> datetime:
    return datetime(*a, tzinfo=TZ)


# ------------------------------------------------------------------ dönem kuralları (küçük, uydurma otoyol)

SIRA = {"A": 1, "B": 2, "C": 3}


def yol(ucret: int, tarih: datetime | None, adlar="ABC") -> dict:
    """Üç gişeli otoyol; bir çiftin ücreti `ucret` + gişe numaraları (A–B: ucret + 3)."""
    return {"id": "x", "ad": "X Otoyolu", "yol": "O-0", "gecerlilik": to_iso(tarih), "yonlu": False, "ucret_geri": None,
            "istasyonlar": [{"ad": a, "lat": 1.0} for a in adlar], "serbest_gecis": [],
            "ucret": [[[ucret + SIRA[a] + SIRA[b]] * 6 for b in adlar[:i]] for i, a in enumerate(adlar)]}


class Defter:
    """Tabloyu sırayla değiştirir, geçmişi işler. belge=False: KGM'nin belgesi aynı, radarın okuması değişti."""

    def __init__(self):
        self.gecmis, self.tablo = {"schema": 1, "otoyollar": {}}, {}

    def yaz(self, o: dict | None, zaman: datetime, belge: bool = True) -> "Defter":
        yeni = {"x": o} if o else {}
        ug.isle(self.gecmis, self.tablo, yeni, zaman, {"x"} if belge and o else frozenset())
        self.tablo = copy.deepcopy(yeni)
        return self

    def donemler(self) -> list[tuple]:
        """(ücret, başlangıç, bitiş), eskiden yeniye; bitişi olmayan tablodaki ücrettir."""
        y = self.gecmis["otoyollar"]["x"]
        son = [{**self.tablo["x"], **y["guncel"]}] if y["guncel"] else []
        return [(d["ucret"][1][0][0] - 3, f"{from_iso(d['baslangic']):%d.%m.%Y %H:%M}",
                 f"{from_iso(d['bitis']):%d.%m.%Y %H:%M}" if d.get("bitis") else None) for d in y["donemler"] + son]

    @property
    def guncel(self) -> dict:
        return self.gecmis["otoyollar"]["x"]["guncel"]


Y26, Y27 = t(2026, 1, 1), t(2027, 1, 1)
ESKI = (100, "01.01.2026 00:00", "31.12.2026 23:59")
GORULDU = t(2026, 11, 9, 2, 4)


@pytest.fixture
def defter():
    d = Defter().yaz(yol(100, Y26), GORULDU)
    assert d.donemler() == [(100, "01.01.2026 00:00", None)] and d.guncel["kayit"] == to_iso(GORULDU)
    return d


@pytest.mark.parametrize("gorulme", [t(2026, 12, 31, 23, 30), t(2027, 1, 1, 3, 6), t(2027, 1, 4)])
def test_zamda_eski_ucret_tarihleriyle_kalir(defter, gorulme):
    """Erken yayımlanan, zamanında ya da geç yakalanan zamda dönemler KGM'nin tarihine göre ayrılır."""
    defter.yaz(yol(130, Y27), gorulme)
    assert defter.donemler() == [ESKI, (130, "01.01.2027 00:00", None)]
    assert defter.guncel["kayit"] == to_iso(gorulme)
    [d] = defter.gecmis["otoyollar"]["x"]["donemler"]
    assert d["kayit"] == to_iso(GORULDU) and d["istasyonlar"] == ["A", "B", "C"]   # konum saklanmaz


def test_ayni_ucretler_yeni_donem_acmaz(defter):
    adi_degisen = yol(100, Y26)
    adi_degisen["istasyonlar"][2]["ad"] = "Cem"
    defter.yaz(adi_degisen, t(2026, 12, 1))                         # yalnızca bir gişenin adı değişti
    defter.yaz(yol(100, Y26), t(2026, 12, 2))
    defter.yaz(yol(100, Y26, adlar="CAB"), t(2026, 12, 3))          # sütun sırası değişti
    defter.yaz(yol(100, Y27), t(2027, 1, 1, 3))                     # yalnızca tarih yenilendi
    assert defter.donemler() == [(100, "01.01.2026 00:00", None)]
    defter.yaz(yol(130, t(2027, 7, 1)), t(2027, 7, 1, 3))
    assert defter.donemler()[0] == (100, "01.01.2026 00:00", "30.06.2027 23:59")


def test_yururluge_girmeden_degisen_tarife_gecmise_girmez(defter):
    defter.yaz(yol(130, Y27), t(2026, 12, 31, 21))
    defter.yaz(yol(128, Y27), t(2026, 12, 31, 22))                  # düzeltildi
    assert defter.donemler() == [ESKI, (128, "01.01.2027 00:00", None)]
    defter.yaz(yol(128, t(2027, 1, 15)), t(2026, 12, 31, 23))       # ertelendi
    assert defter.donemler() == [(100, "01.01.2026 00:00", "14.01.2027 23:59"), (128, "15.01.2027 00:00", None)]
    yanlis, kalkan = copy.deepcopy(defter), copy.deepcopy(defter)
    defter.yaz(yol(100, Y26), t(2027, 1, 3))                        # vazgeçildi
    assert defter.donemler() == [(100, "01.01.2026 00:00", None)] and defter.guncel["kayit"] == to_iso(GORULDU)
    yanlis.yaz(yol(127, t(2025, 1, 1)), t(2027, 1, 3, 9))           # başlamadan yılı yanlış yazılarak değişti
    assert yanlis.donemler() == [(100, "01.01.2026 00:00", "03.01.2027 08:59"), (127, "03.01.2027 09:00", None)]
    kalkan.yaz(None, t(2027, 1, 3))                                 # başlamadan KGM sayfasından kalktı
    assert kalkan.donemler() == [(100, "01.01.2026 00:00", "14.01.2027 23:59")]


def test_kgmnin_duzeltmesi_donemdir_radarin_duzeltmesi_degildir(defter):
    defter.yaz(yol(130, Y27), t(2027, 1, 1, 3))
    defter.yaz(yol(129, Y27), t(2027, 1, 2), belge=False)           # aynı belge, radarın okuma kuralı düzeldi
    assert defter.donemler() == [ESKI, (129, "01.01.2027 00:00", None)]
    defter.yaz(yol(128, Y27), t(2027, 1, 5, 10))                    # KGM belgeyi tarihi değiştirmeden düzeltti
    assert defter.donemler() == [ESKI, (129, "01.01.2027 00:00", "05.01.2027 09:59"), (128, "05.01.2027 10:00", None)]
    assert defter.guncel["tarihsiz"]


def test_tarihi_unutulan_zammin_tarihi_sonradan_duzelir(defter):
    defter.yaz(yol(130, Y26), t(2027, 1, 1, 3, 6))                  # yeni ücret, eski tarih
    assert defter.donemler() == [(100, "01.01.2026 00:00", "01.01.2027 03:05"), (130, "01.01.2027 03:06", None)]
    defter.yaz(yol(130, Y27), t(2027, 1, 1, 12))
    assert defter.donemler() == [ESKI, (130, "01.01.2027 00:00", None)]
    assert defter.guncel == {"baslangic": to_iso(Y27), "kayit": to_iso(t(2027, 1, 1, 3, 6)), "gecerlilik": to_iso(Y27)}


def test_geri_alinan_zam_ve_yanlis_tarih_donem_silmez(defter):
    defter.yaz(yol(130, Y27), t(2027, 1, 1, 3))
    defter.yaz(yol(100, Y26), t(2027, 1, 5))                        # yürürlükteki zam geri alındı
    uc = [ESKI, (130, "01.01.2027 00:00", "04.01.2027 23:59")]
    assert defter.donemler() == [*uc, (100, "05.01.2027 00:00", None)]
    defter.yaz(yol(150, t(2025, 7, 1)), t(2027, 7, 1))              # KGM yılı yanlış yazdı
    assert defter.donemler() == [*uc, (100, "05.01.2027 00:00", "30.06.2027 23:59"), (150, "01.07.2027 00:00", None)]


def test_kalkan_otoyolun_ucreti_gecmiste_kalir(defter):
    defter.yaz(yol(130, Y27), t(2027, 1, 1, 3))
    defter.yaz(None, t(2027, 1, 10))
    y = defter.gecmis["otoyollar"]["x"]
    assert defter.donemler() == [ESKI, (130, "01.01.2027 00:00", "10.01.2027 00:00")]
    assert y["guncel"] is None and y["donemler"][-1]["kalkti"]
    ayrilan = copy.deepcopy(defter)
    defter.yaz(yol(130, Y27), t(2027, 1, 12))                       # aynı tarifeyle geri geldi
    assert defter.donemler() == [ESKI, (130, "01.01.2027 00:00", None)]
    assert defter.guncel["kayit"] == to_iso(t(2027, 1, 1, 3))
    ayrilan.yaz(yol(150, t(2027, 7, 1)), t(2027, 7, 1, 2))          # aylar sonra yeni tarifeyle
    assert ayrilan.donemler()[1:] == [(130, "01.01.2027 00:00", "10.01.2027 00:00"), (150, "01.07.2027 00:00", None)]


def test_tablo_yeniden_kurulunca_kayit_zamani_korunur(defter):
    """Tablo dosyası silinip yeniden oluşursa geçmişteki dönem aynen sürer."""
    defter.tablo = {}
    defter.yaz(yol(100, Y26), t(2026, 12, 1))
    assert defter.donemler() == [(100, "01.01.2026 00:00", None)] and defter.guncel["kayit"] == to_iso(GORULDU)


def test_gecmise_islenemeyen_tarife_eskisinin_tarihini_almaz(defter):
    """Geçmiş bir kez yazılamadıysa tablodaki ücretler, geçmişteki önceki tarifenin tarihiyle etiketlenmez."""
    defter.tablo = {"x": yol(130, Y27)}
    defter.yaz(yol(150, t(2027, 7, 1)), t(2027, 7, 1, 2))
    assert defter.donemler() == [(130, "01.01.2027 00:00", "30.06.2027 23:59"), (150, "01.07.2027 00:00", None)]
    assert defter.gecmis["otoyollar"]["x"]["donemler"][0]["kayit"] is None


# ------------------------------------------------------------------ radar turu

@pytest.fixture
def belge(web, monkeypatch):
    """belge(url, carpan, tarih): KGM'nin belgesini değiştirir. PDF'in sonuna eklenen satır dosyanın özetini değiştirir;
    okunan ücretler çarpanla çarpılır, tarih verilen olur."""
    asil = ut.parse_matrix_pdf

    def oku(data, *, ref=None):
        tablolar = asil(data, ref=ref)
        if m := re.search(rb"\n%deneme (\S+) (\S+)$", data):
            for tablo in tablolar:
                tablo["gecerlilik"] = m[2].decode()
                for alan in ("ucret", "ucret_geri"):
                    tablo[alan] = tablo[alan] and [[c and [v * float(m[1]) for v in c] for c in r] for r in tablo[alan]]
        return tablolar

    monkeypatch.setattr(ut, "parse_matrix_pdf", oku)

    def degistir(url, carpan, tarih):
        durum, govde, tur = web.routes[url]
        web.routes[url] = (durum, govde.split(b"\n%deneme")[0] + f"\n%deneme {carpan} {to_iso(tarih)}".encode(), tur)
    return degistir


def test_radar_ustune_yazmadan_once_eskisini_saklar(cfg, web, belge, monkeypatch):
    store, state = _setup(cfg, web)
    ut.refresh(cfg, store, state, T0, transport=web.transport)
    eski = {o["id"]: o for o in store.read("ucret-tablosu.json", None)["otoyollar"]}
    g = ug.oku(store)["otoyollar"]
    assert list(g) == ["izmir-aydin", "kmo-kinali-odayeri"] and all(y["donemler"] == [] for y in g.values())
    assert g["izmir-aydin"]["guncel"] == {"baslangic": to_iso(Y26), "kayit": to_iso(T0), "gecerlilik": to_iso(Y26)}
    assert g["kmo-kinali-odayeri"]["guncel"]["baslangic"] == to_iso(t(2026, 7, 1))

    # Zam: eski ücretler geçmişte, yenileri tabloda; öbür otoyola dokunulmaz
    belge(KMO, 1.25, Y27)
    t1 = t(2027, 1, 1, 3, 6)
    ut.refresh(cfg, store, state, t1, transport=web.transport)
    y = ug.oku(store)["otoyollar"]["kmo-kinali-odayeri"]
    [d] = y["donemler"]
    assert (d["baslangic"], d["bitis"], d["kayit"]) == (to_iso(t(2026, 7, 1)), "2026-12-31T23:59:59+03:00", to_iso(T0))
    o = eski["kmo-kinali-odayeri"]
    assert (d["ucret"], d["ucret_geri"], d["yonlu"]) == (o["ucret"], o["ucret_geri"], True)
    assert d["serbest_gecis"] == [{k: s[k] for k in ("ad", "yon", "ucret")} for s in o["serbest_gecis"]] != []
    assert y["guncel"] == {"baslangic": to_iso(Y27), "kayit": to_iso(t1), "gecerlilik": to_iso(Y27)}
    assert store.read("ucret-tablosu.json", None)["otoyollar"][1]["ucret"][1][0][0] == d["ucret"][1][0][0] * 1.25
    assert ug.oku(store)["otoyollar"]["izmir-aydin"] == g["izmir-aydin"]

    # Değişiklik yoksa dosyaya dokunulmaz; okuma kuralı değişince aynı belgeden gelen fark zam sayılmaz
    once = store.path(ug.DOSYA).read_bytes()
    ut.refresh(cfg, store, state, t1 + timedelta(hours=25), transport=web.transport)
    oku = ut.parse_matrix_pdf
    monkeypatch.setattr(ut, "SURUM", ut.SURUM + 1)
    monkeypatch.setattr(ut, "parse_matrix_pdf", lambda *a, **k: [{**x, "ucret": x["ucret"][:-1] + [[None] * 6]} if len(x["ucret"]) == 6
                                                                else x for x in oku(*a, **k)])
    ut.refresh(cfg, store, state, t1 + timedelta(hours=50), transport=web.transport)
    assert store.read("ucret-tablosu.json", None)["otoyollar"][0]["ucret"][-1] == [None] * 6
    assert store.path(ug.DOSYA).read_bytes() == once

    # Aynı tarihli ama içeriği değişen belge KGM'nin düzeltmesidir
    belge(KMO, 1.5, Y27)
    t2 = t1 + timedelta(hours=75)
    ut.refresh(cfg, store, state, t2, transport=web.transport)
    y = ug.oku(store)["otoyollar"]["kmo-kinali-odayeri"]
    assert [x["bitis"] for x in y["donemler"]] == ["2026-12-31T23:59:59+03:00", to_iso(t2 - timedelta(seconds=1))]
    assert y["guncel"]["baslangic"] == to_iso(t2) and y["guncel"]["tarihsiz"]


def test_gecmis_yazilamazsa_ucretler_guncellenir_ve_bir_kez_bildirilir(cfg, web, telegram, belge):
    store, _ = _setup(cfg, web)

    def tur(zaman):
        run_once(cfg, now=zaman, notify_client=telegram.client, transport=web.transport)
        return _teknik(telegram, "ÜCRET GEÇMİŞİ YAZILAMADI")

    assert tur(T0) == [] and tur(T0 + timedelta(hours=1)) == []
    store.path(ug.DOSYA).write_text("<<<<<<< bozuk", encoding="utf-8")
    belge(IZMIR, 1.25, Y27)
    [msg] = tur(t(2027, 1, 1, 3))
    assert "sitede güncel" in msg and "python -m radar ucret-gecmisi" in msg
    assert store.read("ucret-tablosu.json", None)["otoyollar"][0]["gecerlilik"] == to_iso(Y27)
    assert store.path(ug.DOSYA).read_text(encoding="utf-8") == "<<<<<<< bozuk"       # bozuk dosyanın üzerine yazılmaz
    assert tur(t(2027, 1, 1, 4)) == [] and tur(t(2027, 1, 1, 5)) == []
    # Dosya düzelince hata kaydı silinir
    assert "gecmis_hatasi" in store.read("state.json", {})[ut.STATE_KEY]
    store.path(ug.DOSYA).unlink()
    assert tur(t(2027, 1, 2, 9)) == []
    assert "gecmis_hatasi" not in store.read("state.json", {})[ut.STATE_KEY]


# ------------------------------------------------------------------ ilk kurulum ve depodaki dosya

@pytest.mark.skipif(shutil.which("git") is None, reason="git kurulu değil")
def test_gecmis_gitten_kurulur(cfg, capsys, monkeypatch):
    store = Store(cfg.data_dir)

    def git(*a):
        subprocess.run(["git", "-C", str(cfg.data_dir), "-c", "user.name=deneme", "-c", "user.email=deneme@example.com", *a],
                       check=True, capture_output=True)

    def surum(ucret, tarih, adlar, zaman, kaydet=True):
        """Gişeler sırayla 1, 2, 3…; yazılmayan çift için None."""
        store.write("ucret-tablosu.json", {"olusturma": to_iso(zaman), "otoyollar": [{
            **yol(0, tarih, adlar=""), "istasyonlar": [{"ad": a} for a in adlar], "ucret": ucret}]})
        if kaydet:
            git("add", ".")
            git("commit", "-qm", "radar: veri güncellemesi")

    cfg.data_dir.mkdir()
    git("init", "-q")
    u = lambda v: [v] * 6  # noqa: E731
    # Hereke eskiden tek gişe okunuyordu; bugün Batı (yalnız öncekiler) ve Doğu (yalnız sonrakiler) ayrı
    surum([[], [u(1)], [u(2), u(3)]], Y26, ["Gebze", "Batı Hereke", "Körfez"], t(2026, 11, 9))
    surum([[], [u(10)], [u(20), u(30)]], Y26, ["Gebze", "Batı Hereke", "Körfez"], t(2026, 12, 7))      # okuma düzeltildi
    surum([[], [u(11)], [u(21), u(31)]], Y27, ["Gebze", "Batı Hereke", "Körfez"], t(2027, 1, 1, 3))
    surum([[], [u(11)], [None, None], [u(21), None, u(31)]], Y27,
          ["Gebze", "Batı Hereke", "Doğu Hereke", "Körfez"], t(2027, 1, 1, 13), kaydet=False)

    assert cli.cmd_ucret_gecmisi(None, cfg) == 0
    out = capsys.readouterr().out
    assert "1 Ocak 2026 – 31 Aralık 2026 · radar 9 Kasım 2026 00:00 tarihinde kaydetti" in out
    assert "1 Ocak 2027 – … · radar 1 Ocak 2027 03:00 tarihinde kaydetti" in out
    [d] = ug.oku(store)["otoyollar"]["x"]["donemler"]
    assert d["istasyonlar"] == ["Gebze", "Batı Hereke", "Doğu Hereke", "Körfez"]
    assert d["ucret"] == [[], [u(10)], [None, None], [u(20), None, u(30)]]
    monkeypatch.setattr(ug, "gitten_kur", lambda _: pytest.fail("dosya varken komut yalnızca listelemeli"))
    assert cli.cmd_ucret_gecmisi(None, cfg) == 0


def test_komut_kalkan_otoyolu_da_listeler(cfg, capsys, defter):
    defter.yaz(None, t(2026, 12, 10))
    ug.yaz(Store(cfg.data_dir), defter.gecmis)
    assert cli.cmd_ucret_gecmisi(None, cfg) == 0
    assert capsys.readouterr().out.splitlines() == [
        "X Otoyolu", "    1 Ocak 2026 – 10 Aralık 2026 (KGM sayfasından kalktı) · radar 9 Kasım 2026 02:04 tarihinde kaydetti"]


def test_depodaki_gecmis_tabloyla_uyumlu():
    store = Store(ROOT / "data")
    gecmis = ug.oku(store)
    assert store.path(ug.DOSYA).read_text(encoding="utf-8") == ug.metin(gecmis)
    tablo = {o["id"]: o for o in store.read("ucret-tablosu.json", None)["otoyollar"]}
    assert set(tablo) <= set(gecmis["otoyollar"])
    for oid, y in gecmis["otoyollar"].items():
        sinirlar = []
        for d in y["donemler"]:
            n = len(d["istasyonlar"])
            for m in [d["ucret"]] + ([d["ucret_geri"]] if d["yonlu"] else []):
                assert [len(r) for r in m] == list(range(n)), oid
                assert all(c is None or len(c) == 6 for r in m for c in r), oid
            assert any(c for r in d["ucret"] for c in r), oid
            sinirlar += [from_iso(d["baslangic"]), from_iso(d["bitis"])]
        if oid in tablo:
            assert y["guncel"]["gecerlilik"] == tablo[oid]["gecerlilik"], oid
            sinirlar.append(from_iso(y["guncel"]["baslangic"]))
        assert sinirlar == sorted(set(sinirlar)), oid          # dönemler sıralı, çakışmıyor
