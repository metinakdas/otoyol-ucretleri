"""Bildirim metinleri (Telegram HTML ve e-posta)."""

from __future__ import annotations

import html
from datetime import datetime
from decimal import Decimal

from .config import Config
from .guvenlik import safe_url
from .matching import KIND_FREE
from .models import FLAG_LABELS, STATUS_LABELS
from .timeutil import days_until, fmt_date, fmt_datetime, from_iso, relative_days

FLAG_NOTES = {
    "degerler_okunamadi": "Ücretler kaynaktan okunamadı; belgeyi kontrol edin.",
    "tarih_belirsiz": "Yürürlük tarihi okunamadı; kaynağı kontrol edin.",
    "kapsam_kontrol": "Kapsam genel ifadeyle duyuruldu; hangi geçişlerin dahil olduğunu kaynaktan kontrol edin.",
    "saat_kontrol": "Başlangıç ve bitiş saatleri okunamadı; bayram günleri varsayıldı.",
    "bitis_varsayildi": "Kararda bitiş yazmıyor; yalnız başladığı gün ücretsiz sayıldı. Kaynağı kontrol edin.",
    "olagan_disi": "Ücret değişimi olağan dışı (düşüş ya da çok yüksek artış).",
    "kontrol_et": "Okunan değerleri kaynakla karşılaştırın.",
    "gorulme_tarihi": "Kaynakta yürürlük tarihi yazmıyor; değişikliğin radarca ilk görüldüğü an esas alındı.",
}


def esc(text: str | None) -> str:
    return html.escape(text or "", quote=False)


def money(value: str | None) -> str:
    if value is None:
        return "?"
    d = Decimal(str(value)).quantize(Decimal("0.01"))
    whole, frac = f"{d:.2f}".split(".")
    groups = []
    while len(whole) > 3:
        groups.insert(0, whole[-3:])
        whole = whole[:-3]
    groups.insert(0, whole)
    return ".".join(groups) + "," + frac + " TL"


def names(cfg: Config, ids: list[str]) -> str:
    return ", ".join(cfg.crossing_name(i) for i in ids) or "—"


class Text:
    """Telegram (HTML) ve düz metin satırlarını birlikte üretir."""

    def __init__(self):
        self.html: list[str] = []
        self.plain: list[str] = []

    def line(self, html_text: str, plain_text: str | None = None) -> "Text":
        self.html.append(html_text)
        self.plain.append(plain_text if plain_text is not None else html.unescape(_strip_tags(html_text)))
        return self

    def blank(self) -> "Text":
        return self.line("", "")

    def render(self) -> tuple[str, str]:
        return "\n".join(self.html).strip(), "\n".join(self.plain).strip()


def _strip_tags(s: str) -> str:
    import re
    return re.sub(r"<[^>]+>", "", s)


def _link(url: str, label: str) -> str:
    url = safe_url(url)
    return f'<a href="{html.escape(url, quote=True)}">{esc(label)}</a>' if url else esc(label)


def _change_lines(t: Text, cfg: Config, ev: dict) -> None:
    if ev["kind"] == KIND_FREE:
        t.line(f"Kapsamda: {esc(names(cfg, ev['crossings']))}")
        if ev.get("excluded"):
            t.line(f"Kapsam dışı: {esc(names(cfg, ev['excluded']))}")
        start, end = from_iso(ev.get("effective_from")), from_iso(ev.get("effective_to"))
        t.line(f"Başlangıç: {fmt_datetime(start)}   Bitiş: {fmt_datetime(end)}")
        return
    shown = 0
    for cid, change in ev.get("prices", {}).items():
        new = (change.get("new") or {}).get("1")
        old = (change.get("old") or {}).get("1")
        if new is None:
            continue
        if old is not None:
            t.line(f"{esc(cfg.crossing_name(cid))}, 1. sınıf: {money(old)} → <b>{money(new)}</b>",
                   f"{cfg.crossing_name(cid)}, 1. sınıf: {money(old)} → {money(new)}")
        else:
            t.line(f"{esc(cfg.crossing_name(cid))}, 1. sınıf: <b>{money(new)}</b>",
                   f"{cfg.crossing_name(cid)}, 1. sınıf: {money(new)}")
        shown += 1
    if not shown and ev.get("crossings"):
        t.line(f"Geçişler: {esc(names(cfg, ev['crossings']))}")
    extra_docs = len(ev.get("documents") or [])
    if extra_docs and extra_docs > shown:
        t.line(f"Değişen tarife belgesi: {extra_docs} (tümü panelde)")


def _footer(t: Text, cfg: Config, ev: dict) -> None:
    for flag in ev.get("flags", []):
        if flag in FLAG_NOTES:
            t.line(f"<i>Not: {esc(FLAG_NOTES[flag])}</i>", f"Not: {FLAG_NOTES[flag]}")
    if ev.get("evidence"):
        last = ev["evidence"][-1]
        t.line(f"Kaynak: {_link(last['url'], last.get('publisher') or 'kaynak')}",
               f"Kaynak: {last['url']}")
    if cfg.settings.panel_url:
        t.line(_link(cfg.settings.panel_url, "Panelde aç"), f"Panel: {cfg.settings.panel_url}")


def decision(cfg: Config, ev: dict, now: datetime) -> tuple[str, str, str]:
    urgent = "kacirildi" in ev.get("flags", [])
    head = "ACİL · KAÇIRILDI" if urgent else "KARAR ÇIKTI"
    t = Text().line(f"<b>[{head}] {esc(ev['title'])}</b>", f"[{head}] {ev['title']}")
    _change_lines(t, cfg, ev)
    eff = from_iso(ev.get("effective_from"))
    if ev["kind"] != KIND_FREE:
        t.line(f"Yürürlük: <b>{fmt_datetime(eff)}</b>" + (f" ({relative_days(eff, now)})" if eff else ""),
               f"Yürürlük: {fmt_datetime(eff)}" + (f" ({relative_days(eff, now)})" if eff else ""))
    if urgent:
        t.line("<b>Yürürlük anı geçmiş; ilgili taksimetreleri hemen kontrol edin.</b>",
               "Yürürlük anı geçmiş; ilgili taksimetreleri hemen kontrol edin.")
    _footer(t, cfg, ev)
    h, p = t.render()
    return f"[Tarife Radarı] {head}: {ev['title']}", h, p


def tarife_guncellendi(cfg: Config, ev: dict, now: datetime) -> tuple[str, str, str]:
    """Karar bildirildikten sonra KGM'nin yenilediği belgeler (dosyalar parça parça yayımlanır ya da düzeltilir)."""
    head = "TARİFE YENİDEN GÜNCELLENDİ"
    t = Text().line(f"<b>[{head}] {esc(ev['title'])}</b>", f"[{head}] {ev['title']}")
    t.line("KGM, daha önce bildirilen karardan sonra tarife belgelerinde yeni değişiklik yaptı. Ücretleri yeniden kontrol edin.")
    _change_lines(t, cfg, ev)
    t.line(f"Yürürlük: {fmt_datetime(from_iso(ev.get('effective_from')))}")
    _footer(t, cfg, ev)
    h, p = t.render()
    return f"[Tarife Radarı] {head}: {ev['title']}", h, p


def zam_haberi(cfg: Config, ev: dict) -> tuple[str, str, str]:
    """Resmî belgesi okunamayan geçişler (Avrasya, Göcek) için: haberde görülen zam, doğrulanmadan hemen bildirilir."""
    head = "ZAM HABERİ · DOĞRULANMADI"
    t = Text().line(f"<b>[{head}] {esc(ev['title'])}</b>", f"[{head}] {ev['title']}")
    t.line(f"Geçiş: {esc(names(cfg, ev['crossings']))}")
    t.line("Resmî kaynaktan doğrulanmadı; sitedeki ücret değişmedi. Yeni ücreti işletmecinin sitesinden kontrol edin.")
    for e in ev["evidence"][:3]:
        t.line(f"• {_link(e['url'], e.get('publisher') or 'haber')}: {esc(e['title'])}", f"- {e['title']}: {e['url']}")
    h, p = t.render()
    return f"[Tarife Radarı] {head}: {ev['title']}", h, p


def radar_durdu(saat: float, son: datetime) -> tuple[str, str, str]:
    head = "RADAR ÇALIŞMAMIŞ"
    t = Text().line(f"<b>[{head}] {saat:.0f} saat</b>", f"[{head}] {saat:.0f} saat")
    t.line(f"Son kayıt: {fmt_datetime(son)}. Bu sürede kaynaklar okunmadı; radar şimdi yeniden çalışıyor ve değişiklik "
           "varsa ayrıca bildirecek.")
    t.line("Cloudflare zamanlayıcısını (tarife-radari-zamanlayici) ve GitHub Actions'ı kontrol edin.")
    h, p = t.render()
    return f"[Tarife Radarı] {head}: {saat:.0f} saat", h, p


def reminder(cfg: Config, ev: dict, days: int, now: datetime) -> tuple[str, str, str]:
    eff = from_iso(ev.get("effective_from"))
    head = f"HATIRLATMA · {days} gün kaldı" if days > 1 else "HATIRLATMA · yarın yürürlükte"
    t = Text().line(f"<b>[{head}] {esc(ev['title'])}</b>", f"[{head}] {ev['title']}")
    _change_lines(t, cfg, ev)
    t.line(f"Yürürlük: <b>{fmt_datetime(eff)}</b>", f"Yürürlük: {fmt_datetime(eff)}")
    _footer(t, cfg, ev)
    h, p = t.render()
    return f"[Tarife Radarı] {head}: {ev['title']}", h, p


def in_force(cfg: Config, ev: dict, now: datetime) -> tuple[str, str, str]:
    eff = from_iso(ev.get("effective_from"))
    # Radar bir süre çalışmadıysa geçiş geç fark edilebilir; o zaman "bugün" denmez
    head = "BUGÜN YÜRÜRLÜKTE" if eff is None or days_until(eff, now) == 0 else f"YÜRÜRLÜĞE GİRDİ · {fmt_date(eff)}"
    t = Text().line(f"<b>[{head}] {esc(ev['title'])}</b>", f"[{head}] {ev['title']}")
    _change_lines(t, cfg, ev)
    _footer(t, cfg, ev)
    h, p = t.render()
    return f"[Tarife Radarı] {head}: {ev['title']}", h, p


def ended(cfg: Config, ev: dict, now: datetime) -> tuple[str, str, str]:
    head = "SONA ERDİ"
    t = Text().line(f"<b>[{head}] Ücretsiz geçiş bitti: {esc(ev['title'])}</b>",
                    f"[{head}] Ücretsiz geçiş bitti: {ev['title']}")
    t.line(f"Geçiş ücretleri yeniden alınıyor: {esc(names(cfg, ev['crossings']))}")
    _footer(t, cfg, ev)
    h, p = t.render()
    return f"[Tarife Radarı] {head}: {ev['title']}", h, p


def date_changed(cfg: Config, ev: dict, now: datetime) -> tuple[str, str, str]:
    head = "TARİH DEĞİŞTİ"
    eff = from_iso(ev.get("effective_from"))
    t = Text().line(f"<b>[{head}] {esc(ev['title'])}</b>", f"[{head}] {ev['title']}")
    t.line(f"Yeni yürürlük: <b>{fmt_datetime(eff)}</b>", f"Yeni yürürlük: {fmt_datetime(eff)}")
    _change_lines(t, cfg, ev)
    _footer(t, cfg, ev)
    h, p = t.render()
    return f"[Tarife Radarı] {head}: {ev['title']}", h, p


def cancelled(cfg: Config, ev: dict, now: datetime) -> tuple[str, str, str]:
    head = "İPTAL / ERTELENDİ"
    t = Text().line(f"<b>[{head}] {esc(ev['title'])}</b>", f"[{head}] {ev['title']}")
    t.line("Bu karara göre yapılmış hazırlıkları geri alın; yeni tarih açıklanırsa ayrıca bildirilir.")
    _footer(t, cfg, ev)
    h, p = t.render()
    return f"[Tarife Radarı] {head}: {ev['title']}", h, p


def watch_started(cfg: Config, ev: dict, now: datetime) -> tuple[str, str, str]:
    head = "İZLEME BAŞLADI"
    t = Text().line(f"<b>[{head}] {esc(ev['title'])}</b>", f"[{head}] {ev['title']}")
    t.line("Karar açıklandığında ayrıca bildirilecek.")
    if cfg.settings.panel_url:
        t.line(_link(cfg.settings.panel_url, "Panelde aç"), f"Panel: {cfg.settings.panel_url}")
    h, p = t.render()
    return f"[Tarife Radarı] {head}: {ev['title']}", h, p


def yeni_tarife_yok(cfg: Config, donem: str, baslangic: datetime, eski: list[str], toplam: int,
                    acilis: datetime | None, url: str) -> tuple[str, str, str]:
    head = "YENİ TARİFE GÖRÜLMEDİ"
    t = Text().line(f"<b>[{head}] {esc(donem)}</b>", f"[{head}] {donem}")
    t.line(f"Dönem {fmt_datetime(baslangic)} itibarıyla başladı, ama KGM'nin {toplam} tarife belgesinden "
           + ("hiçbirinde yeni ücret yok." if len(eski) == toplam else f"{len(eski)} tanesi hâlâ eski tarihli:"))
    if len(eski) < toplam:
        for ad in eski[:10]:
            t.line(f"• {esc(ad)}", f"- {ad}")
        if len(eski) > 10:
            t.line(f"… ve {len(eski) - 10} belge daha")
    t.line(f"Dosyalar en son {fmt_datetime(acilis)} açıldı." if acilis else "Dosyalar henüz açılamadı.")
    t.line("Zam gelmemiş olabilir ya da KGM belgeleri geç yayımlıyor. Ücretleri elle kontrol edin; yeni tarife görülünce "
           "ayrıca bildirilecek.")
    t.line(f"Kaynak: {_link(url, 'KGM geçiş ücretleri')}", f"Kaynak: {url}")
    h, p = t.render()
    return f"[Tarife Radarı] {head}: {donem}", h, p


def source_error(cfg: Config, name: str, url: str, hours: float, error: str) -> tuple[str, str, str]:
    head = "KAYNAK HATASI"
    t = Text().line(f"<b>[{head}] {esc(name)}</b>", f"[{head}] {name}")
    t.line(f"{int(hours)} saattir okunamıyor.")
    t.line(f"Son hata: <code>{esc(error[:300])}</code>", f"Son hata: {error[:300]}")
    t.line(f"Adres: {_link(url, url)}", f"Adres: {url}")
    t.line("Site yapısı değişmiş ya da erişim engellenmiş olabilir. \"python -m radar kaynak-testi\" ile kontrol edin.")
    h, p = t.render()
    return f"[Tarife Radarı] {head}: {name}", h, p


def tarife_okunamadi(belge: str, url: str, hata: str, saat: float | None, sitede: bool) -> tuple[str, str, str]:
    """saat None: belge indirildi ama tablosu okunamadı; sayı: bu kadar saattir indirilemiyor."""
    head = "TARİFE OKUNAMADI"
    t = Text().line(f"<b>[{head}] {esc(belge)}</b>", f"[{head}] {belge}")
    t.line("KGM'nin belgesi açıldı ama içindeki ücret tablosu okunamadı." if saat is None
           else f"KGM'nin belgesi {int(saat)} saattir indirilemiyor.")
    t.line("Sitede bu otoyolun önceki ücretleri duruyor; zam geldiyse eski kalmıştır." if sitede
           else "Bu belgedeki ücretler sitede yok.")
    t.line(f"Hata: <code>{esc(hata[:300])}</code>", f"Hata: {hata[:300]}")
    t.line(f"Belge: {_link(url, url)}", f"Belge: {url}")
    t.line("Radar saatte bir yeniden dener; okununca site kendiliğinden güncellenir.")
    h, p = t.render()
    return f"[Tarife Radarı] {head}: {belge}", h, p


def otoyol_kalkti(otoyol: str) -> tuple[str, str, str]:
    head = "OTOYOL SİTEDEN KALKTI"
    t = Text().line(f"<b>[{head}] {esc(otoyol)}</b>", f"[{head}] {otoyol}")
    t.line("KGM'nin sayfasında bu otoyolun tarifesi artık yok (belge kalktı ya da adı değişti). Ücretleri "
           "hesaplayıcıdan da kalktı.")
    t.line("Tarife geri gelirse otoyol bir sonraki okumada kendiliğinden döner.")
    h, p = t.render()
    return f"[Tarife Radarı] {head}: {otoyol}", h, p


def ucret_gecmisi_yazilamadi(hata: str) -> tuple[str, str, str]:
    head = "ÜCRET GEÇMİŞİ YAZILAMADI"
    t = Text().line(f"<b>[{head}]</b>", f"[{head}]")
    t.line("Otoyol ücretleri sitede güncel, ama eski ücretler geçmişe eklenemedi.")
    t.line(f"Hata: <code>{esc(hata[:300])}</code>", f"Hata: {hata[:300]}")
    t.line("Eski ücretler Git'te duruyor: <code>data/ucret-gecmisi.json</code> silinip "
           "<code>python -m radar ucret-gecmisi</code> çalıştırılırsa geçmiş yeniden kurulur.",
           "Eski ücretler Git'te duruyor: data/ucret-gecmisi.json silinip "
           "python -m radar ucret-gecmisi çalıştırılırsa geçmiş yeniden kurulur.")
    h, p = t.render()
    return f"[Tarife Radarı] {head}", h, p


def gise_kaydi_eksik(cfg: Config, giseler: list[dict]) -> tuple[str, str, str]:
    head = "GİŞE KAYDI EKSİK"
    t = Text().line(f"<b>[{head}] {len(giseler)} gişe</b>", f"[{head}] {len(giseler)} gişe")
    t.line("KGM tarifesinde olup gişe kaydında (config/giseler.yaml) olmayan gişeler:")
    for g in giseler[:40]:
        tur = " (serbest geçiş)" if g.get("tur") == "serbest" else ""
        t.line(f"• {esc(g['ad'])}{tur} · {esc(g.get('otoyol_adi') or g['otoyol'])}",
               f"- {g['ad']}{tur} · {g.get('otoyol_adi') or g['otoyol']}")
    if len(giseler) > 40:
        t.line(f"… ve {len(giseler) - 40} gişe daha")
    t.line("Ücret hesabında seçilebilirler ama haritada görünmezler. Kayda tarifedeki adıyla ekleyin; "
           "konum bilinmiyorsa \"konum: null\" yazın.")
    if any(g.get("tur") == "serbest" for g in giseler):
        t.line("Serbest geçiş satırları kayıtta \"serbest_gecis\" bölümüne, \"satirlar\" listesiyle yazılır.")
    h, p = t.render()
    return f"[Tarife Radarı] {head}: {len(giseler)} gişe", h, p


def setup_done(cfg: Config, n_sources: int, n_prices: int, notes: list[str]) -> tuple[str, str, str]:
    head = "KURULUM"
    t = Text().line(f"<b>[{head}] Tarife Radarı çalışmaya başladı</b>", f"[{head}] Tarife Radarı çalışmaya başladı")
    t.line(f"İzlenen kaynak: {n_sources}. Ücreti kaydedilen geçiş: {n_prices}.")
    t.line("Bundan sonra yalnızca değişiklikler bildirilecek.")
    h, p = t.render()
    return "[Tarife Radarı] Kurulum tamamlandı", h, p


def _event_line(cfg: Config, ev: dict, now: datetime) -> str:
    eff = from_iso(ev.get("effective_from"))
    when = f" · yürürlük {fmt_date(eff)} ({relative_days(eff, now)})" if eff else ""
    status = STATUS_LABELS.get(ev["status"], ev["status"])
    flags = ", ".join(FLAG_LABELS[f] for f in ev.get("flags", []) if f in FLAG_LABELS and f != "takvim")
    url = ev["evidence"][-1]["url"] if ev.get("evidence") else ""
    return f"- [{status}] {ev['title']}{when}" + (f" ({flags})" if flags else "") + (f"\n  {url}" if url else "")


def digest(cfg: Config, title: str, sections: list[tuple[str, list[dict]]], problems: list[str], now: datetime) -> tuple[str, str, str]:
    lines = [title, ""]
    for heading, items in sections:
        if not items:
            continue
        lines.append(heading)
        lines.extend(_event_line(cfg, ev, now) for ev in items)
        lines.append("")
    if problems:
        lines.append("Kaynak sorunları")
        lines.extend(f"- {p}" for p in problems)
        lines.append("")
    if cfg.settings.panel_url:
        lines.append(f"Panel: {cfg.settings.panel_url}")
    plain = "\n".join(lines).strip()
    html_body = "<pre style=\"font-family:inherit;white-space:pre-wrap\">" + esc(plain) + "</pre>"
    return f"[Tarife Radarı] {title}", html_body, plain
