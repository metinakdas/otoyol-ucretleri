"""Bir radar turu: kaynakları oku → kayıtları güncelle → bildir → kaydet."""

from __future__ import annotations

import hashlib
import json
import logging
from copy import deepcopy
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta

import httpx

from . import calendar as cal
from . import messages as msg
from . import denetim, eposta, lifecycle, notify, resmi_gazete, saat_dilimi, ucret_tablosu
from . import panel as panel_mod
from . import prices as ledger
from .collectors import Context, collect, son_acilis, yeniden_ac
from .config import Config
from .fetch import Fetcher
from .guvenlik import redact
from .lifecycle import DECIDED
from .matching import KIND_FREE, Matcher
from .store import Store
from .timeutil import from_iso, hours_since, now as tz_now, to_iso

log = logging.getLogger(__name__)


@dataclass
class RunReport:
    first_run: bool = False
    sources: list[tuple[str, str, str]] = field(default_factory=list)
    candidates: int = 0
    new_events: int = 0
    status_changes: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    messages: list[str] = field(default_factory=list)
    written: list[str] = field(default_factory=list)


def _link_period(ev: dict, cfg: Config) -> None:
    """Ücretsiz geçiş kararını tarihine göre bilinen bir bayram dönemine bağlar."""
    if ev["kind"] != KIND_FREE or ev.get("period_id"):
        return
    start = from_iso(ev.get("effective_from"))
    if not start:
        return
    for p in cfg.periods:
        if p.start - timedelta(days=2) <= start.date() <= p.end + timedelta(days=1):
            ev["period_id"] = p.id
            return


def _panel_signature(data: dict) -> str:
    d = deepcopy(data)
    d.pop("last_run", None)
    for s in d.get("sources", []):
        s.pop("last_success", None)
        s.pop("info", None)
        s.pop("files_opened_at", None)
    for doc in d.get("documents", []):
        doc.pop("checked_at", None)
    return hashlib.sha256(json.dumps(d, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def _durum_ozeti(state: dict) -> dict:
    """state.json'ın dosya saatleri dışındaki hâli: yalnızca saat değiştiyse her turda Git kaydı ve yayın açılmaz."""
    out = {}
    for k, v in state.items():
        if isinstance(v, dict) and isinstance(v.get("docs"), dict):
            v = {**v, "docs": {d: {a: b for a, b in x.items() if a not in ("checked_at", "opened_at")}
                               for d, x in v["docs"].items()}}
        out[k] = v
    return out


def _tablonun_gordugu(cfg: Config, state: dict, health: dict, ctx: Context, report: RunReport, delay: float,
                      transport: httpx.BaseTransport | None) -> list:
    """Ücret tablosunun gördüğü ama tarife izleyicisinin henüz açmadığı değişiklikler: aynı turda okunur, bildirilir."""
    yeni = ucret_tablosu.radarin_gormedigi(cfg, state)
    if not yeni:
        return []
    sid, anahtarlar = yeni
    src = next(s for s in cfg.sources if s.id == sid)
    st = deepcopy(state[sid])   # okuma yarıda kalırsa eski kayıt dursun, fark sonraki turda yine görülsün
    yeniden_ac(st, anahtarlar)
    with Fetcher(cfg.settings.user_agent, min_delay=delay, transport=transport) as fetcher:
        sonuc = collect(src, st, replace(ctx, fetcher=fetcher))
    for k in anahtarlar:
        if st["docs"][k].get("error"):   # bu belge inmedi: eski kaydı geri konur
            st["docs"][k] = state[sid]["docs"][k]
    state[sid] = st
    health.setdefault(sid, {})["info"] = sonuc.info
    report.notes.append(f"Ücret tablosunda {len(anahtarlar)} belge değişti; tarife izleyicisi de aynı turda okudu: {sonuc.info}")
    return sonuc.candidates


def run_once(
    cfg: Config,
    *,
    now: datetime | None = None,
    send: bool = True,
    dry_run: bool = False,
    transport: httpx.BaseTransport | None = None,
    notify_client: httpx.Client | None = None,
) -> RunReport:
    now = now or tz_now()
    store = Store(cfg.data_dir)
    report = RunReport(first_run=not store.exists)

    state: dict = store.read("state.json", {})
    state.pop("_harita", None)   # kaldırılan OpenStreetMap harita adımının eski kaydı
    onceki_durum = deepcopy(_durum_ozeti(state))
    health: dict = store.read("health.json", {})
    sent: dict = store.read("notifications.json", {})
    crossings_data: dict = store.read("crossings.json", {})
    meta: dict = store.read("meta.json", {})
    events = store.load_events()
    rules = store.load_rules()

    # 1) Kaynakları oku
    matcher = Matcher(cfg.crossings, cfg.generic_phrases)
    delay = 0 if transport is not None else cfg.settings.request_delay
    fetcher = Fetcher(cfg.settings.user_agent, min_delay=delay, transport=transport)
    ctx = Context(cfg=cfg, matcher=matcher, fetcher=fetcher, now=now, crossings_data=crossings_data, notes=report.notes)
    candidates = []
    health_changed = False
    try:
        for src in cfg.sources:
            if not src.enabled:
                continue
            st = state.setdefault(src.id, {})
            h = health.setdefault(src.id, {})
            was_ok = h.get("ok")
            try:
                result = collect(src, st, ctx)
                candidates.extend(result.candidates)
                h.update(ok=True, last_success=to_iso(now), info=result.info)
                h.pop("error", None)
                h.pop("failing_since", None)
                report.sources.append((src.id, "tamam", result.info))
            except Exception as exc:
                log.debug("Kaynak hatası %s", src.id, exc_info=True)
                h["ok"] = False
                h["error"] = redact(exc, cfg.settings)[:500]
                h.setdefault("failing_since", to_iso(now))
                report.sources.append((src.id, "HATA", h["error"][:200]))
            if h.get("ok") != was_ok:
                health_changed = True
    finally:
        fetcher.close()
    report.candidates = len(candidates)

    # 1b) Gişeden gişeye ücret tabloları (günde bir ya da tarife belgesi değişince); gişe konumları
    # config/giseler.yaml kaydından her turda yansıtılır. Hata radarın asıl işini etkilemez.
    if not dry_run:
        try:
            note = ucret_tablosu.refresh(cfg, store, state, now, transport=transport)
        except Exception as exc:  # beklenmeyen hata da radar turunu durdurmasın
            log.debug("Ücret tablosu hatası", exc_info=True)
            note = f"Ücret tablosu alınamadı: {redact(exc, cfg.settings)[:200]}"
        if note:
            report.notes.append(note)
            if note.startswith("Ücret tablosu:") and "güncellendi" in note:
                report.written.append(ucret_tablosu.DOSYA)
        try:
            candidates.extend(_tablonun_gordugu(cfg, state, health, ctx, report, delay, transport))
            report.candidates = len(candidates)
        except Exception as exc:
            log.debug("Tarife belgeleri yeniden okunamadı", exc_info=True)
            report.notes.append(f"Ücret tablosunda değişen belgeler tarife izleyicisine okutulamadı, sonraki turda yeniden "
                                f"denenecek: {redact(exc, cfg.settings)[:200]}")

    # 1c) Otomatik doğruluk denetimi: tablo, KGM'nin resmî ücret sorgulamasıyla (haftada bir). Hata turu etkilemez.
    if not dry_run:
        try:
            report.notes.extend(denetim.kontrol(cfg, store, state, now, transport=transport))
        except Exception as exc:
            log.debug("Doğruluk denetimi hatası", exc_info=True)
            report.notes.append(f"Doğruluk denetimi yapılamadı: {redact(exc, cfg.settings)[:200]}")

    # 1d) Dünya saat dilimleri (tzdata sürümü yükselince). Hata radarın asıl işini etkilemez.
    tz_messages: list = []
    if not dry_run:
        try:
            tz_messages, tz_notes, tz_written = saat_dilimi.kontrol(cfg, store, state, sent, now)
            report.notes.extend(tz_notes)
            if tz_written:
                report.written.append(saat_dilimi.DOSYA)
        except Exception as exc:
            log.debug("Saat dilimi hatası", exc_info=True)
            report.notes.append(f"Saat dilimi kontrolü yapılamadı: {redact(exc, cfg.settings)[:200]}")

    # 2) Takvim ve kayıtlar
    created_watch = cal.ensure_watch_events(events, cfg, now)
    for cand in candidates:
        if cand.cancel:
            target = lifecycle.find_match(events, cand, now, statuses=("sinyal", "gundemde", "karar_cikti", "yururlukte"))
            if target and lifecycle.cancel_event(target, cand, crossings_data, rules, now):
                report.status_changes.append(f"İptal/erteleme: {target['title']}")
            continue
        if not cand.kind:
            continue
        ev = lifecycle.find_match(events, cand, now)
        if ev is None:
            ev = lifecycle.new_event(cand, now)
            events[ev["id"]] = ev
            report.new_events += 1
        lifecycle.merge(ev, cand, now)
        _link_period(ev, cfg)

    for ev in events.values():
        before = ev["status"]
        if lifecycle.promote(ev, now):
            report.status_changes.append(f"{lifecycle.label(before)} → {lifecycle.label(ev['status'])}: {ev['title']}")
        if ev["status"] in DECIDED and not ev.get("applied"):
            report.notes.extend(lifecycle.apply_decision(ev, cfg, crossings_data, rules, now))
    transitions = lifecycle.advance(events, cfg, now)
    for ev, kind in transitions:
        report.status_changes.append(f"{kind}: {ev['title']}")

    # 3) Bildirimler
    n_prices = sum(1 for c in cfg.crossings if ledger.entries(crossings_data, c.id))
    kayitsiz = (state.get(ucret_tablosu.STATE_KEY) or {}).get("kayitsiz") or []
    def izleme() -> dict:  # özet e-postasındaki "İzlenenler" ve yaklaşan saat dilimi değişiklikleri
        ozet = eposta.izleme_ozeti(cfg, store.read(ucret_tablosu.DOSYA, None), store.read(saat_dilimi.DOSYA, None),
                                   saat_dilimi.panel_ozeti(state), now)
        ozet["dosya_acilis"] = from_iso(next((son_acilis(state.get(s.id) or {}) for s in cfg.sources
                                              if s.type == "tarife_listesi" and s.enabled), None))
        return ozet

    messages = notify.plan(cfg, events, transitions, created_watch, health, sent, now,
                           first_run=report.first_run, n_prices=n_prices, notes=report.notes,
                           kayitsiz_giseler=kayitsiz, izleme=izleme,
                           ek_sorunlar=[x for x in [denetim.sorun(state, now) if cfg.settings.denetim else None] if x],
                           ) + tz_messages
    if not report.first_run:   # ilk turda yalnızca kurulum mesajı gider
        messages += (resmi_gazete.mesajlar(cfg, state, sent, now) + denetim.mesajlar(state, sent, now)
                     + ucret_tablosu.mesajlar(cfg, state, sent, now) + cal.mesajlar(cfg, state, sent, now))
        son = meta.get("heartbeat_at")
        if son and hours_since(son, now) >= cfg.settings.stall_hours and f"durus:{son}" not in sent:
            konu, h, duz = msg.radar_durdu(hours_since(son, now), from_iso(son))
            messages.append(notify.Message(key=f"durus:{son}", channels=("tech", "email"), subject=konu, html=h, plain=duz))
    if send or dry_run:
        report.messages = notify.deliver(cfg, messages, sent, now, dry_run=dry_run, client=notify_client)
    else:
        report.messages = [f"[bildirim kapalı] {m.subject}" for m in messages if m.channels]

    if dry_run:
        return report

    # 4) Kaydet (yalnızca değişen dosyalar yazılır)
    heartbeat_due = hours_since(meta.get("heartbeat_at"), now) * 60 >= cfg.settings.heartbeat_minutes
    if (heartbeat_due or _durum_ozeti(state) != onceki_durum) and store.write("state.json", state):
        report.written.append("state.json")
    for name, data in (("crossings.json", crossings_data), ("notifications.json", sent)):
        if store.write(name, data):
            report.written.append(name)
    if store.save_events(events):
        report.written.append("events/")
    if store.save_rules(rules):
        report.written.append("rules/")

    panel_data = panel_mod.build(cfg, events=events, rules=rules, crossings_data=crossings_data,
                                 state=state, health=health, now=now, last_run=to_iso(now))
    signature = _panel_signature(panel_data)
    if heartbeat_due or health_changed or signature != meta.get("panel_signature") or report.written:
        store.write("health.json", health)
        store.write("panel.json", panel_data)
        meta.update(heartbeat_at=to_iso(now), panel_signature=signature)
        store.write("meta.json", meta)
        report.written.append("panel.json")
    return report
