"""1 Ocak 2027: KGM zamlı dosyaları eskilerinin üzerine yazdı; radar dosyaları açmadığı hâlde "0 değişiklik" dedi,
ücret tablosu zammı görüp siteyi güncelledi ama bildirim 8,5 saat sonra gitti. Aynısı bir daha olmasın."""

from datetime import datetime

from conftest import FIX
from radar import calendar as cal
from radar.pipeline import run_once
from radar.store import Store
from radar.timeutil import TZ, to_iso
from test_ucret_gecmisi import belge  # noqa: F401 (fixture)
from test_ucret_tablosu import FSM, IZMIR, KMO, KGM_LIST, _setup


def t(*a):
    return datetime(*a, tzinfo=TZ)


Y27 = t(2027, 1, 1)


def _hazirla(cfg, web, telegram):
    """Tablo 31 Aralık 03:06'da, izleyici 11:05'te okumuş: 1 Ocak 03:10'da yalnızca tablonun zamanı gelmiştir."""
    for s in cfg.sources:
        s.enabled = s.id == "kgm-tarifeler"
    cfg.settings.doc_recheck_hours = 24
    _setup(cfg, web)
    _tur(cfg, web, telegram, t(2026, 12, 31, 3, 6))
    store = Store(cfg.data_dir)
    st = store.read("state.json", {})
    for d in st["kgm-tarifeler"]["docs"].values():
        d["checked_at"] = d["opened_at"] = to_iso(t(2026, 12, 31, 11, 5))
    store.write("state.json", st)
    telegram.take()
    return store


def _tur(cfg, web, telegram, an):
    return run_once(cfg, now=an, transport=web.transport, notify_client=telegram.client)


def _zam(web, belge):
    web.pdf(FSM, FIX / "1-15Temmuz-FSM-2027.pdf")
    belge(IZMIR, 1.25, Y27)
    belge(KMO, 1.1, Y27)


def test_tablonun_gordugu_zam_ayni_turda_bildirilir(cfg, web, telegram, belge):  # noqa: F811
    store = _hazirla(cfg, web, telegram)
    _zam(web, belge)
    rep = _tur(cfg, web, telegram, t(2027, 1, 1, 3, 10))
    assert any("3 belge değişti; tarife izleyicisi de aynı turda okudu" in n for n in rep.notes), rep.notes
    zam = [m for m in telegram.take() if "KAÇIRILDI" in m]
    assert len(zam) == 1 and "59,00 TL → <b>72,00 TL</b>" in zam[0]
    fsm = store.read("crossings.json", {})["15-temmuz-sehitler"]["prices"]
    assert fsm[-1]["classes"]["1"] == "72.00" and fsm[-1]["valid_from"] == "2027-01-01T00:00:00+03:00"
    # Sonraki turlarda yinelenmez: izleyicinin kaydı da yenilendi
    for an in (t(2027, 1, 1, 3, 40), t(2027, 1, 1, 5, 10), t(2027, 1, 2, 9)):
        rep = _tur(cfg, web, telegram, an)
        assert not any("aynı turda okudu" in n for n in rep.notes)
        assert not any("KAÇIRILDI" in m or "KARAR" in m for m in telegram.take())


def test_izleyici_o_an_okuyamazsa_sonraki_turda_yeniden_dener(cfg, web, telegram, belge, monkeypatch):  # noqa: F811
    from radar import pipeline
    _hazirla(cfg, web, telegram)
    _zam(web, belge)
    asil = pipeline._tablonun_gordugu

    def kopuk(cfg_, state, health, ctx, report, delay, transport):
        yollar = dict(web.routes)
        web.error(FSM, 500)
        try:
            return asil(cfg_, state, health, ctx, report, delay, transport)
        finally:
            web.routes.update(yollar)
    monkeypatch.setattr(pipeline, "_tablonun_gordugu", kopuk)
    _tur(cfg, web, telegram, t(2027, 1, 1, 3, 10))
    assert not any("72,00" in m for m in telegram.take())
    monkeypatch.setattr(pipeline, "_tablonun_gordugu", asil)
    _tur(cfg, web, telegram, t(2027, 1, 1, 3, 40))
    assert sum("72,00" in m for m in telegram.take()) == 1


def test_bilgi_dosya_acilmadiysa_soyler(cfg, web, telegram):
    store = _hazirla(cfg, web, telegram)
    rep = _tur(cfg, web, telegram, t(2026, 12, 31, 23, 36))
    assert rep.sources[0][2] == "3 tarife belgesi, dosyalar bu turda açılmadı (son açılış 31 Aralık 2026 11:05)"
    src = next(s for s in store.read("panel.json", {})["sources"] if s["id"] == "kgm-tarifeler")
    assert src["files_opened_at"] == to_iso(t(2026, 12, 31, 11, 5))
    rep = _tur(cfg, web, telegram, t(2027, 1, 1, 11, 6))
    assert rep.sources[0][2] == "3 tarife belgesi, 3 dosya açıldı, 0 değişiklik"
    # İnmeyen dosya açılmış sayılmaz
    web.error(FSM, 500)
    _tur(cfg, web, telegram, t(2027, 1, 2, 12))
    src = next(s for s in store.read("panel.json", {})["sources"] if s["id"] == "kgm-tarifeler")
    assert src["files_opened_at"] == to_iso(t(2027, 1, 1, 11, 6))


def test_yilbasinda_yeni_tarife_yoksa_bir_kez_uyarir(cfg, web, telegram, belge):  # noqa: F811
    _hazirla(cfg, web, telegram)
    _tur(cfg, web, telegram, t(2027, 1, 1, 2, 40))
    assert not any("GÖRÜLMEDİ" in m for m in telegram.take())
    _tur(cfg, web, telegram, t(2027, 1, 1, 3, 10))
    [uyari] = [m for m in telegram.take() if "GÖRÜLMEDİ" in m]
    assert "3 tarife belgesinden hiçbirinde yeni ücret yok" in uyari and "2027 yılbaşı" in uyari
    _tur(cfg, web, telegram, t(2027, 1, 1, 6))
    assert not any("GÖRÜLMEDİ" in m for m in telegram.take())


def test_yilbasi_uyarisi_yalniz_eski_belgeleri_sayar(cfg):
    def belge_(ad, gecerlilik, **ek):
        return {"title": ad, "effective_from": gecerlilik and to_iso(gecerlilik), "checked_at": to_iso(Y27), **ek}

    docs = {"a": belge_("1- Köprüler", Y27), "b": belge_("2- Osmangazi", t(2026, 7, 1)),
            "c": belge_("3- Kalkan", t(2026, 1, 1), removed_at=to_iso(Y27)), "d": belge_("4- Tarihsiz", None)}
    state = {"kgm-tarifeler": {"docs": docs}}
    [m] = cal.mesajlar(cfg, state, {}, t(2027, 1, 1, 3))
    assert "3 tarife belgesinden 1 tanesi hâlâ eski tarihli" in m.plain and "- 2- Osmangazi" in m.plain
    assert "Kalkan" not in m.plain and m.channels == ("telegram", "email")
    assert cal.mesajlar(cfg, state, {m.key: "x"}, t(2027, 1, 1, 4)) == []       # bir kez
    assert cal.mesajlar(cfg, state, {}, t(2027, 1, 4, 1)) == []                  # üç günden sonra gitmez
    docs["b"]["effective_from"] = to_iso(Y27)
    assert cal.mesajlar(cfg, state, {}, t(2027, 1, 1, 3)) == []                  # hepsi yeni
