"""Resmî Gazete izleme.

Her günün (ve varsa mükerrer sayıların) içindekiler sayfası (fihrist) okunur. Başlığında otoyol, köprü, tünel,
geçiş ücreti, Karayolları Genel Müdürlüğü ya da yap-işlet-devret geçen maddeler:

- Ücret değişikliği ya da ücretsiz geçiş kararıysa (başlıktan anlaşılıyorsa) olağan kayıt akışına girer;
  Resmî Gazete resmî kaynaktır, tek başına "karar" sayılır.
- Değilse (ör. özelleştirme kararı, yönetmelik değişikliği) bilgi amaçlı "[RESMÎ GAZETE]" bildirimi gider.

Bayramda köprü ve otoyolların ücretsiz olması, geçişlerden söz etmeyen genel bir başlıkla yayımlanır (YARARLANMA); dinî
bayramların izleme penceresinde o başlık da bilgi olarak bildirilir.

Site, olmayan bir sayı istenince hata vermeden bugünün sayısını gösterir. Bu yüzden her madde, adresindeki
tarih damgasıyla (ör. 20261209-3.pdf, mükerrerde 20261027M1-1.pdf) istenen sayıya ait mi diye denetlenir.
İlan bölümü (ihale ilanları) izlenmez.
"""

from __future__ import annotations

import html as html_mod
import io
import logging
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from urllib.parse import urljoin, urlsplit

from .calendar import in_watch
from .guvenlik import safe_url
from .matching import best_quote
from .models import Candidate
from .textutil import clean_spaces, fold, short_hash, shorten
from .timeutil import TZ, fmt_date, from_iso, hours_since, to_iso

log = logging.getLogger(__name__)

SITE = "https://www.resmigazete.gov.tr"
_SITE_ADLARI = {"www.resmigazete.gov.tr", "resmigazete.gov.tr"}
YAYINCI = "Resmî Gazete"
GERI_GUN = 3            # yayımlanmamış (ya da kaçırılmış) günlük sayı en fazla bu kadar gün geriye aranır
MUKERRER_SAAT = 3       # bugünün ve dünün mükerrer sayıları en fazla bu sıklıkla denetlenir
MUKERRER_EN_FAZLA = 3   # bir günde aranacak en yüksek mükerrer sayı numarası
BILDIRIM_GUN = 7        # gönderilemeyen bilgi bildirimi en fazla bu kadar gün yeniden denenir
SAKLA_GUN = 10          # sayı kayıtlarının tutulduğu gün sayısı

# Başlıkta aranan ifadeler (Türkçe harfler katlanmış: "köprü" → "kopru"). "Köprübaşı", "Köprülü", "Köprüköy",
# "Köprüören" gibi yer adları eşleşmez. Yap-işlet-devret tek başına aranmaz (liman, havalimanı, enerji projelerini
# de kapsar); otoyol/köprü/tünel adı geçen YİD başlıkları zaten yakalanır.
ILGILI = [
    ("otoyol", re.compile(r"\botoyol\w*")),
    ("köprü", re.compile(r"\bkopru(?!basi|lu|koy|oren)\w*")),
    ("tünel", re.compile(r"\btunel\w*")),
    ("geçiş ücreti", re.compile(r"\bgecis(?:ler\w*)? ucret\w*|\bgecislerde\b.*\bucret\w*")),
    # KGM adı tek başına yetmez: Resmî Gazete'de çoğu kez kamulaştırma ve taşınmaz kararlarında geçer
    ("Karayolları Genel Müdürlüğü + ücret",
     re.compile(r"karayollari genel mudurlug\w*.*\b(?:ucret|tarife)\w*|\b(?:ucret|tarife)\w*.*karayollari genel mudurlug\w*")),
    ("serbest geçiş", re.compile(r"serbest gecis\w*")),
]

# Ücretle ilgisiz, sık yayımlanan karar türleri (ör. "… Otoyolu Projesi Kapsamında Araziye Girilerek …
# Taşınmazların Acele Kamulaştırılması"): başlıkta geçerse madde ilgili sayılmaz.
ILGISIZ = re.compile(r"kamulastir\w*|\btasinmaz\w*|araziye girilerek|acele el koy\w*")

# "Kamu Kurum ve Kuruluşlarının Ürettikleri Bazı Mal ve Hizmetlerden Ücretsiz veya İndirimli Olarak Faydalanacakların
# Tespitine İlişkin Karar": 2024-2026'daki bütün bayram kararlarının başlığı. Metin resim olarak basıldığından kapsamı
# okunamaz; aynı başlık ayda birkaç kez başka hizmetler için de çıktığından yalnızca bayram yaklaşırken bildirilir.
YARARLANMA = re.compile(r"\bhizmetlerden ucretsiz\b.*\bfaydalan")
YARARLANMA_ADI = "bayram öncesi ücretsiz yararlanma kararı"

_PARCA = re.compile(
    r'<div class="card-title html-title"[^>]*>(?P<bolum>.*?)</div>'
    r'|<div class="html-subtitle"[^>]*>(?P<tur>.*?)</div>'
    r'|<div class="fihrist-item[^"]*">\s*<a href="(?P<url>[^"]+)"[^>]*>(?P<baslik>.*?)</a>',
    re.S,
)
_ETIKET = re.compile(r"<[^>]+>")
_BASTAKI_CIZGI = re.compile(r"^[\s\-–—]+")


@dataclass
class Madde:
    baslik: str
    url: str
    bolum: str = ""   # ör. YÜRÜTME VE İDARE BÖLÜMÜ
    tur: str = ""     # ör. CUMHURBAŞKANI KARARI, YÖNETMELİK


def fihrist_adresi(gun: date, mukerrer: int = 0) -> str:
    return f"{SITE}/fihrist?tarih={gun.isoformat()}" + (f"&mukerrer={mukerrer}" if mukerrer else "")


def damga(gun: date, mukerrer: int = 0) -> str:
    return gun.strftime("%Y%m%d") + (f"M{mukerrer}" if mukerrer else "")


def _metin(parca: str) -> str:
    return clean_spaces(html_mod.unescape(_ETIKET.sub(" ", parca or "")))


def maddeler(sayfa: str, gun: date, mukerrer: int = 0) -> list[Madde]:
    """İçindekiler sayfasındaki, istenen sayıya ait maddeler (ilan bölümü hariç)."""
    on_ek = damga(gun, mukerrer)
    dosya = re.compile(rf"/{re.escape(on_ek)}(?:-\d+)?\.(?:pdf|htm|html)$", re.IGNORECASE)
    out: list[Madde] = []
    bolum = tur = ""
    for m in _PARCA.finditer(sayfa):
        if m.group("bolum") is not None:
            bolum, tur = _metin(m.group("bolum")), ""
            continue
        if m.group("tur") is not None:
            tur = _metin(m.group("tur"))
            continue
        url = safe_url(urljoin(SITE + "/", html_mod.unescape(m.group("url") or "").strip()))
        if (not url or any(ch in url for ch in '"<> ') or urlsplit(url).netloc.lower() not in _SITE_ADLARI or "/ilanlar/" in url
                or not dosya.search(urlsplit(url).path)):
            continue
        baslik = _BASTAKI_CIZGI.sub("", _metin(m.group("baslik")))
        if baslik:
            out.append(Madde(baslik=baslik, url=url, bolum=bolum, tur=tur))
    return out


def eslesen(baslik: str) -> list[str]:
    """Başlıkta geçen ilgili ifadeler (boşsa madde ilgisizdir)."""
    t = fold(baslik)
    if ILGISIZ.search(t):
        return []
    return [ad for ad, rx in ILGILI if rx.search(t)]


def _pdf_metni(data: bytes, sayfa: int = 6) -> str:
    import pdfplumber  # yavaş yüklenen bağımlılık, yalnızca gerektiğinde

    with pdfplumber.open(io.BytesIO(data)) as pdf:
        return "\n".join((p.extract_text() or "") for p in pdf.pages[:sayfa])


def ayrinti_metni(fetcher, url: str) -> str:
    from .extract import page_text

    r = fetcher.get(url)
    metin = _pdf_metni(r.content) if r.is_pdf else page_text(r.text)
    # Resmî Gazete PDF'lerinin çoğunda yazı tipi kodlaması metne çevrilemez ("(cid:5)(cid:23)…"); o metin işe yaramaz
    if metin.count("(cid:") > 20:
        return ""
    return metin[:30000]


# ---------------------------------------------------------------------------
# Toplayıcı
# ---------------------------------------------------------------------------

def _bilgi_kaydi(madde: Madde, gun: date, mukerrer: int, ifadeler: list[str], ozet: str, now: datetime) -> dict:
    return {
        "key": f"resmigazete:{short_hash(madde.url)}",
        "at": to_iso(now),
        "tarih": gun.isoformat(),
        "mukerrer": mukerrer,
        "baslik": madde.baslik,
        "url": madde.url,
        "tur": madde.tur,
        "bolum": madde.bolum,
        "eslesen": ifadeler,
        "ozet": ozet,
    }


def collect(src, st: dict, ctx):
    """collectors.collect() tarafından çağrılır (kaynak türü: resmi_gazete)."""
    from .collectors import CollectError, CollectResult, _candidate_from_item

    now = ctx.now.astimezone(TZ)
    bugun = now.date()
    sayilar: dict = st.setdefault("sayilar", {})
    ilk = not st.get("baslangic")   # ilk okuma sessizdir: o anki maddeler yalnızca "görüldü" sayılır
    seen: list[str] = st.setdefault("seen", [])
    seen_set = set(seen)
    bildirimler: list[dict] = st.setdefault("bildirimler", [])
    bayram_yakin = any(p.kind == "bayram" and in_watch(p, now) for p in ctx.cfg.periods)

    # Hangi sayılar okunacak: yayımlanmamış günlük sayılar (son GERI_GUN gün) ve bugünün/dünün mükerrerleri
    istekler: list[tuple[date, int]] = []
    for geri in range(GERI_GUN - 1, -1, -1):
        gun = bugun - timedelta(days=geri)
        if not (sayilar.get(gun.isoformat()) or {}).get("normal"):
            istekler.append((gun, 0))
    for gun in (bugun - timedelta(days=1), bugun):
        kayit = sayilar.get(gun.isoformat()) or {}
        if hours_since(kayit.get("mukerrer_kontrol"), now) >= MUKERRER_SAAT:
            istekler.append((gun, int(kayit.get("mukerrer") or 0) + 1))

    adaylar: list[Candidate] = []
    okunan = basarili = yeni = ilgili = yeni_bilgi = 0
    for gun, muk in istekler:
        kayit = sayilar.setdefault(gun.isoformat(), {})
        while True:
            try:
                r = ctx.fetcher.get(fihrist_adresi(gun, muk))
            except Exception as exc:
                ctx.notes.append(f"Resmî Gazete okunamadı ({gun.isoformat()}{f' mükerrer {muk}' if muk else ''}): {exc}")
                break
            basarili += 1
            if muk:
                kayit["mukerrer_kontrol"] = to_iso(now)
            liste = maddeler(r.text, gun, muk)
            if not liste:
                break   # henüz yayımlanmadı ya da bu numarada mükerrer yok
            okunan += 1
            if muk:
                kayit["mukerrer"] = muk
            else:
                kayit["normal"] = to_iso(now)
            for madde in liste:
                h = short_hash(madde.url)
                if h in seen_set:
                    continue
                seen.append(h)
                seen_set.add(h)
                yeni += 1
                ifadeler = eslesen(madde.baslik)
                if not ifadeler and bayram_yakin and YARARLANMA.search(fold(madde.baslik)):
                    ifadeler = [YARARLANMA_ADI]
                if ilk or not ifadeler:
                    continue
                ilgili += 1
                detay = ""
                try:
                    detay = ayrinti_metni(ctx.fetcher, madde.url)
                except Exception as exc:
                    ctx.notes.append(f"Resmî Gazete metni okunamadı: {madde.url} ({exc})")
                yayin = datetime(gun.year, gun.month, gun.day, tzinfo=TZ)
                aday = _candidate_from_item(src, ctx, title=madde.baslik, url=madde.url, detail=detay,
                                            published=yayin, publisher=YAYINCI)
                # İptal/erteleme başlıkları (ör. "… İhalesinin İptali") resmî kaynaktan gelince bir kaydı doğrudan
                # iptal ederdi; Resmî Gazete'de bunlar bilgi olarak bildirilir, karar elle değerlendirilir.
                if aday and aday.kind and not aday.cancel:
                    adaylar.append(aday)   # karar bildirimi kayıt akışından gider
                else:
                    ozet = best_quote(detay) if detay else ""
                    bildirimler.append(_bilgi_kaydi(madde, gun, muk, ifadeler, ozet, now))
                    yeni_bilgi += 1
            if not muk or muk >= MUKERRER_EN_FAZLA:
                break
            muk += 1   # bir mükerrer bulunduysa sonrakine de bakılır

    # Sorun: hiçbir sayfa okunamadı ya da dünün ve bugünün sayısında hiç madde bulunamadı (site her gün yayımlar;
    # sayfa yapısı değişmiş ya da bakım/engel sayfası geliyor olabilir). Bu turda bulunan bir madde varsa hata
    # verilmez (yoksa "görüldü" sayılan madde kaybolurdu), yalnızca not düşülür.
    sorun = None
    if istekler and not basarili:
        sorun = "Resmî Gazete içindekiler sayfası okunamadı."
    elif not any((sayilar.get(g.isoformat()) or {}).get("normal") for g in (bugun, bugun - timedelta(days=1))):
        sorun = "Dünün ve bugünün Resmî Gazete içindekilerinde madde bulunamadı; sayfa yapısı değişmiş olabilir."
    if sorun and not (adaylar or yeni_bilgi):
        raise CollectError(sorun)
    if sorun:
        ctx.notes.append(sorun)

    if ilk and okunan:
        st["baslangic"] = to_iso(now)
    sinir = (bugun - timedelta(days=SAKLA_GUN)).isoformat()
    for k in [k for k in sayilar if k < sinir]:
        del sayilar[k]
    st["seen"] = seen[-3000:]
    del bildirimler[:-30]
    if ilk:
        info = f"{okunan} sayı (başlangıç kaydı)"
    elif not istekler:
        info = "yeni sayı beklenmiyor"
    else:
        info = f"{okunan} sayı okundu, {yeni} yeni madde, {ilgili} ilgili"
    return CollectResult(adaylar, info)


# ---------------------------------------------------------------------------
# Bildirimler
# ---------------------------------------------------------------------------

def _satirlar(cfg, b: dict) -> tuple[str, str, str]:
    from .messages import Text, _link, esc

    head = "RESMÎ GAZETE"
    gun = date.fromisoformat(b["tarih"])
    sayi = f"{fmt_date(datetime(gun.year, gun.month, gun.day))} tarihli" + (
        f" mükerrer ({b['mukerrer']}.)" if b.get("mukerrer") else "")
    t = Text().line(f"<b>[{head}] {esc(b['baslik'])}</b>", f"[{head}] {b['baslik']}")
    t.line(esc(" · ".join(x for x in (f"{sayi} Resmî Gazete", (b.get("tur") or "").capitalize()) if x)))
    t.line(f"Eşleşen: {esc(', '.join(b.get('eslesen') or []))}")
    if b.get("ozet"):
        t.line(f"<i>“{esc(shorten(b['ozet'], 280))}”</i>", f"“{shorten(b['ozet'], 280)}”")
    t.line(f"Metin: {_link(b['url'], 'Resmî Gazete')}", f"Metin: {b['url']}")
    if YARARLANMA_ADI in (b.get("eslesen") or []):
        t.line("Bayramda köprü ve otoyolların ücretsiz olması bu başlıkla yayımlanır. Kararı açıp kapsamına ve tarihlerine bakın.")
    else:
        t.line("Başlıktan ücret ya da ücretsiz geçiş kararı anlaşılmadı; bilgi amaçlı. Ücreti etkiliyorsa metni kontrol edin.")
    h, p = t.render()
    return f"[Tarife Radarı] {head}: {shorten(b['baslik'], 120)}", h, p


def mesajlar(cfg, state: dict, sent: dict, now: datetime) -> list:
    """Gönderilmemiş bilgi bildirimleri (Telegram + e-posta)."""
    from .notify import Message

    out = []
    for src in cfg.sources:
        if src.type != "resmi_gazete" or not src.enabled:
            continue
        for b in (state.get(src.id) or {}).get("bildirimler") or []:
            if b["key"] in sent or hours_since(b["at"], now) >= BILDIRIM_GUN * 24:
                continue
            subject, h, p = _satirlar(cfg, b)
            out.append(Message(key=b["key"], channels=("telegram", "email"), subject=subject, html=h, plain=p))
    return out
