"""Komut satırı.

    python -m radar calistir        Bir radar turu çalıştırır (GitHub Actions bunu 30 dakikada bir çağırır)
    python -m radar kaynak-testi    Kaynakların okunup okunmadığını ve PDF'lerden okunan ücretleri gösterir
    python -m radar test-bildirim   Telegram ve e-posta ayarlarını deneme mesajıyla sınar
    python -m radar panel           Paneli yerelde açar (--ornek: örnek veriyle)
    python -m radar ucret-tablosu   Otoyolların gişeden gişeye ücret tablolarını KGM PDF'lerinden yeniler
                                    (gişe konumları config/giseler.yaml kaydından gelir)
    python -m radar ucret-gecmisi   Otoyol ücretlerinin hangi tarihler arasında geçerli olduğunu listeler
    python -m radar yol-geometri    Otoyolların gerçek yol çizgisini OSRM'den bir kez çekip data/yol-geometri.json'a
                                    yazar (elle çalıştırılır; radar turunda yok)
    python -m radar denetim         Ücret tablosunu KGM'nin resmî ücret sorgulamasıyla hemen karşılaştırır
    python -m radar durum           Kayıtların ve ücretlerin özetini yazdırır
    python -m radar yayinla         Projeyi güvenlik taramasından geçirip GitHub'da yayınlar
"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime

from . import __version__
from .config import ConfigError, load_config
from .timeutil import TZ, fmt_date, fmt_datetime, from_iso, now as tz_now


def _utf8_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def _parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    dt = datetime.fromisoformat(value)
    return dt if dt.tzinfo else dt.replace(tzinfo=TZ)


# ---------------------------------------------------------------------------

def cmd_calistir(args, cfg) -> int:
    import time as _time

    from . import izleme
    from .pipeline import run_once

    _bas = _time.monotonic()
    try:
        report = run_once(cfg, now=_parse_time(args.zaman), send=not args.bildirim_yok, dry_run=args.deneme)
    except Exception as exc:
        if not args.deneme:  # çökme Grafana'ya hemen bildirilir; hata yine de yukarı iletilir
            izleme_notu = izleme.cokme(cfg, exc, _time.monotonic() - _bas)
            if izleme_notu:
                print(f"  · {izleme_notu}")
        raise
    print(f"Tarife Radarı {__version__} · {fmt_datetime(_parse_time(args.zaman) or tz_now())}")
    if report.first_run:
        print("İlk çalıştırma: kaynaklar başlangıç olarak kaydedildi, değişiklik bildirimi gönderilmedi.")
    for sid, status, info in report.sources:
        print(f"  [{status}] {sid}: {info}")
    if report.status_changes:
        print("Durum değişiklikleri:")
        for line in report.status_changes:
            print(f"  - {line}")
    for note in report.notes:
        print(f"  · {note}")
    for line in report.messages:
        print(f"  ✉ {line}")
    if args.deneme:
        print("Deneme modu: hiçbir dosya yazılmadı.")
    elif report.written:
        print("Yazılan: " + ", ".join(report.written))
    # Deneme turları Grafana'ya yazılmaz: gerçek bir tur gibi görünüp "tur yok" alarmını susturmasın
    izleme_notu = None if args.deneme else izleme.gonder(cfg, report, _time.monotonic() - _bas)
    if izleme_notu:
        print(f"  · {izleme_notu}")
    failed = [s for s in report.sources if s[1] != "tamam"]
    return 0 if not failed or len(failed) < len(report.sources) else 1


def cmd_kaynak_testi(args, cfg) -> int:
    from .extract import extract_links, page_text, parse_tariff_pdf, same_site
    from .fetch import Fetcher
    from .matching import Matcher
    from .collectors import PDF_RE, _is_tariff

    matcher = Matcher(cfg.crossings, cfg.generic_phrases)
    now = tz_now()
    sources = [s for s in cfg.sources if (args.hepsi or s.enabled) and (not args.kaynak or s.id == args.kaynak)]
    if not sources:
        print("Kaynak bulunamadı. Kimliği config/sources.yaml'dan kontrol edin.")
        return 1
    bad = 0
    with Fetcher(cfg.settings.user_agent, min_delay=cfg.settings.request_delay) as f:
        for src in sources:
            print(f"\n== {src.name} ({src.id}) {'[kapalı]' if not src.enabled else ''}")
            print(f"   {src.url}")
            try:
                r = f.get(src.url)
            except Exception as exc:
                bad += 1
                print(f"   HATA: {exc}")
                continue
            print(f"   HTTP {r.status} · {r.content_type or '?'} · {len(r.content):,} bayt")
            if src.type == "tarife_listesi":
                links = [l for l in extract_links(r.text, r.final_url) if PDF_RE.search(l.url) and _is_tariff(l.text, l.url)]
                print(f"   PDF tarife bağlantısı: {len(links)}")
                for l in links:
                    mapped = matcher.crossings_for_document(l.text, l.url)
                    tag = ", ".join(c.name for c in mapped) if mapped else "—"
                    print(f"   - {l.text[:80]}  →  {tag}")
                    if any(c.parse == "sinif_tablosu" for c in mapped) and not args.hizli:
                        try:
                            pr = f.get(l.url)
                            parsed = parse_tariff_pdf(pr.content, now)
                            prices = ", ".join(f"{k}. sınıf {v}" for k, v in sorted(parsed.prices.items())) or "okunamadı"
                            print(f"       geçerlilik: {fmt_datetime(parsed.effective_from)} · {prices}")
                            for w in parsed.warnings:
                                print(f"       uyarı: {w}")
                        except Exception as exc:
                            print(f"       PDF okunamadı: {exc}")
            elif src.type == "liste":
                items = [l for l in extract_links(r.text, r.final_url) if len(l.text) >= 25 and same_site(l.url, src.url)]
                print(f"   Başlık sayısı: {len(items)}")
                for l in items[:8]:
                    cls = matcher.classify(l.text, src.crossings)
                    mark = f"  ← ilgili ({cls.kind or 'iptal'})" if cls else ""
                    print(f"   - {l.text[:100]}{mark}")
            elif src.type == "resmi_gazete":
                from . import resmi_gazete as rg

                gun = now.date()
                r = f.get(rg.fihrist_adresi(gun))
                liste = rg.maddeler(r.text, gun)
                print(f"   Bugünkü sayı: {len(liste)} madde" + ("" if liste else " (henüz yayımlanmamış olabilir)"))
                for m in liste[:12]:
                    ifade = rg.eslesen(m.baslik)
                    mark = f"  ← ilgili ({', '.join(ifade)})" if ifade else ""
                    print(f"   - {m.baslik[:100]}{mark}")
            elif src.type == "rss":
                import feedparser

                feed = feedparser.parse(r.content)
                print(f"   Haber sayısı: {len(feed.entries)}")
                for e in feed.entries[:8]:
                    cls = matcher.classify(e.get("title", ""), src.crossings)
                    mark = f"  ← ilgili ({cls.kind or 'iptal'})" if cls else ""
                    print(f"   - {e.get('title', '')[:100]}{mark}")
            else:
                text = page_text(r.text, src.selector)
                print(f"   Metin uzunluğu: {len(text)} karakter")
    print("\nBitti." + (f" {bad} kaynak okunamadı." if bad else " Tüm kaynaklar okundu."))
    return 1 if bad else 0


def cmd_test_bildirim(args, cfg) -> int:
    from .guvenlik import redact
    from .notify import send_email, send_telegram, send_whatsapp

    s = cfg.settings
    text = "<b>[TEST] Tarife Radarı</b>\nBu bir deneme mesajıdır. Bildirim ayarları çalışıyor."
    ok = True
    if s.telegram_ready:
        try:
            send_telegram(cfg, s.telegram_chat_id, text)
            print("Telegram: gönderildi.")
            if s.telegram_tech_chat_id:
                send_telegram(cfg, s.telegram_tech_chat_id, text.replace("[TEST]", "[TEST · teknik grup]"))
                print("Telegram teknik grup: gönderildi.")
        except Exception as exc:
            ok = False
            print(f"Telegram: HATA {redact(exc, s)}")
    else:
        print("Telegram: TELEGRAM_BOT_TOKEN ve TELEGRAM_CHAT_ID tanımlı değil (.env).")
    if s.whatsapp_ready:
        try:
            send_whatsapp(cfg, "[TEST] Tarife Radarı\nBu bir deneme mesajıdır. WhatsApp ayarları çalışıyor.")
            print(f"WhatsApp: gönderildi ({len(s.wa_to)} alıcı, şablon {s.wa_template}).")
        except Exception as exc:
            ok = False
            print(f"WhatsApp: HATA {redact(exc, s)}")
    else:
        print("WhatsApp: WHATSAPP_TOKEN, WHATSAPP_PHONE_NUMBER_ID ve WHATSAPP_TO tanımlı değil (.env). İsteğe bağlı.")
    if s.email_ready:
        try:
            send_email(cfg, "[Tarife Radarı] Test", "Bu bir deneme mesajıdır. E-posta ayarları çalışıyor.")
            print(f"E-posta: gönderildi ({', '.join(s.email_to)}).")
        except Exception as exc:
            ok = False
            print(f"E-posta: HATA {redact(exc, s)}")
    else:
        print("E-posta: SMTP_HOST, EMAIL_TO ve SMTP_FROM/SMTP_USER tanımlı değil (.env).")
    return 0 if ok else 1


def cmd_panel(args, cfg) -> int:
    from .demo import sample_panel
    from .panel import serve, write_json

    if args.ornek:
        write_json(cfg.root / "panel" / "ornek-panel.json", sample_panel(cfg, tz_now()))
    elif not (cfg.data_dir / "panel.json").exists():
        print("Henüz panel verisi yok. Önce 'python -m radar calistir' çalıştırın ya da '--ornek' ile örnek veriye bakın.")
        return 1
    serve(cfg.root, port=args.port, sample=args.ornek, open_browser=not args.tarayici_yok)
    return 0


def cmd_ucret_tablosu(args, cfg) -> int:
    from . import ucret_tablosu
    from .store import Store

    store = Store(cfg.data_dir)
    state = store.read("state.json", {})
    print("KGM otoyol tarife PDF'leri okunuyor (gişeden gişeye ücretler)…")
    note = ucret_tablosu.refresh(cfg, store, state, tz_now(), force=True)
    if store.exists:  # radar hiç çalışmadıysa state.json yazılmaz; ilk tur yine "ilk çalıştırma" olur
        store.write("state.json", state)
    print(note or "Ücret tablosu: değişiklik yok.")
    data = store.read(ucret_tablosu.DOSYA, None)
    st = state.get(ucret_tablosu.STATE_KEY) or {}
    if data:
        print(f"\n{len(data['otoyollar'])} otoyol tablosu:")
        for o in data["otoyollar"]:
            stations = o["istasyonlar"]
            located = sum(1 for s in stations if s["lat"] is not None)
            yon = " · yöne göre" if o.get("yonlu") else ""
            print(f"  {o['ad']} [{o['yol'] or '—'}]: {len(stations)} istasyon, konum {located}/{len(stations)}{yon}")
            for w in o.get("uyarilar") or []:
                print(f"      uyarı: {w}")
    for err in st.get("hatalar") or []:
        print(f"  OKUNAMADI: {err}")
    kayitsiz = st.get("kayitsiz") or []
    if kayitsiz:
        print(f"\nGişe kaydında (config/giseler.yaml) olmayan {len(kayitsiz)} gişe; haritada görünmezler:")
        for k in kayitsiz:
            tur = " (serbest geçiş)" if k.get("tur") == "serbest" else ""
            print(f"  - {k['ad']}{tur}  [{k['otoyol']}]")
        print("  Kayda tarifedeki adıyla ekleyin (konum bilinmiyorsa 'konum: null').")
    for b in st.get("baglanti_eksik") or []:
        print(f"  BAĞLANTI ÇÖZÜLEMEDİ: {b}")
    if data and data.get("baglantilar") is not None:
        print(f"\nTablolar arası bağlantı: {len(data['baglantilar'])}")
    if not data:
        return 1
    return 1 if (note or "").startswith("Ücret tablosu alınamadı") else 0


def cmd_ucret_gecmisi(args, cfg) -> int:
    from . import ucret_gecmisi
    from .store import Store

    store = Store(cfg.data_dir)
    if not store.path(ucret_gecmisi.DOSYA).exists():
        print("Ücret geçmişi yok; Git'teki eski tablolardan kuruluyor…")
        ucret_gecmisi.yaz(store, ucret_gecmisi.gitten_kur(store))
    adlar = {o["id"]: o["ad"] for o in (store.read("ucret-tablosu.json", None) or {}).get("otoyollar") or []}
    for oid, y in ucret_gecmisi.oku(store)["otoyollar"].items():
        print(adlar.get(oid) or (y["donemler"][-1]["ad"] if y["donemler"] else oid))
        for d in [*y["donemler"], *([y["guncel"]] if y["guncel"] else [])]:
            bitis = fmt_date(from_iso(d["bitis"])) if d.get("bitis") else "…"
            kayit = f" · radar {fmt_datetime(from_iso(d['kayit']))} tarihinde kaydetti" if d.get("kayit") else ""
            print(f"    {fmt_date(from_iso(d['baslangic']))} – {bitis}{' (KGM sayfasından kalktı)' if d.get('kalkti') else ''}{kayit}")
    return 0


def cmd_yol_geometri(args, cfg) -> int:
    from .yol_geometri import calistir

    konumlar = {c.id: c.location for c in cfg.crossings if c.location}
    return calistir(cfg.data_dir, adres=args.osrm, yalniz=args.yalniz, gecis_konumlari=konumlar)


def cmd_yayinla(args, cfg) -> int:
    from .yayin import main as yayin_main

    return yayin_main(args)


def cmd_durum(args, cfg) -> int:
    from . import prices as ledger
    from .models import STATUS_LABELS
    from .store import Store

    store = Store(cfg.data_dir)
    if not store.exists:
        print("Henüz kayıt yok. Önce 'python -m radar calistir' çalıştırın.")
        return 1
    now = tz_now()
    data = store.read("crossings.json", {})
    print("Güncel ücretler (1. sınıf):")
    for c in cfg.crossings:
        if not c.panel:
            continue
        cur = ledger.entry_at(data, c.id, now)
        up = ledger.upcoming_entry(data, c.id, now)
        line = f"  {c.name}: {cur['classes'].get('1') + ' TL' if cur else '—'}"
        if up:
            line += f"  →  {up['classes'].get('1')} TL ({fmt_datetime(from_iso(up['valid_from']))})"
        print(line)
    events = store.load_events()
    open_events = [e for e in events.values() if e["status"] in ("sinyal", "gundemde", "karar_cikti")]
    print(f"\nAçık kayıtlar: {len(open_events)}")
    for e in sorted(open_events, key=lambda e: e["updated_at"], reverse=True):
        print(f"  [{STATUS_LABELS[e['status']]}] {e['title']} · yürürlük {fmt_datetime(from_iso(e.get('effective_from')))}")
    health = store.read("health.json", {})
    print("\nKaynaklar:")
    for s in cfg.sources:
        if not s.enabled:
            continue
        h = health.get(s.id, {})
        state = "çalışıyor" if h.get("ok") else f"HATA: {h.get('error', 'bilinmiyor')}"
        print(f"  {s.name}: {state}")
    tablo = store.read("ucret-tablosu.json", None)
    if tablo:
        stations = [s for o in tablo["otoyollar"] for s in o["istasyonlar"]]
        located = sum(1 for s in stations if s.get("lat") is not None)
        print(f"\nOtoyol gişeleri: {len(stations)} gişe, {located} tanesinin konumu var (config/giseler.yaml)")
    else:
        print("\nOtoyol ücret tablosu henüz yok ('python -m radar ucret-tablosu').")
    return 0


# ---------------------------------------------------------------------------

def cmd_denetim(args, cfg) -> int:
    from . import denetim, ucret_tablosu
    from .fetch import Fetcher
    from .store import Store

    store = Store(cfg.data_dir)
    data = store.read(ucret_tablosu.DOSYA, None)
    if not denetim.denetlenebilir(data):
        print("Ücret tablosunda resmî sorgulamanın kapsadığı otoyol yok. Önce: python -m radar ucret-tablosu")
        return 1
    now = tz_now()
    args.ornek = max(1, min(30, args.ornek))
    erken = [o["ad"] for o in denetim.denetlenebilir(data) if not denetim.yururlukte(o, now)]
    if erken:
        print("Uyarı: bu otoyolların tablodaki tarifesi henüz yürürlükte değil ya da yeni girdi; KGM sorgusu eski "
              "ücreti verebilir, farklar beklenir: " + ", ".join(erken))
    print(f"KGM ücret sorgulamasıyla karşılaştırılıyor ({args.ornek} örnek, {denetim.SORGU})…")
    try:
        with Fetcher(cfg.settings.user_agent, min_delay=cfg.settings.request_delay) as f:
            sonuc = denetim.denetle(data, f, now, args.ornek)
    except Exception as exc:
        print(f"Denetim yapılamadı: {exc}")
        return 1
    isaret = {"ayni": "aynı", "farkli": "FARKLI", "belirsiz": "belirsiz"}
    for r in sonuc["ornekler"]:
        ek = f" · KGM {r['kgm']}" if r.get("kgm") is not None and r["durum"] == "farkli" else ""
        neden = f" ({r['neden']})" if r.get("neden") else ""
        print(f"  [{isaret[r['durum']]}] {r['otoyol_adi']}: {r['giris']} → {r['cikis']} {r['sinif']}. sınıf · "
              f"tablo {r.get('tablo')}{ek}{neden}")
    if sonuc["eslesmeyen"]:
        print("KGM listesinde adı bulunamayan gişeler (denetlenmez): " + ", ".join(sonuc["eslesmeyen"]))
    print(f"Sonuç: {sonuc['ayni']}/{sonuc['toplam']} aynı, {len(sonuc['farkli'])} farklı, {sonuc['belirsiz']} belirsiz. "
          "(Bu komut kayıt yazmaz ve bildirim göndermez.)")
    return 1 if sonuc["farkli"] else 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m radar", description="Tarife Radarı: geçiş ücreti değişikliklerini izler.")
    p.add_argument("--ayrinti", action="store_true", help="Ayrıntılı günlük")
    sub = p.add_subparsers(dest="komut", required=True)

    c = sub.add_parser("calistir", aliases=["run"], help="Bir radar turu çalıştırır")
    c.add_argument("--bildirim-yok", action="store_true", help="Bildirim göndermeden çalıştır")
    c.add_argument("--deneme", action="store_true", help="Hiçbir dosya yazmadan ve göndermeden ne olacağını göster")
    c.add_argument("--zaman", help="Şimdiki zamanı taklit et (ör. 2026-12-31T23:00)")
    c.set_defaults(func=cmd_calistir)

    k = sub.add_parser("kaynak-testi", help="Kaynakları dener, PDF'lerden okunan ücretleri gösterir")
    k.add_argument("--kaynak", help="Yalnızca bu kaynak kimliği")
    k.add_argument("--hepsi", action="store_true", help="Kapalı kaynakları da dene")
    k.add_argument("--hizli", action="store_true", help="PDF'leri indirme")
    k.set_defaults(func=cmd_kaynak_testi)

    t = sub.add_parser("test-bildirim", help="Telegram, WhatsApp ve e-postaya deneme mesajı gönderir")
    t.set_defaults(func=cmd_test_bildirim)

    pn = sub.add_parser("panel", help="Paneli yerelde açar")
    pn.add_argument("--ornek", action="store_true", help="Örnek veriyle aç")
    pn.add_argument("--port", type=int, default=8000)
    pn.add_argument("--tarayici-yok", action="store_true", help="Tarayıcıyı otomatik açma")
    pn.set_defaults(func=cmd_panel)

    u = sub.add_parser("ucret-tablosu", help="Otoyolların gişeden gişeye ücret tablolarını KGM PDF'lerinden yeniler")
    u.set_defaults(func=cmd_ucret_tablosu)

    ug = sub.add_parser("ucret-gecmisi", help="Otoyol ücretlerinin dönemlerini listeler; geçmiş dosyası yoksa Git'teki "
                                              "eski tablolardan kurar")
    ug.set_defaults(func=cmd_ucret_gecmisi)

    g = sub.add_parser("yol-geometri", help="Otoyolların yol çizgisini OSRM'den çekip data/yol-geometri.json'a yazar")
    g.add_argument("--osrm", default="https://router.project-osrm.org", help="OSRM sunucusunun adresi")
    g.add_argument("--yalniz", metavar="OTOYOL", help="Yalnızca bu otoyolu (ve ona değen bağlantıları) yenile")
    g.set_defaults(func=cmd_yol_geometri)

    dn = sub.add_parser("denetim", help="Ücret tablosunu KGM'nin resmî ücret sorgulamasıyla hemen karşılaştırır")
    dn.add_argument("--ornek", type=int, default=10, help="Karşılaştırılacak gişe çifti sayısı (varsayılan 10)")
    dn.set_defaults(func=cmd_denetim)

    d = sub.add_parser("durum", help="Kayıtların özetini yazdırır")
    d.set_defaults(func=cmd_durum)

    y = sub.add_parser("yayinla", help="Güvenlik taramasından geçirip GitHub'da yayınlar")
    y.add_argument("--depo", default="otoyol-ucretleri", help="Depo adı (varsayılan: otoyol-ucretleri)")
    y.add_argument("--gizli", action="store_true", help="Gizli (private) depo oluştur")
    y.add_argument("--deneme", action="store_true", help="Yalnızca kontrol ve tarama yap, hiçbir şey gönderme")
    y.add_argument("--yalnizca-ayarlar", action="store_true",
                   help="Kodu göndermeden anahtarları ve güvenlik ayarlarını yeniden uygula")
    y.set_defaults(func=cmd_yayinla)
    return p


def main(argv: list[str] | None = None) -> int:
    _utf8_console()
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.ayrinti else logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    try:
        cfg = load_config()
    except ConfigError as exc:
        print(f"Yapılandırma hatası: {exc}")
        return 2
    return args.func(args, cfg)
