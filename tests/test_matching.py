import pytest

from radar.matching import KIND_FREE, KIND_PRICE, Matcher


def matcher(cfg):
    return Matcher(cfg.crossings, cfg.generic_phrases)


def test_aliases(cfg):
    m = matcher(cfg)
    assert m.find_crossings("Boğaziçi Köprüsü'nde yeni dönem") == ["15-temmuz-sehitler"]
    assert m.find_crossings("3. Köprü ve Avrasya Tüneli") == ["yavuz-sultan-selim", "avrasya-tuneli"]
    assert m.find_crossings("1915 Çanakkale Köprüsü") == ["1915-canakkale"]
    # Bölüm adı geçiş adı değildir
    assert m.find_crossings("Kuzey Marmara bölgesinde yağış") == []


def test_classify_free_passage(cfg):
    c = matcher(cfg).classify("Kurban Bayramı'nda köprü ve otoyollar ücretsiz olacak")
    assert c.kind == KIND_FREE and c.generic and not c.cancel


def test_classify_price(cfg):
    c = matcher(cfg).classify("Avrasya Tüneli geçiş ücretlerine zam")
    assert c.kind == KIND_PRICE and c.crossings == ["avrasya-tuneli"]


def test_classify_ignores_unrelated(cfg):
    m = matcher(cfg)
    assert m.classify("Bayramda toplu taşıma ücretsiz") is None  # köprü/otoyol yok
    assert m.classify("Köprü ve otoyollarda bakım çalışması") is None  # ücret yok
    assert m.classify("Köprü ve otoyollarda geçiş ücreti ödemeyenlere ceza") is None  # ceza haberi


@pytest.mark.parametrize("baslik", [
    # Bayramdan sonraki kullanım sayıları
    "Bayramda ücretsiz köprü ve otoyollardan 15 milyon araç geçti",
    "Kurban Bayramı'nda köprü ve otoyollardan 9 milyon araç ücretsiz geçiş yaptı",
    "Vatandaşlarımız bayram boyunca köprü ve otoyolları ücretsiz kullandı",
    "Bayramda köprü ve otoyolları ücretsiz kullanan araç sayısı 20 milyonu geçti",
    # Soru
    "Bayramda köprü ve otoyollar ücretsiz mi?",
    "Avrasya Tüneli bayramda ücretsiz olacak mı",
    "Bayramda Avrasya Tüneli ücretsiz mi? Avrasya Tüneli geçiş ücreti var mı?",
    "Avrasya Tüneli bayramda ücretsiz mi, bedava mı? İşte açıklama",
    # Olumsuz
    "Yılbaşında köprü ve otoyollar ücretsiz değil",
    "Avrasya Tüneli'nde bayramda ücretsiz geçiş yok",
    "Avrasya Tüneli ücretsiz geçiş kapsamında değil",
    # Zam olmadığını söyleyenler
    "Köprü ve otoyol geçiş ücretlerine zam yapıldığı iddiası doğru değildir",
    "Bakanlıktan köprü ve otoyol zammı iddialarına yalanlama",
    "Köprü ve otoyol ücretlerine zam yapılmayacak",
    # "zaman" zam değildir
    "Avrasya Tüneli 285 milyon saat zaman kazandırdı",
    "Avrasya Tüneli bayramda ücretsiz geçiş kapsamı dışında",
])
def test_karar_olmayan_basliklar_sayilmaz(cfg, baslik):
    assert matcher(cfg).classify(baslik) is None


@pytest.mark.parametrize("baslik, tur", [
    ("Ramazan Bayramı'nda köprü ve otoyollar ücretsiz", KIND_FREE),
    ("Bakan açıkladı: Köprü ve otoyollar 9 gün ücretsiz olacak", KIND_FREE),
    ("Bayram tatilinde köprü ve otoyollardan ücret alınmayacak", KIND_FREE),
    ("Bayramda köprü ve otoyollar ücretsiz, Avrasya Tüneli ücretsiz değil", KIND_FREE),
    ("Geçen bayram 15 milyon vatandaşımız yararlandı, köprü ve otoyollar yine ücretsiz olacak", KIND_FREE),
    ("Bayramda ücretsiz mi? Köprü ve otoyollar bayram boyunca ücretsiz", KIND_FREE),
    ("Araç sahiplerine müjde: bayramda ücretsiz köprü ve otoyol uygulaması hayata geçti", KIND_FREE),
    ("Köprü ve otoyol geçiş ücretlerine yüzde 25 zam", KIND_PRICE),
    ("Avrasya Tüneli geçiş ücreti ne kadar oldu? 2027 zamlı tarife", KIND_PRICE),
    ("Avrasya Tüneli geçiş ücreti ne kadar, kaç TL?", KIND_PRICE),
    ("Avrasya Tüneli'ne zam geldi, köprü ve otoyollara zam yok", KIND_PRICE),
    ("Köprü ve otoyollarda yeni ücretler yürürlükte", KIND_PRICE),
])
def test_gercek_karar_basliklari_kaybolmaz(cfg, baslik, tur):
    assert matcher(cfg).classify(baslik).kind == tur


def test_gecis_adi_vermeyen_ucretsiz_ulasim_basligi(cfg):
    """Bakanlık bayram kararını böyle duyurur; köprü ve otoyollar yalnızca haberin metninde geçer."""
    m = matcher(cfg)
    assert m.free_title("RAMAZAN BAYRAMI’NDA ÜCRETSİZ ULAŞIM 18 Mart 2026")
    for baslik in ("Bayramda ücretsiz ulaşım olacak mı?", "Kurban Bayramı'nda köprü ve otoyollar ücretsiz", "Bayram trafiğine yakın takip"):
        assert not m.free_title(baslik), baslik


def test_kapsam_ucretsiz_denen_cumlelerden_okunur(cfg):
    m = matcher(cfg)
    metin = ("Karayolları Genel Müdürlüğü işletmesindeki otoyollar ile Fatih Sultan Mehmet Köprüsü bayramda ücretsiz olacak. "
             "Osmangazi Köprüsü'nde geçişler her zamanki ücretle sürecek.")
    assert m.free_scope(metin) == (["fatih-sultan-mehmet"], True)
    # Yalnızca raylı sistemler ücretsizse köprü ve otoyollar için karar yoktur
    rayli = "Marmaray ve Başkentray bayramda ücretsiz olacak. Köprü ve otoyollarda bakım çalışmaları sürüyor."
    assert m.free_scope(rayli) is None and m.classify_free_body("Bayramda ücretsiz ulaşım", rayli) is None


def test_classify_with_source_default(cfg):
    c = matcher(cfg).classify("Yeni ücret tarifesi açıklandı", default_crossings=["avrasya-tuneli"])
    assert c.kind == KIND_PRICE


def test_cancel_in_title(cfg):
    c = matcher(cfg).classify("Köprü ve otoyol zammı ertelendi")
    assert c.cancel and c.kind == KIND_PRICE


def test_excluded_yid(cfg):
    text = ("Bayram boyunca KGM'nin işlettiği köprü ve otoyollar ücretsiz olacak. "
            "Yap-işlet-devret modeliyle yapılan Yavuz Sultan Selim Köprüsü ve Osmangazi Köprüsü'nde uygulanmayacak.")
    excluded = matcher(cfg).find_excluded(text)
    for cid in ("yavuz-sultan-selim", "osmangazi", "1915-canakkale", "avrasya-tuneli"):
        assert cid in excluded
    assert "15-temmuz-sehitler" not in excluded


def test_document_mapping(cfg):
    m = matcher(cfg)
    ids = lambda text, url: [c.id for c in m.crossings_for_document(text, url)]
    base = "https://www.kgm.gov.tr/SiteCollectionDocuments/KGMdocuments/Otoyollar/OtoyolKopruUcret/2026Gecis_Ucret/"
    assert ids("1- 15 Temmuz Şehitler ve Fatih Sultan Mehmet Köprüleri Geçiş Ücretleri Tarifesi", base + "1-15Temmuz-FSM.pdf") == [
        "15-temmuz-sehitler", "fatih-sultan-mehmet"]
    assert ids("3- Yavuz Sultan Selim Köprüsü", base + "3-YSSKoprusu.pdf") == ["yavuz-sultan-selim"]
    assert ids("13- Yavuz Sultan Selim Köprüsü ve Kuzey Çevre Otoyolu", base + "13-YSSKuzeyCevreYolu.pdf") == []
    assert ids("12- Gebze-Orhangazi-İzmir Otoyolu", base + "12-Gebze-Orhangazi-Izmir.pdf") == []
    assert ids("4- 1915 Çanakkale Köprüsü", base + "4-1915Canakkale.pdf") == ["1915-canakkale"]
    assert ids("18- Malkara-Çanakkale Otoyolu", base + "18-Malkara-Canakkale.pdf") == []
    # KGM'nin gerçek başlığı köprünün adını da içerir; otoyol ücretleri köprü ücreti sayılmamalı
    assert ids("18- Malkara - Çanakkale (1915 Çanakkale Köprürüsü dahil) Otoyolu Geçiş Ücretleri",
               base + "18-Malkara-Canakkale.pdf") == []
