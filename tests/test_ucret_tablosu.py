"""Gişeden gişeye ücret tabloları: KGM PDF matrislerinin okunması, gişe kaydıyla eşleme ve yenileme.

Gerçek KGM PDF'lerinden iki küçük örnek tests/fixtures altında (kamu belgesi): İzmir–Aydın (üçgen tablo)
ve Kuzey Marmara Kınalı–Odayeri (yöne göre değişen kare tablo + serbest geçiş noktaları). Anadolu Otoyolu
PDF'i büyük olduğundan yapısı, pdfplumber'ın o PDF'ten çıkardığı gerçek hücrelerle taklit edilir.
"""

from __future__ import annotations

import copy
import json
from datetime import datetime, timedelta

import httpx
import pytest

from conftest import FIX, ROOT
from radar import ucret_tablosu as ut
from radar.pipeline import run_once
from radar.store import Store
from radar.timeutil import TZ, to_iso

T0 = datetime(2026, 11, 9, 2, 0, tzinfo=TZ)
KGM_LIST = "https://www.kgm.gov.tr/Sayfalar/KGM/SiteTr/Otoyollar/UcretlerYeni.aspx"
BASE = "https://www.kgm.gov.tr/SiteCollectionDocuments/KGMdocuments/Otoyollar/OtoyolKopruUcret/2026Gecis_Ucret/"
IZMIR = BASE + "7-Izmir-Aydin.pdf"
KMO = BASE + "14-KMOAvrupaKinali-Odayeri.pdf"
FSM = BASE + "1-15Temmuz-FSM.pdf"
KAYIT_DOSYASI = ROOT / "config" / "giseler.yaml"


# ------------------------------------------------------------------ Anadolu Otoyolu yapısı

def _blok(ad, km, satirlar):
    rows = [[ad, ""] + [f"{k:.3f}".replace(".", ",") + " km" for k in km]]
    for sinif, degerler in enumerate(satirlar, 1):
        rows.append(["", str(sinif)] + [f"{v},00" for v in degerler])
    return rows


def anadolu_tablosu() -> list[list]:
    """5-AnadoluOtoyoluCamlica-Akinci.pdf tablosunun Körfez–Akyazı dilimi (hücreler PDF'teki gibi).

    PDF'teki iki tuhaflık da korunur: Körfez'in satırı bu dilimde yok (yalnızca sütunu var) ve
    Batı İzmit'in kendi sütunu yok: köşegeni Kandıra sütununa düşer.
    """
    header = ["İSTASYON", "ARAÇ SINIFI", "KÖRFEZ", "KANDIRA", "KARTEPE", "DOĞU İZMİT", "SAPANCA",
              "ADAPAZARI", "BEKİRPAŞA", "AKYAZI"]
    rows = [["ANADOLU OTOYOLU (Ç"] + [None] * 9, header]
    rows += _blok("BATI İZMİT", [7.0], [[40, 289], [45, 345], [49, 432], [56, 568], [115, 708], [15, 115]])
    rows += _blok("KANDIRA", [19.0], [[40, 289], [45, 345], [65, 432], [102, 568], [115, 708], [15, 115]])
    rows += _blok("KARTEPE", [24.25, 5.25], [[40, 40, 289], [45, 45, 345], [65, 49, 432], [102, 69, 568],
                                             [115, 115, 708], [15, 15, 115]])
    rows += _blok("DOĞU İZMİT", [26.35, 7.35, 2.1], [[40, 40, 40, 289], [45, 45, 45, 345], [56, 49, 49, 432],
                                                    [115, 69, 69, 568], [148, 115, 115, 708], [15, 15, 15, 115]])
    rows += _blok("SAPANCA", [45.85, 26.85, 21.6, 19.5],
                  [[49, 40, 40, 40, 250], [56, 45, 45, 45, 292], [102, 65, 65, 65, 407], [148, 115, 115, 103, 542],
                   [168, 148, 148, 115, 659], [20, 15, 15, 15, 102]])
    rows += _blok("ADAPAZARI", [59.35, 40.35, 35.1, 33.0, 13.5],
                  [[49, 49, 49, 49, 40, 250], [56, 56, 56, 56, 45, 292], [102, 69, 69, 65, 65, 407],
                   [148, 115, 115, 115, 73, 542], [168, 148, 148, 148, 115, 607], [20, 20, 20, 20, 15, 102]])
    rows += _blok("BEKİRPAŞA", [65.43, 46.43, 41.18, 39.08, 19.58, 6.08],
                  [[73, 49, 49, 49, 40, 40, 250], [82, 56, 56, 56, 45, 45, 292], [148, 102, 102, 69, 65, 49, 407],
                   [168, 148, 148, 115, 103, 69, 542], [193, 168, 168, 148, 115, 115, 595],
                   [33, 20, 20, 20, 15, 15, 102]])
    rows += _blok("AKYAZI", [75.15, 56.15, 50.9, 48.8, 29.3, 15.8, 9.725],
                  [[73, 49, 49, 49, 40, 40, 40, 250], [82, 56, 56, 56, 45, 45, 45, 292],
                   [148, 102, 102, 102, 69, 65, 49, 407], [168, 148, 148, 148, 102, 73, 69, 542],
                   [193, 168, 168, 168, 148, 115, 115, 595], [33, 20, 20, 20, 15, 15, 15, 102]])
    rows.append(["Not: Ücretlere KDV Dahildir."] + [None] * 9)
    width = len(header)
    return [r + [""] * (width - len(r)) for r in rows]


def test_anadolu_otoyolu_adapazari_akyazi():
    t = ut.tablo_coz(anadolu_tablosu()).to_dict()
    assert t["tur"] == "ucgen" and not t["yonlu"] and t["ucret_geri"] is None
    assert t["istasyonlar"] == ["Körfez", "Batı İzmit", "Kandıra", "Kartepe", "Doğu İzmit", "Sapanca",
                                "Adapazarı", "Bekirpaşa", "Akyazı"]
    a, b = t["istasyonlar"].index("Adapazarı"), t["istasyonlar"].index("Akyazı")
    assert t["ucret"][b][a] == [40, 45, 65, 73, 115, 15]
    assert t["km"][b][a] == 15.8
    assert t["azami"][b] == [250, 292, 407, 542, 595, 102]
    # Her satırda yalnızca önceki istasyonlar
    assert [len(r) for r in t["ucret"]] == list(range(9)) and [len(r) for r in t["km"]] == list(range(9))

    # Kendi sütunu olmayan Batı İzmit: önceki istasyona (Körfez) ücreti var, sonrakilerle yok
    assert t["ucret"][1][0] == [40, 45, 49, 56, 115, 15] and t["km"][1][0] == 7.0
    assert all(t["ucret"][i][1] is None for i in range(2, 9))
    # Kandıra sütunun sahibi: Kartepe'nin 5,25 km'lik hücresi Kandıra'ya yazılır
    assert t["km"][3][2] == 5.25
    # Satırı olmayan Körfez: azami yok, ama sonrakilerden ücreti var
    assert t["azami"][0] is None and t["ucret"][8][0] == [73, 82, 148, 168, 193, 33]
    assert any("Batı İzmit" in w and "sütunu yok" in w for w in t["uyarilar"])
    assert any("Körfez" in w and "satırı yok" in w for w in t["uyarilar"])


def test_satirda_bati_sutunda_dogu_yazan_gise_iki_ayri_gisedir():
    """5 numaralı tarifede Hereke: satır BATI HEREKE, sütun DOĞU HEREKE. KGM'nin ücret sorgusunda ikisi ayrı gişe."""
    def satirlar(*ilk):
        return [[v + 5 * s for v in ilk] for s in range(6)]

    header = ["İSTASYON", "ARAÇ SINIFI", "DİL İSKELESİ", "DOĞU HEREKE", "KÖRFEZ"]
    rows = [header] + _blok("DİL İSKELESİ", [], satirlar(390)) + _blok("BATI HEREKE", [7.5], satirlar(40, 390))
    rows += _blok("KÖRFEZ", [23.7, 13.2], satirlar(63, 51, 390))
    t = ut.tablo_coz([r + [""] * (len(header) - len(r)) for r in rows]).to_dict()
    assert t["istasyonlar"] == ["Dil İskelesi", "Batı Hereke", "Doğu Hereke", "Körfez"]
    assert t["ucret"][1][0][0] == 40 and t["km"][1][0] == 7.5          # Batı Hereke: yalnız batısıyla
    assert t["ucret"][3][2][0] == 51 and t["km"][3][2] == 13.2         # Doğu Hereke: yalnız doğusuyla
    assert t["ucret"][2] == [None, None] and t["ucret"][3][1] is None
    assert t["ucret"][3][0][0] == 63                                   # Dil İskelesi ↔ Körfez değişmedi
    assert t["azami"][1][0] == 390 and t["azami"][2] is None

    assert ut._karsi_gise("BATI HEREKE", "DOĞU HEREKE") and ut._karsi_gise("X (KUZEY)", "X (GÜNEY)")
    for a, b in (("BATI İZMİT", "KANDIRA"), ("BATI İZMİT", "DOĞU HEREKE"), ("BATI HEREKE", "BATI HEREKE"),
                 ("HEREKE", "DOĞU HEREKE"), ("KARACABEY 1", "KARACABEY 2")):
        assert not ut._karsi_gise(a, b), (a, b)


def test_bozuk_hucre_sessizce_kabul_edilmez():
    table = anadolu_tablosu()
    table[-3][4] = "1l5,00"   # Akyazı 5. sınıf, yanlış okunmuş hücre
    with pytest.raises(ut.UcretTablosuHatasi, match="ücret okunamadı"):
        ut.tablo_coz(table)
    table = anadolu_tablosu()
    table[4][1] = "7"         # bozuk sınıf sırası
    with pytest.raises(ut.UcretTablosuHatasi):
        ut.tablo_coz(table)


def test_tire_bos_hucre_sayilir():
    assert ut.ucret_oku("-") is None and ut.ucret_oku(" – ") is None
    for bozuk in ("-5,00", "1-5,00", "- x"):
        with pytest.raises(ut.UcretTablosuHatasi):
            ut.ucret_oku(bozuk)


def test_kurtkoy_akyazi_2027_gercek_pdf():
    """KGM 2027'de Sevindikli – İlimtepe arasına "-" yazdı; belge yine okunur, o çiftin ücreti boş kalır."""
    (t,) = ut.parse_matrix_pdf((FIX / "ucret-15-KMOAnadoluKurtkoy-Akyazi-2027.pdf").read_bytes(), ref=T0)
    assert t["gecerlilik"] == "2027-01-01T00:00:00+03:00" and len(t["istasyonlar"]) == 14
    ad = t["istasyonlar"].index
    kurna, sev, ilim, tem = ad("Kurnaköy 2"), ad("Sevindikli"), ad("İlimtepe"), ad("TEM Akyazı")
    assert ut.ucret_hucresi(t, kurna, tem) == [660, 1030, 1205, 1560, 1970, 450]
    assert ut.ucret_hucresi(t, sev, kurna) == [215, 340, 405, 530, 660, 180]
    assert ut.ucret_hucresi(t, sev, ilim) is None and ut.ucret_hucresi(t, ilim, sev) is None
    bos = [(g, c) for g in range(14) for c in range(14) if g != c and ut.ucret_hucresi(t, g, c) is None]
    assert sorted(bos) == sorted([(sev, ilim), (ilim, sev)])


def test_tek_ucretli_kopru_matris_sayilmaz():
    assert ut.parse_matrix_pdf((FIX / "1-15Temmuz-FSM-2026.pdf").read_bytes(), ref=T0) == []


# ------------------------------------------------------------------ gerçek PDF'ler

def test_izmir_aydin_gercek_pdf():
    [t] = ut.parse_matrix_pdf((FIX / "ucret-7-Izmir-Aydin-2026.pdf").read_bytes(), ref=T0)
    assert t["istasyonlar"] == ["Işıkkent", "Tahtalıçay (Havalimanı)", "Torbalı", "Belevi", "Germencik", "Aydın Batı"]
    assert t["tur"] == "ucgen" and not t["yonlu"]
    assert t["ucret"][2][0] == [49, 56, 65, 102, 115, 20] and t["km"][2][0] == 23.15
    assert t["ucret"][5][4] == [49, 56, 65, 102, 115, 20] and t["km"][5][4] == 21.9
    assert t["azami"][0] == [73, 82, 115, 148, 168, 33]
    assert t["gecerlilik"] == "2026-01-01T00:00:00+03:00"
    assert "Ücretlere KDV Dahildir." in t["notlar"]


def test_yone_gore_degisen_kare_tablo_gercek_pdf():
    [t] = ut.parse_matrix_pdf((FIX / "ucret-14-KMOAvrupaKinali-Odayeri-2026.pdf").read_bytes(), ref=T0)
    assert t["istasyonlar"] == ["Kınalı", "Silivri", "Çatalca", "Nakkaş", "Yassıören", "Tayakadın", "Fatih"]
    assert t["tur"] == "kare" and t["yonlu"]
    # ucret[i][j]: j'den girip i'den çıkış; ucret_geri[i][j]: i'den girip j'den çıkış
    assert t["ucret"][1][0] == [65, 120, 120, 165, 225, 65]          # Kınalı → Silivri
    assert t["ucret_geri"][1][0] == [105, 120, 165, 195, 225, 65]    # Silivri → Kınalı
    assert t["ucret_geri"][6][0][2] == 480                           # PDF'te "4 8 0 , 0 0" yazılı hücre
    assert t["azami"][6] == [260, 410, 490, 630, 800, 195]
    assert t["km"] == [[None] * i for i in range(7)]
    assert t["gecerlilik"] == "2026-07-01T00:00:00+03:00"
    sgs = {(s["ad"], s["yon"]): s["ucret"] for s in t["serbest_gecis"]}
    assert len(sgs) == 15 and sgs[("21 (Terminal A)", "Kuzey - Güney")] == [19.5, 29.5, 34.5, 48, 60, 12]


GEBZE = BASE + "12-Gebze-Orhangazi-Izmir.pdf"
KOPRU = [1170, 1870, 2225, 2950, 3720, 820]


def _gebze_izmir() -> tuple[dict, dict]:
    tablolar = ut.parse_matrix_pdf((FIX / "ucret-12-Gebze-Orhangazi-Izmir-2026.pdf").read_bytes(), ref=T0)
    gb, bi = ut.otoyol_kayitlari(tablolar, GEBZE, "12-Gebze-Orhangazi-Izmir")
    return gb, bi


def _kurallar(o: dict) -> dict[str, str]:
    kayit = ut.gise_kaydi_oku(KAYIT_DOSYASI)
    return {k: g["yalniz"] for k, g in kayit[o["id"]].items() if g.get("yalniz")}


def test_gebze_izmir_gercek_pdf_iki_tablo():
    gb, bi = _gebze_izmir()
    assert gb["id"] == "gebze-orhangazi-izmir-gebze-bursa" and bi["id"] == "gebze-orhangazi-izmir-bursa-izmir"
    assert [s["ad"] for s in gb["istasyonlar"]] == [
        "Osmangazi Köprüsü (İzmir Yönü)", "Osmangazi Köprüsü (İstanbul Yönü)", "Altınova", "Kılıç", "Orhangazi",
        "Gemlik", "Bursa Serbest Bölge", "Bursa Kuzey"]
    assert len(bi["istasyonlar"]) == 14 and bi["istasyonlar"][-1]["ad"] == "İzmir"
    assert gb["yonlu"] and bi["yonlu"] and gb["gecerlilik"] == "2026-07-01T00:00:00+03:00"
    assert gb["azami"][0] == KOPRU                       # köşegen değişmez: köprü ücretinin kendisi


def test_osmangazi_koprusu_guneye_girislerde_ucrete_eklenir():
    """Güneye (İzmir Yönü'nden giriş) her ücret köprüyü içerir ve kuzey yönündeki ücrete eşittir."""
    gb, _ = _gebze_izmir()
    for k in range(2, len(gb["istasyonlar"])):
        guney, kuzey = ut.ucret_hucresi(gb, 0, k), ut.ucret_hucresi(gb, k, 1)
        assert guney is not None and guney == kuzey, gb["istasyonlar"][k]["ad"]
    assert ut.ucret_hucresi(gb, 0, 2) == [1235, 1975, 2330, 3070, 3885, 885]   # Altınova: 1.170 + 65
    assert ut.ucret_hucresi(gb, 0, 7) == [1540, 2500, 2950, 3925, 4930, 1115]  # Bursa Kuzey
    assert any("köprü ücreti" in u for u in gb["uyarilar"])
    assert not any("farklı" in u for u in gb["uyarilar"])


def test_kopru_girisi_iki_kez_uygulansa_da_bir_kez_sayilir():
    """İkinci çağrı (ya da KGM köprüyü tabloya kendisi eklerse) ücrete yeniden köprü eklemez."""
    gb, _ = _gebze_izmir()
    once = copy.deepcopy(gb["ucret"])
    ut.kopru_girisi_uygula(gb)
    assert gb["ucret"] == once
    assert ut.ucret_hucresi(gb, 0, 2) == [1235, 1975, 2330, 3070, 3885, 885]
    assert not any("eklenemedi" in u for u in gb["uyarilar"])


def test_kopru_girisi_tutmayan_hucreye_dokunmaz():
    """Güney + köprü kuzeye eşit değilse (tablo yapısı değişmiş) hücre değişmez, uyarı yazılır."""
    gb, _ = _gebze_izmir()
    ham = copy.deepcopy(gb)
    for k in range(2, len(ham["istasyonlar"])):    # köprüyü geri çıkar: ham KGM hücreleri
        f = ut.ucret_hucresi(ham, 0, k)
        ut._hucre_yaz(ham, 0, k, [v - b for v, b in zip(f, KOPRU)])
    kuzey = ut.ucret_hucresi(ham, 3, 1)
    ut._hucre_yaz(ham, 3, 1, [v + 5 for v in kuzey])  # Kılıç → İstanbul Yönü bozulsun
    ham["uyarilar"] = []
    ut.kopru_girisi_uygula(ham)
    assert ut.ucret_hucresi(ham, 0, 3) == [105, 165, 195, 260, 310, 105]   # Kılıç: dokunulmadı
    assert ut.ucret_hucresi(ham, 0, 2) == [1235, 1975, 2330, 3070, 3885, 885]
    assert any("eklenemedi" in u and "Kılıç" in u for u in ham["uyarilar"])


def test_kural_surumu_degisince_tablo_yenilenir(cfg):
    """SURUM artınca belgeler 24 saat beklenmeden bir sonraki turda yeniden okunur."""
    simdi = T0
    state = {ut.STATE_KEY: {"son_deneme": to_iso(simdi - timedelta(hours=2)), "imza": None,
                            "belgeler": {"12": {"surum": ut.SURUM - 1, "otoyollar": ["gebze-orhangazi-izmir-gebze-bursa"]}}}}
    state[ut.STATE_KEY]["imza"] = ut._imza(state, cfg)
    existing = {"otoyollar": [{"id": "x"}]}
    assert ut.needs_refresh(cfg, state, existing, simdi)
    state[ut.STATE_KEY]["belgeler"]["12"]["surum"] = ut.SURUM
    assert not ut.needs_refresh(cfg, state, existing, simdi)


def test_kopru_girisi_baska_tabloya_dokunmaz():
    _, bi = _gebze_izmir()
    [t] = [t for t in ut.parse_matrix_pdf((FIX / "ucret-12-Gebze-Orhangazi-Izmir-2026.pdf").read_bytes(), ref=T0)
           if t["istasyonlar"][0] == "Bursa Batı"]
    assert bi["ucret"] == t["ucret"] and bi["ucret_geri"] == t["ucret_geri"]


def test_yarim_kavsak_ceza_hucreleri_cikarilir():
    """Gişe kaydındaki yön kısıtları U dönüşü / en uzak mesafe ceza hücrelerini boşaltır, gerçek ücretleri bırakır."""
    gb, bi = _gebze_izmir()
    for o in (gb, bi):
        ut.yapilamaz_uygula(o, ut.yasak_ciftler(o, _kurallar(o)))
    # Osmangazi: İzmir Yönü'nden girip İstanbul Yönü'nden çıkış (köprüde U dönüşü)
    assert ut.ucret_hucresi(gb, 0, 1) is None
    assert [(e["giris"], e["cikis"]) for e in gb["yapilamaz_hareketler"]] == [
        ("Osmangazi Köprüsü (İzmir Yönü)", "Osmangazi Köprüsü (İstanbul Yönü)")]
    assert ut.ucret_hucresi(gb, 0, 7) is not None and ut.ucret_hucresi(gb, 7, 1) is not None
    # Karacabey - MKP 1 yalnız Bursa tarafıyla, 2 yalnız İzmir tarafıyla
    ad = [s["ad"] for s in bi["istasyonlar"]]
    mkp1, mkp2 = ad.index("Karacabey - Mustafakemalpaşa - 1"), ad.index("Karacabey - Mustafakemalpaşa - 2")
    for t in range(len(ad)):
        for g, c in ((mkp1, t), (t, mkp1)):
            if t != mkp1:
                assert (ut.ucret_hucresi(bi, g, c) is not None) == (t < mkp1), (ad[g], ad[c])
        for g, c in ((mkp2, t), (t, mkp2)):
            if t != mkp2:
                assert (ut.ucret_hucresi(bi, g, c) is not None) == (t > mkp2), (ad[g], ad[c])
    assert ut.ucret_hucresi(bi, 0, mkp1) == ut.ucret_hucresi(bi, mkp1, 0) is not None
    assert ut.ucret_hucresi(bi, 0, len(ad) - 1) is not None          # Bursa Batı → İzmir dokunulmaz
    # Çıkarılan her ücret bir ucun köşegeni (KGM'nin "en uzak mesafe" cezası); gerçek ücret silinmedi
    for e in bi["yapilamaz_hareketler"]:
        g, c = ad.index(e["giris"]), ad.index(e["cikis"])
        assert e["ucret"] in (bi["azami"][g], bi["azami"][c]), e
    assert len(bi["yapilamaz_hareketler"]) == 26


def test_yon_kisitlari_tekrar_uygulanabilir_ve_geri_alinir():
    _, bi = _gebze_izmir()
    ilk = {k: json.loads(json.dumps(bi[k])) for k in ("ucret", "ucret_geri")}
    kurallar = _kurallar(bi)
    ut.yapilamaz_uygula(bi, ut.yasak_ciftler(bi, kurallar))
    bir = json.dumps(bi, sort_keys=True)
    ut.yapilamaz_uygula(bi, ut.yasak_ciftler(bi, kurallar))
    assert json.dumps(bi, sort_keys=True) == bir
    ut.yapilamaz_uygula(bi, set())                       # kural kaldırıldı: ücretler geri gelir
    assert {k: bi[k] for k in ("ucret", "ucret_geri")} == ilk and bi["yapilamaz_hareketler"] == []


def test_yasak_ciftler_onceki_sonraki():
    o = {"istasyonlar": [{"ad": a} for a in ("A", "B", "C", "D")]}
    assert ut.yasak_ciftler(o, {"b": "onceki"}) == {("B", "C"), ("C", "B"), ("B", "D"), ("D", "B")}
    assert ut.yasak_ciftler(o, {"c": "sonraki"}) == {("C", "A"), ("A", "C"), ("C", "B"), ("B", "C")}
    assert ut.yasak_ciftler(o, {"c": "her"}) == set()


def test_yonsuz_tabloda_yon_kisiti_tek_hucre():
    """Üçgen (yönsüz) tabloda iki yön aynı hücredir; kısıt onu bir kez çıkarır."""
    [t] = ut.parse_matrix_pdf((FIX / "ucret-7-Izmir-Aydin-2026.pdf").read_bytes(), ref=T0)
    [o] = ut.otoyol_kayitlari([t], IZMIR, "7-Izmir-Aydin")
    ut.yapilamaz_uygula(o, ut.yasak_ciftler(o, {"torbali": "onceki"}))
    assert len(o["yapilamaz_hareketler"]) == 3                       # Torbalı ↔ Belevi, Germencik, Aydın Batı
    assert ut.ucret_hucresi(o, 2, 3) is None and ut.ucret_hucresi(o, 3, 2) is None
    assert ut.ucret_hucresi(o, 0, 2) is not None


def test_turkce_baslik_harfi():
    assert ut.baslik_harfi("ADAPAZARI") == "Adapazarı"
    assert ut.baslik_harfi("Ş.PINAR") == "Ş.Pınar"
    assert ut.baslik_harfi("İ.PINAR") == "İ.Pınar"
    assert ut.baslik_harfi("DÜZCE (GÖLYAKA)") == "Düzce (Gölyaka)"
    assert ut.baslik_harfi("İSKENDERUN OSB") == "İskenderun OSB"
    assert ut.baslik_harfi("YUMURTALIK SERBEST B.") == "Yumurtalık Serbest B."
    assert ut.baslik_harfi("MALKARA G-1") == "Malkara G-1"
    assert ut.baslik_harfi("KMO AKYAZI") == "KMO Akyazı"
    assert ut.baslik_harfi("ISPARTAKULE") == "Ispartakule"
    assert ut.baslik_harfi("Ankara Alın") == "Ankara Alın"   # küçük harf içeren ada dokunulmaz


# ------------------------------------------------------------------ gişe kaydı

# Testlerin gişe kaydı (config/giseler.yaml biçiminde). KMO'nun "Fatih" gişesi bilerek yazılmadı.
KAYIT = """
serbest_gecis:
  kmo-kinali-odayeri:
    - ad: Terminal
      satirlar: [21 (Terminal A), 21 (Terminal B), 22 (Terminal 2 Yanyol A), 22 (Terminal 2 Yanyol B),
                 23 (Terminal 1 Yanyol A), 23 (Terminal 1 Yanyol B)]
      konum: [41.24, 28.76]
      il: İstanbul
    - {ad: 24 (Kargo), satirlar: [24 (Kargo A), 24 (Kargo B)], konum: [41.24, 28.82], il: İstanbul}
    - ad: Hasdal bağlantısı
      satirlar: [71 A1 (Habipler A), 71 A2 (Habipler Yanyol A ), 71 B2 (Habipler Yanyol B), 72 A (Cebeci),
                 72 B (Cebeci), 73 A (Hasdal A), 73 B (Hasdal B)]
      konum: null
      il: İstanbul
izmir-aydin:
  - {ad: Işıkkent, konum: [38.33, 27.21], il: İzmir}
  - {ad: Tahtalıçay (Havalimanı), konum: [38.27, 27.22], il: İzmir}
  - {ad: Torbalı, konum: [38.18, 27.32], il: İzmir}
  - {ad: Belevi, konum: [38.03, 27.45], il: İzmir}
  - {ad: Germencik, konum: [37.88, 27.58], il: Aydın}
  - {ad: Aydın Batı, konum: null, il: Aydın}
kmo-kinali-odayeri:
  - {ad: Kınalı, konum: [41.13, 28.21], il: İstanbul}
  - {ad: Silivri, konum: [41.13, 28.29], il: İstanbul}
  - {ad: Çatalca, konum: [41.16, 28.47], il: İstanbul}
  - {ad: Nakkaş, konum: [41.16, 28.56], il: İstanbul}
  - {ad: Yassıören, konum: [41.22, 28.60], il: İstanbul}
  - {ad: Tayakadın, konum: [41.25, 28.68], il: İstanbul}
"""


def test_konumlar_gise_kaydindan_yazilir(tmp_path):
    [t] = ut.parse_matrix_pdf((FIX / "ucret-7-Izmir-Aydin-2026.pdf").read_bytes(), ref=T0)
    [o] = ut.otoyol_kayitlari([t], IZMIR, "7- KGM İzmir - Aydın Otoyolu Geçiş Ücretleri")
    assert (o["id"], o["yol"]) == ("izmir-aydin", "O-31")
    assert o["istasyonlar"][0] == {"ad": "Işıkkent", "lat": None, "lon": None, "il": None, "bolge": None}
    path = tmp_path / "giseler.yaml"
    path.write_text(KAYIT, encoding="utf-8")
    assert ut.konumlari_uygula([o], ut.gise_kaydi_oku(path)) == []
    konum = {s["ad"]: (s["lat"], s["lon"], s["il"], s["bolge"]) for s in o["istasyonlar"]}
    assert konum["Işıkkent"] == (38.33, 27.21, "İzmir", "ege")
    assert konum["Germencik"] == (37.88, 27.58, "Aydın", "ege")
    assert konum["Aydın Batı"] == (None, None, "Aydın", "ege")


# ------------------------------------------------------------------ yenileme

def kgm_page() -> str:
    return f"""<html><body>
<a href="{FSM}">1- 15 Temmuz Şehitler ve Fatih Sultan Mehmet Köprüleri Geçiş Ücretleri Tarifesi</a>
<a href="{IZMIR}">7- KGM İzmir - Aydın Otoyolu (Işıkkent - Aydın Batı Kesimi ) Geçiş Ücretleri</a>
<a href="{KMO}">14- Kuzey Marmara Avrupa (Kınalı - Odayeri) Otoyolu Geçiş Ücretleri</a>
<a href="https://www.kgm.gov.tr/strateji.pdf">2024-2028 Stratejik Plan</a>
</body></html>"""


def _setup(cfg, web):
    web.html(KGM_LIST, kgm_page())
    web.pdf(FSM, FIX / "1-15Temmuz-FSM-2026.pdf")
    web.pdf(IZMIR, FIX / "ucret-7-Izmir-Aydin-2026.pdf")
    web.pdf(KMO, FIX / "ucret-14-KMOAvrupaKinali-Odayeri-2026.pdf")
    cfg.gise_kaydi = cfg.data_dir.parent / "giseler.yaml"
    cfg.gise_kaydi.write_text(KAYIT, encoding="utf-8")
    return Store(cfg.data_dir), {}


def test_yenileme_dosyayi_yazar(cfg, web):
    store, state = _setup(cfg, web)
    note = ut.refresh(cfg, store, state, T0, transport=web.transport)
    assert note == ("Ücret tablosu: 2 otoyol, 13 istasyon güncellendi; "
                    "gişe kaydında olmayan 1 gişe: Fatih (kmo-kinali-odayeri)")
    data = store.read("ucret-tablosu.json", None)
    assert data["schema"] == 1 and data["olusturma"] == to_iso(T0) and data["kaynak"] == "KGM geçiş ücreti tarifeleri"
    assert list(data["siniflar"]) == ["1", "2", "3", "4", "5", "6"] and "Motosiklet" in data["siniflar"]["6"]
    izmir, kmo = data["otoyollar"]
    assert izmir["id"] == "izmir-aydin" and izmir["belge"] == IZMIR
    assert izmir["belge_adi"].startswith("7- KGM İzmir - Aydın Otoyolu")
    assert izmir["istasyonlar"][0] == {"ad": "Işıkkent", "lat": 38.33, "lon": 27.21, "il": "İzmir", "bolge": "ege"}
    assert kmo["istasyonlar"][-1] == {"ad": "Fatih", "lat": None, "lon": None, "il": None, "bolge": None}
    assert set(izmir) >= {"id", "ad", "yol", "belge", "belge_adi", "istasyonlar", "ucret", "km", "azami"}
    assert kmo["id"] == "kmo-kinali-odayeri" and kmo["yonlu"] and kmo["ucret_geri"]
    st = state["_ucret_tablosu"]
    assert st["hata"] is None and st["hatalar"] == [] and st["konum"]["izmir-aydin"] == "5/6"
    assert st["kayitsiz"] == [{"otoyol": "kmo-kinali-odayeri", "ad": "Fatih",
                               "otoyol_adi": "Kuzey Marmara Otoyolu (Kınalı – Odayeri)"}]
    fsm = next(d for d in st["belgeler"].values() if d["url"] == FSM)
    assert fsm["matris"] is False and fsm["otoyollar"] == [] and fsm["hata"] is None
    assert all("strateji" not in u for u in web.requests)

    # Günde bir: hemen ardından yeniden indirilmez
    n = len(web.requests)
    assert ut.refresh(cfg, store, state, T0 + timedelta(hours=3), transport=web.transport) is None
    assert len(web.requests) == n
    # Bir gün sonra yeniden bakılır; içerik aynıysa dosya yeniden yazılmaz
    assert ut.refresh(cfg, store, state, T0 + timedelta(hours=25), transport=web.transport) is None
    assert len(web.requests) > n
    assert store.read("ucret-tablosu.json", None)["olusturma"] == to_iso(T0)


def test_gise_kaydi_degisince_pdf_indirilmeden_yansir(cfg, web):
    store, state = _setup(cfg, web)
    ut.refresh(cfg, store, state, T0, transport=web.transport)
    n = len(web.requests)
    cfg.gise_kaydi.write_text(KAYIT + "  - {ad: Fatih, konum: [41.24, 28.71], il: İstanbul}\n", encoding="utf-8")
    note = ut.refresh(cfg, store, state, T0 + timedelta(hours=1), transport=web.transport)
    assert note == "Ücret tablosu: gişe konumları güncellendi (config/giseler.yaml)"
    assert len(web.requests) == n                         # PDF'ler yeniden indirilmedi
    kmo = store.read("ucret-tablosu.json", None)["otoyollar"][1]
    assert kmo["istasyonlar"][-1] == {"ad": "Fatih", "lat": 41.24, "lon": 28.71, "il": "İstanbul", "bolge": "marmara"}
    assert state["_ucret_tablosu"]["kayitsiz"] == [] and state["_ucret_tablosu"]["konum"]["kmo-kinali-odayeri"] == "7/7"
    # Değişiklik yoksa hiçbir şey yazılmaz
    assert ut.refresh(cfg, store, state, T0 + timedelta(hours=2), transport=web.transport) is None

    # Bozuk kayıt: konumlar olduğu gibi kalır, not bir kez düşülür
    before = store.read("ucret-tablosu.json", None)
    cfg.gise_kaydi.write_text("izmir-aydin: [\n", encoding="utf-8")
    note = ut.refresh(cfg, store, state, T0 + timedelta(hours=3), transport=web.transport)
    assert note.startswith("Gişe kaydı okunamadı")
    assert ut.refresh(cfg, store, state, T0 + timedelta(hours=4), transport=web.transport) is None
    assert store.read("ucret-tablosu.json", None) == before
    # Bozuk kayıtla tam yenileme: ücretler okunur, önceki konumlar korunur
    ut.refresh(cfg, store, state, T0 + timedelta(days=2), force=True, transport=web.transport)
    assert store.read("ucret-tablosu.json", None)["otoyollar"] == before["otoyollar"]


def test_kayitsiz_gise_teknik_gruba_bir_kez_bildirilir(cfg, web, telegram):
    _setup(cfg, web)
    run_once(cfg, now=T0, notify_client=telegram.client, transport=web.transport)   # ilk tur: yalnız kurulum
    telegram.take()
    run_once(cfg, now=T0 + timedelta(minutes=30), notify_client=telegram.client, transport=web.transport)
    msgs = [m for m in telegram.sent if "GİŞE KAYDI EKSİK" in m["text"]]
    assert len(msgs) == 1 and msgs[0]["chat_id"] == "-200"
    assert "Fatih · Kuzey Marmara Otoyolu (Kınalı – Odayeri)" in msgs[0]["text"]
    telegram.take()
    run_once(cfg, now=T0 + timedelta(hours=1), notify_client=telegram.client, transport=web.transport)
    assert not any("GİŞE KAYDI EKSİK" in t for t in telegram.texts())


def test_yenileme_serbest_gecis_konumlarini_ve_baglantilari_yazar(cfg, web):
    store, state = _setup(cfg, web)
    cfg.gise_kaydi.write_text(KAYIT + """  - {ad: Fatih, konum: [41.24345, 28.71436], il: İstanbul}
baglantilar:
  - a: {otoyol: kmo-kinali-odayeri, ad: Kınalı}
    b: {otoyol: izmir-aydin, ad: Işıkkent}
    yol_km: 1000
    not: deneme (gerçek bağlantı değil)
    ara_serbest: {ab: [{otoyol: kmo-kinali-odayeri, ad: 24 (Kargo A), yon: Kuzey - Güney}]}
""", encoding="utf-8")
    ut.refresh(cfg, store, state, T0, transport=web.transport)
    data = store.read("ucret-tablosu.json", None)
    kmo = data["otoyollar"][1]
    kargo = next(r for r in kmo["serbest_gecis"] if r["ad"] == "24 (Kargo A)")
    assert (kargo["lat"], kargo["lon"], kargo["il"], kargo["bolge"]) == (41.24, 28.82, "İstanbul", "marmara")
    hasdal = next(r for r in kmo["serbest_gecis"] if r["ad"] == "73 A (Hasdal A)")
    assert (hasdal["lat"], hasdal["il"]) == (None, "İstanbul")         # kayıtlı ama konumu bilinmiyor
    assert data["baglantilar"] == [{
        "a": {"otoyol": "kmo-kinali-odayeri", "i": 0, "ad": "Kınalı"},
        "b": {"otoyol": "izmir-aydin", "i": 0, "ad": "Işıkkent"},
        "tek_yon": False, "yol_km": 1000.0, "uzaklik_km": data["baglantilar"][0]["uzaklik_km"],
        "ara_serbest": {"ab": [{"otoyol": "kmo-kinali-odayeri", "j": 3, "ad": "24 (Kargo A)", "yon": "Kuzey - Güney"}],
                        "ba": []},
        "ucretlendirme": "ayri", "not": "deneme (gerçek bağlantı değil)",
    }]
    assert data["otoyollar"][0]["dahil_gecisler"] == [] and state["_ucret_tablosu"]["baglanti_eksik"] == []

    # Bağlantının ucu tablodan kalkarsa yayımlanmaz, not düşülür (PDF indirilmeden)
    cfg.gise_kaydi.write_text(cfg.gise_kaydi.read_text(encoding="utf-8").replace("ad: Işıkkent}", "ad: Yok}"),
                              encoding="utf-8")
    note = ut.refresh(cfg, store, state, T0 + timedelta(hours=1), transport=web.transport)
    assert "tabloda bulunamayan 1 bağlantı: Kınalı ↔ Yok" in note
    assert store.read("ucret-tablosu.json", None)["baglantilar"] == []


def test_kayitsiz_serbest_gecis_teknik_gruba_bir_kez_bildirilir(cfg, web, telegram):
    _setup(cfg, web)
    # Serbest geçiş bölümü olmayan kayıt: KMO'nun serbest geçiş satırları "kayıt eksik" sayılır
    cfg.gise_kaydi.write_text("izmir-aydin:" + KAYIT.split("izmir-aydin:", 1)[1], encoding="utf-8")
    run_once(cfg, now=T0, notify_client=telegram.client, transport=web.transport)
    telegram.take()
    run_once(cfg, now=T0 + timedelta(minutes=30), notify_client=telegram.client, transport=web.transport)
    [msg] = [m for m in telegram.sent if "GİŞE KAYDI EKSİK" in m["text"]]
    assert msg["chat_id"] == "-200"
    assert "21 (Terminal A) (serbest geçiş) · Kuzey Marmara Otoyolu (Kınalı – Odayeri)" in msg["text"]
    assert "Fatih · Kuzey Marmara" in msg["text"] and "serbest_gecis" in msg["text"]
    telegram.take()
    run_once(cfg, now=T0 + timedelta(hours=1), notify_client=telegram.client, transport=web.transport)
    assert not any("GİŞE KAYDI EKSİK" in t for t in telegram.texts())


def test_okunamayan_pdf_onceki_veriyi_korur(cfg, web):
    store, state = _setup(cfg, web)
    ut.refresh(cfg, store, state, T0, transport=web.transport)
    before = store.read("ucret-tablosu.json", None)

    web.routes[IZMIR] = (200, b"%PDF-1.4 bozuk dosya", "application/pdf")
    t1 = T0 + timedelta(days=1, hours=1)
    note = ut.refresh(cfg, store, state, t1, transport=web.transport)
    assert note == "Ücret tablosu: 1 belge okunamadı, önceki veri korundu"
    after = store.read("ucret-tablosu.json", None)
    assert after == before
    st = state["_ucret_tablosu"]
    assert len(st["hatalar"]) == 1 and st["hatalar"][0].startswith("7- KGM İzmir")
    key = next(k for k, d in st["belgeler"].items() if d["url"] == IZMIR)
    assert st["belgeler"][key]["hata"] and st["belgeler"][key]["otoyollar"] == ["izmir-aydin"]

    # Sayfanın kendisi okunamazsa da dosya olduğu gibi kalır
    web.error(KGM_LIST, 503)
    note = ut.refresh(cfg, store, state, t1 + timedelta(days=1), transport=web.transport)
    assert note.startswith("Ücret tablosu alınamadı") and "503" in note
    assert store.read("ucret-tablosu.json", None) == before

    # Düzelince yeniden okunur ve hata temizlenir
    web.html(KGM_LIST, kgm_page())
    web.pdf(IZMIR, FIX / "ucret-7-Izmir-Aydin-2026.pdf")
    ut.refresh(cfg, store, state, t1 + timedelta(days=2), transport=web.transport)
    assert state["_ucret_tablosu"]["hatalar"] == [] and state["_ucret_tablosu"]["belgeler"][key]["hata"] is None
    assert store.read("ucret-tablosu.json", None)["otoyollar"] == before["otoyollar"]


def test_okunamayan_belge_degismese_de_yeniden_denenir(cfg, web, monkeypatch):
    """Hatalı okunan belgenin etag'i sorulmaz; yoksa 304 yanıtı eski ücretleri kalıcı kılardı."""
    store, state = _setup(cfg, web)
    etag, sorulan = '"v1"', []

    def yanit(request):
        r = web.handler(request)
        if str(request.url) != IZMIR:
            return r
        sorulan.append(request.headers.get("if-none-match"))
        if sorulan[-1] == etag:
            return httpx.Response(304)
        # Sürüm değişince dosyanın özeti de değişsin (PDF sonuna yorum satırı)
        return httpx.Response(200, content=r.content + f"\n%{etag}\n".encode(), headers={"content-type": "application/pdf", "etag": etag})

    tr = httpx.MockTransport(yanit)
    ut.refresh(cfg, store, state, T0, transport=tr)
    etag = '"v2"'
    asil = ut.parse_matrix_pdf
    monkeypatch.setattr(ut, "parse_matrix_pdf", lambda *a, **k: (_ for _ in ()).throw(ut.UcretTablosuHatasi("okunamadı")))
    ut.refresh(cfg, store, state, T0 + timedelta(days=2), transport=tr)
    assert state[ut.STATE_KEY]["hatalar"]

    monkeypatch.setattr(ut, "parse_matrix_pdf", asil)
    ut.refresh(cfg, store, state, T0 + timedelta(days=4), transport=tr)
    assert sorulan == [None, '"v1"', None] and state[ut.STATE_KEY]["hatalar"] == []
    ut.refresh(cfg, store, state, T0 + timedelta(days=6), transport=tr)
    assert sorulan[-1] == '"v2"'          # hata yokken etag yine sorulur


def test_eksik_okuma_saatte_bir_yalniz_eksik_belgeyle_denenir(cfg, web):
    """İndirilemeyen tarife ertesi günü beklemez; okunabilen belgeler her denemede yeniden indirilmez."""
    store, state = _setup(cfg, web)
    ut.refresh(cfg, store, state, T0, transport=web.transport)
    st = state[ut.STATE_KEY]
    t1 = T0 + timedelta(hours=25)

    def dene(saat):
        web.requests.clear()
        ut.refresh(cfg, store, state, t1 + timedelta(hours=saat), transport=web.transport)
        return {u for u in web.requests if u.lower().endswith((".pdf", ".aspx"))}

    web.error(IZMIR, 503)
    assert dene(0) == {KGM_LIST, FSM, IZMIR, KMO} and len(st["hatalar"]) == 1
    assert dene(0.5) == set()                                 # belge kontrol sıklığından önce denenmez
    assert dene(1) == {KGM_LIST, IZMIR} and len(st["hatalar"]) == 1
    # Sayfa da okunamazsa hangi belgenin değiştiği bilinmez: düzelince hepsine bakılır
    web.error(KGM_LIST, 503)
    assert dene(2) == {KGM_LIST} and st["hata"]
    web.html(KGM_LIST, kgm_page())
    assert dene(3) == {KGM_LIST, FSM, IZMIR, KMO} and st["hata"] is None
    # Radar başka bir belgenin değiştiğini gördüyse de hepsine bakılır
    kaynak = next(s.id for s in cfg.sources if s.type == "tarife_listesi")
    state[kaynak] = {"docs": {"x": {"sha256": "yeni"}}}
    assert dene(4) == {KGM_LIST, FSM, IZMIR, KMO}
    # Belge düzelince hata kalkar, sıradaki kontrol yine bir gün sonradır
    web.pdf(IZMIR, FIX / "ucret-7-Izmir-Aydin-2026.pdf")
    assert dene(5) == {KGM_LIST, IZMIR} and st["hatalar"] == []
    belge = next(d for d in st["belgeler"].values() if d["url"] == IZMIR)
    assert belge["hata"] is None and not {"hata_ilk", "hata_turu", "hata_zamani"} & set(belge)
    assert dene(7) == set() and dene(29.5) == {KGM_LIST, FSM, IZMIR, KMO}


def test_tablosu_taninmayan_belge_otoyolu_sessizce_dusurmez(cfg, web):
    """Belge açıldı ama içinde ücret tablosu tanınmadı (biçim değişti): hata sayılır, eski ücretler durur."""
    store, state = _setup(cfg, web)
    ut.refresh(cfg, store, state, T0, transport=web.transport)
    before = store.read("ucret-tablosu.json", None)
    web.pdf(IZMIR, FIX / "1-15Temmuz-FSM-2026.pdf")           # PDF sağlam, gişe-gişe tablosu yok
    note = ut.refresh(cfg, store, state, T0 + timedelta(days=2), transport=web.transport)
    assert note == "Ücret tablosu: 1 belge okunamadı, önceki veri korundu"
    assert "1 yerine 0 ücret tablosu" in state[ut.STATE_KEY]["hatalar"][0]
    assert store.read("ucret-tablosu.json", None) == before


def _teknik(telegram, baslik):
    msgs = [m for m in telegram.sent if baslik in m["text"]]
    telegram.take()
    assert all(m["chat_id"] == "-200" for m in msgs)
    return [m["text"] for m in msgs]


def test_okunamayan_tarife_teknik_gruba_bir_kez_bildirilir(cfg, web, telegram):
    _setup(cfg, web)

    def tur(saat):
        run_once(cfg, now=T0 + timedelta(hours=saat), notify_client=telegram.client, transport=web.transport)
        return _teknik(telegram, "TARİFE OKUNAMADI")

    assert tur(0) == [] and tur(1) == []
    # Belge açıldı ama okunamadı: yeniden denemek sonucu değiştirmez, hemen bildirilir
    web.routes[IZMIR] = (200, b"%PDF-1.4 bozuk dosya", "application/pdf")
    [msg] = tur(26)
    assert "7- KGM İzmir - Aydın Otoyolu" in msg and "içindeki ücret tablosu okunamadı" in msg
    assert "önceki ücretleri duruyor" in msg and IZMIR in msg
    assert tur(27) == [] and tur(60) == []
    # Düzeldikten sonra yeni bir hata yeni olaydır; indirilemeyen belge 2 saat sonra bildirilir (hata_saat)
    web.pdf(IZMIR, FIX / "ucret-7-Izmir-Aydin-2026.pdf")
    assert tur(62) == []
    web.error(IZMIR, 503)
    assert tur(87) == [] and tur(88) == []
    [msg] = tur(90)
    assert "3 saattir indirilemiyor" in msg
    assert tur(113) == []
    # Gişe tablosu olmayan belge (köprü) hesaplayıcıyı etkilemez; onu asıl radar izler
    web.pdf(IZMIR, FIX / "ucret-7-Izmir-Aydin-2026.pdf")
    web.error(FSM, 503)
    assert tur(140) == [] and tur(170) == []


def test_siteden_kalkan_otoyol_teknik_gruba_bir_kez_bildirilir(cfg, web, telegram):
    _setup(cfg, web)

    def tur(saat):
        rapor = run_once(cfg, now=T0 + timedelta(hours=saat), notify_client=telegram.client, transport=web.transport)
        return rapor, _teknik(telegram, "OTOYOL SİTEDEN KALKTI")

    tur(0), tur(1)
    web.html(KGM_LIST, "\n".join(l for l in kgm_page().splitlines() if IZMIR not in l))
    rapor, [msg] = tur(26)
    assert "İzmir – Aydın Otoyolu" in msg
    assert any("siteden kalkan otoyol: İzmir – Aydın Otoyolu" in n for n in rapor.notes)
    tablo = json.loads((cfg.data_dir / "ucret-tablosu.json").read_text(encoding="utf-8"))
    assert [o["id"] for o in tablo["otoyollar"]] == ["kmo-kinali-odayeri"]
    assert tur(27)[1] == [] and tur(52)[1] == []
    # Geri gelirse kendiliğinden döner ve uyarı kaydı silinir
    web.html(KGM_LIST, kgm_page())
    assert tur(78)[1] == []
    state = json.loads((cfg.data_dir / "state.json").read_text(encoding="utf-8"))
    assert "kalkan" not in state[ut.STATE_KEY] and state[ut.STATE_KEY]["otoyol"] == 2


def test_radar_turu_ucret_tablosunu_yazar_ve_hata_turu_bozmaz(cfg, web, monkeypatch):
    _setup(cfg, web)
    report = run_once(cfg, now=T0, send=False, transport=web.transport)
    assert "ucret-tablosu.json" in report.written
    assert json.loads((cfg.data_dir / "ucret-tablosu.json").read_text(encoding="utf-8"))["otoyollar"]

    web.routes[IZMIR] = (200, b"%PDF-1.4 bozuk dosya", "application/pdf")
    report = run_once(cfg, now=T0 + timedelta(days=2), send=False, transport=web.transport)
    assert "Ücret tablosu: 1 belge okunamadı, önceki veri korundu" in report.notes

    def patlat(*a, **k):
        raise RuntimeError("beklenmeyen hata")

    assert json.loads((cfg.data_dir / "ucret-tablosu.json").read_text(encoding="utf-8"))["otoyollar"]

    monkeypatch.setattr(ut, "refresh", patlat)
    report = run_once(cfg, now=T0 + timedelta(days=4), send=False, transport=web.transport)
    assert any(n.startswith("Ücret tablosu alınamadı") for n in report.notes)


def test_ucret_tablosu_komutu(cfg, web, monkeypatch, capsys):
    from radar import cli

    store, _ = _setup(cfg, web)
    real = ut.refresh
    monkeypatch.setattr(ut, "refresh", lambda c, s, st, now, force=False: real(c, s, st, now, force=force,
                                                                                transport=web.transport))
    assert cli.cmd_ucret_tablosu(None, cfg) == 0
    out = capsys.readouterr().out
    assert "2 otoyol tablosu" in out and "İzmir – Aydın Otoyolu" in out and "konum 5/6" in out
    assert "olmayan 1 gişe" in out and "- Fatih  [kmo-kinali-odayeri]" in out
    assert not (cfg.data_dir / "state.json").exists()   # radar hiç çalışmadıysa ilk tur bozulmaz


def test_panel_sunucusu_dosyayi_sunar():
    from radar.panel import _allowed_path

    assert _allowed_path("/data/ucret-tablosu.json") == "/data/ucret-tablosu.json"
    assert _allowed_path("/data/harita.json") is None      # OSM gişe verisi artık yok
