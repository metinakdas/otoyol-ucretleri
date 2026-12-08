"""Yol geometrisi üreteci: polyline, sadeleştirme, diken temizliği, gişe izdüşümü ve sahte OSRM ile uçtan uca.

Ağ kullanılmaz; OSRM yanıtları httpx.MockTransport ile taklit edilir."""

from __future__ import annotations

import json
import math

import httpx
import pytest

from radar import yol_geometri as yg


def dogu(lat: float, lon: float, m: float) -> tuple[float, float]:
    """(lat, lon)'dan m metre doğudaki nokta."""
    return lat, lon + m / (yg._M_DERECE * math.cos(math.radians(lat)))


def kuzey(lat: float, lon: float, m: float) -> tuple[float, float]:
    return lat + m / yg._M_DERECE, lon


def dogu_hatti(lat: float, lon: float, km: float, adim_m: float = 200) -> list[tuple[float, float]]:
    return [dogu(lat, lon, k * adim_m) for k in range(int(km * 1000 / adim_m) + 1)]


# ---------------------------------------------------------------------------- polyline

def test_polyline_google_ornegi():
    # Google'ın belgelerindeki örnek
    pts = [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)]
    assert yg.polyline_kodla(pts) == "_p~iF~ps|U_ulLnnqC_mqNvxq`@"
    assert yg.polyline_coz("_p~iF~ps|U_ulLnnqC_mqNvxq`@") == pts


def test_polyline_gidis_donus():
    pts = [(40.99246, 29.17128), (40.9742, 29.214), (40.9742, 29.214), (36.46336, 34.11962), (-0.00001, -179.99999)]
    geri = yg.polyline_coz(yg.polyline_kodla(pts))
    assert len(geri) == len(pts)
    for a, b in zip(pts, geri):
        assert abs(a[0] - b[0]) < 1e-9 and abs(a[1] - b[1]) < 1e-9


def test_polyline_yuvarlama_js_ile_ayni():
    # Python round(2.5) == 2; Google/JS Math.round yukarı yuvarlar (-2.5 → -2)
    assert (yg._yuvarla(2.5), yg._yuvarla(3.5), yg._yuvarla(-2.5), yg._yuvarla(-2.6)) == (3, 4, -2, -3)


# ---------------------------------------------------------------------------- sadeleştirme

def test_sadelestir_duz_cizgi_iki_uc_kalir():
    hat = dogu_hatti(40.0, 30.0, 10)
    s = yg.sadelestir(hat, 25)
    assert s == [hat[0], hat[-1]]


def test_sadelestir_kosesi_korur_kucuk_sapmayi_atar():
    a = (40.0, 30.0)
    b = dogu(*a, 5000)
    c = kuzey(*b, 5000)
    sapma = kuzey(*dogu(*a, 2500), 10)        # 10 m'lik titreme: gider
    s = yg.sadelestir([a, sapma, b, c], 25)
    assert s == [a, b, c]


# ---------------------------------------------------------------------------- diken temizliği

def _diken_ekle(hat, k, uzunluk_m, kayma_m=30):
    """hat[k]'dan kuzeye uzunluk_m gidip (kayma_m yandan) geri dönen bir diken ekler."""
    p = hat[k]
    git = [kuzey(*p, d) for d in range(100, int(uzunluk_m) + 1, 100)]
    don = [dogu(*kuzey(*p, d), kayma_m) for d in range(int(uzunluk_m), 0, -100)]
    return hat[:k + 1] + git + don + hat[k + 1:]


def test_ortadaki_diken_temizlenir():
    hat = dogu_hatti(40.0, 30.0, 20)
    dikenli = _diken_ekle(hat, 50, 1500)
    temiz, notlar = yg.dikenleri_temizle(dikenli)
    assert notlar and "diken çıkarıldı" in notlar[0]
    assert abs(yg.uzunluk(temiz) - 20000) < 150
    assert max(yg.en_yakin(hat, p)[0] for p in temiz) < 50


def test_uzun_dal_da_temizlenir_ama_viraj_kalmaz():
    hat = dogu_hatti(40.0, 30.0, 40)
    dikenli = _diken_ekle(hat, 100, 15000)
    temiz, _ = yg.dikenleri_temizle(dikenli)
    assert abs(yg.uzunluk(temiz) - 40000) < 200
    # Diken olmayan L biçimli yol olduğu gibi kalır
    a = (40.0, 30.0)
    l_yol = dogu_hatti(*a, 5) + [kuzey(*dogu(*a, 5000), d) for d in range(200, 5001, 200)]
    temiz2, notlar2 = yg.dikenleri_temizle(l_yol)
    assert not notlar2 and len(temiz2) == len(l_yol)


def test_bastaki_diken_kesilir():
    # OSRM ilk noktayı karşı şeride oturtup dönmek için 5 km geri gitmiş: dönüşün bittiği yerden kesilir
    bas = (40.0, 30.0)
    gidis = [dogu(*bas, -d) for d in range(0, 5001, 200)]
    donus = [kuzey(*dogu(*bas, -d), 25) for d in range(5000, -1, -200)]
    ileri = [dogu(*bas, d) for d in range(200, 20001, 200)]
    kesilen, notlar = yg.dikenleri_temizle(gidis + donus + ileri)
    assert "baştaki diken kesildi" in notlar[0]
    assert abs(yg.uzunluk(kesilen) - 20000) < 300
    assert yg.mesafe(kesilen[0], bas) < 100


# ---------------------------------------------------------------------------- izdüşüm ve istasyon_n

def test_istasyon_n_izdusumu_kose_olarak_ekler():
    a = (40.0, 30.0)
    hat = [a, dogu(*a, 10000), dogu(*a, 20000)]
    gise_kolda = kuzey(*dogu(*a, 4000), 800)          # kavşak kolunda, hattın 800 m dışında
    gise_koseye = dogu(*a, 10000)                     # tam köşede
    gise_uzak = kuzey(*dogu(*a, 15000), 5000)         # 5 km dışarıda: null
    yeni, n, uz = yg.istasyonlari_yerlestir(hat, [a, gise_kolda, None, gise_koseye, gise_uzak, hat[-1]])
    assert n == [0, 1, None, 2, None, 3]
    assert len(yeni) == 4
    assert yg.mesafe(yeni[1], dogu(*a, 4000)) < 1
    assert abs(uz[1] - 800) < 2 and uz[2] is None and uz[4] > 4900


def test_istasyon_n_ayni_parcada_iki_gise_sirali():
    a = (40.0, 30.0)
    hat = [a, dogu(*a, 10000)]
    yeni, n, _ = yg.istasyonlari_yerlestir(hat, [dogu(*a, 7000), dogu(*a, 3000), dogu(*a, 3000)])
    assert n == [2, 1, 1]
    assert len(yeni) == 4


# ---------------------------------------------------------------------------- sahte OSRM ile uçtan uca

class SahteOsrm:
    """Noktaları ana hat boyunca (doğuya giden düz yol) birleştiren sahte OSRM. Ana hattın dışındaki noktaya
    (kavşak kolu) hattaki en yakın yerden kuzeye çıkıp geri dönen bir rota verir: gerçek OSRM'deki diken."""

    def __init__(self, lat0, lon0, km):
        self.hat = dogu_hatti(lat0, lon0, km, 100)
        self.istekler: list[httpx.Request] = []

    def _hatta(self, p):
        d, seg, t, q = yg.en_yakin(self.hat, p)
        return seg, d, q

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.istekler.append(request)
        koord = request.url.path.split("/driving/")[1]
        noktalar = [(float(c.split(",")[1]), float(c.split(",")[0])) for c in koord.split(";")]
        if any(abs(p[0]) > 89 for p in noktalar):
            return httpx.Response(400, json={"code": "NoRoute", "message": "Impossible route"})
        rota = []
        for p, s in zip(noktalar, noktalar[1:]):
            sp, dp, qp = self._hatta(p)
            ss, ds, qs = self._hatta(s)
            rota += [p, qp] if dp > 50 else [qp]   # koldaki noktadan ana hatta çıkış
            adim = 1 if ss >= sp else -1
            rota += self.hat[sp + (adim > 0):ss + (adim > 0):adim] if sp != ss else []
            if ds > 50:
                rota += [qs, s]
            else:
                rota.append(qs)
        coords = [[lon, lat] for lat, lon in rota]
        return httpx.Response(200, json={"code": "Ok", "routes": [{"geometry": {"type": "LineString",
                                                                                  "coordinates": coords}}]})


def _tablo(lat0, lon0):
    st = [
        {"ad": "Batı", "lat": lat0, "lon": lon0},
        {"ad": "Kol", "lat": kuzey(*dogu(lat0, lon0, 10000), 1500)[0], "lon": dogu(lat0, lon0, 10000)[1]},
        {"ad": "Konumsuz", "lat": None, "lon": None},
        {"ad": "Uzak Kol", "lat": kuzey(*dogu(lat0, lon0, 20000), 4000)[0], "lon": dogu(lat0, lon0, 20000)[1]},
        {"ad": "Doğu", "lat": dogu(lat0, lon0, 30000)[0], "lon": dogu(lat0, lon0, 30000)[1]},
    ]
    km = [[None] * i for i in range(len(st))]
    km[-1][0] = 30.0
    return {
        "otoyollar": [
            {"id": "deneme", "ad": "Deneme Otoyolu", "istasyonlar": st, "km": km,
             "serbest_gecis": [{"ad": "SGS", "lat": dogu(lat0, lon0, 35000)[0], "lon": dogu(lat0, lon0, 35000)[1]}]},
            {"id": "komsu", "ad": "Komşu Otoyolu", "km": [[], [None]],
             "istasyonlar": [{"ad": "K1", "lat": dogu(lat0, lon0, 40000)[0], "lon": dogu(lat0, lon0, 40000)[1]},
                             {"ad": "K2", "lat": dogu(lat0, lon0, 45000)[0], "lon": dogu(lat0, lon0, 45000)[1]}]},
        ],
        "baglantilar": [
            {"a": {"otoyol": "deneme", "i": 4, "ad": "Doğu"}, "b": {"otoyol": "komsu", "i": 0, "ad": "K1"},
             "tek_yon": False, "yol_km": 10.0,
             "ara_serbest": {"ab": [{"otoyol": "deneme", "j": 0, "ad": "SGS"}], "ba": []}},
            {"a": {"otoyol": "deneme", "i": 2, "ad": "Konumsuz"}, "b": {"otoyol": "komsu", "i": 1, "ad": "K2"},
             "tek_yon": False, "yol_km": 20.0, "ara_serbest": {"ab": [], "ba": []}},
        ],
    }


def test_uctan_uca_sahte_osrm(tmp_path):
    lat0, lon0 = 40.0, 30.0
    sahte = SahteOsrm(lat0, lon0, 50)
    (tmp_path / "ucret-tablosu.json").write_text(json.dumps(_tablo(lat0, lon0)), encoding="utf-8")
    cikti: list[str] = []
    kod = yg.calistir(tmp_path, adres="http://osrm.test", transport=httpx.MockTransport(sahte.handler),
                      bekleme=0, yazdir=cikti.append)
    veri = json.loads((tmp_path / "yol-geometri.json").read_text(encoding="utf-8"))
    assert veri["schema"] == 1 and veri["kaynak"].startswith("OpenStreetMap")
    h = veri["otoyollar"]["deneme"]
    n = h["istasyon_n"]
    assert len(n) == 5
    assert n[2] is None                        # konumsuz
    assert n[3] is None                        # "Uzak Kol" ana hattın 4 km dışında: çizgiye >3 km
    assert n[0] < n[1] < n[4]                  # yol sırasıyla artan ("Kol" 1,5 km dışarıda: izdüşümü hatta)
    pts = yg.polyline_coz(h["cizgi"])
    # Kollara giren dikenler yok: çizgi ana hattın üstünde ve 30 km
    assert max(yg.en_yakin(sahte.hat, p)[0] for p in pts) < 5
    assert 29.8 <= h["km"] <= 30.2
    # "Uzak Kol" (4 km dışarıda) ara nokta yapılıp yeniden çekildi; kolu temizlendi
    assert len([r for r in sahte.istekler if "/driving/" in r.url.path]) >= 2
    assert all(r.headers["User-Agent"].startswith("TarifeRadari-yol-geometri/") for r in sahte.istekler)
    assert all(r.url.params["overview"] == "full" for r in sahte.istekler)
    # Bağlantı: Doğu → SGS → K1 çizildi; konumsuz gişeli bağlantı atlandı
    assert len(veri["baglantilar"]) == 1
    b = veri["baglantilar"][0]
    assert b["a"] == {"otoyol": "deneme", "ad": "Doğu"} and b["b"] == {"otoyol": "komsu", "ad": "K1"}
    assert 9.8 <= b["km"] <= 10.2
    assert kod == 1                            # atlanan bağlantı olduğu için
    metin = "\n".join(cikti)
    assert "atlandı" in metin and "Dosya boyutu" in metin and "Konumsuz" in metin


def test_yalniz_bir_otoyol_digerlerini_korur(tmp_path):
    lat0, lon0 = 40.0, 30.0
    sahte = SahteOsrm(lat0, lon0, 50)
    (tmp_path / "ucret-tablosu.json").write_text(json.dumps(_tablo(lat0, lon0)), encoding="utf-8")
    onceki = {"schema": 1, "olusturma": "x", "kaynak": "x",
              "otoyollar": {"deneme": {"cizgi": "eski", "istasyon_n": [0], "km": 1.0},
                            "silinmis": {"cizgi": "eski", "istasyon_n": [], "km": 0}},
              "baglantilar": [{"a": {"otoyol": "deneme", "ad": "Doğu"}, "b": {"otoyol": "komsu", "ad": "K1"},
                               "cizgi": "eski", "km": 1.0}]}
    (tmp_path / "yol-geometri.json").write_text(json.dumps(onceki), encoding="utf-8")
    yg.calistir(tmp_path, adres="http://osrm.test", yalniz="komsu", transport=httpx.MockTransport(sahte.handler),
                bekleme=0, yazdir=lambda _m: None)
    veri = json.loads((tmp_path / "yol-geometri.json").read_text(encoding="utf-8"))
    assert veri["otoyollar"]["deneme"]["cizgi"] == "eski"          # dokunulmadı
    assert veri["otoyollar"]["komsu"]["cizgi"] != "eski"
    assert "silinmis" not in veri["otoyollar"]                      # tabloda olmayan otoyol düşer
    assert veri["baglantilar"][0]["cizgi"] != "eski"                # komsu'ya değen bağlantı yenilendi
    with pytest.raises(yg.YolGeometriHatasi):
        with yg.Osrm("http://osrm.test", transport=httpx.MockTransport(sahte.handler), bekleme=0) as o:
            yg.olustur(_tablo(lat0, lon0), o, yalniz="yok")


def test_osrm_hatasi_ve_bekleme():
    beklenen: list[float] = []
    sahte = SahteOsrm(40.0, 30.0, 10)
    with yg.Osrm("http://osrm.test/", transport=httpx.MockTransport(sahte.handler), bekleme=5,
                 uyku=beklenen.append) as o:
        o.rota([(40.0, 30.0), dogu(40.0, 30.0, 5000)])
        o.rota([(40.0, 30.0), dogu(40.0, 30.0, 5000)])
        assert beklenen and beklenen[0] > 4      # ikinci istekten önce beklendi
        with pytest.raises(yg.YolGeometriHatasi, match="NoRoute"):
            o.rota([(90.0, 30.0), (40.0, 30.0)])


def _tek_otoyol(st):
    return {"otoyollar": [{"id": "t", "ad": "T", "istasyonlar": st, "km": [[None] * i for i in range(len(st))]}],
            "baglantilar": []}


def _gise(ad, p):
    return {"ad": ad, "lat": p[0], "lon": p[1]}


def test_ilk_gise_yolun_ucunda_degilse_cizgi_uzatilir():
    # Tablo sırası: B (10. km), A (0. km), C (30. km): A, B'nin ötesinde
    lat0, lon0 = 40.0, 30.0
    sahte = SahteOsrm(lat0, lon0, 40)
    st = [_gise("B", dogu(lat0, lon0, 10000)), _gise("A", (lat0, lon0)), _gise("C", dogu(lat0, lon0, 30000))]
    with yg.Osrm("http://osrm.test", transport=httpx.MockTransport(sahte.handler), bekleme=0) as o:
        h = yg.ana_hat(_tek_otoyol(st)["otoyollar"][0], o)
    assert any("ötesine uzatıldı" in n for n in h.notlar)
    assert abs(yg.uzunluk(h.cizgi) - 30000) < 100
    assert h.istasyon_n[1] == 0 and 0 < h.istasyon_n[0] < h.istasyon_n[2]
    r = yg._hat_dogrulama(_tek_otoyol(st)["otoyollar"][0], h)
    assert not r["monoton"] and "B" in r["bozuk"][0]


def test_ana_hattan_uzak_kol_ara_nokta_yapilmaz():
    # X, M–B arasının 30 km dışında: öbekten geçmek çok dolanır, kol sayılır; rota yeniden çekilmez
    lat0, lon0 = 40.0, 30.0
    sahte = SahteOsrm(lat0, lon0, 40)
    st = [_gise("A", (lat0, lon0)), _gise("M", dogu(lat0, lon0, 10000)),
          _gise("X", kuzey(*dogu(lat0, lon0, 15000), 30000)), _gise("B", dogu(lat0, lon0, 30000))]
    with yg.Osrm("http://osrm.test", transport=httpx.MockTransport(sahte.handler), bekleme=0) as o:
        h = yg.ana_hat(_tek_otoyol(st)["otoyollar"][0], o)
    # Ana hat yalnızca bir kez (A → B) çekildi; X ara nokta yapılmadı (sonraki istekler X'e kol rotaları)
    ana_istekler = [r for r in sahte.istekler if r.url.path.endswith("30.352194,40.000000")]
    assert len(ana_istekler) == 1 and all(r.url.path.count(";") == 1 for r in sahte.istekler)
    assert h.kol == [2] and h.istasyon_n[2] is None
    assert h.istasyon_n[0] < h.istasyon_n[1] < h.istasyon_n[3]
    assert abs(yg.uzunluk(h.cizgi) - 30000) < 100
    # X'e kol: ana hattan 15. km'de ayrılır, 30 km kuzeye gider
    kn, kc = h.kollar[2]
    assert yg.mesafe(h.cizgi[kn], dogu(lat0, lon0, 15000)) < 5
    assert kc[0] == h.cizgi[kn] and kc[-1] == (st[2]["lat"], st[2]["lon"])
    assert abs(yg.uzunluk(kc) - 30000) < 100
    assert h.istasyon_n[1] < kn < h.istasyon_n[3]


def test_kol_ayrilma_noktasi_koseye_eklenir_uzun_kol_atlanir(tmp_path, monkeypatch):
    # K1 ana hattın 12. km'sinden 5 km kuzeyde; K2 ise 50 km kuzeyde (sınır 40 km'ye indirilir: K2 atlanır)
    monkeypatch.setattr(yg, "KOL_EN_UZUN_M", 40000.0)
    lat0, lon0 = 40.0, 30.0
    sahte = SahteOsrm(lat0, lon0, 40)
    st = [_gise("A", (lat0, lon0)), _gise("K1", kuzey(*dogu(lat0, lon0, 12345), 5000)),
          _gise("B", dogu(lat0, lon0, 20000)), _gise("K2", kuzey(*dogu(lat0, lon0, 30000), 50000)),
          _gise("C", dogu(lat0, lon0, 40000))]
    (tmp_path / "ucret-tablosu.json").write_text(json.dumps(_tek_otoyol(st)), encoding="utf-8")
    cikti: list[str] = []
    yg.calistir(tmp_path, adres="http://osrm.test", transport=httpx.MockTransport(sahte.handler), bekleme=0,
                yazdir=cikti.append)
    veri = json.loads((tmp_path / "yol-geometri.json").read_text(encoding="utf-8"))
    h = veri["otoyollar"]["t"]
    n = h["istasyon_n"]
    pts = yg.polyline_coz(h["cizgi"])
    assert n[1] is None and n[3] is None
    assert n[0] == 0 and n[2] is not None and n[4] == len(pts) - 1
    assert list(h["kollar"]) == ["1"]
    k = h["kollar"]["1"]
    assert n[0] < k["n"] < n[2]
    assert yg.mesafe(pts[k["n"]], dogu(lat0, lon0, 12345)) < 3          # ayrılma köşesi eklendi
    kol = yg.polyline_coz(k["cizgi"])
    assert kol[0] == pts[k["n"]] and yg.mesafe(kol[-1], (st[1]["lat"], st[1]["lon"])) < 2
    assert 4.9 <= yg.uzunluk(kol) / 1000 <= 5.1
    metin = "\n".join(cikti)
    assert "kola bağlanan: K1" in metin and "KOL ATLANDI: K2" in metin


def test_uclar_en_distaki_giselere_kirpilir():
    a = (40.0, 30.0)
    hat = [dogu(*a, -2000), a, dogu(*a, 10000), dogu(*a, 12000)]
    cizgi, n = yg.uclari_kirp(hat, [1, None, 2])
    assert cizgi == [a, dogu(*a, 10000)] and n == [0, None, 1]


def test_bogaz_baglantisi_her_gecis_icin_yonlu_cizgi(tmp_path):
    """gecisler'li bağlantı her geçiş için ayrı çizgi üretir; OSRM'e geçişin konumu ara nokta, araç yönü
    (bearings) bütün noktalarda aynı (doğuya) verilir. Konumu bilinmeyen geçiş hata olarak raporlanır."""
    lat0, lon0 = 40.0, 30.0
    sahte = SahteOsrm(lat0, lon0, 50)
    tablo = _tablo(lat0, lon0)
    tablo["baglantilar"][0]["gecisler"] = {"g1": {"yol_km": 10.0}, "g2": {"yol_km": 10.0}}
    (tmp_path / "ucret-tablosu.json").write_text(json.dumps(tablo), encoding="utf-8")
    konum = dogu(lat0, lon0, 35000)
    yg.calistir(tmp_path, adres="http://osrm.test", transport=httpx.MockTransport(sahte.handler), bekleme=0,
                yazdir=lambda _m: None, gecis_konumlari={"g1": konum})
    veri = json.loads((tmp_path / "yol-geometri.json").read_text(encoding="utf-8"))
    gecisli = [b for b in veri["baglantilar"] if b.get("gecis")]
    assert [b["gecis"] for b in gecisli] == ["g1"]               # g2'nin konumu yok: yazılmaz
    assert gecisli[0]["a"]["ad"] == "Doğu" and abs(gecisli[0]["km"] - 10.0) < 0.5
    yonlu = [r for r in sahte.istekler if "bearings" in r.url.params]
    assert len(yonlu) == 1 and yonlu[0].url.params["bearings"] == "90,60;90,60;90,60"
    assert len(yonlu[0].url.path.split("/driving/")[1].split(";")) == 3
