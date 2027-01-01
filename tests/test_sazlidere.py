"""Sazlıdere Köprüsü henüz açılmadı: yalnızca ücret haberleri izlenir, panelde geçiş olarak görünmez."""

from datetime import datetime

import pytest

from radar.matching import KIND_PRICE, Matcher
from radar.panel import build
from radar.timeutil import TZ

CID = "sazlidere"


def test_panelde_gecis_olarak_gorunmez(cfg):
    panel = build(cfg, events={}, rules={}, crossings_data={}, state={}, health={},
                  now=datetime(2027, 1, 1, 15, tzinfo=TZ), last_run=None)
    assert CID not in [c["id"] for c in panel["crossings"]]
    assert panel["names"][CID] == "Sazlıdere Köprüsü"  # kaydı açılırsa adı yazılabilsin
    src = next(s for s in cfg.sources if s.id == "haber-sazlidere-bing")
    assert src.enabled and src.tier == "haber" and src.yalniz == [CID]


@pytest.mark.parametrize("baslik, ilgili", [
    ("Sazlıdere Köprüsü'nün geçiş ücreti belli oldu", True),
    ("Sazlıdere Köprüsü için ücret tarifesi açıklandı", True),
    ("Sazlıdere Köprüsü'nde iki yaka tabliye montajıyla 30 metre sonra birleşecek", False),
    ("Sazlıdere Köprüsü (4. köprü) nerede, ne zaman açılacak? İşte son hali", False),
])
def test_yalnizca_ucret_haberi_ilgili(cfg, baslik, ilgili):
    c = Matcher(cfg.crossings, cfg.generic_phrases).classify(baslik)
    assert (c is not None) == ilgili
    if ilgili:
        assert c.kind == KIND_PRICE and c.crossings == [CID]


def test_bayram_kararinda_haric_sayilmaz(cfg):
    m = Matcher(cfg.crossings, cfg.generic_phrases)
    haric = m.find_excluded("Yap-işlet-devret modeliyle yapılan köprüler hariç olmak üzere otoyollar ücretsiz olacak.")
    assert "osmangazi" in haric and "gocek-tuneli" in haric and CID not in haric
