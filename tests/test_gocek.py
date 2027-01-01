"""Göcek Tüneli: KGM listesinde olmayan, haberlerden izlenen tünel. 5. sınıfın ücreti yok ama geçişi yasak değil."""

import json
from datetime import datetime
from pathlib import Path

from radar import prices as ledger
from radar.matching import KIND_PRICE, Matcher
from radar.panel import build, crossing_place
from radar.timeutil import TZ

ROOT = Path(__file__).resolve().parent.parent
CID = "gocek-tuneli"


def test_kayit_ve_harita_bilgisi(cfg):
    yer = crossing_place(cfg.crossing(CID))
    assert yer["tur"] == "tunel" and yer["iller"] == ["Muğla"] and yer["bolge"] == "ege"
    assert yer["gecemez_siniflar"] == [] and yer["kisit_notu"] is None and "basından" in yer["ucret_notu"]
    assert CID not in cfg.generic_scope  # bayram kararlarının genel kapsamına girmez (yap-işlet-devret)


def test_ucretler(cfg):
    data = json.loads((ROOT / "data" / "crossings.json").read_text(encoding="utf-8"))
    eski = ledger.entry_at(data, CID, datetime(2026, 12, 31, 23, tzinfo=TZ))
    yeni = ledger.entry_at(data, CID, datetime(2027, 1, 1, 0, 0, tzinfo=TZ))
    assert eski["classes"] == {"1": "75.00", "2": "150.00", "3": "185.00", "4": "300.00", "6": "40.00"}
    assert yeni["classes"] == {"1": "100.00", "2": "200.00", "3": "235.00", "4": "385.00", "6": "50.00"}
    panel = build(cfg, events={}, rules={}, crossings_data=data, state={}, health={},
                  now=datetime(2027, 1, 1, 15, tzinfo=TZ), last_run=None)
    c = next(x for x in panel["crossings"] if x["id"] == CID)
    assert c["current"]["classes"]["1"] == "100.00" and len(c["history"]) >= 2


def test_zam_haberi_goceke_baglanir(cfg):
    src = next(s for s in cfg.sources if s.id == "haber-gocek-bing")
    assert src.enabled and src.type == "rss" and src.tier == "haber" and src.yalniz == [CID]
    m = Matcher(cfg.crossings, cfg.generic_phrases)
    c = m.classify("Göcek Tüneli’ne yüzde 33,3 zam: Geçiş ücreti 100 lira oldu")
    assert c.kind == KIND_PRICE and c.crossings == [CID]
