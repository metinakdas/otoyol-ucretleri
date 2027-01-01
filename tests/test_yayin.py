"""Siteyi yayımlayan adım (radar.yml): panelin kullandığı her veri dosyası siteye gider, betikler sürüm damgası alır."""

import re
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
AKIS = (KOK / ".github" / "workflows" / "radar.yml").read_text(encoding="utf-8")


def test_panelin_istedigi_veriler_yayimlanir():
    istenen = {d for js in (KOK / "panel").glob("*.js")
               for d in re.findall(r'"data/([\w-]+\.json)"', js.read_text(encoding="utf-8"))}
    yayimlanan = set(re.search(r"for f in ([^;]+); do", AKIS)[1].split())
    assert "ucret-gecmisi.json" in istenen and istenen == yayimlanan


def test_betikler_ve_stil_surum_damgasi_alir():
    """Damgasız dosya tarayıcının önbelleğinden eski gelir ve yeni sayfayla karışır."""
    desen = re.search(r's#(\(src\|href\)=.+?)#\\1=', AKIS)[1].replace('\\"', '"')
    sayfa = (KOK / "panel" / "index.html").read_text(encoding="utf-8")
    damgali = {m[1] for m in re.findall(desen, sayfa)}
    assert damgali == set(re.findall(r'(?:src|href)="([\w-]+\.(?:js|css))"', sayfa))
