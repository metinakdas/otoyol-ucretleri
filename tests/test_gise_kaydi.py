"""Gişe kaydı (config/giseler.yaml), il-bölge tablosu ve geçişlerin yapılandırmadaki konumları.

Otoyol gişelerinin konumları yalnızca bizim kaydımızdan gelir; radar çalışırken dışarıdan konum alınmaz.
"""

from __future__ import annotations

import json
import re
import shutil

import pytest

from radar import bolgeler
from radar import ucret_tablosu as ut
from radar.config import ConfigError, load_config

from conftest import ROOT

KAYIT = ROOT / "config" / "giseler.yaml"


# ------------------------------------------------------------------ il ve bölge

def test_il_ve_bolge_tablosu():
    assert len(bolgeler.ILLER) == 81
    sayilar = {b[0]: 0 for b in bolgeler.BOLGELER}
    for _, b in bolgeler.ILLER.values():
        sayilar[b] += 1
    assert sayilar == {"marmara": 11, "ege": 8, "akdeniz": 8, "ic-anadolu": 13,
                       "karadeniz": 18, "dogu-anadolu": 14, "guneydogu-anadolu": 9}
    assert bolgeler.plaka_bul("TR-34") == 34
    assert bolgeler.plaka_bul("istanbul") == 34
    assert bolgeler.plaka_bul("İĞDIR") == 76
    assert bolgeler.plaka_bul("41") == 41
    assert bolgeler.plaka_bul("TR-99") is None
    assert bolgeler.bolge(77) == "marmara"


def test_gecis_konumlari_yapilandirmadan(cfg):
    osmangazi = cfg.crossing("osmangazi")
    assert osmangazi.kind == "kopru" and osmangazi.provinces == [41, 77]
    assert cfg.crossing("avrasya-tuneli").kind == "tunel"
    for c in cfg.crossings:
        if c.panel:
            assert c.location and bolgeler.turkiye_icinde(*c.location), c.id


@pytest.mark.parametrize("ek, hata", [
    ("    il: Atlantis\n", "bilinmeyen il"),
    ("    konum: [48.85, 2.35]\n", "Türkiye sınırları dışında"),
    ("    tur: feribot\n", "tur"),
    ("    gecemez_siniflar: [\"7\"]\n", "gecemez_siniflar"),
    ("    gecemez_siniflar: \"3\"\n", "gecemez_siniflar"),
    ("    gecemez_siniflar: [\"3\", \"3\"]\n", "tekrarsız"),
    ("    kisit_notu: \"\"\n", "kisit_notu"),
    ("    otoyollar: izmir-cesme\n", "otoyollar"),
    ("    otoyollar: [izmir-cesme, izmir-cesme]\n", "otoyollar"),
])
def test_yanlis_konum_ayari_yakalanir(tmp_path, ek, hata):
    shutil.copytree(ROOT / "config", tmp_path / "config")
    path = tmp_path / "config" / "crossings.yaml"
    text = path.read_text(encoding="utf-8")
    # kgm-otoyollari kaydının sonuna yanlış satırı ekle (önceki değerleri ezer)
    text = text.replace("    panel: false\n    tur: otoyol\n", "    panel: false\n    tur: otoyol\n" + ek)
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigError, match=hata):
        load_config(tmp_path)


def test_bayramda_ucretsiz_otoyollar_kgmnin_islettikleridir(cfg):
    """Rota hesabındaki "şu an ücretsiz" notu bu listeye dayanır. Yap-işlet-devret yolları bayramda ücretlidir:
    liste, KGM'nin kendi ücret sorgusundaki 7 otoyolla aynı olmalı."""
    from radar.denetim import KGM_OTOYOLLARI
    tablo = json.loads((ROOT / "data" / "ucret-tablosu.json").read_text(encoding="utf-8"))
    yollar = cfg.crossing("kgm-otoyollari").roads
    assert sorted(yollar) == sorted(KGM_OTOYOLLARI)
    assert set(yollar) <= {o["id"] for o in tablo["otoyollar"]}
    assert [c.id for c in cfg.crossings if c.roads] == ["kgm-otoyollari"]


def test_gecis_kisitlari_yapilandirmadan_panele(cfg):
    """Sınıf kısıtları (gecemez_siniflar, kisit_notu) panel verisine aynı adlarla geçer; fiyatlar değişmez."""
    from radar.panel import crossing_place
    beklenen = {"15-temmuz-sehitler": ["2", "3", "4", "5"], "fatih-sultan-mehmet": ["3", "4", "5"],
                "avrasya-tuneli": ["3", "4", "5"], "yavuz-sultan-selim": [], "osmangazi": []}
    for cid, siniflar in beklenen.items():
        yer = crossing_place(cfg.crossing(cid))
        assert yer["gecemez_siniflar"] == siniflar, cid
        assert bool(yer["kisit_notu"]) == bool(siniflar), cid
    panel = json.loads((ROOT / "data" / "panel.json").read_text(encoding="utf-8"))
    for c in panel["crossings"]:
        assert c["gecemez_siniflar"] == beklenen.get(c["id"], []), c["id"]
        assert c["current"]["classes"].get("3") is not None or c["id"] == "avrasya-tuneli"


# ------------------------------------------------------------------ gerçek kayıt

def test_kayit_gecerli_ve_tarifedeki_her_gise_kayitli(cfg):
    """config/giseler.yaml okunur ve depodaki ücret tablosunun her istasyonu kayıtta vardır."""
    assert cfg.gise_kaydi == KAYIT
    kayit = ut.gise_kaydi_oku(KAYIT)
    tablo = json.loads((ROOT / "data" / "ucret-tablosu.json").read_text(encoding="utf-8"))
    eksik = []
    for o in tablo["otoyollar"]:
        gises = kayit.get(o["id"]) or {}
        eksik += [f"{o['id']}/{s['ad']}" for s in o["istasyonlar"] if ut._ad_anahtari(s["ad"]) not in gises]
    assert eksik == []
    for oid, gises in kayit.items():
        for g in gises.values():
            assert g["il"] and g["bolge"], (oid, g["ad"])


def _tablolar():
    """Depodaki yayımlanan tablo ve panelin örnek tablosu."""
    for ad in ("data/ucret-tablosu.json", "panel/ornek-ucret-tablosu.json"):
        yield ad, json.loads((ROOT / ad).read_text(encoding="utf-8"))


def test_kayittaki_her_gise_ve_serbest_gecis_noktasinin_konumu_var():
    """Konumsuz gişe haritada hiç görünmez: kayıtta konum: null olan tek bir gişe ya da nokta bile olmamalı.

    Gişe noktası haritalanmamışsa en makul tahmin yazılır ve "not"ta belirtilir (dosyanın başındaki açıklama).
    """
    konumsuz = [f"{oid}/{g['ad']}" for oid, gises in ut.gise_kaydi_oku(KAYIT).items()
                for g in gises.values() if g["lat"] is None or g["lon"] is None]
    konumsuz += [f"serbest_gecis/{oid}/{p['ad']}" for oid, rows in ut.serbest_kaydi_oku(KAYIT).items()
                 for p in rows.values() if p["lat"] is None or p["lon"] is None]
    assert konumsuz == []


@pytest.mark.parametrize("ad, tablo", list(_tablolar()), ids=lambda v: v if isinstance(v, str) else "")
def test_tablodaki_her_istasyon_ve_serbest_gecis_haritada(ad, tablo):
    """Yayımlanan (ve örnek) tablodaki bütün istasyonların ve serbest geçiş satırlarının konumu var ve Türkiye içinde."""
    eksik, disarida = [], []
    for o in tablo["otoyollar"]:
        noktalar = [(s["ad"], s) for s in o["istasyonlar"]]
        noktalar += [(f"{r['ad']} (serbest geçiş)", r) for r in o.get("serbest_gecis") or []]
        for isim, p in noktalar:
            lat, lon = p.get("lat"), p.get("lon")
            if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
                eksik.append(f"{o['id']}/{isim}")
            elif not bolgeler.turkiye_icinde(lat, lon):
                disarida.append(f"{o['id']}/{isim} ({lat}, {lon})")
            elif ad.startswith("data/") and not (p.get("il") and p.get("bolge")):   # örnek tabloda il yok
                eksik.append(f"{o['id']}/{isim}: il/bölge yok")
    assert eksik == [], ad
    assert disarida == [], ad


def test_tahmini_konumlar_notta_belirtilir():
    """Tahmini konumla eklenen gişelerin notu bunu söyler (yanlış nokta sanılıp kesin bilgi gibi okunmasın)."""
    import yaml

    raw = yaml.safe_load(KAYIT.read_text(encoding="utf-8"))
    tahmini = {item["ad"] for oid, items in raw.items() if oid not in ut._AYRILMIS
               for item in items if str(item.get("not") or "").startswith("Tahmini konum")}
    assert {"Liman", "Küçükılıçlı", "Ağaçlı"} <= tahmini


def test_kayittaki_komsu_giseler_yol_km_siyle_celismez():
    """Kuş uçuşu uzaklık tarifedeki yol km'sini (biraz payla) aşamaz: yanlış yere konmuş gişeyi yakalar."""
    import math

    def uzaklik(a, b):
        p1, p2 = math.radians(a[0]), math.radians(b[0])
        dp, dl = p2 - p1, math.radians(b[1] - a[1])
        h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
        return 2 * 6371.0 * math.asin(math.sqrt(h))

    kayit = ut.gise_kaydi_oku(KAYIT)
    tablo = json.loads((ROOT / "data" / "ucret-tablosu.json").read_text(encoding="utf-8"))
    celiski = []
    for o in tablo["otoyollar"]:
        gises = kayit[o["id"]]
        pos = [gises[ut._ad_anahtari(s["ad"])] for s in o["istasyonlar"]]
        km = o.get("km") or []
        for i in range(len(pos)):
            for j in range(i):
                k = km[i][j] if i < len(km) and j < len(km[i]) else None
                if k and pos[i]["lat"] is not None and pos[j]["lat"] is not None:
                    d = uzaklik((pos[i]["lat"], pos[i]["lon"]), (pos[j]["lat"], pos[j]["lon"]))
                    if d > k * 1.15 + 3:
                        celiski.append(f"{o['id']}: {pos[j]['ad']} → {pos[i]['ad']} km={k} kuş={d:.1f}")
    assert celiski == []


# ------------------------------------------------------------------ okuma ve eşleme

def _yaz(tmp_path, text: str):
    path = tmp_path / "giseler.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_kayit_eslemesi_harf_farkina_dayanikli(tmp_path):
    path = _yaz(tmp_path, """
izmir-aydin:
  - ad: ISIKKENT
    konum: [38.34124, 27.23407]
    il: İzmir
  - ad: Tahtalıçay  (Havalimanı)
    konum: [38.27234, 27.21707]
    il: izmir
  - ad: Aydın Batı
    konum: null
    il: Aydın
""")
    kayit = ut.gise_kaydi_oku(path)
    otoyollar = [{"id": "izmir-aydin", "ad": "İzmir – Aydın Otoyolu", "istasyonlar": [
        {"ad": "Işıkkent", "lat": 1.0, "lon": 1.0},
        {"ad": "Tahtalıçay (Havalimanı)", "lat": None, "lon": None},
        {"ad": "Aydın Batı", "lat": None, "lon": None},
        {"ad": "Torbalı", "lat": 38.1, "lon": 27.3},           # kayıtta yok: eski konum da silinir
    ]}, {"id": "baska-otoyol", "ad": "Başka", "istasyonlar": [{"ad": "Işıkkent", "lat": None, "lon": None}]}]
    kayitsiz = ut.konumlari_uygula(otoyollar, kayit)
    st = otoyollar[0]["istasyonlar"]
    assert st[0] == {"ad": "Işıkkent", "lat": 38.34124, "lon": 27.23407, "il": "İzmir", "bolge": "ege"}
    assert (st[1]["lat"], st[1]["il"]) == (38.27234, "İzmir")
    assert st[2] == {"ad": "Aydın Batı", "lat": None, "lon": None, "il": "Aydın", "bolge": "ege"}  # kayıtlı, konumsuz
    assert st[3] == {"ad": "Torbalı", "lat": None, "lon": None, "il": None, "bolge": None}
    # Aynı ad başka otoyolda kayıtlı değilse eşleşmez (eşleşme otoyol kimliği + ad)
    assert otoyollar[1]["istasyonlar"][0]["lat"] is None
    assert kayitsiz == [
        {"otoyol": "izmir-aydin", "otoyol_adi": "İzmir – Aydın Otoyolu", "ad": "Torbalı"},
        {"otoyol": "baska-otoyol", "otoyol_adi": "Başka", "ad": "Işıkkent"},
    ]


@pytest.mark.parametrize("text, hata", [
    ("a:\n  - ad: X\n    konum: [48.85, 2.35]\n", "Türkiye dışında"),
    ("a:\n  - ad: X\n    konum: [40.1]\n", "enlem, boylam"),
    ("a:\n  - ad: X\n    il: Atlantis\n", "bilinmeyen il"),
    ("a:\n  - ad: X\n  - ad: x\n", "iki kez"),
    ("a:\n  - konum: null\n", "adı olmayan"),
    ("a: X\n", "gişe listesi"),
    ("a: [\n", "okunamadı"),
    ("a:\n  - ad: X\n    yalniz: ileri\n", "yalniz 'onceki' ya da 'sonraki'"),
    ("a:\n  - ad: X\n    yon: \"\"\n", "yon kısa bir metin"),
    ("a:\n  - ad: X\n    yon: [a]\n", "yon kısa bir metin"),
    ("a:\n  - ad: X\n    diger_adlar: Y\n", "diger_adlar ad listesi"),
    ("a:\n  - ad: X\n    diger_adlar: [\"\"]\n", "diger_adlar ad listesi"),
])
def test_bozuk_kayit_yakalanir(tmp_path, text, hata):
    with pytest.raises(ut.GiseKaydiHatasi, match=hata):
        ut.gise_kaydi_oku(_yaz(tmp_path, text))


def test_arama_adlari_tabloya_yazilir_ve_kayitla_birlikte_kalkar(tmp_path):
    kayit = ut.gise_kaydi_oku(_yaz(tmp_path, "a:\n  - ad: Ş.Pınar\n    diger_adlar: [Şekerpınar]\n  - ad: Gebze\n"))
    otoyollar = [{"id": "a", "istasyonlar": [{"ad": "Ş.Pınar"}, {"ad": "Gebze"}]}]
    ut.konumlari_uygula(otoyollar, kayit)
    pinar, gebze = otoyollar[0]["istasyonlar"]
    assert pinar["ad"] == "Ş.Pınar" and pinar["diger_adlar"] == ["Şekerpınar"] and "diger_adlar" not in gebze
    # Kayıt okunamazsa önceki tablodaki adlar korunur; kayıttan silinen ad tablodan da kalkar
    assert ut._kayit_tablodan({"otoyollar": otoyollar})[0]["a"][ut._ad_anahtari("Ş.Pınar")]["diger_adlar"] == ["Şekerpınar"]
    ut.konumlari_uygula(otoyollar, ut.gise_kaydi_oku(_yaz(tmp_path, "a:\n  - ad: Ş.Pınar\n  - ad: Gebze\n")))
    assert "diger_adlar" not in otoyollar[0]["istasyonlar"][0]


def test_hereke_iki_ayri_gisedir():
    """KGM'nin tarifesi ve ücret sorgulaması: Batı Hereke yalnızca İstanbul, Doğu Hereke yalnızca Ankara yönünde kullanılır."""
    [o] = [o for o in _tablo()["otoyollar"] if o["id"] == "anadolu-camlica-akinci"]
    adlar = [s["ad"] for s in o["istasyonlar"]]
    bati, dogu = adlar.index("Batı Hereke"), adlar.index("Doğu Hereke")
    assert dogu == bati + 1
    ucretli = {i: {j for j in range(len(adlar)) if j != i and any(ut.ucret_hucresi(o, i, j) or [])} for i in (bati, dogu)}
    assert ucretli[bati] and all(j < bati for j in ucretli[bati])
    assert ucretli[dogu] and all(j > dogu for j in ucretli[dogu])


def test_kayit_dosyasi_yoksa_bos(tmp_path):
    assert ut.gise_kaydi_oku(tmp_path / "yok.yaml") == {}


def test_radar_dosyalari_haritaya_dis_kaynak_kullanmaz():
    """Radar kodunda OpenStreetMap/Overpass'tan veri çeken bir adım kalmamalı (karolar yalnızca panelde)."""
    for path in (ROOT / "radar").glob("*.py"):
        text = path.read_text(encoding="utf-8").lower()
        assert "overpass" not in text, path.name
    assert not (ROOT / "radar" / "harita.py").exists()


# ------------------------------------------------------------------ serbest geçiş noktaları ve bağlantılar

def _tablo():
    return json.loads((ROOT / "data" / "ucret-tablosu.json").read_text(encoding="utf-8"))


def _km(a, b):
    return ut._uzaklik((a["lat"], a["lon"]), (b["lat"], b["lon"]))


def test_serbest_gecis_kaydi_tarifedeki_her_satiri_kapsar():
    """Tablolardaki her serbest geçiş satırı kayıtta; SGS adlı istasyonlar serbest, 'Serbest Bölge' değil."""
    kayit = ut.gise_kaydi_oku(KAYIT)
    serbest = ut.serbest_kaydi_oku(KAYIT)
    tablo = _tablo()
    eksik = [f"{o['id']}/{r['ad']}" for o in tablo["otoyollar"] for r in o["serbest_gecis"]
             if ut._ad_anahtari(r["ad"]) not in (serbest.get(o["id"]) or {})]
    assert eksik == []
    assert sum(len(o["serbest_gecis"]) for o in tablo["otoyollar"]) >= 40
    for o in tablo["otoyollar"]:
        for s in o["istasyonlar"]:
            g = kayit[o["id"]][ut._ad_anahtari(s["ad"])]
            if re.search(r"\bSGS\b", s["ad"]):
                assert g["serbest"] and s.get("serbest") is True, s["ad"]
            if "serbest b" in s["ad"].lower():          # Serbest Bölge çıkışı serbest geçiş değildir
                assert not g["serbest"] and "serbest" not in s, s["ad"]
        for r in o["serbest_gecis"]:                    # yayımlanan tabloda konum alanları var
            assert {"lat", "lon", "il", "bolge"} <= set(r), (o["id"], r["ad"])
    for oid, rows in serbest.items():
        for p in rows.values():
            assert p["il"] and p["bolge"], (oid, p["ad"])


def test_serbest_noktalar_ayni_otoyolun_giselerine_yakin():
    """Her serbest geçiş noktası aynı otoyolun en yakın gişesinden 40 km'den uzak olamaz (yanlış yer)."""
    kayit = ut.gise_kaydi_oku(KAYIT)
    for oid, rows in ut.serbest_kaydi_oku(KAYIT).items():
        gises = [g for g in kayit[oid].values() if g["lat"] is not None]
        for p in rows.values():
            if p["lat"] is not None:
                assert min(_km(p, g) for g in gises) < 40, (oid, p["ad"])


def test_baglantilar_kayitta_gecerli_ve_yakin():
    """Bağlantının iki ucu tarifede var, farklı tablolarda; kuş uçuşu uzaklık yol km'sini aşmaz.

    Kavşak bağlantıları (yol_km ≤ 5) birkaç km içindedir; daha uzun olanlar ara kesimi gişesiz aynı
    otoyoldur ve 70 km'yi geçmez (en uzunu Ankara çevre yolu, 68 km).
    """
    kayit = ut.gise_kaydi_oku(KAYIT)
    baglantilar = ut.baglanti_kaydi_oku(KAYIT)
    tablo = {o["id"]: o for o in _tablo()["otoyollar"]}
    assert len(baglantilar) >= 10
    for b in baglantilar:
        uclar = []
        for u in (b["a"], b["b"]):
            assert u["otoyol"] in tablo, u
            adlar = [ut._ad_anahtari(s["ad"]) for s in tablo[u["otoyol"]]["istasyonlar"]]
            assert ut._ad_anahtari(u["ad"]) in adlar, u
            uclar.append(kayit[u["otoyol"]][ut._ad_anahtari(u["ad"])])
        assert b["a"]["otoyol"] != b["b"]["otoyol"]
        assert b["not"] and 0 < b["yol_km"] <= 70
        assert uclar[0]["lat"] is not None and uclar[1]["lat"] is not None, b
        d = _km(*uclar)
        assert d <= b["yol_km"] + 1, (b["a"]["ad"], b["b"]["ad"], d)
        if b["yol_km"] <= 5:
            assert d <= 5, (b["a"]["ad"], b["b"]["ad"], d)
        for yon in ("ab", "ba"):
            for r in b["ara_serbest"][yon]:
                rows = tablo[r["otoyol"]]["serbest_gecis"]
                assert any(ut._ad_anahtari(x["ad"]) == ut._ad_anahtari(r["ad"]) and x["yon"] == r["yon"]
                           for x in rows), r


def test_yayimlanan_baglantilar_tabloyla_tutarli():
    """data/ucret-tablosu.json'daki bağlantılar: indeksler doğru istasyonu ve serbest geçiş satırını gösterir."""
    data = _tablo()
    tablo = {o["id"]: o for o in data["otoyollar"]}
    assert len(data["baglantilar"]) == len(ut.baglanti_kaydi_oku(KAYIT))
    for b in data["baglantilar"]:
        assert set(b) - {"gecisler"} == {"a", "b", "tek_yon", "yol_km", "uzaklik_km", "ara_serbest", "ucretlendirme", "not"}
        for u in (b["a"], b["b"]):
            assert tablo[u["otoyol"]]["istasyonlar"][u["i"]]["ad"] == u["ad"]
        assert b["ucretlendirme"] == "ayri" and b["uzaklik_km"] is not None
        for yon in ("ab", "ba"):
            for r in b["ara_serbest"][yon]:
                x = tablo[r["otoyol"]]["serbest_gecis"][r["j"]]
                assert (x["ad"], x["yon"]) == (r["ad"], r["yon"])
    # İzmit Kuzey (KMO) → Paşaköy (YSS) sorusu Kurnaköy bağlantısıyla yanıtlanabilir
    assert any({b["a"]["ad"], b["b"]["ad"]} == {"Kurnaköy", "Kurnaköy 2"} for b in data["baglantilar"])
    assert tablo["yss-kuzey-cevre"]["dahil_gecisler"] == ["yavuz-sultan-selim"]
    assert tablo["izmir-aydin"]["dahil_gecisler"] == []


def test_bogaz_baglantisi_secilebilir_gecisler():
    """Boğaz bağlantısı (Mahmutbey ↔ Çamlıca): seçenekleri crossings.yaml'daki, tabloya dahil olmayan geçişler;
    YSS seçenek değildir (Kuzey Çevre tablosuna dahil)."""
    import yaml
    data = _tablo()
    gecis_id = {c["id"] for c in yaml.safe_load((ROOT / "config" / "crossings.yaml").read_text(encoding="utf-8"))["crossings"]}
    dahil = {g for o in data["otoyollar"] for g in o["dahil_gecisler"]}
    bogaz = [b for b in data["baglantilar"] if b.get("gecisler")]
    assert [(b["a"]["ad"], b["b"]["ad"]) for b in bogaz] == [("Mahmutbey", "Anadolu (Çamlıca)")]
    g = bogaz[0]["gecisler"]
    assert set(g) == {"fatih-sultan-mehmet", "15-temmuz-sehitler", "avrasya-tuneli"}
    assert set(g) <= gecis_id and not set(g) & dahil
    assert all(20 < v["yol_km"] < 60 for v in g.values()) and not bogaz[0]["tek_yon"]


def test_bogaz_baglantisi_kayit_hatalari(tmp_path):
    """gecisler: tabloya dahil geçiş, tek_yon ile birlikte, boş ve sayı olmayan yol_km reddedilir."""
    taban = ["baglantilar:", "  - a: {otoyol: x, ad: A}", "    b: {otoyol: y, ad: B}", "    yol_km: 30",
             "    not: deneme"]

    def yaz(*ek):
        p = tmp_path / "giseler.yaml"
        p.write_text("\n".join(taban + list(ek)) + "\n", encoding="utf-8")
        return p

    assert ut.baglanti_kaydi_oku(yaz("    gecisler: {fatih-sultan-mehmet: {yol_km: 42}}"))[0]["gecisler"] == {
        "fatih-sultan-mehmet": {"yol_km": 42.0}}
    for ek in (["    gecisler: {yavuz-sultan-selim: {yol_km: 42}}"],
               ["    tek_yon: true", "    gecisler: {fatih-sultan-mehmet: {yol_km: 42}}"],
               ["    gecisler: {fatih-sultan-mehmet: {yol_km: x}}"],
               ["    gecisler: {}"]):
        with pytest.raises(ut.GiseKaydiHatasi):
            ut.baglanti_kaydi_oku(yaz(*ek))


def test_dahil_kopru_yerleri_tabloda_bulunur():
    """Ücrete dahil köprünün yakası (panelde köprü ücreti ayrı satır): her dahil köprünün yeri tabloda bulunur."""
    tablo = {o["id"]: o for o in _tablo()["otoyollar"]}
    for oid, gecisler in ut.DAHIL_GECIS_YERLERI.items():
        o = tablo[oid]
        assert set(gecisler) == set(o["dahil_gecisler"])
        for gecis, yaka in gecisler.items():
            # Kayıttaki bütün adlar tabloda bulunmalı (tarife adı değişirse burada yakalanır)
            assert len(o["dahil_gecis_yerleri"][gecis]) == len(yaka), (oid, gecis)
    assert tablo["yss-kuzey-cevre"]["dahil_gecis_yerleri"] == {"yavuz-sultan-selim": [0, 1, 2, 3, 4]}
    assert tablo["izmir-aydin"]["dahil_gecis_yerleri"] == {}


_BAG = "baglantilar:\n  - {a: {otoyol: x, ad: A}, b: {otoyol: y, ad: B}, yol_km: 1, not: n"


@pytest.mark.parametrize("text, hata", [
    ("baglantilar:\n  - {a: {otoyol: x, ad: A}, b: {otoyol: x, ad: B}, yol_km: 1, not: n}\n", "aynı tabloda"),
    ("baglantilar:\n  - {a: {otoyol: x, ad: A}, b: {otoyol: y, ad: B}, yol_km: 1}\n", "not yazılmalı"),
    ("baglantilar:\n  - {a: {otoyol: x, ad: A}, b: {otoyol: y, ad: B}, not: n}\n", "yol_km"),
    ("baglantilar:\n  - {a: {otoyol: x}, b: {otoyol: y, ad: B}, yol_km: 1, not: n}\n", "otoyol, ad"),
    (_BAG + "}\n  - {a: {otoyol: y, ad: b}, b: {otoyol: x, ad: a}, yol_km: 1, not: n}\n", "iki kez"),
    (_BAG + ", ara_serbest: {ileri: []}}\n", "ab ve ba"),
    (_BAG + ", tek_yon: evet}\n", "tek_yon"),
    ("baglantilar: {a: 1}\n", "liste"),
])
def test_bozuk_baglanti_kaydi_yakalanir(tmp_path, text, hata):
    with pytest.raises(ut.GiseKaydiHatasi, match=hata):
        ut.baglanti_kaydi_oku(_yaz(tmp_path, text))


@pytest.mark.parametrize("text, hata", [
    ("serbest_gecis:\n  x:\n    - {ad: A, satirlar: B}\n", "satirlar"),
    ("serbest_gecis:\n  x:\n    - {ad: A, satirlar: [B]}\n    - {ad: C, satirlar: [b]}\n", "iki kez"),
    ("serbest_gecis:\n  x:\n    - {ad: A, konum: [48.8, 2.3]}\n", "Türkiye dışında"),
    ("serbest_gecis: [1]\n", "otoyol kimlikleri"),
    ("x:\n  - {ad: A, serbest: evet}\n", "serbest true ya da false"),
])
def test_bozuk_serbest_kaydi_yakalanir(tmp_path, text, hata):
    with pytest.raises(ut.GiseKaydiHatasi, match=hata):
        path = _yaz(tmp_path, text)
        ut.gise_kaydi_oku(path)
        ut.serbest_kaydi_oku(path)


def test_serbest_bayragi_satir_konumlari_ve_baglanti_cozumu(tmp_path):
    path = _yaz(tmp_path, """
serbest_gecis:
  kmo:
    - {ad: Kargo, satirlar: [24 (Kargo A), 24 (Kargo B)], konum: [41.23771, 28.81599], il: İstanbul}
baglantilar:
  - a: {otoyol: kmo, ad: Fatih}
    b: {otoyol: yss, ad: Odayeri}
    yol_km: 9
    not: O-7
    ara_serbest:
      ab: [{otoyol: kmo, ad: 24 (Kargo A), yon: Kuzey - Güney}]
      ba: [{otoyol: kmo, ad: 24 (Kargo B)}]
  - {a: {otoyol: kmo, ad: Fatih}, b: {otoyol: yss, ad: Yok}, yol_km: 1, not: n}
kmo:
  - {ad: Fatih, konum: [41.24345, 28.71436], il: İstanbul, serbest: true}
yss:
  - {ad: Odayeri, konum: [41.23794, 28.82095], il: İstanbul}
""")
    otoyollar = [
        {"id": "kmo", "ad": "KMO", "istasyonlar": [{"ad": "Fatih"}],
         "serbest_gecis": [{"ad": "24 (Kargo A)", "yon": "Kuzey - Güney", "ucret": [12] * 6},
                           {"ad": "24 (Kargo B)", "yon": "Güney - Kuzey", "ucret": [12] * 6},
                           {"ad": "21 (Terminal A)", "yon": "Kuzey - Güney", "ucret": [19.5] * 6},
                           {"ad": "21 (Terminal A)", "yon": "Güney - Kuzey", "ucret": [19.5] * 6}]},
        {"id": "yss", "ad": "YSS", "istasyonlar": [{"ad": "Odayeri", "serbest": True}], "serbest_gecis": []},
    ]
    kayitsiz = ut.konumlari_uygula(otoyollar, ut.gise_kaydi_oku(path), ut.serbest_kaydi_oku(path))
    assert otoyollar[0]["istasyonlar"][0]["serbest"] is True
    assert "serbest" not in otoyollar[1]["istasyonlar"][0]           # kayıtta yoksa eski bayrak silinir
    rows = otoyollar[0]["serbest_gecis"]
    assert (rows[0]["lat"], rows[0]["lon"], rows[0]["il"], rows[0]["bolge"]) == (41.23771, 28.81599, "İstanbul", "marmara")
    assert rows[1]["lat"] == 41.23771 and rows[2]["lat"] is None
    # Kayıtta olmayan satır bir kez (iki yönü olsa da) bildirilir
    assert kayitsiz == [{"otoyol": "kmo", "otoyol_adi": "KMO", "ad": "21 (Terminal A)", "tur": "serbest"}]

    baglantilar, eksik = ut.baglantilari_coz(otoyollar, ut.baglanti_kaydi_oku(path))
    assert baglantilar == [{
        "a": {"otoyol": "kmo", "i": 0, "ad": "Fatih"}, "b": {"otoyol": "yss", "i": 0, "ad": "Odayeri"},
        "tek_yon": False, "yol_km": 9.0, "uzaklik_km": 8.9, "ucretlendirme": "ayri", "not": "O-7",
        "ara_serbest": {"ab": [{"otoyol": "kmo", "j": 0, "ad": "24 (Kargo A)", "yon": "Kuzey - Güney"}],
                        "ba": [{"otoyol": "kmo", "j": 1, "ad": "24 (Kargo B)", "yon": "Güney - Kuzey"}]},
    }]
    assert eksik == ["Fatih ↔ Yok: tabloda yok: yss / Yok"]


def test_yon_ipucu_ve_yon_kisiti_kayittan_tabloya():
    """Yarım kavşak gişeleri: kayıttaki "yon" istasyona yazılır, "yalniz" ceza hücrelerini kaldırır."""
    kayit = ut.gise_kaydi_oku(KAYIT)
    yarim = {(oid, g["ad"]): (g["yalniz"], g["yon"]) for oid, gs in kayit.items() for g in gs.values() if g["yalniz"]}
    assert yarim[("gebze-orhangazi-izmir-bursa-izmir", "Karacabey - Mustafakemalpaşa - 1")] == ("onceki", "Bursa yönü")
    assert yarim[("aydin-denizli", "Kumkısık-B")][0] == "sonraki"
    assert all(yon for _, yon in yarim.values())
    tablo = {o["id"]: o for o in _tablo()["otoyollar"]}
    for (oid, ad), (_, yon) in yarim.items():
        st = next(s for s in tablo[oid]["istasyonlar"] if ut._ad_anahtari(s["ad"]) == ut._ad_anahtari(ad))
        assert st["yon"] == yon, ad
    for o in tablo.values():
        assert isinstance(o["yapilamaz_hareketler"], list), o["id"]
        ad = [s["ad"] for s in o["istasyonlar"]]
        for e in o["yapilamaz_hareketler"]:
            g, c = ad.index(e["giris"]), ad.index(e["cikis"])
            assert ut.ucret_hucresi(o, g, c) is None and e["ucret"], (o["id"], e)


def test_yayimlanan_tabloda_osmangazi_kopru_ucreti_iki_yonde():
    """Hersek'ten (İzmir Yönü) güneye her ücret köprüyü içerir: kuzey yönündeki ücretin aynısı."""
    o = next(o for o in _tablo()["otoyollar"] if o["id"] == "gebze-orhangazi-izmir-gebze-bursa")
    ad = [s["ad"] for s in o["istasyonlar"]]
    g, k = ad.index("Osmangazi Köprüsü (İzmir Yönü)"), ad.index("Osmangazi Köprüsü (İstanbul Yönü)")
    assert ut.ucret_hucresi(o, g, k) is None                         # köprüde U dönüşü
    for c in range(len(ad)):
        if c not in (g, k):
            assert ut.ucret_hucresi(o, g, c) == ut.ucret_hucresi(o, c, k) is not None, ad[c]
