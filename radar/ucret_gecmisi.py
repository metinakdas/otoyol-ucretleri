"""Otoyol gişe ücretlerinin geçmişi (data/ucret-gecmisi.json): hangi tarihte kaç liraydı.

ucret-tablosu.json yalnızca KGM'nin son tarifesini tutar; yeni tarife gelince üzerine yazılır. Bu modül üzerine
yazılacak ücretleri tarihleriyle saklar. Köprü ve tünellerin tarihli kaydı ayrıdır (data/crossings.json, prices.py).

Her otoyol için:
  guncel    tablodaki ücretlerin başlangıcı ve radarın onları kaydettiği an (ücretlerin kendisi tabloda durur);
            gecerlilik: bu bilginin ait olduğu tablonun tarihi; tarihsiz: KGM tarihi değiştirmeden ücreti değiştirdi,
            başlangıç değişikliğin görüldüğü andır
  donemler  önceki ücretler, eskiden yeniye (kalkti: KGM belgeyi sayfasından kaldırdı)

Dönem, ücretlerin aynı kaldığı süredir. KGM aynı ücretleri yeni tarihle yayımlarsa ya da radar aynı belgeyi düzeltilmiş
kurallarla yeniden okursa yeni dönem açılmaz.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Set
from datetime import datetime, timedelta

from .store import Store
from .timeutil import TZ, from_iso, to_iso
from .ucret_tablosu import DOSYA as TABLO
from .ucret_tablosu import _karsi_gise, ucret_hucresi

DOSYA = "ucret-gecmisi.json"
SCHEMA = 1
_ILK = datetime(1, 1, 1, tzinfo=TZ)        # başlangıcı bilinmeyen kayıt en eskidir


def _an(iso: str | None) -> datetime:
    return from_iso(iso) or _ILK


def _adlar(o: dict) -> list[str]:
    return [s["ad"] if isinstance(s, dict) else s for s in o["istasyonlar"]]


def _ucretler(o: dict) -> dict[tuple, list]:
    """Gişe adlarıyla bütün ücretler: sütun sırası, konum ya da belge adı değişikliği ücret farkı sayılmaz."""
    adlar = _adlar(o)
    out: dict[tuple, list] = {}
    for g, giris in enumerate(adlar):
        for c, cikis in enumerate(adlar):
            f = ucret_hucresi(o, g, c)
            if f is not None:
                out[giris, cikis] = f
    for s in o.get("serbest_gecis") or []:
        out["serbest", s.get("ad"), s.get("yon")] = s.get("ucret")
    return out


def _ayni(a: dict, b: dict) -> bool:
    """Ücretler aynı mı. KGM yalnızca bir gişenin adını değiştirdiyse de aynıdır."""
    def sirayla(o: dict) -> list:
        return [o["ucret"], o.get("ucret_geri"), [s.get("ucret") for s in o.get("serbest_gecis") or []]]
    return _ucretler(a) == _ucretler(b) or sirayla(a) == sirayla(b)


def _donem(o: dict, guncel: dict) -> dict:
    return {
        "baslangic": guncel["baslangic"], "bitis": None, "kayit": guncel["kayit"],
        **({"tarihsiz": True} if guncel.get("tarihsiz") else {}),
        "ad": o.get("ad"), "yol": o.get("yol"), "yonlu": bool(o.get("yonlu")), "istasyonlar": _adlar(o),
        "ucret": o["ucret"], "ucret_geri": o.get("ucret_geri"),
        "serbest_gecis": [{k: s.get(k) for k in ("ad", "yon", "ucret")} for s in o.get("serbest_gecis") or []],
    }


def _onceki_biter(y: dict, bas: datetime) -> None:
    """Son dönem, yenisinden bir saniye önce biter; daha önce KGM sayfasından kalkmışsa bitişi değişmez."""
    if y["donemler"]:
        son = y["donemler"][-1]
        if not son.get("kalkti") or _an(son["bitis"]) >= bas:
            son["bitis"] = to_iso(bas - timedelta(seconds=1))
            son.pop("kalkti", None)


def _baslat(y: dict, n: dict, baslangic: str | None, now: datetime) -> None:
    """Tablodaki ücretlerin (n) dönemini açar. Tarihi yoksa ya da önceki dönemden sonra değilse (KGM'nin düzeltmesi,
    geri alınan zam, yazım hatası) dönem ücretin görüldüğü andan başlar. Kayıtlı dönem hiçbir durumda silinmez;
    yalnızca geri gelen aynı tarife birleşir."""
    son = y["donemler"][-1] if y["donemler"] else None
    if son and baslangic and _an(son["baslangic"]) >= _an(baslangic):
        if _ayni(son, n):
            y["donemler"].pop()
            y["guncel"] = {k: son[k] for k in ("baslangic", "kayit", "tarihsiz") if k in son}
            return
        baslangic = None
    _onceki_biter(y, _an(baslangic) if baslangic else now)
    y["guncel"] = {"baslangic": baslangic or to_iso(now), "kayit": to_iso(now)}
    if not baslangic:
        y["guncel"]["tarihsiz"] = True


def isle(gecmis: dict, eski: dict[str, dict], yeni: dict[str, dict], now: datetime,
         degisen: Set[str] = frozenset()) -> list[str]:
    """Tablo `eski`den `yeni`ye geçerken üzerine yazılacak ücretleri geçmişe alır; alınan otoyolların kimlikleri döner.

    degisen: belgesinin içeriği değişen otoyollar. Tarih aynıyken ücret değiştiyse KGM'nin düzeltmesini radarın
    kendi okuma kuralı düzeltmesinden ayırır.
    """
    alinan: list[str] = []
    for oid in [*yeni, *(i for i in eski if i not in yeni)]:
        o, n = eski.get(oid), yeni.get(oid)
        y = gecmis["otoyollar"].setdefault(oid, {"guncel": None, "donemler": []})
        if o and (y["guncel"] or {"gecerlilik": ""}).get("gecerlilik") != o.get("gecerlilik"):
            # Geçmiş tutulmadan önce yazılmış ya da geçmişe işlenememiş tablo: ne zaman kaydedildiği bilinmiyor
            _baslat(y, o, o.get("gecerlilik"), now)
            y["guncel"]["kayit"] = None
        g = y["guncel"]
        basladi = bool(g) and _an(g["baslangic"]) < now
        if n is None:
            if basladi:
                y["donemler"].append({**_donem(o, g), "bitis": to_iso(now), "kalkti": True})
                alinan.append(oid)
            y["guncel"] = None
            continue
        tarih = n.get("gecerlilik")
        if o is None:
            if not (g and g["baslangic"] == tarih):
                _baslat(y, n, tarih, now)
        elif _ayni(o, n):
            # Ücret aynı, dönem sürer. Başlamamış tarifenin ya da tarihsiz düzeltmenin tarihi sonradan belli olabilir
            onceki = _an(y["donemler"][-1]["baslangic"]) if y["donemler"] else _ILK
            if tarih and (g.get("tarihsiz") or not basladi) and _an(tarih) > onceki:
                g["baslangic"] = tarih
                g.pop("tarihsiz", None)
                _onceki_biter(y, _an(tarih))
        elif tarih != o.get("gecerlilik") or oid in degisen:
            if basladi:                    # hiç başlamamış tarife geçmişe girmez
                y["donemler"].append(_donem(o, g))
                alinan.append(oid)
            _baslat(y, n, tarih, now)
        y["guncel"]["gecerlilik"] = tarih
    return alinan


# ---------------------------------------------------------------------------- dosya

def oku(store: Store) -> dict:
    return store.read(DOSYA, None) or {"schema": SCHEMA, "otoyollar": {}}


def metin(gecmis: dict) -> str:
    """Her dönem tek satır: bir tarifenin yüzlerce ücreti Git farkında tek satır görünür, dosya küçük kalır."""
    def kisa(v) -> str:
        return json.dumps(v, ensure_ascii=False, separators=(",", ":"))

    yollar = []
    for oid, y in gecmis["otoyollar"].items():
        donemler = ",\n".join("        " + kisa(d) for d in y["donemler"])
        yollar.append(f'    {kisa(oid)}: {{\n      "guncel": {kisa(y["guncel"])},\n      "donemler": ['
                      + (f"\n{donemler}\n      " if donemler else "") + "]\n    }")
    return f'{{\n  "schema": {SCHEMA},\n  "otoyollar": {{\n' + ",\n".join(yollar) + "\n  }\n}\n"


def yaz(store: Store, gecmis: dict) -> bool:
    return store.write_text(DOSYA, metin(gecmis))


# ---------------------------------------------------------------------------- ilk kurulum

def _uyarla(d: dict, o: dict) -> dict:
    """Git'ten gelen eski dönemi bugünkü tablonun gişelerine taşır. Eski sürümler bugünkü okuma kurallarından önce
    yazıldı: Batı ve Doğu Hereke tek gişeydi, yapılamayan bazı hareketlerin ücreti duruyordu."""
    yer = {ad: i for i, ad in enumerate(d["istasyonlar"])}
    adlar = _adlar(o)
    sira = [yer[ad] if ad in yer else next((i for x, i in yer.items() if _karsi_gise(x, ad)), None) for ad in adlar]

    def ucret(g: int, c: int) -> list | None:
        if sira[g] is None or sira[c] is None or ucret_hucresi(o, g, c) is None:
            return None
        return ucret_hucresi(d, sira[g], sira[c])

    n = range(len(adlar))
    return {**d, "yonlu": bool(o.get("yonlu")), "istasyonlar": adlar,
            "ucret": [[ucret(j, i) for j in range(i)] for i in n],
            "ucret_geri": [[ucret(i, j) for j in range(i)] for i in n] if o.get("ucret_geri") else None}


def gitten_kur(store: Store) -> dict:
    """Geçmişi ucret-tablosu.json'un Git'teki eski sürümlerinden kurar. Tek seferliktir; radar turu kullanmaz."""
    def git(*args: str) -> str:
        return subprocess.run(["git", "-C", str(store.root), *args], check=True, capture_output=True).stdout.decode("utf-8")

    surumler = [json.loads(git("show", f"{c}:./{TABLO}"))
                for c in git("log", "--reverse", "--format=%H", "--", TABLO).split()]
    surumler.append(store.read(TABLO, None) or surumler[-1])
    gecmis: dict = {"schema": SCHEMA, "otoyollar": {}}
    onceki: dict[str, dict] = {}
    for tablo in surumler:
        simdi = {o["id"]: o for o in tablo["otoyollar"]}
        isle(gecmis, onceki, simdi, from_iso(tablo["olusturma"]))
        onceki = simdi
    for oid, y in gecmis["otoyollar"].items():
        if oid in onceki:
            y["donemler"] = [_uyarla(d, onceki[oid]) for d in y["donemler"]]
    return gecmis
