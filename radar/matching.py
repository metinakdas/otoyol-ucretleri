"""Geçiş adı eşleme ve haber/duyuru sınıflandırma."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .config import CrossingCfg
from .textutil import fold, sentences, shorten

KIND_PRICE = "ucret_degisikligi"
KIND_FREE = "ucretsiz_gecis"

_FREE = [r"ucretsiz", r"ucret alinmayacak", r"ucret alinmaz", r"bedava", r"ucret odemeden"]
# "Ücretsiz" sözcüğü her zaman ücretsiz geçiş kararı değildir. Olumsuz ve soru biçimleri metinden çıkarılır; aynı
# cümlede kalan başka bir "ücretsiz" yine sayılır ("köprüler ücretsiz, Avrasya Tüneli ücretsiz değil").
_FREE_DEGIL = re.compile(
    r"\b(?:ucretsiz|bedava)\s+(?:(?:gecis|hak|kapsam|uygulama)\w*\s+){0,3}"
    r"(?:degil|yok|olmayacak|olmaz|olmadi|uygulanmayacak|disinda)"
    r"|\b(?:ucretsiz|bedava)\s+(?:\S+\s+){0,2}?m[iu]\b"
)
# Bayramdan sonraki kullanım sayıları: "ücretsiz köprü ve otoyollardan 15 milyon araç geçti"
_KULLANIM = re.compile(
    r"\b(?:arac|tasit|vatandas|kisi|yolcu|surucu)\w*\s+(?:\S+\s+){0,6}?"
    r"(?:gecti|gecis yapti|yararlandi|faydalandi|kullandi)\b"
)
_GELECEK = re.compile(r"olacak|alinmayacak|uygulanacak")
# Güçlü ücret ifadeleri: tek başına yeterli
_PRICE_STRONG = [
    r"\bzam(?!an)\w*", r"\btarife\w*", r"yeni ucret\w*",
    r"\bucret\w*\s+(?:artis\w*|guncelle\w*|belirlen\w*|degis\w*)",
]
# Zayıf ücret ifadeleri: ceza, ihale gibi gürültü kelimeleriyle birlikteyse sayılmaz
_PRICE_WEAK = [r"gecis ucret\w*", r"\bfiyat\w*", r"\bindirim\w*"]
_NOISE = [r"\bceza\w*", r"\bihlal\w*", r"\bkacak\w*", r"\bbakiye\w*", r"\bihale\w*", r"\bkaza\w*"]
_PRICE = _PRICE_STRONG + _PRICE_WEAK
# Zam olmadığını söyleyen sözler: "zam yok" metinden çıkarılır, yalanlama cümlesi bütünüyle sayılmaz.
_ZAM_YOK = re.compile(r"\bzam\w*\s+(?:yok|yapilm(?:adi|ayacak|iyor)|gelme(?:di|yecek)|olmayacak|soz konusu degil)\w*")
_YALANLAMA = re.compile(
    r"\biddia\w*.*\b(?:dogru degil|gercegi yansitm|gercek degil|gercek disi)|\b(?:asilsiz|yalanla|dezenformasyon)"
)
# İptal yalnızca başlıktan okunur; gövdedeki "uygulanmayacak" gibi ifadeler çoğu zaman kapsam dışını anlatır.
_CANCEL = [r"\biptal\w*", r"\berte(?:le|len)\w*", r"vazgec\w*", r"geri cekil\w*"]
_EXCLUDE = re.compile(
    r"haric|dahil degil|(?:kapsam|uygulama)\w* disi|kapsamina girmiyor|ucretli olacak|ucretli olmaya devam|"
    r"uygulanmayacak|gecerli olmayacak"
)
_YID = re.compile(r"yap[- ]?islet[- ]?devret|\byid\b")
# "Karayolları Genel Müdürlüğü işletmesindeki otoyollar": köprüler adıyla sayılınca genel ifade yerine böyle yazılır
_KGM_OTOYOL = re.compile(r"\b(?:karayollari genel mudurlug\w*|kgm)\b.{0,60}?\botoyol")


def _any(patterns: list[str], text: str) -> bool:
    return any(re.search(p, text) for p in patterns)


def _ucretsiz_cumleler(text: str) -> list[str]:
    """Bir şeyin ücretsiz olduğunu ya da olacağını söyleyen cümleler."""
    out = []
    for cumle in sentences(text):
        c = _FREE_DEGIL.sub(" ", fold(cumle))
        if _any(_FREE, c) and not c.endswith("?") and (_GELECEK.search(c) or not _KULLANIM.search(c)):
            out.append(cumle)
    return out


def _ucret_degisikligi_mi(text: str) -> bool:
    """Yalanlama cümleleri dışında ücret değişikliğinden söz ediliyor mu?"""
    t = fold(text)
    kalan = " ".join(_ZAM_YOK.sub(" ", c) for c in map(fold, sentences(text)) if not _YALANLAMA.search(c))
    # Konu ücretsiz geçişse ("bayramda ücretsiz mi, geçiş ücreti var mı?") zayıf ifade fiyat haberi sayılmaz
    zayif = _any(_PRICE_WEAK, kalan) and not _any(_NOISE, t) and not _any(_FREE, t)
    return _any(_PRICE_STRONG, kalan) or zayif


@dataclass
class Classification:
    kind: str | None            # KIND_PRICE | KIND_FREE | None
    cancel: bool
    crossings: list[str]        # metinde adı geçen geçişler
    generic: bool               # "köprü ve otoyollar" gibi genel ifade var mı
    excluded: list[str] = field(default_factory=list)


class Matcher:
    def __init__(self, crossings: list[CrossingCfg], generic_phrases: list[str]):
        self.crossings = crossings
        pairs = []
        for c in crossings:
            for alias in [c.name, *c.aliases]:
                fa = fold(alias)
                if fa and c.aliases:  # adı listesi boş olanlar (ör. KGM otoyolları) yalnızca genel ifadeyle eşleşir
                    pairs.append((fa, c.id))
        # Uzun ad önce: "1915 çanakkale köprüsü" kısa addan önce denenir
        self._aliases = sorted(set(pairs), key=lambda p: -len(p[0]))
        self._generic = [fold(p) for p in generic_phrases if p]

    @staticmethod
    def _position(haystack: str, needle: str) -> int:
        m = re.search(r"(?<![a-z0-9])" + re.escape(needle) + r"(?![a-z0-9])", haystack)
        return m.start() if m else -1

    def find_crossings(self, text: str) -> list[str]:
        """Metinde adı geçen geçişler, metindeki sırasıyla."""
        t = fold(text)
        first: dict[str, int] = {}
        for alias, cid in self._aliases:
            pos = self._position(t, alias)
            if pos >= 0 and (cid not in first or pos < first[cid]):
                first[cid] = pos
        return sorted(first, key=first.get)

    def is_generic(self, text: str) -> bool:
        t = fold(text)
        return any(p in t for p in self._generic)

    def find_excluded(self, text: str) -> list[str]:
        """"... hariç" gibi cümlelerde adı geçen geçişler."""
        out: list[str] = []
        for sentence in sentences(text):
            fs = fold(sentence)
            if not _EXCLUDE.search(fs):
                continue
            ids = self.find_crossings(sentence)
            if _YID.search(fs):  # "yap-işlet-devret ile yapılanlar hariç" → tüm YİD geçişleri
                # (açılmamış geçişler hariç: "ücretli kalacaklar" arasında sayılmaz)
                ids += [c.id for c in self.crossings if c.panel and fold(c.operator) == "yid"]
            for cid in ids:
                if cid not in out:
                    out.append(cid)
        return out

    def classify(self, text: str, default_crossings: list[str] | tuple = ()) -> Classification | None:
        """İlgisiz metinler için None döner."""
        t = fold(text)
        crossings = self.find_crossings(text)
        generic = self.is_generic(text)
        if not (crossings or generic or default_crossings):
            return None
        cancel = _any(_CANCEL, t)
        kind = KIND_FREE if _ucretsiz_cumleler(text) else KIND_PRICE if _ucret_degisikligi_mi(text) else None
        if kind is None and not cancel:
            return None
        return Classification(kind=kind, cancel=cancel, crossings=crossings, generic=generic,
                              excluded=self.find_excluded(text))

    def free_title(self, title: str) -> bool:
        """Geçiş adı vermeden ücretsiz ulaşım duyuran başlık mı?

        Bakanlık bayram kararını "RAMAZAN BAYRAMI'NDA ÜCRETSİZ ULAŞIM" diye duyurur; köprü ve otoyollar yalnızca
        haberin metninde geçer. Aynı başlık millî bayramlarda yalnızca raylı sistemler için kullanılır."""
        return bool(_ucretsiz_cumleler(title)) and self.classify(title) is None

    def free_scope(self, text: str) -> tuple[list[str], bool] | None:
        """Ücretsiz denen cümlelerdeki geçişler ve "köprü ve otoyollar" gibi genel bir ifade geçip geçmediği."""
        adlar: list[str] = []
        genel = False
        for cumle in _ucretsiz_cumleler(text):
            adlar += [c for c in self.find_crossings(cumle) if c not in adlar]
            genel = genel or self.is_generic(cumle) or bool(_KGM_OTOYOL.search(fold(cumle)))
        return (adlar, genel) if adlar or genel else None

    def classify_free_body(self, title: str, body: str) -> Classification | None:
        """Başlığı geçiş adı vermeyen ücretsiz ulaşım haberini (free_title) metninden sınıflandırır."""
        kapsam = self.free_scope(body) if self.free_title(title) else None
        if kapsam is None:
            return None
        return Classification(kind=KIND_FREE, cancel=_any(_CANCEL, fold(title)), crossings=kapsam[0], generic=kapsam[1],
                              excluded=self.find_excluded(body))

    def crossings_for_document(self, link_text: str, url: str) -> list[CrossingCfg]:
        """KGM tarife PDF'inin hangi geçişlere ait olduğunu tariff_match ifadeleriyle bulur."""
        hay = fold(link_text) + " " + fold(url.rsplit("/", 1)[-1])
        out = []
        for c in self.crossings:
            if any(fold(m) and fold(m) in hay for m in c.tariff_match):
                out.append(c)
        return out


def best_quote(text: str, limit: int = 280) -> str:
    """Kanıt olarak en anlamlı cümle: ücret/ücretsiz/tarih geçen ilk cümle."""
    for s in sentences(text):
        fs = fold(s)
        if _any(_FREE + _PRICE + _CANCEL, fs) and len(s) > 25:
            return shorten(s, limit)
    return shorten(text, limit)
