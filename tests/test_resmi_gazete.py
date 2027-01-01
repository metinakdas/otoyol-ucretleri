"""Resmî Gazete izleme: içindekiler sayfasının okunması, ilgili maddelerin seçilmesi, kayıt ve bildirimler.
Sahte siteyle, internete çıkmadan."""

from datetime import date, datetime, timedelta

import pytest

from radar import resmi_gazete as rg
from radar.pipeline import run_once
from radar.store import Store
from radar.timeutil import TZ

SITE = "https://www.resmigazete.gov.tr"


def t(*a):
    return datetime(*a, tzinfo=TZ)


def fihrist(items: list[tuple[str, str, str]]) -> str:
    """items: (bölüm alt başlığı, dosya adı, başlık). Gerçek sayfanın yapısıyla aynı."""
    parts = ["<html><body><div id=\"html-content\" class=\"html-content\">",
             "<div class=\"card-title html-title\" tabindex='0'> YÜRÜTME VE İDARE BÖLÜMÜ </div>"]
    son_tur = None
    for tur, dosya, baslik in items:
        if tur != son_tur:
            parts.append(f"<div class=\"html-subtitle\" tabindex='0'> {tur} </div>")
            son_tur = tur
        yol = f"/ilanlar/eskiilanlar/{dosya}" if tur == "İLAN" else f"/eskiler/{dosya}"
        parts.append(f'<div class="fihrist-item mb-1"><a href="{SITE}{yol}" data-modal="True">–– {baslik}</a></div>')
    parts.append("</div></body></html>")
    return "".join(parts)


def gunluk(gun: date, n: int = 2) -> list[tuple[str, str, str]]:
    d = gun.strftime("%Y%m%d")
    return [("YÖNETMELİK", f"{gun:%Y/%m}/{d}-{i}.htm", f"Örnek Üniversitesi {i}. Yönetmeliği") for i in range(1, n + 1)]


def test_maddeler_tarih_damgasi_ve_ilanlar():
    gun = date(2026, 12, 10)
    sayfa = fihrist([
        ("CUMHURBAŞKANI KARARI", "2026/12/20261210-1.pdf", "Bazı Otoyol ve Köprülerin Özelleştirme Kapsamına Alınması"),
        ("YÖNETMELİK", "2026/12/20261210-2.htm", "Bir Yönetmelik"),
        ("İLAN", "2026/12/20261210-3.htm", "a - Artırma, Eksiltme ve İhale İlânları"),
        # Olmayan sayı istenince site bugünün sayısını verir: başka tarihli maddeler alınmaz
        ("YÖNETMELİK", "2026/12/20261209-4.htm", "Başka Günün Maddesi"),
    ])
    out = rg.maddeler(sayfa, gun)
    assert [m.baslik for m in out] == ["Bazı Otoyol ve Köprülerin Özelleştirme Kapsamına Alınması", "Bir Yönetmelik"]
    assert out[0].tur == "CUMHURBAŞKANI KARARI" and out[0].bolum == "YÜRÜTME VE İDARE BÖLÜMÜ"
    assert out[0].url == f"{SITE}/eskiler/2026/12/20261210-1.pdf"
    assert rg.maddeler(sayfa, date(2026, 12, 11)) == []
    # Mükerrer: yalnızca M1 damgalı maddeler
    muk = fihrist([("CUMHURBAŞKANI KARARI", "2026/12/20261210M1-1.pdf", "Mükerrer Karar")])
    assert [m.baslik for m in rg.maddeler(muk, gun, 1)] == ["Mükerrer Karar"]
    assert rg.maddeler(muk, gun) == []
    # Başka siteye giden bağlantı alınmaz
    yabanci = sayfa.replace(f'{SITE}/eskiler/2026/12/20261210-2.htm', "https://kotu.example/20261210-2.htm")
    assert [m.baslik for m in rg.maddeler(yabanci, gun)] == ["Bazı Otoyol ve Köprülerin Özelleştirme Kapsamına Alınması"]


def test_eslesen_basliklar():
    ilgili = {
        "Bazı Otoyol ve Köprülerin Özelleştirme Kapsamına Alınmasına İlişkin Karar": ["otoyol", "köprü"],
        "Avrasya Tüneli İşletme Esasları": ["tünel"],
        "Karayolları Genel Müdürlüğü Ücret Tarifesi Hakkında Tebliğ": ["Karayolları Genel Müdürlüğü + ücret"],
        "Otoyollarda Serbest Geçiş Sistemine İlişkin Yönetmelik": ["otoyol", "serbest geçiş"],
        "Yap-İşlet-Devret Modeliyle Yapılan Kuzey Marmara Otoyolu Hakkında Karar": ["otoyol"],
        "1915 Çanakkale Köprüsüne İlişkin Karar": ["köprü"],
        "Köprülerden Geçişlerde Uygulanacak Esaslar": ["köprü"],
    }
    for baslik, beklenen in ilgili.items():
        assert rg.eslesen(baslik) == beklenen, baslik
    ilgisiz = [
        "Köprübaşı Belediyesi İmar Yönetmeliği",
        "Köprülü Kanyon Milli Parkı Uzun Devreli Gelişme Planı",
        "Karayolları Genel Müdürlüğü Taşınmazları ile Kullanımındaki Alanların İdaresi Hakkında Yönetmelik",
        "Kuzey Marmara Otoyolu Projesi Kapsamında Araziye Girilerek Yol Yapım Çalışmalarının Tamamlanması Amacıyla "
        "Bazı Taşınmazların Karayolları Genel Müdürlüğünce Acele Kamulaştırılmasına İlişkin Karar",
        "Ödeme Hizmetleri Hakkında Yönetmelik",
        # Yap-işlet-devret tek başına aranmaz: liman, havalimanı, enerji projelerini de kapsar
        "Yap-İşlet-Devret Modeli Çerçevesinde Yapılan Liman Projelerine İlişkin Karar",
        "Köprüköy Belediyesi Yönetmeliği",
    ]
    for baslik in ilgisiz:
        assert rg.eslesen(baslik) == [], baslik


BAYRAM_KARARI = ("Ramazan Bayramı Süresince Karayolları Genel Müdürlüğü Sorumluluğundaki Otoyol ve Köprülerden "
                 "Ücretsiz Geçiş Uygulamasına İlişkin Karar")
IPTAL = "Bazı Otoyol ve Köprülerin Özelleştirilmesine İlişkin İhalenin İptali Hakkında Karar"
BAYRAM_METNI = """<html><body><article><h1>KARAR</h1>
<p>Ramazan Bayramı nedeniyle 8 Mart 2027 Pazartesi günü saat 12.00'den 11 Mart 2027 Perşembe günü saat 24.00'e kadar
Karayolları Genel Müdürlüğü sorumluluğundaki otoyol ve köprülerden geçişlerde ücret alınmayacaktır.</p>
</article></body></html>"""
OZELLESTIRME = "Bazı Otoyol ve Köprülerin Özelleştirme Kapsamına Alınmasına İlişkin Karar (Karar Sayısı: 11999)"


class Gazete:
    """Sahte Resmî Gazete: gün → maddeler; mükerrerler ayrı. Olmayan sayı istenince (gerçek site gibi)
    "bugünün" sayısını verir."""

    def __init__(self, web):
        self.web = web
        self.gunler: dict[tuple[date, int], list] = {}
        self.bugun = None

    def koy(self, gun: date, items, mukerrer: int = 0) -> None:
        self.gunler[(gun, mukerrer)] = items

    def yayinla(self, bugun: date) -> None:
        self.bugun = bugun
        yedek = fihrist(self.gunler.get((bugun, 0)) or gunluk(bugun))
        for g in range(-1, 6):
            gun = bugun - timedelta(days=g)
            for m in range(0, 4):
                adres = rg.fihrist_adresi(gun, m)
                items = self.gunler.get((gun, m))
                yayimlandi = gun <= bugun and items is not None
                self.web.html(adres, fihrist(items) if yayimlandi else yedek)


def test_uctan_uca(cfg, web, telegram):
    for s in cfg.sources:
        s.enabled = s.id == "resmi-gazete"
    store = Store(cfg.data_dir)
    gz = Gazete(web)
    d1, d2 = date(2026, 12, 10), date(2026, 12, 11)
    for g in range(0, 5):
        gz.koy(d1 - timedelta(days=g), gunluk(d1 - timedelta(days=g)))

    def tur(when):
        return run_once(cfg, now=when, transport=web.transport, notify_client=telegram.client)

    def mesajlar():   # takvimin "izleme başladı" mesajı bu testin konusu değil
        return [m for m in telegram.take() if "İZLEME BAŞLADI" not in m]

    # 1) İlk tur sessiz: o anki maddeler yalnızca görüldü sayılır
    gz.koy(d1, gunluk(d1) + [("CUMHURBAŞKANI KARARI", "2026/12/20261210-9.pdf", "Eski Otoyol Kararı")])
    gz.yayinla(d1)
    rep = tur(t(2026, 12, 10, 9))
    assert rep.first_run and rep.sources == [("resmi-gazete", "tamam", rep.sources[0][2])]
    assert "başlangıç" in rep.sources[0][2]
    msgs = telegram.take()
    assert len(msgs) == 1 and "KURULUM" in msgs[0]

    # 2) Ertesi gün yayımlanmadan önce: dünün sayısı zaten okundu, bugünkü henüz yok → bildirim yok
    gz.yayinla(d1)
    rep = tur(t(2026, 12, 11, 0, 5))
    assert rep.sources[0][1] == "tamam"
    assert mesajlar() == []

    # 3) Yeni sayı: biri ücretsiz geçiş kararı (kayıt açılır), biri özelleştirme (bilgi bildirimi),
    # biri kamulaştırma (ilgisiz), ayrıca mükerrer sayıda bir bilgi maddesi
    gz.koy(d2, [
        ("CUMHURBAŞKANI KARARI", "2026/12/20261211-1.htm", BAYRAM_KARARI),
        ("CUMHURBAŞKANI KARARI", "2026/12/20261211-2.pdf", OZELLESTIRME),
        ("CUMHURBAŞKANI KARARI", "2026/12/20261211-5.pdf", IPTAL),
        ("CUMHURBAŞKANI KARARI", "2026/12/20261211-3.pdf",
         "Kuzey Marmara Otoyolu Projesi Kapsamında Bazı Taşınmazların Acele Kamulaştırılmasına İlişkin Karar"),
        ("YÖNETMELİK", "2026/12/20261211-4.htm", "Örnek Yönetmelik"),
    ])
    gz.koy(d2, [("YÖNETMELİK", "2026/12/20261211M1-1.htm", "Otoyollar Yönetmeliğinde Değişiklik Yapılmasına Dair Yönetmelik")], 1)
    gz.yayinla(d2)
    web.html(f"{SITE}/eskiler/2026/12/20261211-1.htm", BAYRAM_METNI)
    web.html(f"{SITE}/eskiler/2026/12/20261211M1-1.htm", "<html><body><p>Yönetmelik metni.</p></body></html>")
    web.routes[f"{SITE}/eskiler/2026/12/20261211-2.pdf"] = (200, b"%PDF-1.4 bozuk", "application/pdf")
    rep = tur(t(2026, 12, 11, 3, 10))   # mükerrerler son kontrolden (00:05) 3 saat sonra yeniden denetlenir
    assert rep.sources[0][1] == "tamam", rep.sources
    msgs = mesajlar()
    karar = [m for m in msgs if "KARAR ÇIKTI" in m]
    bilgi = [m for m in msgs if "[RESMÎ GAZETE]" in m]
    assert len(karar) == 1 and "Ramazan Bayramı" in karar[0], msgs
    assert len(bilgi) == 3, msgs
    # İptal başlığı resmî kaynaktan bile olsa bir kaydı kendiliğinden iptal etmez; bilgi olarak gider
    assert any("İhalenin İptali" in m for m in bilgi)
    assert any("Özelleştirme" in m and "11 Aralık 2026 tarihli Resmî Gazete" in m for m in bilgi)
    assert any("Otoyollar Yönetmeliğinde" in m and "mükerrer (1.)" in m for m in bilgi)
    assert not any("Kamulaştırılması" in m for m in msgs)
    assert f"{SITE}/eskiler/2026/12/20261211-2.pdf" in "".join(bilgi)
    events = [e for e in store.load_events().values() if e["kind"] == "ucretsiz_gecis"]
    assert all(e["status"] != "iptal_ertelendi" for e in store.load_events().values())
    assert len(events) == 1 and events[0]["kind"] == "ucretsiz_gecis" and events[0]["status"] == "karar_cikti"
    assert events[0]["effective_from"].startswith("2027-03-08T12:00")

    # 4) Aynı gün yeniden: aynı maddeler ikinci kez bildirilmez; mükerrer 3 saatte bir denetlenir
    istek = len(web.requests)
    rep = tur(t(2026, 12, 11, 3, 40))
    assert mesajlar() == []
    assert not any("mukerrer" in u for u in web.requests[istek:])
    rep = tur(t(2026, 12, 11, 6, 30))
    assert mesajlar() == []
    assert any("mukerrer=2" in u for u in web.requests[istek:])


@pytest.mark.parametrize("gun, bildirilir", [(date(2027, 3, 5), True), (date(2027, 4, 5), False)], ids=["bayram", "olagan"])
def test_bayram_karari_gecisten_soz_etmeyen_baslikla_da_bildirilir(cfg, web, telegram, gun, bildirilir):
    """2024-2026'daki bütün bayram kararları bu başlıkla, metni resim olarak yayımlandı. Aynı başlık yıl boyunca başka
    hizmetler için de çıktığından yalnızca bayramın izleme penceresinde bildirilir."""
    for s in cfg.sources:
        s.enabled = s.id == "resmi-gazete"
    gz = Gazete(web)
    for g in range(0, 5):
        gz.koy(gun - timedelta(days=g), gunluk(gun - timedelta(days=g)))
    dun = gun - timedelta(days=1)
    gz.yayinla(dun)
    run_once(cfg, now=t(dun.year, dun.month, dun.day, 9), transport=web.transport, notify_client=telegram.client)
    telegram.take()
    dosya = f"{gun:%Y/%m}/{gun:%Y%m%d}-9.pdf"
    gz.koy(gun, gunluk(gun) + [("CUMHURBAŞKANI KARARI", dosya, "Kamu Kurum ve Kuruluşlarının Ürettikleri Bazı Mal ve "
                                "Hizmetlerden Ücretsiz veya İndirimli Olarak Faydalanacakların Tespitine İlişkin Karar")])
    gz.yayinla(gun)
    web.routes[f"{SITE}/eskiler/{dosya}"] = (200, b"%PDF-1.4 resim", "application/pdf")
    run_once(cfg, now=t(gun.year, gun.month, gun.day, 9), transport=web.transport, notify_client=telegram.client)
    bilgi = [m for m in telegram.take() if "[RESMÎ GAZETE]" in m]
    assert len(bilgi) == (1 if bildirilir else 0)
    if bildirilir:
        assert "Bayramda köprü ve otoyolların ücretsiz olması bu başlıkla yayımlanır" in bilgi[0] and dosya in bilgi[0]


def test_site_okunamazsa_kaynak_hatasi(cfg, web, telegram):
    for s in cfg.sources:
        s.enabled = s.id == "resmi-gazete"
    rep = run_once(cfg, now=t(2026, 12, 10, 9), transport=web.transport, notify_client=telegram.client)
    assert rep.sources[0][1] == "HATA"


def test_sayfa_yapisi_degisirse_kaynak_hatasi(cfg, web, telegram):
    """Site HTTP 200 ile madde içermeyen bir sayfa (bakım, yeni tasarım) verirse kaynak "tamam" görünmez."""
    for s in cfg.sources:
        s.enabled = s.id == "resmi-gazete"
    for g in range(-1, 6):
        gun = date(2026, 12, 10) - timedelta(days=g)
        for m in range(0, 4):
            web.html(rg.fihrist_adresi(gun, m), "<html><body><h1>Bakım çalışması</h1></body></html>")
    rep = run_once(cfg, now=t(2026, 12, 10, 9), transport=web.transport, notify_client=telegram.client)
    assert rep.sources[0][1] == "HATA" and "sayfa yapısı" in rep.sources[0][2]


def test_yayindaki_kurulumda_yeni_kaynak_sessiz_baslar(cfg, web, telegram):
    """Radar zaten çalışıyorken (state.json var) eklenen kaynak, o anki maddeleri bildirmez."""
    for s in cfg.sources:
        s.enabled = s.id == "resmi-gazete"
    Store(cfg.data_dir).write("state.json", {"baska-kaynak": {}})
    gz = Gazete(web)
    gun = date(2026, 12, 10)
    for g in range(0, 5):
        gz.koy(gun - timedelta(days=g), gunluk(gun - timedelta(days=g)))
    gz.koy(gun, [("CUMHURBAŞKANI KARARI", "2026/12/20261210-1.pdf", OZELLESTIRME)])
    gz.yayinla(gun)
    rep = run_once(cfg, now=t(2026, 12, 10, 9), transport=web.transport, notify_client=telegram.client)
    assert not rep.first_run and "başlangıç" in rep.sources[0][2]
    assert not any("RESMÎ GAZETE" in m for m in telegram.texts())


def test_tur_sonundaki_hata_bulunan_maddeyi_kaybettirmez(cfg, web, telegram):
    for s in cfg.sources:
        s.enabled = s.id == "resmi-gazete"
    gz = Gazete(web)
    d1, d2 = date(2026, 12, 10), date(2026, 12, 11)
    for g in range(0, 5):
        gz.koy(d1 - timedelta(days=g), gunluk(d1 - timedelta(days=g)))
    gz.yayinla(d1)
    run_once(cfg, now=t(2026, 12, 10, 9), transport=web.transport, notify_client=telegram.client)   # başlangıç
    gz.koy(d2, [("CUMHURBAŞKANI KARARI", "2026/12/20261211-2.pdf", OZELLESTIRME)])
    gz.yayinla(d2)
    web.routes[f"{SITE}/eskiler/2026/12/20261211-2.pdf"] = (200, b"%PDF-1.4 bozuk", "application/pdf")
    for m in range(1, 4):   # mükerrer istekleri hata veriyor
        web.error(rg.fihrist_adresi(d1, m))
        web.error(rg.fihrist_adresi(d2, m))
    rep = run_once(cfg, now=t(2026, 12, 11, 9), transport=web.transport, notify_client=telegram.client)
    assert rep.sources[0][1] == "tamam", rep.sources
    assert any("Özelleştirme" in m for m in telegram.texts())


def test_baglantidaki_tirnak_reddedilir():
    # Bağlantıdaki &quot; çözülünce tırnak olur; böyle adres hiç alınmaz (bildirimde href dışına taşmasın)
    sayfa = fihrist([("YÖNETMELİK", "2026/12/20261210-1.htm&quot;onmouseover=x", "Otoyol Yönetmeliği")])
    assert rg.maddeler(sayfa, date(2026, 12, 10)) == []


def test_bildirim_baglantisinda_tirnak_kacislanir():
    from radar.messages import _link

    assert _link('https://www.resmigazete.gov.tr/x" style="a', "Metin") == (
        '<a href="https://www.resmigazete.gov.tr/x&quot; style=&quot;a">Metin</a>')
