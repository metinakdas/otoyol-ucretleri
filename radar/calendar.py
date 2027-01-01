"""Bayram ve yılbaşı gibi bilinen dönemler için izleme kayıtları."""

from __future__ import annotations

from datetime import datetime, time, timedelta

from .config import Config, Period
from .lifecycle import _history
from .matching import KIND_FREE, KIND_PRICE
from .timeutil import TZ, fmt_date, from_iso, to_iso

UYARI_GUN = 3   # "yeni tarife görülmedi" uyarısı dönem başladıktan sonra en geç bu kadar gün içinde gider


def watch_start(p: Period) -> datetime:
    return datetime.combine(p.start - timedelta(days=p.watch_days), time(0, 0), tzinfo=TZ)


def in_watch(p: Period, now: datetime) -> bool:
    return watch_start(p) <= now and now.date() <= p.end


def upcoming(cfg: Config, now: datetime, limit: int = 4) -> list[Period]:
    items = [p for p in cfg.periods if p.end >= now.date()]
    return sorted(items, key=lambda p: p.start)[:limit]


def ensure_watch_events(events: dict, cfg: Config, now: datetime) -> list[dict]:
    """İzleme dönemine giren her dönem için bir kez "Sinyal" kaydı açar."""
    created = []
    for p in cfg.periods:
        if not in_watch(p, now):
            continue
        eid = f"takvim-{p.id}"
        if eid in events:
            continue
        # Bu dönem için karar zaten geldiyse ayrıca izleme kaydı açma
        if any(e.get("period_id") == p.id and e["status"] not in ("kapandi", "iptal_ertelendi") for e in events.values()):
            continue
        kind = KIND_FREE if p.kind == "bayram" else KIND_PRICE
        what = "ücretsiz geçiş kararı izleniyor" if kind == KIND_FREE else "geçiş ücreti değişikliği izleniyor"
        ev = {
            "id": eid,
            "kind": kind,
            "status": "sinyal",
            "title": f"{p.name} yaklaşıyor ({fmt_date(datetime.combine(p.start, time(0, 0), tzinfo=TZ))}): {what}",
            "crossings": list(cfg.generic_scope),
            "excluded": [],
            "documents": [],
            "prices": {},
            "effective_from": None,
            "effective_to": None,
            "period_id": p.id,
            "flags": ["takvim"],
            "evidence": [],
            "applied": False,
            "created_at": to_iso(now),
            "updated_at": to_iso(now),
            "history": [],
        }
        _history(ev, now, "İzleme dönemi başladı")
        events[eid] = ev
        created.append(ev)
    return created


def mesajlar(cfg: Config, state: dict, sent: dict, now: datetime) -> list:
    """Yılbaşı geldiği hâlde tarife belgeleri hâlâ eski tarihliyse bir kez uyarır (donem_uyari_saat sonra).

    Beklenen zam görülmeyince sessiz kalmak "her şey yolunda" izlenimi veriyordu: belge gerçekten değişmemiş de
    olabilir, radar yeni hâlini görememiş de. İki durumda da ekibin bilmesi gerekir."""
    from . import messages as msg
    from .collectors import son_acilis
    from .notify import Message

    src = next((s for s in cfg.sources if s.type == "tarife_listesi" and s.enabled), None)
    st = state.get(src.id) or {} if src else {}
    belgeler = [d for d in (st.get("docs") or {}).values() if not d.get("removed_at")]
    # Dönem config/calendar.yaml'dan okunmaz: takvime yeni yıl eklenmesi unutulsa da uyarı gitsin
    start = datetime(now.year, 1, 1, tzinfo=TZ)
    key = f"yeni-tarife-yok:yilbasi-{now.year}"
    if key in sent or not timedelta(hours=cfg.settings.period_alert_hours) <= now - start < timedelta(days=UYARI_GUN):
        return []
    eski = [d.get("title") or "?" for d in belgeler if d.get("effective_from") and from_iso(d["effective_from"]) < start]
    if not eski:
        return []
    konu, h, duz = msg.yeni_tarife_yok(cfg, f"{now.year} yılbaşı ücret dönemi", start, eski, len(belgeler),
                                       from_iso(son_acilis(st)), src.url)
    return [Message(key=key, channels=("telegram", "email"), subject=konu, html=h, plain=duz)]
