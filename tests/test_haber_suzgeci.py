"""Genel haber akışları (AA, TRT): "yalniz" süzgeci yalnızca Avrasya Tüneli'nin adı geçen ücret haberlerini alır."""

from datetime import datetime, timedelta

from radar.collectors import Context, collect_rss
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
