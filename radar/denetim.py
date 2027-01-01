"""Otomatik doğruluk denetimi.

Gişeden gişeye ücret tablosu (data/ucret-tablosu.json) KGM tarife PDF'lerinden okunur. Okumanın doğru olduğunu
düzenli aralıkla KGM'nin resmî ücret sorgulamasıyla (vatandas.kgm.gov.tr/Toll) karşılaştırarak denetler:
rastgele seçilen gişe çiftleri ve sınıflar için tablodaki ücret ile KGM'nin verdiği ücret aynı mı?

- Resmî sorgulama yalnızca 7 KGM otoyolunu kapsar; diğer tablolar (köprülü/YİD otoyolları) denetlenemez.
- Farklı çıkan çiftler 24 saat sonra yeniden sorulur; iki denetimde üst üste farklıysa teknik gruba
  "[DOĞRULUK DENETİMİ]" uyarısı gider (aynı fark bir kez). Sonuç panelde Duyurular → Kaynaklar altında görünür.
- Tabloya henüz yürürlüğe girmemiş bir tarife okunduysa (ör. Aralık sonunda yeni yıl PDF'leri) o otoyol
  yürürlükten 2 gün sonrasına kadar denetlenmez: sorgulama o güne kadar eski ücreti verebilir.
- Bir denetim en fazla 3 dakika sürer; KGM üst üste yanıt vermezse bırakılır, ertesi gün yeniden denenir.
- Sorgulama, tarayıcıdaki formun yaptığı istekleri yapar (sayfa → gişe listesi → sorgu); haftada ~20 istek,
  aralarında beklemeyle. Hiçbir kişisel veri gönderilmez.
"""

from __future__ import annotations

import hashlib
import html as html_mod
import json
import logging
import random
import re
import time
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation

import httpx

from . import ucret_tablosu
from .guvenlik import redact
from .fetch import FetchError
from .timeutil import from_iso, hours_since, to_iso

log = logging.getLogger(__name__)

SITE = "https://vatandas.kgm.gov.tr"
SORGU = SITE + "/Toll"
GISELER = SITE + "/Toll/GetTolls"
GONDER = SITE + "/"
STATE_KEY = "_denetim"
HATA_GUN = 2           # sorgulama bu kadar gün yapılamazsa teknik gruba bir kez uyarı gider
OZET_SAAT = 24         # bu kadar saattir yapılamayan denetim özet e-postasında "okunamıyor" diye yazılır
YENIDEN_DENE_SAAT = 3  # başarısız denetim en erken bu kadar saat sonra yeniden denenir (KGM kesintileri çoğunlukla kısa)
BILDIRIM_GUN = 7
KM_TOLERANS = 1.0      # km farkı bundan büyükse panelde not edilir (uyarı gitmez; ücret esas)
YURURLUK_PAYI = timedelta(days=2)   # yeni tarife yürürlüğe girdikten sonra KGM sorgusunun güncellenmesi için pay
TEYIT_SAAT = 24        # farklı çıkan çiftler bu kadar saat sonra yeniden sorulur; uyarı iki denetimde üst üste farklıysa
SURE_SINIRI = 180      # bir denetimin en uzun süresi (saniye); radar turu GitHub'da 20 dakikayla sınırlı
ART_ARDA_HATA = 2      # bu kadar sorgu üst üste yanıtsız kalırsa denetim bırakılır
ISTEK_ZAMANASIMI = 25  # saniye; aktarıcı KGM'yi en çok bu kadar bekler (10 saniye çoğu denemede yetmedi)
ACILIS_DENEME = 2      # sorgu sayfası ve gişe listeleri için deneme sayısı; ücret sorguları yinelenmez

# Bizim otoyol kimliği → KGM sorgu sayfasındaki otoyol adında geçen ifade (yalnızca harf/rakam, katlanmış).
KGM_OTOYOLLARI = {
    "anadolu-camlica-akinci": "anadoluotoyolu",
    "avrupa-mahmutbey-edirne": "avrupaotoyolu",
    "cukurova-nigde-mersin-adana": "nigdemersin",
    "cukurova-adana-gaziantep": "adanadogugaziantep",
    "cukurova-gaziantep-sanliurfa": "gaziantepdogusanliurfa",
    "izmir-aydin": "izmiraydin",
    "izmir-cesme": "izmircesme",
}

# KGM sorgusunda tarife PDF'inden farklı yazılan gişeler: sorgudaki ad → tablodaki ad (katlanmış).
KGM_GISE_ADLARI = {
    "kucukkilicli": "kucukilicli",                     # KÜÇÜKKILIÇLI → Küçükılıçlı
    "yumurtalikserbestbolge": "yumurtalikserbestb",    # YUMURTALIK SERBEST BÖLGE → Yumurtalık Serbest B.
}

_SECENEK = re.compile(r'<option[^>]*value="(\d+)"[^>]*>(.*?)</option>', re.S)
_OTOYOL_SECIMI = re.compile(r'<select[^>]*id="HighwayId"[^>]*>(.*?)</select>', re.S)
_ANAHTAR = re.compile(r'name="__RequestVerificationToken"[^>]*value="([^"]+)"')
# Yanıttaki cümle tek bir metin düğümündedir; [^<>] aramayı o düğümle sınırlar (yoksa sayfanın başından yakalar).
_SONUC = re.compile(
    r">\s*(?P<a>[^<>]+?) ile (?P<b>[^<>]+?) arasındaki ücret (?P<s>\d)\.\s*sınıf araçlar için (?P<u>[\d.,]+)\s*TL['’]dir"
    r"(?:\.\s*Bu iki gişe arası mesafe (?P<km>[\d.,]+)\s*km)?",
)
_ETIKET = re.compile(r"<[^>]+>")


class DenetimHatasi(Exception):
    pass


def _anahtar(ad: str | None) -> str:
    anahtar = ucret_tablosu._ad_anahtari(ad)
    return KGM_GISE_ADLARI.get(anahtar, anahtar)


def tl(deger: str) -> Decimal | None:
    """'1.234,50' → 1234.50; '49' → 49."""
    s = deger.strip().rstrip(".")
    s = s.replace(".", "").replace(",", ".") if "," in s else s.replace(".", "")
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def km_sayi(deger: str | None) -> float | None:
    if not deger:
        return None
    try:
        return float(deger.strip().rstrip(".").replace(".", "").replace(",", "."))
    except ValueError:
        return None


def sonuc_coz(sayfa: str) -> dict | None:
    """Sorgu yanıtındaki "A ile B arasındaki ücret 1. sınıf araçlar için 49 TL'dir…" cümlesi."""
    m = _SONUC.search(html_mod.unescape(re.sub(r"\s+", " ", sayfa)))
    if not m:
        return None
    return {"giris": m["a"].strip(), "cikis": m["b"].strip(), "sinif": int(m["s"]), "ucret": tl(m["u"]),
            "km": km_sayi(m["km"])}


def otoyol_secenekleri(sayfa: str) -> dict[str, str]:
    """KGM sorgu sayfasındaki otoyol seçenekleri: bizim otoyol kimliği → KGM'nin otoyol numarası."""
    blok = _OTOYOL_SECIMI.search(sayfa)
    out: dict[str, str] = {}
    for deger, ad in _SECENEK.findall(blok.group(1) if blok else ""):
        anahtar = _anahtar(html_mod.unescape(_ETIKET.sub("", ad)))
        for oid, ifade in KGM_OTOYOLLARI.items():
            if ifade in anahtar and oid not in out:
                out[oid] = deger
    return out


# ---------------------------------------------------------------------------
# KGM ile konuşan kısım
# ---------------------------------------------------------------------------

class Sorgulayici:
    def __init__(self, fetcher):
        self.f = fetcher
        self.belirtec: str | None = None
        self.otoyollar: dict[str, str] = {}

    @staticmethod
    def _dene(istek):
        """Denetimin tamamı bu yanıtlara bağlı: tek bir kopukluk bütün denetimi düşürmesin."""
        for kalan in range(ACILIS_DENEME - 1, -1, -1):
            try:
                return istek()
            except FetchError:
                if not kalan:
                    raise

    def ac(self) -> None:
        r = self._dene(lambda: self.f.get(SORGU))
        m = _ANAHTAR.search(r.text)
        if not m:
            raise DenetimHatasi("sorgu sayfasında form anahtarı bulunamadı; sayfa yapısı değişmiş olabilir")
        self.belirtec = html_mod.unescape(m.group(1))
        self.otoyollar = otoyol_secenekleri(r.text)
        if not self.otoyollar:
            raise DenetimHatasi("sorgu sayfasında bilinen otoyol bulunamadı; sayfa yapısı değişmiş olabilir")

    def giseler(self, oid: str) -> list[str]:
        r = self._dene(lambda: self.f.post(GISELER, {"highwayId": self.otoyollar[oid]}))
        try:
            veri = json.loads(r.text)
        except ValueError:
            raise DenetimHatasi("gişe listesi JSON değil") from None
        return [str(x) for x in veri if isinstance(x, str)]

    def sor(self, oid: str, giris: str, cikis: str, sinif: int) -> dict | None:
        r = self.f.post(GONDER, {
            "HighwayId": self.otoyollar[oid], "EntranceTollId": giris, "ExitTollId": cikis,
            "SinifId": str(sinif), "__RequestVerificationToken": self.belirtec or "",
        })
        yeni = _ANAHTAR.search(r.text)   # her yanıt yeni bir form anahtarı taşır
        if yeni:
            self.belirtec = html_mod.unescape(yeni.group(1))
        return sonuc_coz(r.text)


# ---------------------------------------------------------------------------
# Örnek seçimi ve karşılaştırma
# ---------------------------------------------------------------------------

def denetlenebilir(data: dict | None) -> list[dict]:
    return [o for o in (data or {}).get("otoyollar") or [] if o.get("id") in KGM_OTOYOLLARI]


def imza(otoyollar: list[dict]) -> str:
    icerik = [(o["id"], o.get("gecerlilik"), o.get("ucret"), o.get("ucret_geri")) for o in otoyollar]
    return hashlib.sha256(json.dumps(icerik, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def _sayi_mi(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def havuz(o: dict, kgm_adlari: dict[str, str]) -> list[tuple[int, int]]:
    """KGM'de adı bulunan iki istasyon arasındaki, ücreti dolu (giriş, çıkış) çiftleri.

    0 TL'lik çiftler (ör. Kınalı – Küçükılıçlı) alınmaz: KGM sorgusu onlara ücret yerine hata sayfası döndürür."""
    adlar = [s["ad"] if isinstance(s, dict) else s for s in o.get("istasyonlar") or []]
    var = [i for i, ad in enumerate(adlar) if _anahtar(ad) in kgm_adlari]
    out = []
    for g in var:
        for c in var:
            if g == c:
                continue
            try:
                f = ucret_tablosu.ucret_hucresi(o, g, c)
            except (IndexError, TypeError):
                continue
            if isinstance(f, list) and any(_sayi_mi(v) and v > 0 for v in f):
                out.append((g, c))
    return out


def ornekle(otoyollar: list[dict], adlar: dict[str, dict[str, str]], n: int, rng: random.Random,
            takip: list[dict] | None = None) -> list[dict]:
    """n örnek: önce önceki denetimde farklı çıkanlar, sonra otoyollara sırayla dağıtılmış rastgele çiftler."""
    by_id = {o["id"]: o for o in otoyollar}
    secilen: list[dict] = []
    gorulen: set[tuple] = set()

    def ekle(o: dict, g: int, c: int, sinif: int) -> None:
        ist = o["istasyonlar"]
        gad = ist[g]["ad"] if isinstance(ist[g], dict) else ist[g]
        cad = ist[c]["ad"] if isinstance(ist[c], dict) else ist[c]
        secilen.append({"otoyol": o["id"], "otoyol_adi": o.get("ad") or o["id"], "g": g, "c": c,
                        "giris": gad, "cikis": cad, "sinif": sinif})
        gorulen.add((o["id"], g, c, sinif))

    for t in takip or []:
        o = by_id.get(t.get("otoyol"))
        if not o:
            continue
        ist = [_anahtar(s["ad"] if isinstance(s, dict) else s) for s in o["istasyonlar"]]
        try:
            g, c = ist.index(_anahtar(t["giris"])), ist.index(_anahtar(t["cikis"]))
        except ValueError:
            continue
        if _anahtar(t["giris"]) not in adlar.get(o["id"], {}) or _anahtar(t["cikis"]) not in adlar.get(o["id"], {}):
            continue
        try:   # tablo değişmiş olabilir (ör. yön kısıtıyla hücre boşaltıldı): yalnızca hâlâ ücreti olan çift
            f, sinif = ucret_tablosu.ucret_hucresi(o, g, c), int(t["sinif"])
        except (IndexError, TypeError, ValueError):
            continue
        if isinstance(f, list) and 1 <= sinif <= len(f) and _sayi_mi(f[sinif - 1]) and (o["id"], g, c, sinif) not in gorulen:
            ekle(o, g, c, sinif)

    havuzlar = {o["id"]: havuz(o, adlar.get(o["id"], {})) for o in otoyollar}
    sira = [oid for oid in havuzlar if havuzlar[oid]]
    rng.shuffle(sira)
    deneme = 0
    while len(secilen) < n and sira and deneme < n * 20:
        oid = sira[deneme % len(sira)]
        deneme += 1
        o = by_id[oid]
        g, c = rng.choice(havuzlar[oid])
        f = ucret_tablosu.ucret_hucresi(o, g, c)
        siniflar = [k + 1 for k, v in enumerate(f) if _sayi_mi(v) and v > 0]
        sinif = rng.choice(siniflar)
        if (oid, g, c, sinif) in gorulen:
            continue
        ekle(o, g, c, sinif)
    return secilen


def karsilastir(o: dict, ornek: dict, kgm: dict | None, kgm_giris: str, kgm_cikis: str) -> dict:
    f = ucret_tablosu.ucret_hucresi(o, ornek["g"], ornek["c"])
    bizim = f[ornek["sinif"] - 1]
    try:
        km_bizim = ucret_tablosu.ucret_hucresi({**o, "ucret": o.get("km"), "ucret_geri": None, "yonlu": False},
                                               ornek["g"], ornek["c"])
    except (IndexError, TypeError):
        km_bizim = None
    out = {k: ornek[k] for k in ("otoyol", "otoyol_adi", "giris", "cikis", "sinif")}
    out.update(tablo=bizim, km_tablo=km_bizim if _sayi_mi(km_bizim) else None)
    if kgm is None:
        return {**out, "durum": "belirsiz", "neden": "KGM yanıtında ücret cümlesi yok"}
    if (_anahtar(kgm["giris"]) != _anahtar(kgm_giris) or _anahtar(kgm["cikis"]) != _anahtar(kgm_cikis)
            or kgm["sinif"] != ornek["sinif"]):
        return {**out, "durum": "belirsiz", "neden": "KGM yanıtı başka bir sorguya ait"}
    out.update(kgm=float(kgm["ucret"]) if kgm["ucret"] is not None else None, km_kgm=kgm["km"])
    if kgm["ucret"] is None:
        return {**out, "durum": "belirsiz", "neden": "KGM ücreti okunamadı"}
    ayni = Decimal(str(bizim)) == kgm["ucret"]
    out["durum"] = "ayni" if ayni else "farkli"
    if out["km_tablo"] is not None and kgm["km"] is not None and abs(out["km_tablo"] - kgm["km"]) > KM_TOLERANS:
        out["km_farki"] = True
    return out


def denetle(data: dict, fetcher, now: datetime, n: int = 10, takip: list[dict] | None = None, *,
            otoyollar: list[dict] | None = None, sure_siniri: float = SURE_SINIRI) -> dict:
    """Bir denetim. Bağlantı/sayfa hatasında DenetimHatasi ya da ağ hatası yükseltir."""
    bas = time.monotonic()

    def sure_doldu() -> bool:
        return time.monotonic() - bas > sure_siniri

    otoyollar = denetlenebilir(data) if otoyollar is None else otoyollar
    if not otoyollar:
        raise DenetimHatasi("ücret tablosunda resmî sorgulamanın kapsadığı otoyol yok")
    s = Sorgulayici(fetcher)
    s.ac()
    otoyollar = [o for o in otoyollar if o["id"] in s.otoyollar]
    adlar: dict[str, dict[str, str]] = {}      # otoyol → {ad anahtarı: KGM'deki ad}
    eslesmeyen: list[str] = []
    for o in otoyollar:
        if sure_doldu():
            raise DenetimHatasi(f"KGM sorgusu çok yavaş: gişe listeleri {sure_siniri:.0f} saniyede alınamadı")
        kgm = {_anahtar(a): a for a in s.giseler(o["id"])}
        adlar[o["id"]] = kgm
        for ist in o.get("istasyonlar") or []:
            ad = ist["ad"] if isinstance(ist, dict) else ist
            if _anahtar(ad) not in kgm:
                eslesmeyen.append(f"{ad} ({o['id']})")
    rng = random.Random(to_iso(now))
    ornekler = ornekle(otoyollar, adlar, n, rng, takip)
    if not ornekler:
        raise DenetimHatasi("karşılaştırılacak gişe çifti bulunamadı (gişe adları KGM listesiyle eşleşmiyor)")
    by_id = {o["id"]: o for o in otoyollar}
    sonuclar = []
    art_arda = 0
    for ornek in ornekler:
        if sure_doldu():
            break   # kalan örnekler bir sonraki denetime
        o = by_id[ornek["otoyol"]]
        kg, kc = adlar[o["id"]][_anahtar(ornek["giris"])], adlar[o["id"]][_anahtar(ornek["cikis"])]
        temel = {k: ornek[k] for k in ("otoyol", "otoyol_adi", "giris", "cikis", "sinif")}
        try:
            kgm = s.sor(o["id"], kg, kc, ornek["sinif"])
        except Exception as exc:
            art_arda += 1
            if art_arda >= ART_ARDA_HATA:
                raise DenetimHatasi(f"KGM sorgusu üst üste {art_arda} kez yanıt vermedi: {redact(exc)[:160]}") from None
            sonuclar.append({**temel, "durum": "belirsiz", "neden": f"sorgu yapılamadı: {redact(exc)[:120]}"})
            continue
        art_arda = 0
        try:
            sonuclar.append(karsilastir(o, ornek, kgm, kg, kc))
        except Exception as exc:   # tek örneğin beklenmedik verisi denetimi durdurmasın
            sonuclar.append({**temel, "durum": "belirsiz", "neden": f"karşılaştırılamadı: {redact(exc)[:120]}"})
    belirsiz = sum(r["durum"] == "belirsiz" for r in sonuclar)
    if not sonuclar or belirsiz * 2 > len(sonuclar):
        neden = next((r.get("neden") for r in sonuclar if r.get("neden")), "") if sonuclar else "süre doldu"
        raise DenetimHatasi(f"KGM yanıtlarının çoğundan ücret okunamadı ({belirsiz}/{len(sonuclar)}); sorgu sayfası "
                            f"değişmiş olabilir ({neden})")
    return {
        "zaman": to_iso(now),
        "toplam": len(sonuclar),
        "ayni": sum(r["durum"] == "ayni" for r in sonuclar),
        "farkli": [r for r in sonuclar if r["durum"] == "farkli"],
        "belirsiz": sum(r["durum"] == "belirsiz" for r in sonuclar),
        "km_farki": [r for r in sonuclar if r.get("km_farki")],
        "otoyol": len({r["otoyol"] for r in sonuclar}),
        "eslesmeyen": eslesmeyen[:30],
        "ornekler": sonuclar,
    }


# ---------------------------------------------------------------------------
# Radar turu
# ---------------------------------------------------------------------------

def zamani_geldi(cfg, st: dict, otoyollar: list[dict], now: datetime) -> bool:
    if hours_since(st.get("son_deneme"), now) < (YENIDEN_DENE_SAAT if st.get("hata") else TEYIT_SAAT):
        return False
    return (bool(st.get("hata")) or bool(st.get("teyit")) or st.get("imza") != imza(otoyollar)
            or hours_since(st.get("son_basari"), now) >= cfg.settings.denetim_gun * 24)


def yururlukte(o: dict, now: datetime) -> bool:
    """Tablodaki tarife, KGM sorgusunun da güncellenmiş olması beklenecek kadar önce yürürlüğe girdi mi?"""
    g = from_iso(o.get("gecerlilik"))
    return g is None or g + YURURLUK_PAYI <= now


def _denetim_gunu(st: dict) -> str | None:
    """Ertelenen denetimin yapılacağı ilk an (yürürlük + pay)."""
    g = from_iso((st.get("ertelendi") or {}).get("yururluk"))
    return to_iso(g + YURURLUK_PAYI) if g else None


def _fark_anahtari(r: dict) -> tuple:
    return (r["otoyol"], _anahtar(r["giris"]), _anahtar(r["cikis"]), int(r["sinif"]))


def _fark_satiri(r: dict) -> str:
    return (f"{r['otoyol_adi']}: {r['giris']} → {r['cikis']} {r['sinif']}. sınıf · tablo {_para(r['tablo'])}, "
            f"KGM {_para(r.get('kgm'))}")


def _para(v) -> str:
    if v is None:
        return "?"
    d = Decimal(str(v))
    return (f"{d:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".").removesuffix(",00")) + " TL"


def _bildirim(key: str, kind: str, lines: list[str], now: datetime) -> dict:
    return {"key": key, "kind": kind, "at": to_iso(now), "lines": lines}


def kontrol(cfg, store, state: dict, now: datetime, *, transport: httpx.BaseTransport | None = None,
            zorla: bool = False) -> list[str]:
    """Zamanı geldiyse denetimi yapar, sonucu state'e yazar. Günlük notlarını döndürür."""
    from .fetch import Fetcher

    if not cfg.settings.denetim and not zorla:
        return []
    st = state.setdefault(STATE_KEY, {})
    data = store.read(ucret_tablosu.DOSYA, None)
    tum = denetlenebilir(data)
    if not tum:
        return []
    # Yeni tarifesi henüz yürürlüğe girmemiş (ya da yeni girmiş) otoyollar örneklenmez: KGM sorgusu eski ücreti verir
    otoyollar = tum if zorla else [o for o in tum if yururlukte(o, now)]
    if not otoyollar:
        # Yalnızca yürürlük tarihi yazılır: her turda değişen bir alan state.json'ı her turda yeniden yazdırırdı
        st["ertelendi"] = {"yururluk": min(o["gecerlilik"] for o in tum)}
        return []
    st.pop("ertelendi", None)
    if not zorla and not zamani_geldi(cfg, st, otoyollar, now):
        return []

    st["son_deneme"] = to_iso(now)
    delay = 0 if transport is not None else cfg.settings.request_delay
    onceki = (st.get("sonuc") or {}).get("farkli") or []
    takip = [{k: r[k] for k in ("otoyol", "giris", "cikis", "sinif")} for r in onceki]
    try:
        # İstemci kendisi yinelemez: yavaş bir KGM radar turunu uzatmasın (denetim birkaç saat sonra yeniden denenir)
        with Fetcher(cfg.settings.user_agent, min_delay=delay, transport=transport, timeout=ISTEK_ZAMANASIMI,
                     retries=0) as fetcher:
            sonuc = denetle(data, fetcher, now, cfg.settings.denetim_ornek, takip, otoyollar=otoyollar)
    except Exception as exc:
        log.debug("Doğruluk denetimi yapılamadı", exc_info=True)
        st["hata"] = redact(exc, cfg.settings)[:300]
        st.setdefault("hata_baslangic", to_iso(now))
        if hours_since(st["hata_baslangic"], now) >= HATA_GUN * 24:
            _ekle(st, _bildirim(f"denetim-hata:{st['hata_baslangic'][:10]}", "hata", [
                "[DOĞRULUK DENETİMİ YAPILAMIYOR] KGM ücret sorgulaması",
                f"{int(hours_since(st['hata_baslangic'], now) // 24)} gündür denetim yapılamıyor.",
                f"Son hata: {st['hata']}",
                f"Adres: {SORGU}",
                "Sayfa yapısı değişmiş ya da erişim engellenmiş olabilir. \"python -m radar denetim\" ile deneyin.",
            ], now))
        return [f"Doğruluk denetimi yapılamadı: {st['hata']}"]

    st.pop("hata", None)
    st.pop("hata_baslangic", None)
    st.update(son_basari=to_iso(now), imza=imza(otoyollar), sonuc=sonuc)
    gecmis = st.setdefault("gecmis", [])
    gecmis.append({"zaman": sonuc["zaman"], "toplam": sonuc["toplam"], "ayni": sonuc["ayni"],
                   "farkli": len(sonuc["farkli"]), "belirsiz": sonuc["belirsiz"]})
    del gecmis[:-12]
    # Uyarı yalnızca iki denetimde üst üste farklı çıkan çiftler için (KGM'nin bir kaynağı geç güncellenmiş olabilir);
    # yeni farklar 24 saat sonra yeniden sorulur
    onceki_anahtar = {_fark_anahtari(r) for r in onceki}
    teyitli = [r for r in sonuc["farkli"] if _fark_anahtari(r) in onceki_anahtar]
    sonuc["teyit_bekliyor"] = len(sonuc["farkli"]) - len(teyitli)
    if sonuc["teyit_bekliyor"]:
        st["teyit"] = True
    else:
        st.pop("teyit", None)
    if teyitli:
        imzasi = hashlib.sha256(json.dumps(sorted(_fark_satiri(r) for r in teyitli),
                                           ensure_ascii=False).encode()).hexdigest()[:12]
        n = len(teyitli)
        _ekle(st, _bildirim(f"denetim:{imzasi}", "fark", [
            f"[DOĞRULUK DENETİMİ] {n}/{sonuc['toplam']} ücret KGM sorgulamasından farklı",
            "Ücret tablosu (KGM tarife PDF'leri) KGM'nin resmî ücret sorgulamasıyla karşılaştırıldı; aşağıdakiler "
            "en az 24 saat arayla iki denetimde üst üste farklı çıktı:",
            *(f"• {_fark_satiri(r)}" for r in teyitli[:15]),
            "PDF okuma hatası ya da KGM'nin iki kaynağından birinin güncellenmemiş olması olabilir. "
            "Hesaplayıcı tablodaki ücreti gösterir.",
            f"Elle kontrol: {SORGU}",
        ], now))
    return [f"Doğruluk denetimi: {sonuc['ayni']}/{sonuc['toplam']} aynı"
            + (f", {len(sonuc['farkli'])} farklı" if sonuc["farkli"] else "")
            + (f", {sonuc['belirsiz']} belirsiz" if sonuc["belirsiz"] else "")]


def _ekle(st: dict, b: dict) -> None:
    liste = st.setdefault("bildirimler", [])
    if all(x["key"] != b["key"] for x in liste):
        liste.append(b)
    del liste[:-10]


def mesajlar(state: dict, sent: dict, now: datetime) -> list:
    """Gönderilmemiş denetim uyarıları (teknik grup)."""
    from .notify import Message

    out = []
    for b in (state.get(STATE_KEY) or {}).get("bildirimler") or []:
        if b["key"] in sent or hours_since(b["at"], now) >= BILDIRIM_GUN * 24:
            continue
        head, body = b["lines"][0], b["lines"][1:]
        h = "\n".join([f"<b>{html_mod.escape(head)}</b>", *(html_mod.escape(x) for x in body)])
        out.append(Message(key=b["key"], channels=("tech",), subject=f"[Tarife Radarı] {head}", html=h,
                           plain="\n".join(b["lines"])))
    return out


def sorun(state: dict, now: datetime) -> tuple[str, str] | None:
    """Denetim bir günden uzun süredir yapılamıyorsa özet e-postası için (uzun, kısa) satır."""
    st = state.get(STATE_KEY) or {}
    saat = hours_since(st.get("hata_baslangic"), now) if st.get("hata") and st.get("hata_baslangic") else 0
    if saat < OZET_SAAT:
        return None
    ad = "Doğruluk denetimi (KGM ücret sorgulaması)"
    return f"{ad}: {int(saat)} saattir yapılamıyor ({st['hata'][:120]})", f"{ad} ({int(saat)} saattir)"


def panel_ozeti(state: dict) -> dict | None:
    st = state.get(STATE_KEY)
    if not st:
        return None
    s = st.get("sonuc") or {}
    return {
        "son_basari": st.get("son_basari"),
        "son_deneme": st.get("son_deneme"),
        "hata": st.get("hata"),
        "hata_baslangic": st.get("hata_baslangic"),
        "denetim_gunu": _denetim_gunu(st),
        "ertelendi": st.get("ertelendi"),
        "toplam": s.get("toplam"),
        "ayni": s.get("ayni"),
        "belirsiz": s.get("belirsiz"),
        "farkli": [{k: r.get(k) for k in ("otoyol_adi", "giris", "cikis", "sinif", "tablo", "kgm")}
                   for r in s.get("farkli") or []],
        "teyit_bekliyor": bool(st.get("teyit")),
        "sorgu": SORGU,
    }
