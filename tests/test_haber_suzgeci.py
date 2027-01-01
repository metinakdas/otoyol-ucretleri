"""Genel haber akışları (AA, TRT): "yalniz" süzgeci yalnızca Avrasya Tüneli'nin adı geçen ücret haberlerini alır."""

from datetime import datetime, timedelta

import pytest

from radar.collectors import Context, clean_title, collect_rss
from radar.fetch import Fetcher
from radar.matching import Matcher
from radar.timeutil import TZ

URL = "https://www.aa.com.tr/tr/rss/default?cat=guncel"


def _rss(basliklar, simdi):
    tarih = (simdi - timedelta(hours=1)).strftime("%a, %d %b %Y %H:%M:%S +0300")
    ogeler = "".join(
        f"<item><title>{b}</title><link>https://www.aa.com.tr/tr/{i}</link><guid>{i}</guid>"
        f"<pubDate>{tarih}</pubDate></item>" for i, b in enumerate(basliklar)
    )
    return f'<?xml version="1.0"?><rss version="2.0"><channel><title>AA</title>{ogeler}</channel></rss>'


def test_yalniz_avrasya_ucret_haberleri_gecer(cfg, web):
    src = next(s for s in cfg.sources if s.id == "haber-avrasya-aa-guncel")
    assert src.enabled and src.yalniz == ["avrasya-tuneli"] and not src.crossings
    assert not next(s for s in cfg.sources if s.id == "avrasya-ucretler").enabled

    simdi = datetime.now(TZ)
    fetcher = Fetcher(cfg.settings.user_agent, min_delay=0, respect_robots=False, transport=web.transport)
    ctx = Context(cfg=cfg, matcher=Matcher(cfg.crossings, cfg.generic_phrases), fetcher=fetcher, now=simdi,
                  crossings_data={})
    st: dict = {}
    web.html(URL, _rss(["Eski haber"], simdi))
    collect_rss(src, st, ctx)  # ilk tur: başlangıç kaydı

    web.html(URL, _rss([
        "Eski haber",
        "Avrasya Tüneli geçiş ücretlerine yeni yılda zam geldi",
        "Osmangazi Köprüsü geçiş ücretine zam",
        "Köprü ve otoyol geçiş ücretlerine yüzde 25 zam",
        "Avrasya Tüneli'nde sürdürülebilirlik raporu yayımlandı",
    ], simdi))
    sonuc = collect_rss(src, st, ctx)
    assert [c.title for c in sonuc.candidates] == ["Avrasya Tüneli geçiş ücretlerine yeni yılda zam geldi"]
    assert sonuc.candidates[0].crossings == ["avrasya-tuneli"]


BING = "https://www.bing.com/news/search?q=%22Avrasya+T%C3%BCneli%22&format=rss&mkt=tr-TR"


def _bing(tid, simdi):
    tarih = (simdi - timedelta(hours=1)).strftime("%a, %d %b %Y %H:%M:%S GMT")
    oge = ("<item><title>Avrasya Tüneli geçiş ücretine zam</title>"
           f"<link>http://www.bing.com/news/apiclick.aspx?ref=FexRss&amp;aid=&amp;tid={tid}"
           "&amp;url=https%3a%2f%2fwww.ornekhaber.com.tr%2favrasya-zam&amp;c=1</link>"
           f"<pubDate>{tarih}</pubDate><News:Source>ornekhaber</News:Source></item>")
    return ('<?xml version="1.0"?><rss version="2.0" xmlns:News="https://www.bing.com/news/search?q=&amp;format=RSS">'
            f"<channel><title>Bing</title>{oge}</channel></rss>")


def test_bing_baglantisi_cozulur_ve_her_turda_yeni_sayilmaz(cfg, web):
    src = next(s for s in cfg.sources if s.id == "haber-avrasya-bing")
    simdi = datetime.now(TZ)
    fetcher = Fetcher(cfg.settings.user_agent, min_delay=0, respect_robots=False, transport=web.transport)
    ctx = Context(cfg=cfg, matcher=Matcher(cfg.crossings, cfg.generic_phrases), fetcher=fetcher, now=simdi,
                  crossings_data={})
    st: dict = {"seen": ["baslangic"]}  # başlangıç kaydı geçilmiş say
    web.html(BING, _bing("aaa111", simdi))
    ilk = collect_rss(src, st, ctx).candidates
    assert len(ilk) == 1
    assert ilk[0].url == "https://www.ornekhaber.com.tr/avrasya-zam" and ilk[0].publisher == "ornekhaber"

    web.html(BING, _bing("bbb222", simdi))  # Bing her istekte farklı tid verir
    assert collect_rss(src, st, ctx).candidates == []


def test_aygm_kaynagi_tanimli(cfg):
    src = next(s for s in cfg.sources if s.id == "aygm-haberler")
    assert src.enabled and src.type == "liste" and src.tier == "resmi"


@pytest.mark.parametrize("baslik, beklenen", [
    ("RAMAZAN BAYRAMI’NDA ÜCRETSİZ ULAŞIM 07 Mart 2027", "RAMAZAN BAYRAMI’NDA ÜCRETSİZ ULAŞIM"),
    ("Köprüler bayramda ücretsiz olacak 07.03.2027", "Köprüler bayramda ücretsiz olacak"),
    ("Köprüler ücretsiz: 8 Mart 2027", "Köprüler ücretsiz: 8 Mart 2027"),            # gelecekteki tarih yayın tarihi olamaz
    ("Köprüler ücretsiz: 4-6 Mart 2027", "Köprüler ücretsiz: 4-6 Mart 2027"),        # aralığın sonu
    ("15 Temmuz Şehitler Köprüsü ücretsiz", "15 Temmuz Şehitler Köprüsü ücretsiz"),
    ("Otoyol ücretleri 1 Mart 2027 itibarıyla değişti", "Otoyol ücretleri 1 Mart 2027 itibarıyla değişti"),
])
def test_basligin_sonundaki_yayin_tarihi_atilir(baslik, beklenen):
    """Bakanlığın haber listesinde başlığın sonunda yayın tarihi durur; bildirimde kararın başlangıcı sanılmasın."""
    assert clean_title(baslik, datetime(2027, 3, 7, 10, tzinfo=TZ)) == beklenen
