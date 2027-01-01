"""Otomatik doğruluk denetimi: ücret tablosu ile KGM'nin resmî ücret sorgulamasının karşılaştırılması.
KGM'nin sorgu sitesi sahte bir sunucuyla taklit edilir; internete çıkılmaz."""

import json
from datetime import datetime, timedelta
from decimal import Decimal
from urllib.parse import parse_qs

import httpx

from radar import denetim, ucret_tablosu
from radar.pipeline import run_once
from radar.store import Store
from radar.timeutil import TZ, to_iso

T0 = datetime(2026, 12, 9, 12, tzinfo=TZ)

ADLAR = ["Çeşme", "Alaçatı", "Karaburun", "Urla", "Güzelbahçe"]
# ucret[i][j] (j < i): j'den girip i'den çıkmak; 6 sınıf
UCRET = [[], [[20, 25, 30, 40, 50, 10]], [[40, 45, 55, 70, 90, 20], [25, 30, 35, 45, 60, 12]],
         [[53, 60, 70, 90, 115, 25], [35, 40, 50, 65, 80, 18], [20, 22, 28, 35, 45, 10]],
         [[70, 80, 95, 120, 150, 30], [50, 55, 65, 85, 110, 22], [35, 40, 48, 60, 75, 15], [None, None, None, None, None, None]]]
KM = [[], [10.0], [25.5, 15.5], [38.1, 28.1, 12.6], [50.0, 40.0, 24.5, 11.9]]


def tablo(gecerlilik="2026-01-01T00:00:00+03:00") -> dict:
    return {
        "schema": 1, "olusturma": T0.isoformat(), "siniflar": {},
        "otoyollar": [
            {"id": "izmir-cesme", "ad": "İzmir – Çeşme Otoyolu", "gecerlilik": gecerlilik, "tur": "ucgen", "yonlu": False,
             "istasyonlar": [{"ad": a} for a in ADLAR], "ucret": UCRET, "ucret_geri": None, "km": KM},
            # Resmî sorgulamanın kapsamadığı otoyol denetlenmez
            {"id": "kmo-kurtkoy-akyazi", "ad": "KMO", "gecerlilik": gecerlilik, "tur": "kare", "yonlu": False,
             "istasyonlar": [{"ad": "A"}, {"ad": "B"}], "ucret": [[], [[1, 2, 3, 4, 5, 6]]], "km": [[], [1.0]]},
        ],
        "baglantilar": [],
    }


SORGU_SAYFASI = """<!DOCTYPE html><html><body><form id="toll-form" method="post" action="/">
<select class="form-control" id="HighwayId" name="HighwayId">
<option value="10">Anadolu Otoyolu (&#xC7;aml&#x131;ca &#x130;stasyonu - Ak&#x131;nc&#x131; Kesimi )</option>
<option value="60">&#x130;zmir - &#xC7;e&#x15F;me Otoyolu</option>
</select><select id="EntranceTollId" name="EntranceTollId"></select>
<input name="__RequestVerificationToken" type="hidden" value="{belirtec}" /></form></body></html>"""

YANIT = """<!DOCTYPE html><html><body><form id="toll-form" method="post" role="form" action="/">
<div class="row"><div class="col-md-12"><div class="form-group">
                        {a} ile {b} arasındaki ücret {s}. sınıf araçlar için {u} TL&#x27;dir.
 Bu iki gişe arası mesafe {km} km&#x27;dir.                    </div></div></div>
<input name="__RequestVerificationToken" type="hidden" value="{belirtec}" /></form></body></html>"""


def buyuk(ad: str) -> str:
    return ad.replace("i", "İ").replace("ı", "I").upper()


class KgmSitesi:
    """Sorgu sayfası, gişe listesi ve ücret sorgusu. 'sapma' ile belirli çiftlere farklı ücret verir."""

    def __init__(self):
        self.sapma: dict[tuple[str, str, int], int] = {}
        self.bozuk = False
        self.istekler: list[str] = []
        self.belirtecler: list[str] = []
        self.n = 0

    def handler(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        self.istekler.append(f"{request.method} {url}")
        if self.bozuk:
            return httpx.Response(500, text="hata")
        if url.endswith("/robots.txt"):
            return httpx.Response(404, text="yok")
        self.n += 1
        belirtec = f"B{self.n}"
        if request.method == "GET" and url == denetim.SORGU:
            return httpx.Response(200, text=SORGU_SAYFASI.format(belirtec=belirtec),
                                  headers={"content-type": "text/html; charset=utf-8"})
        form = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
        if url == denetim.GISELER:
            assert form["highwayId"] == "60"
            return httpx.Response(200, json=[buyuk(a) for a in ADLAR[:4]] + ["YENİ GİŞE"])
        if url == denetim.GONDER:
            self.belirtecler.append(form["__RequestVerificationToken"])
            ust = [buyuk(a) for a in ADLAR]
            g, c, s = ust.index(form["EntranceTollId"]), ust.index(form["ExitTollId"]), int(form["SinifId"])
            u = UCRET[max(g, c)][min(g, c)][s - 1] + self.sapma.get((ADLAR[g], ADLAR[c], s), 0)
            km = str(KM[max(g, c)][min(g, c)]).replace(".", ",")
            return httpx.Response(200, text=YANIT.format(a=form["EntranceTollId"], b=form["ExitTollId"], s=s, u=u,
                                                         km=km, belirtec=belirtec),
                                  headers={"content-type": "text/html; charset=utf-8"})
        return httpx.Response(404, text="yok")

    @property
    def transport(self):
        return httpx.MockTransport(self.handler)


def hazirla(cfg, gecerlilik="2026-01-01T00:00:00+03:00"):
    cfg.settings.denetim = True
    cfg.settings.denetim_ornek = 6
    for s in cfg.sources:
        s.enabled = False
    store = Store(cfg.data_dir)
    store.write(ucret_tablosu.DOSYA, tablo(gecerlilik))
    store.write("state.json", {})   # kurulum turu geçilmiş say
    return store


def test_sonuc_ve_secenekler():
    sayfa = YANIT.format(a="ABANT", b="YEN&#x130;&#xC7;A&#x11E;A", s=1, u="1.234,50", km="50,3", belirtec="x")
    assert denetim.sonuc_coz(sayfa) == {"giris": "ABANT", "cikis": "YENİÇAĞA", "sinif": 1,
                                         "ucret": Decimal("1234.50"), "km": 50.3}
    assert denetim.sonuc_coz(SORGU_SAYFASI) is None
    assert denetim.otoyol_secenekleri(SORGU_SAYFASI) == {"anadolu-camlica-akinci": "10", "izmir-cesme": "60"}
    assert denetim.tl("49") == 49 and denetim.tl("1.170") == 1170


def test_ornekler_bos_ve_eslesmeyen_hucreleri_atlar():
    import random

    o = tablo()["otoyollar"][0]
    adlar = {"izmir-cesme": {ucret_tablosu._ad_anahtari(a): buyuk(a) for a in ADLAR[:4]}}
    ornekler = denetim.ornekle([o], adlar, 40, random.Random(1))
    assert ornekler and all("Güzelbahçe" not in (x["giris"], x["cikis"]) for x in ornekler)
    assert len({(x["g"], x["c"], x["sinif"]) for x in ornekler}) == len(ornekler)


def test_kgm_de_farkli_yazilan_gise_eslesir_ve_sifir_ucretli_cift_sorulmaz():
    """Küçükılıçlı KGM sorgusunda KÜÇÜKKILIÇLI, Yumurtalık Serbest B. ise … BÖLGE diye geçer."""
    assert denetim._anahtar("KÜÇÜKKILIÇLI") == denetim._anahtar("Küçükılıçlı")
    assert denetim._anahtar("YUMURTALIK SERBEST BÖLGE") == denetim._anahtar("Yumurtalık Serbest B.")
    o = {"id": "avrupa-mahmutbey-edirne", "istasyonlar": [{"ad": "Kınalı"}, {"ad": "Küçükılıçlı"}, {"ad": "Çorlu"}],
         "ucret": [[], [[0] * 6], [[30] * 6, [30] * 6]]}
    adlar = {denetim._anahtar(a): a for a in ("KINALI", "KÜÇÜKKILIÇLI", "ÇORLU")}
    assert sorted(denetim.havuz(o, adlar)) == [(0, 2), (1, 2), (2, 0), (2, 1)]


def test_tutarli_tablo_bildirim_uretmez(cfg, telegram):
    store = hazirla(cfg)
    kgm = KgmSitesi()
    rep = run_once(cfg, now=T0, transport=kgm.transport, notify_client=telegram.client)
    assert any(n.startswith("Doğruluk denetimi: 6/6 aynı") for n in rep.notes), rep.notes
    assert telegram.texts() == []
    st = store.read("state.json", {})["_denetim"]
    assert st["sonuc"]["eslesmeyen"] == ["Güzelbahçe (izmir-cesme)"]
    # Her sorgu bir önceki yanıtın form anahtarıyla gönderilir
    assert kgm.belirtecler[0] == "B1" and kgm.belirtecler[1] != "B1"
    panel = store.read("panel.json", {})["denetim"]
    assert panel["ayni"] == 6 and panel["toplam"] == 6 and panel["farkli"] == []
    # Bir hafta dolmadan yeniden sorulmaz
    n = len(kgm.istekler)
    run_once(cfg, now=T0 + timedelta(days=3), transport=kgm.transport, notify_client=telegram.client)
    assert len(kgm.istekler) == n
    run_once(cfg, now=T0 + timedelta(days=7, hours=1), transport=kgm.transport, notify_client=telegram.client)
    assert len(kgm.istekler) > n


def _her_yerde_sapma(kgm, tl=5):
    for g in ADLAR[:4]:
        for c in ADLAR[:4]:
            for s in range(1, 7):
                kgm.sapma[(g, c, s)] = tl


def test_fark_iki_denetimde_tutarsa_teknik_gruba_bir_kez_bildirilir(cfg, telegram):
    store = hazirla(cfg)
    kgm = KgmSitesi()
    _her_yerde_sapma(kgm)   # KGM her yerde 5 TL fazla diyor
    rep = run_once(cfg, now=T0, transport=kgm.transport, notify_client=telegram.client)
    assert any("6 farklı" in n for n in rep.notes), rep.notes
    # İlk denetimde uyarı yok: farklı çıkanlar 24 saat sonra yeniden sorulur
    assert not any("DOĞRULUK" in m for m in telegram.texts())
    assert store.read("panel.json", {})["denetim"]["teyit_bekliyor"] is True
    farkli = store.read("state.json", {})["_denetim"]["sonuc"]["farkli"]
    run_once(cfg, now=T0 + timedelta(hours=12), transport=kgm.transport, notify_client=telegram.client)
    assert not any("DOĞRULUK" in m for m in telegram.texts())
    run_once(cfg, now=T0 + timedelta(hours=24, minutes=1), transport=kgm.transport, notify_client=telegram.client)
    yeni = store.read("state.json", {})["_denetim"]["sonuc"]["ornekler"]
    # Önce önceki denetimde farklı çıkan çiftler sorulur
    assert [(r["giris"], r["cikis"], r["sinif"]) for r in yeni] == [(r["giris"], r["cikis"], r["sinif"]) for r in farkli]
    teknik = [m for m in telegram.sent if "DOĞRULUK" in m["text"]]
    assert len(teknik) == 1 and teknik[0]["chat_id"] == "-200"
    metin = teknik[0]["text"]
    assert "[DOĞRULUK DENETİMİ] 6/6 ücret KGM sorgulamasından farklı" in metin
    assert "İzmir – Çeşme Otoyolu" in metin and "vatandas.kgm.gov.tr/Toll" in metin
    telegram.take()
    # Aynı fark sonraki denetimlerde yeniden bildirilmez
    run_once(cfg, now=T0 + timedelta(days=2, hours=1), transport=kgm.transport, notify_client=telegram.client)
    assert not any("DOĞRULUK" in m for m in telegram.texts())


def test_gecici_fark_bildirilmez(cfg, telegram):
    store = hazirla(cfg)
    kgm = KgmSitesi()
    _her_yerde_sapma(kgm)
    run_once(cfg, now=T0, transport=kgm.transport, notify_client=telegram.client)
    kgm.sapma.clear()   # KGM ertesi gün düzeldi (ör. sorgu veritabanı geç güncellendi)
    run_once(cfg, now=T0 + timedelta(hours=25), transport=kgm.transport, notify_client=telegram.client)
    assert not any("DOĞRULUK" in m for m in telegram.texts())
    st = store.read("state.json", {})["_denetim"]
    assert st["sonuc"]["ayni"] == 6 and "teyit" not in st


def test_takipteki_bosalan_hucre_atlanir():
    import random

    o = tablo()["otoyollar"][0]
    adlar = {"izmir-cesme": {ucret_tablosu._ad_anahtari(a): buyuk(a) for a in ADLAR[:4]}}
    o["ucret"][2][0] = None   # yön kısıtıyla boşaltılmış hücre
    takip = [{"otoyol": "izmir-cesme", "giris": "Çeşme", "cikis": "Karaburun", "sinif": 1},
             {"otoyol": "izmir-cesme", "giris": "Çeşme", "cikis": "Alaçatı", "sinif": 9}]
    ornekler = denetim.ornekle([o], adlar, 3, random.Random(1), takip)
    assert all((x["giris"], x["cikis"]) != ("Çeşme", "Karaburun") for x in ornekler)
    assert all(1 <= x["sinif"] <= 6 for x in ornekler) and len(ornekler) == 3


def test_yanitsiz_sorgular_denetimi_kisa_keser(cfg, telegram):
    store = hazirla(cfg)
    kgm = KgmSitesi()
    eski = kgm.handler

    sorgu = []

    def asili(request):
        if request.method == "POST" and str(request.url) == denetim.GONDER:
            sorgu.append(1)
            raise httpx.ReadTimeout("zaman aşımı", request=request)
        return eski(request)
    kgm.handler = asili
    rep = run_once(cfg, now=T0, transport=kgm.transport, notify_client=telegram.client)
    assert any("üst üste 2 kez yanıt vermedi" in n for n in rep.notes), rep.notes
    assert len(sorgu) == 2   # yeniden deneme yok; iki yanıtsız sorgudan sonra bırakılır
    assert store.read("state.json", {})["_denetim"]["hata"]


def test_cogunlukla_belirsiz_denetim_basarisiz_sayilir(cfg, telegram):
    store = hazirla(cfg)
    kgm = KgmSitesi()
    eski = kgm.handler

    def bozuk_yanit(request):
        r = eski(request)
        if request.method == "POST" and str(request.url) == denetim.GONDER:
            return httpx.Response(200, text="<html><body>Bakım çalışması</body></html>")
        return r
    kgm.handler = bozuk_yanit
    rep = run_once(cfg, now=T0, transport=kgm.transport, notify_client=telegram.client)
    assert any("çoğundan ücret okunamadı" in n for n in rep.notes), rep.notes
    st = store.read("state.json", {})["_denetim"]
    assert "son_basari" not in st and st["hata"]


def test_yururluge_girmemis_tarife_denetlenmez(cfg, telegram):
    store = hazirla(cfg, gecerlilik="2027-01-01T00:00:00+03:00")
    kgm = KgmSitesi()
    run_once(cfg, now=T0, transport=kgm.transport, notify_client=telegram.client)
    assert kgm.istekler == []
    assert store.read("panel.json", {})["denetim"]["ertelendi"] == {"yururluk": "2027-01-01T00:00:00+03:00"}
    # Yürürlükten sonra 2 gün pay: KGM sorgusunun güncellenmesi beklenir
    run_once(cfg, now=datetime(2027, 1, 1, 0, 30, tzinfo=TZ), transport=kgm.transport, notify_client=telegram.client)
    assert kgm.istekler == []
    run_once(cfg, now=datetime(2027, 1, 3, 0, 30, tzinfo=TZ), transport=kgm.transport, notify_client=telegram.client)
    assert kgm.istekler


def test_sorgu_uzun_sure_yapilamazsa_bir_kez_uyarir(cfg, telegram):
    store = hazirla(cfg)
    kgm = KgmSitesi()
    kgm.bozuk = True
    rep = run_once(cfg, now=T0, transport=kgm.transport, notify_client=telegram.client)
    assert any("Doğruluk denetimi yapılamadı" in n for n in rep.notes)
    assert telegram.texts() == []
    # Hata varken 3 saatte bir yeniden denenir; 2 gün dolunca teknik gruba bir kez uyarı
    n = len(kgm.istekler)
    run_once(cfg, now=T0 + timedelta(hours=2), transport=kgm.transport, notify_client=telegram.client)
    assert len(kgm.istekler) == n
    run_once(cfg, now=T0 + timedelta(hours=3, minutes=1), transport=kgm.transport, notify_client=telegram.client)
    assert len(kgm.istekler) > n
    run_once(cfg, now=T0 + timedelta(hours=47), transport=kgm.transport, notify_client=telegram.client)
    assert not any("YAPILAMIYOR" in m for m in telegram.texts())
    for gun in range(2, 16):
        run_once(cfg, now=T0 + timedelta(days=gun, minutes=1), transport=kgm.transport, notify_client=telegram.client)
    uyarilar = [m for m in telegram.sent if "DOĞRULUK DENETİMİ YAPILAMIYOR" in m["text"]]
    assert len(uyarilar) == 1 and uyarilar[0]["chat_id"] == "-200"
    # Düzelince hata kaydı temizlenir
    kgm.bozuk = False
    run_once(cfg, now=T0 + timedelta(days=17), transport=kgm.transport, notify_client=telegram.client)
    st = store.read("state.json", {})["_denetim"]
    assert "hata" not in st and st["sonuc"]["ayni"] == 6


def test_yapilamayan_denetim_ozet_epostasinda_yazar(cfg):
    from radar import notify
    state = {"_denetim": {"hata": "aktarıcı 502", "hata_baslangic": to_iso(T0)}}
    assert denetim.sorun(state, T0 + timedelta(hours=23)) is None
    an = T0.replace(hour=9) + timedelta(days=3)
    ek = [denetim.sorun(state, an)]
    [ozet] = [m for m in notify.plan(cfg, {}, [], [], {}, {f"haftalik:{an.isocalendar()[0]}-{an.isocalendar()[1]:02d}": "x"}, an,
                                     ek_sorunlar=ek) if m.channels]
    assert "saattir yapılamıyor (aktarıcı 502)" in ozet.plain
    assert "1 kaynak okunamıyor" in ozet.email_html and "Doğruluk denetimi" in ozet.email_html
    assert "Tüm kaynaklar okunuyor" not in ozet.email_html
    assert denetim.sorun({"_denetim": {"sonuc": {}}}, an) is None


def test_acilistaki_tek_kopukluk_denetimi_dusurmez(cfg, telegram):
    store = hazirla(cfg)
    kgm = KgmSitesi()
    eski, kopan = kgm.handler, set()

    def kopuk(request):
        url = str(request.url)
        if url in (denetim.SORGU, denetim.GISELER) and url not in kopan:
            kopan.add(url)
            raise httpx.ConnectError("aktarıcı 502", request=request)
        return eski(request)
    kgm.handler = kopuk
    run_once(cfg, now=T0, transport=kgm.transport, notify_client=telegram.client)
    st = store.read("state.json", {})["_denetim"]
    assert len(kopan) == 2 and "hata" not in st and st["sonuc"]["ayni"] == 6


def test_kapali_ayarla_hic_sorulmaz(cfg, telegram):
    hazirla(cfg)
    cfg.settings.denetim = False
    kgm = KgmSitesi()
    run_once(cfg, now=T0, transport=kgm.transport, notify_client=telegram.client)
    assert kgm.istekler == []
    assert json.dumps(Store(cfg.data_dir).read("panel.json", {}).get("denetim")) == "null"
