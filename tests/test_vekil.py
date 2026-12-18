"""Aktarıcı (vekil) taşıyıcısı: KGM ve Avrasya istekleri Cloudflare aktarıcısına gider, diğerleri doğrudan."""

import httpx
import pytest

from radar.fetch import Fetcher, FetchError, VekilTransport, vekil_transport_ortamdan

VEKIL = "https://vekil.ornek.workers.dev/"


def _fetcher(isleyici):
    gorulen = []

    def kaydet(istek):
        gorulen.append(istek)
        return isleyici(istek)

    tasiyici = VekilTransport(VEKIL, "a" * 40, ic=httpx.MockTransport(kaydet))
    return Fetcher("test", min_delay=0, retries=0, respect_robots=False, transport=tasiyici), gorulen


def test_izinli_site_aktaricidan_gecer():
    def isleyici(istek):
        assert str(istek.url) == VEKIL
        assert istek.headers["x-vekil-hedef"] == "https://www.kgm.gov.tr/Sayfalar/Duyurular.aspx?a=1"
        assert istek.headers["x-vekil-anahtar"] == "a" * 40
        assert istek.headers["if-none-match"] == '"e1"'
        return httpx.Response(200, headers={"content-type": "text/html; charset=utf-8", "etag": '"e2"'},
                              content="Duyurular ğüş".encode())

    f, gorulen = _fetcher(isleyici)
    r = f.get("https://www.kgm.gov.tr/Sayfalar/Duyurular.aspx?a=1", etag='"e1"')
    assert r.status == 200 and r.text == "Duyurular ğüş" and r.headers["etag"] == '"e2"'
    assert r.final_url == "https://www.kgm.gov.tr/Sayfalar/Duyurular.aspx?a=1"
    assert len(gorulen) == 1


def test_post_govdesi_aktarilir():
    def isleyici(istek):
        assert istek.method == "POST" and istek.headers["x-vekil-hedef"] == "https://vatandas.kgm.gov.tr/Toll"
        assert istek.content == b"giris=1&cikis=2"
        return httpx.Response(200, content=b"ok")

    f, _ = _fetcher(isleyici)
    assert f.post("https://vatandas.kgm.gov.tr/Toll", data={"giris": "1", "cikis": "2"}).content == b"ok"


def test_yonlendirme_yine_aktaricidan_izlenir():
    def isleyici(istek):
        hedef = istek.headers["x-vekil-hedef"]
        if hedef.endswith("/eski"):
            return httpx.Response(302, headers={"location": "/yeni"})
        assert hedef == "https://www.avrasyatuneli.com/yeni"
        return httpx.Response(200, content=b"yeni")

    f, gorulen = _fetcher(isleyici)
    r = f.get("https://www.avrasyatuneli.com/eski")
    assert r.content == b"yeni" and r.final_url == "https://www.avrasyatuneli.com/yeni"
    assert len(gorulen) == 2


def test_diger_siteler_dogrudan_gider():
    def isleyici(istek):
        assert str(istek.url) == "https://www.uab.gov.tr/haberler/"
        assert "x-vekil-anahtar" not in istek.headers
        return httpx.Response(200, content=b"uab")

    f, _ = _fetcher(isleyici)
    assert f.get("https://www.uab.gov.tr/haberler/").content == b"uab"


def test_aktarici_hatasi_gercek_nedeni_gosterir():
    def isleyici(istek):
        return httpx.Response(502, headers={"x-vekil-hata": "1"}, content="Hedefe ulaşılamadı: zaman aşımı".encode())

    f, _ = _fetcher(isleyici)
    with pytest.raises(FetchError, match="aktarıcı 502: Hedefe ulaşılamadı"):
        f.get("https://www.kgm.gov.tr/")


def test_ortam_degiskenleri(monkeypatch):
    monkeypatch.delenv("VEKIL_URL", raising=False)
    monkeypatch.delenv("VEKIL_ANAHTAR", raising=False)
    assert vekil_transport_ortamdan() is None
    monkeypatch.setenv("VEKIL_URL", VEKIL)
    assert vekil_transport_ortamdan() is None  # anahtar yoksa doğrudan
    monkeypatch.setenv("VEKIL_ANAHTAR", "b" * 40)
    t = vekil_transport_ortamdan()
    assert isinstance(t, VekilTransport) and t.vekil_url == VEKIL
    t.close()
    monkeypatch.setenv("VEKIL_URL", "http://duz.ornek/")
    with pytest.raises(ValueError):
        vekil_transport_ortamdan()
