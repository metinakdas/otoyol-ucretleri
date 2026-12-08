"""Otoyolların gerçek yol çizgisi: OpenStreetMap yol ağından (OSRM ile) bir kez çekilir, data/yol-geometri.json'a yazılır.

Panel rotayı gişe noktalarını düz çizgilerle birleştirerek çizer. Bu dosya varsa iki gişe arasındaki parçayı
gerçek yol çizgisinden keser. Panelin CSP'si dış bağlantıya izin vermez (connect-src 'self'); geometri bu
yüzden yalnızca burada, elle çalıştırılan bir komutla çekilir ve depoya statik dosya olarak konur:

    python -m radar yol-geometri [--osrm URL] [--yalniz <otoyol kimliği>]

Zamanlanmış radar turunda ÇALIŞMAZ. Gişe konumları değişince (config/giseler.yaml → ucret-tablosu.json) elle
yeniden çalıştırılır. --yalniz verilirse mevcut dosya okunur, yalnızca o otoyol ve ona değen bağlantılar yenilenir.

Ana hat yöntemi:
1. İlk ve son (konumlu) gişe arasında rota çekilir. Ara noktalarda geri dönülebilir (continue_straight=false).
2. Gidiş-dönüş dikenleri temizlenir: çizginin kendi üstünden geri döndüğü parçalar (kavşak kolundaki gişeye girip
   çıkma; OSRM'in noktayı karşı şeride oturtup dönmek için kavşağa gitmesi).
3. Her gişenin çizgiye uzaklığı ölçülür. Tablo sırasında art arda gelen ve ARA_NOKTA_M'den uzak gişeler bir
   öbektir:
   - Öbek ilk gişeden hemen sonra geliyor ve ilk gişenin ötesindeyse (tablonun ilk gişesi yolun ucunda değil),
     çizgi o yöne uzatılır: öbek ilk gişeden önce, uzaktan yakına ara nokta olur. Sondaki öbek için de aynısı.
   - Ortadaki öbek için önceki (p) ve sonraki (q) gişe arasındaki çizgi boyu ile öbekten geçen kuş uçuşu yol
     karşılaştırılır. Öbekten geçmek KOL_ORANI katından uzunsa öbek ana hattan ayrılan bir koldadır (ör. Çukurova:
     Toprakkale'den İskenderun'a): ara nokta yapılmaz. Değilse OSRM başka yoldan gitmiştir: öbek ara nokta yapılıp
     rota yeniden çekilir. Yeni çizgide p–q arası KOL_ORANI katından fazla uzarsa öbek yine kol sayılıp çıkarılır.
4. Ara nokta yapılan gişe varsa rota bir kez daha, ara noktalar gişelerin ana hattaki izdüşümüne taşınarak
   çekilir ("cilalama"): kavşak kolundaki gişeye girip çıkan dikenler kaynağında önlenir. Sonuç daha kötüyse
   (daha az gişe çizgi yakınında ya da çizgi belirgin uzun) önceki çizgi kalır.
5. Douglas-Peucker ile sadeleştirilir (SADE_M), her gişenin çizgi üzerindeki izdüşümü çizgiye köşe olarak
   eklenir; o köşenin sırası "istasyon_n"e yazılır (çizgiye UZAK_M'den uzak ya da konumsuz gişe: null). Çizgi en
   dıştaki iki gişe izdüşümünde kırpılır (OSRM'in son noktada dönmek için gittiği kavşak halkası kalmasın).

Bir tablo ağaç biçimliyse tek çizgi bütün gişelerden geçemez: ana gövde çizilir, koldaki gişeler null kalır
(panel o gişeler için düz çizgiye döner). Tablo sırası yol sırası değilse istasyon_n artan olmaz; üreteç bunu
doğrulama çıktısında "SIRA BOZUK" diye yazar.

Kol gişeleri: ana hatta oturmayan (istasyon_n'i null kalan) konumlu her gişe için kol çizgisi çekilir. Ana hatta
gişenin izdüşümünden KOL_ARAMA_M önceki ve sonraki noktalardan gişeye iki rota istenir; rotanın ana hatta yakın
(KOL_YAKIN_M) kaldığı son nokta kolun ayrıldığı kavşaktır. Kısa kol veren rota alınır. Ayrılma noktası ana hat
çizgisine köşe olarak eklenir (istasyon_n kaydırılır); "kollar"a {"n": ayrılma köşesi, "cizgi": ayrılma → gişe}
yazılır. Kol KOL_EN_UZUN_M'den uzunsa ya da çekilemezse atlanır (doğrulama çıktısında yazılır).

Bağlantılar (tablolar arası gişesiz yol): a gişesinden, ara serbest geçiş noktalarından (ab) geçerek b gişesine.
OSRM uç noktayı çift şeritli yolun öbür şeridine oturtursa rota dönmek için uzak bir kavşağa gider; çizgi
tablodaki yol_km'den belirgin uzunsa ters yön (b'den ba noktalarından a'ya) de çekilir, kısası ters çevrilip alınır.

Dosya biçimi (panel buna göre okur):
    {"schema": 1, "olusturma": ISO zaman, "kaynak": "OpenStreetMap katkıcıları (ODbL), OSRM ile",
     "otoyollar": {"<otoyol id>": {"cizgi": "<polyline5>", "istasyon_n": [int|null, ...], "km": 123.4,
                                   "kollar": {"<istasyon sırası>": {"n": int, "cizgi": "<polyline5>"}}}},
     ("kollar" isteğe bağlı; yalnızca kol gişesi varsa yazılır, o gişelerin istasyon_n'i null kalır)
     "baglantilar": [{"a": {"otoyol", "ad"}, "b": {"otoyol", "ad"}, "cizgi": "<polyline5>", "km": 12.3,
                      "gecis": "<Boğaz bağlantısında geçiş kimliği; yoksa alan yok>"}]}
Polyline: Google algoritması, hassasiyet 5, koordinat sırası (enlem, boylam).
"""

from __future__ import annotations

import math
import time
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field
from typing import Callable

import httpx

from . import __version__
from .store import Store
from .timeutil import now as tz_now, to_iso

DOSYA = "yol-geometri.json"
TABLO = "ucret-tablosu.json"
SEMA = 1
KAYNAK = "OpenStreetMap katkıcıları (ODbL), OSRM ile"
OSRM_VARSAYILAN = "https://router.project-osrm.org"
# Genel bir tanıtım: kişisel bilgi (ad, e-posta, depo adresi) gönderilmez.
USER_AGENT = f"TarifeRadari-yol-geometri/{__version__} (tek seferlik geometri cekimi)"
BEKLEME_SN = 1.1           # iki OSRM isteği arasında en az bu kadar beklenir (herkese açık sunucunun kuralı: ≤1 istek/sn)

UZAK_M = 3000.0            # gişe çizgiye bundan uzaksa istasyon_n'i null
ARA_NOKTA_M = 3000.0       # gişe çizgiye bundan uzaksa ara nokta yapılıp rota yeniden çekilir
SADE_M = 20.0              # Douglas-Peucker toleransı
ON_SADE_M = 4.0            # diken temizliğinden önce yalnızca hızı için yapılan hafif sadeleştirme
DIKEN_M = 350.0            # gidiş ve dönüş kolu bu kadar yakınsa aynı yol sayılır (çift şerit arası + kavşak)
DIKEN_DEVAM_M = 800.0      # diken boyunca (ilk adımdan sonra) izin verilen kollar arası uzaklık
DIKEN_ADIM_M = 100.0
KOL_ORANI = 1.6            # öbekten geçen yol, öbeksiz yolun bu katından (+ KOL_PAYI_M) uzunsa öbek bir koldadır
KOL_PAYI_M = 3000.0
TERS_ORANI = 1.3           # bağlantı çizgisi yol_km'nin bu katından (+ TERS_PAYI_M) uzunsa ters yön de denenir
TERS_PAYI_M = 500.0
EN_FAZLA_TUR = 6
KOL_ARAMA_M = 30000.0      # kol rotası ana hatta gişe izdüşümünün bu kadar öncesinden/sonrasından başlatılır
KOL_YAKIN_M = 150.0        # kol rotası ana hatta bu kadar yakınken henüz ayrılmamıştır
KOL_EN_UZUN_M = 60000.0    # bundan uzun kol çizilmez (İskenderun kolu ~55 km)

YER_R = 6371008.8
_M_DERECE = YER_R * math.pi / 180.0   # bir enlem derecesinin metre karşılığı

Nokta = tuple[float, float]           # (enlem, boylam)


class YolGeometriHatasi(Exception):
    pass


# ---------------------------------------------------------------------------- polyline (Google, hassasiyet 5)

def _yuvarla(x: float) -> int:
    return int(math.floor(x + 0.5))   # JavaScript Math.round ile aynı (Python round'u çifte yuvarlar)


def polyline_kodla(noktalar: list[Nokta], hassasiyet: int = 5) -> str:
    f = 10 ** hassasiyet
    out: list[str] = []
    onceki = (0, 0)
    for lat, lon in noktalar:
        simdi = (_yuvarla(lat * f), _yuvarla(lon * f))
        for d in (simdi[0] - onceki[0], simdi[1] - onceki[1]):
            v = ~(d << 1) if d < 0 else d << 1
            while v >= 0x20:
                out.append(chr((0x20 | (v & 0x1F)) + 63))
                v >>= 5
            out.append(chr(v + 63))
        onceki = simdi
    return "".join(out)


def polyline_coz(metin: str, hassasiyet: int = 5) -> list[Nokta]:
    f = 10 ** hassasiyet
    out: list[Nokta] = []
    i = lat = lon = 0
    while i < len(metin):
        deger = []
        for _ in range(2):
            sonuc = kayma = 0
            while True:
                b = ord(metin[i]) - 63
                i += 1
                sonuc |= (b & 0x1F) << kayma
                kayma += 5
                if b < 0x20:
                    break
            deger.append(~(sonuc >> 1) if sonuc & 1 else sonuc >> 1)
        lat += deger[0]
        lon += deger[1]
        out.append((lat / f, lon / f))
    return out


# ---------------------------------------------------------------------------- geometri

def mesafe(a: Nokta, b: Nokta) -> float:
    """İki nokta arası büyük daire uzaklığı (metre)."""
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp, dl = p2 - p1, math.radians(b[1] - a[1])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * YER_R * math.asin(min(1.0, math.sqrt(h)))


def uzunluk(noktalar: list[Nokta]) -> float:
    return sum(mesafe(a, b) for a, b in zip(noktalar, noktalar[1:]))


def _birikimli(noktalar: list[Nokta]) -> list[float]:
    cum = [0.0]
    for a, b in zip(noktalar, noktalar[1:]):
        cum.append(cum[-1] + mesafe(a, b))
    return cum


def _izdusum(p: Nokta, a: Nokta, b: Nokta) -> tuple[float, float, Nokta]:
    """p'nin [a, b] parçasına izdüşümü: (uzaklık m, t ∈ [0, 1], izdüşüm noktası). Yerel düzlem yaklaşımı."""
    k = math.cos(math.radians(p[0]))
    ax, ay = (a[1] - p[1]) * k, a[0] - p[0]
    bx, by = (b[1] - p[1]) * k, b[0] - p[0]
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    t = 0.0 if l2 == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / l2))
    qx, qy = ax + t * dx, ay + t * dy
    q = (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
    return math.hypot(qx, qy) * _M_DERECE, t, q


def en_yakin(noktalar: list[Nokta], p: Nokta) -> tuple[float, int, float, Nokta]:
    """p'ye en yakın parça: (uzaklık m, parça sırası, t, izdüşüm noktası)."""
    if len(noktalar) == 1:
        return mesafe(noktalar[0], p), 0, 0.0, noktalar[0]
    best = (math.inf, 0, 0.0, noktalar[0])
    for i in range(len(noktalar) - 1):
        a, b = noktalar[i], noktalar[i + 1]
        # Kaba eleme: parçanın kutusu en iyi uzaklıktan daha uzaktaysa izdüşüme gerek yok
        if best[0] < math.inf:
            tol = best[0] / _M_DERECE
            if (p[0] < min(a[0], b[0]) - tol or p[0] > max(a[0], b[0]) + tol
                    or p[1] < min(a[1], b[1]) - tol * 2 or p[1] > max(a[1], b[1]) + tol * 2):
                continue
        d, t, q = _izdusum(p, a, b)
        if d < best[0]:
            best = (d, i, t, q)
    return best


def _nokta_at(noktalar: list[Nokta], cum: list[float], s: float) -> Nokta:
    """Çizgi başından s metre ilerideki nokta."""
    if s <= 0:
        return noktalar[0]
    if s >= cum[-1]:
        return noktalar[-1]
    i = bisect_right(cum, s) - 1
    seg = cum[i + 1] - cum[i]
    t = 0.0 if seg == 0 else (s - cum[i]) / seg
    a, b = noktalar[i], noktalar[i + 1]
    return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))


def _tekrarsiz(noktalar: list[Nokta]) -> list[Nokta]:
    out: list[Nokta] = []
    for p in noktalar:
        if not out or mesafe(out[-1], p) > 0.05:
            out.append(p)
    return out


def sadelestir(noktalar: list[Nokta], tolerans: float = SADE_M) -> list[Nokta]:
    """Douglas-Peucker (yinelemesiz). Uçlar her zaman kalır."""
    n = len(noktalar)
    if n < 3:
        return list(noktalar)
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        i, j = stack.pop()
        if j <= i + 1:
            continue
        a, b = noktalar[i], noktalar[j]
        dmax, kmax = -1.0, -1
        for k in range(i + 1, j):
            d = _izdusum(noktalar[k], a, b)[0]
            if d > dmax:
                dmax, kmax = d, k
        if dmax > tolerans:
            keep[kmax] = True
            stack.append((i, kmax))
            stack.append((kmax, j))
    return [p for p, k in zip(noktalar, keep) if k]


# ---------------------------------------------------------------------------- gidiş-dönüş dikenleri

def _diken(noktalar: list[Nokta], cum: list[float], k: int) -> tuple[float, str] | None:
    """k köşesi bir gidiş-dönüşün dönüm noktası mı? (derinlik m, "ic" | "bas" | "son") ya da None.

    k'dan x metre geri ve x metre ileri giden iki nokta birbirine yakın kaldıkça çizgi kendi üstünden dönüyordur.
    Derinlik, bu yakınlığın sürdüğü en büyük x'tir. Yakınlık çizginin başına/sonuna kadar sürerse diken
    çizginin ucundadır."""
    ck, toplam = cum[k], cum[-1]
    x, derin = DIKEN_M, 0.0
    while True:
        bas, son = ck - x <= 0, ck + x >= toplam
        if bas or son:
            if derin == 0:
                return None
            # Ucun kendisi de karşı kola yakın olmalı
            if bas and mesafe(noktalar[0], _nokta_at(noktalar, cum, 2 * ck)) >= DIKEN_DEVAM_M:
                break
            if son and mesafe(noktalar[-1], _nokta_at(noktalar, cum, 2 * ck - toplam)) >= DIKEN_DEVAM_M:
                break
            derin = ck if bas else toplam - ck
            tur = "bas" if bas else "son"
            return (derin, tur) if mesafe(_nokta_at(noktalar, cum, ck - derin if bas else ck + derin),
                                          noktalar[k]) >= 0.5 * derin else None
        esik = DIKEN_M if derin == 0 else DIKEN_DEVAM_M
        if mesafe(_nokta_at(noktalar, cum, ck - x), _nokta_at(noktalar, cum, ck + x)) >= esik:
            break
        derin = x
        x += DIKEN_ADIM_M
    if derin == 0:
        return None
    # İnce olmalı: dönüm noktası dikenin dibinden derinliğin yarısından uzak (kavşak yonca halkası değil)
    if mesafe(_nokta_at(noktalar, cum, ck - derin), noktalar[k]) < 0.5 * derin:
        return None
    return derin, "ic"


def dikenleri_temizle(noktalar: list[Nokta]) -> tuple[list[Nokta], list[str]]:
    """Çizginin kendi üstünden geri döndüğü parçaları çıkarır. → (çizgi, yapılanların kısa açıklaması)

    Ortadaki diken (kavşak koluna girip çıkma) dibinden kesilip atılır. Baştaki/sondaki diken (OSRM ilk ya da son
    noktayı karşı şeride oturtup dönmek için bir sonraki kavşağa gitmiş) dönüşün bittiği yerden kesilir."""
    pts = _tekrarsiz(noktalar)
    notlar: list[str] = []
    for _ in range(1000):
        if len(pts) < 3:
            break
        cum = _birikimli(pts)
        en_iyi = None
        for k in range(1, len(pts) - 1):
            r = _diken(pts, cum, k)
            if r and (en_iyi is None or r[0] > en_iyi[0]):
                en_iyi = (r[0], k, r[1])
        if en_iyi is None:
            break
        derin, k, tur = en_iyi
        ck, toplam = cum[k], cum[-1]
        if tur == "ic":
            ia = bisect_right(cum, ck - derin)
            ib = bisect_left(cum, ck + derin)
            pts = pts[:ia] + [_nokta_at(pts, cum, ck - derin)] + pts[ib:]
            notlar.append(f"diken çıkarıldı ({derin / 1000:.1f} km)")
        elif tur == "bas":
            pts = [_nokta_at(pts, cum, 2 * ck)] + pts[bisect_right(cum, 2 * ck):]
            notlar.append(f"baştaki diken kesildi ({derin / 1000:.1f} km)")
        else:
            pts = pts[:bisect_left(cum, 2 * ck - toplam)] + [_nokta_at(pts, cum, 2 * ck - toplam)]
            notlar.append(f"sondaki diken kesildi ({derin / 1000:.1f} km)")
        pts = _tekrarsiz(pts)
    return pts, notlar


# ---------------------------------------------------------------------------- gişeleri çizgiye yerleştirme

def istasyonlari_yerlestir(noktalar: list[Nokta], istasyonlar: list[Nokta | None],
                           uzak: float = UZAK_M) -> tuple[list[Nokta], list[int | None], list[float | None]]:
    """Her gişenin çizgi üzerindeki izdüşümünü çizgiye köşe olarak ekler.

    → (yeni çizgi, istasyon_n, uzaklıklar m). İzdüşüm bir köşeye 1 m'den yakınsa o köşe kullanılır.
    Konumsuz ya da çizgiye `uzak`tan uzak gişenin n'i None."""
    n_out: list[int | None] = [None] * len(istasyonlar)
    uzakliklar: list[float | None] = [None] * len(istasyonlar)
    ekle: dict[int, list[tuple[float, Nokta, int]]] = {}
    for si, s in enumerate(istasyonlar):
        if s is None:
            continue
        d, seg, t, q = en_yakin(noktalar, s)
        uzakliklar[si] = d
        if d <= uzak:
            ekle.setdefault(seg, []).append((t, q, si))
    yeni: list[Nokta] = []
    bekleyen: list[int] = []          # bir sonraki köşeye bağlanacak gişeler (izdüşüm o köşenin üstünde)
    for i, p in enumerate(noktalar):
        yeni.append(p)
        for si in bekleyen:
            n_out[si] = len(yeni) - 1
        bekleyen = []
        for t, q, si in sorted(ekle.get(i, []), key=lambda e: e[0]):
            if mesafe(q, yeni[-1]) < 1.0:
                n_out[si] = len(yeni) - 1
            elif i + 1 < len(noktalar) and mesafe(q, noktalar[i + 1]) < 1.0:
                bekleyen.append(si)
            else:
                yeni.append(q)
                n_out[si] = len(yeni) - 1
    return yeni, n_out, uzakliklar


# ---------------------------------------------------------------------------- OSRM

class Osrm:
    """OSRM rota istemcisi. İstekler arasında en az `bekleme` saniye beklenir."""

    def __init__(self, adres: str = OSRM_VARSAYILAN, *, transport: httpx.BaseTransport | None = None,
                 bekleme: float = BEKLEME_SN, uyku: Callable[[float], None] = time.sleep):
        self.adres = adres.rstrip("/")
        self.bekleme = bekleme
        self.uyku = uyku
        self.istek_sayisi = 0
        self._son = None
        self.client = httpx.Client(headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
                                   timeout=httpx.Timeout(90.0, connect=20.0), transport=transport,
                                   follow_redirects=True)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.client.close()

    def _bekle(self) -> None:
        if self._son is not None:
            kalan = self.bekleme - (time.monotonic() - self._son)
            if kalan > 0:
                self.uyku(kalan)
        self._son = time.monotonic()

    def rota(self, noktalar: list[Nokta], yonler: list[int] | None = None) -> list[Nokta]:
        """Noktalardan sırayla geçen araç rotası; (enlem, boylam) listesi.

        yonler: her nokta için aracın gidiş yönü (derece, kuzeyden saat yönünde; ±60° kabul). Köprü gibi iki
        yönlü yolda nokta karşı şeride oturmasın diye verilir (yoksa çizgi köprüyü birkaç kez geçebilir)."""
        if len(noktalar) < 2:
            raise YolGeometriHatasi("rota için en az iki nokta gerekli")
        koord = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in noktalar)
        url = f"{self.adres}/route/v1/driving/{koord}"
        # continue_straight=false: ara noktada geri dönülebilir (yoksa OSRM dönmek için sonraki kavşağa gider)
        params = {"overview": "full", "geometries": "geojson", "steps": "false",
                  "alternatives": "false", "continue_straight": "false"}
        if yonler is not None:
            if len(yonler) != len(noktalar):
                raise YolGeometriHatasi("her nokta için bir yön verilmeli")
            params["bearings"] = ";".join(f"{int(y) % 360},60" for y in yonler)
        r = None
        for deneme in range(4):
            self._bekle()
            self.istek_sayisi += 1
            try:
                r = self.client.get(url, params=params)
            except httpx.HTTPError as exc:
                if deneme == 3:
                    raise YolGeometriHatasi(f"OSRM'e ulaşılamadı: {exc}") from exc
                self.uyku(5 * (deneme + 1))
                continue
            if r.status_code in (429, 500, 502, 503, 504) and deneme < 3:
                self.uyku(5 * (deneme + 1))
                continue
            break
        try:
            data = r.json()
        except ValueError:
            data = {}
        if r.status_code != 200 or data.get("code") != "Ok" or not data.get("routes"):
            kod = data.get("code") or f"HTTP {r.status_code}"
            raise YolGeometriHatasi(f"OSRM rota vermedi: {kod} {data.get('message') or ''}".strip())
        geo = data["routes"][0].get("geometry") or {}
        if isinstance(geo, str):
            return polyline_coz(geo)
        return [(float(lat), float(lon)) for lon, lat in geo.get("coordinates") or []]


# ---------------------------------------------------------------------------- ana hat ve bağlantılar

def _konum(s: dict | None) -> Nokta | None:
    if not s or s.get("lat") is None or s.get("lon") is None:
        return None
    return float(s["lat"]), float(s["lon"])


@dataclass
class HatSonucu:
    cizgi: list[Nokta]
    istasyon_n: list[int | None]
    uzakliklar: list[float | None]
    ara_noktalar: list[int] = field(default_factory=list)   # ara nokta yapılan gişelerin sırası (rota sırasıyla)
    kol: list[int] = field(default_factory=list)            # ana hattın dışındaki kolda kalan gişeler
    notlar: list[str] = field(default_factory=list)
    kollar: dict[int, tuple[int, list[Nokta]]] = field(default_factory=dict)   # gişe sırası → (ayrılma köşesi, çizgi)
    kol_atlanan: list[tuple[int, str]] = field(default_factory=list)          # (gişe sırası, neden)


def _temiz_rota(osrm: Osrm, noktalar: list[Nokta], yon: int | None = None) -> tuple[list[Nokta], list[str]]:
    """OSRM rotası; dikenleri temizlenmiş ve sadeleştirilmiş. yon verilirse bütün noktalarda araç o yöne gider."""
    wps: list[Nokta] = []
    for p in noktalar:                    # aynı yerdeki gişeler (ör. köprünün iki yön gişesi) tek ara nokta
        if not wps or mesafe(wps[-1], p) > 1.0:
            wps.append(p)
    if len(wps) < 2:
        raise YolGeometriHatasi("gişelerin hepsi aynı yerde")
    ham = sadelestir(_tekrarsiz(osrm.rota(wps, None if yon is None else [yon] * len(wps))), ON_SADE_M)
    pts, notlar = dikenleri_temizle(ham)
    return sadelestir(pts, SADE_M), notlar


def _cizgide(pts: list[Nokta], cum: list[float], p: Nokta) -> float:
    """p'nin çizgi üzerindeki izdüşümünün çizgi başından uzaklığı (m)."""
    d, seg, t, q = en_yakin(pts, p)
    return cum[seg] + mesafe(pts[seg], q)


def _cilala(osrm: Osrm, pts: list[Nokta], tn: list[str], ara: list[Nokta], giseler: list[Nokta],
            notlar: list[str]) -> tuple[list[Nokta], list[str]]:
    """Ara noktaları çizgideki izdüşümlerine taşıyıp rotayı yeniden çeker; sonuç daha iyi değilse eskisi kalır."""
    tasinmis = []
    for p in ara:
        d, _seg, _t, q = en_yakin(pts, p)
        tasinmis.append(q if d <= UZAK_M else p)
    try:
        yeni, yeni_tn = _temiz_rota(osrm, tasinmis)
    except YolGeometriHatasi as exc:
        notlar.append(f"cilalama yapılamadı: {exc}")
        return pts, tn

    def yakin(c):
        return sum(1 for g in giseler if en_yakin(c, g)[0] <= UZAK_M)

    def boy(c):
        cum = _birikimli(c)
        return abs(_cizgide(c, cum, ara[-1]) - _cizgide(c, cum, ara[0]))

    if yakin(yeni) >= yakin(pts) and boy(yeni) <= 1.05 * boy(pts) + 1000:
        notlar.append("ara noktalar ana hatta taşınıp yeniden çekildi")
        return yeni, yeni_tn
    notlar.append("cilalama sonucu daha kötü; ilk çizgi kaldı")
    return pts, tn


def uclari_kirp(cizgi: list[Nokta], n: list[int | None]) -> tuple[list[Nokta], list[int | None]]:
    """Çizgiyi en dıştaki iki gişe köşesinin arasına kırpar; istasyon_n kaydırılır."""
    dolu = [x for x in n if x is not None]
    if len(dolu) < 2:
        return cizgi, n
    a, b = min(dolu), max(dolu)
    return cizgi[a:b + 1], [None if x is None else x - a for x in n]


def _otesinde(uc: Nokta, komsu: Nokta, obek: list[Nokta]) -> bool:
    """Öbek, komşudan bakınca ucun ötesinde mi? (öbeğin en uzak gişesi komşuya uçtan uzak ve uç aradaki yolda)"""
    f = max(obek, key=lambda x: mesafe(x, komsu))
    return (mesafe(f, komsu) > mesafe(uc, komsu) + 1000
            and mesafe(komsu, uc) + mesafe(uc, f) <= 1.3 * mesafe(komsu, f) + 1000)


def ana_hat(o: dict, osrm: Osrm) -> HatSonucu:
    """Bir tarife tablosunun ana hat çizgisi (bkz. modül açıklaması)."""
    konumlar = [_konum(s) for s in o["istasyonlar"]]
    konumlu = [i for i, p in enumerate(konumlar) if p is not None]
    if len(konumlu) < 2:
        raise YolGeometriHatasi("konumu bilinen en az iki gişe yok")
    ilk, son = konumlu[0], konumlu[-1]
    bas_ek: list[int] = []        # ilk gişenin ötesine uzatma (rota sırasıyla)
    son_ek: list[int] = []        # son gişenin ötesine uzatma
    orta: set[int] = set()        # tablo sırasıyla aradaki ara noktalar
    kol: set[int] = set()
    adlar = [s["ad"] for s in o["istasyonlar"]]
    notlar: list[str] = []
    denenen: list[tuple[list[int], int, int, float]] = []   # (öbek, p, q, öbeksiz p–q çizgi boyu)

    def sira() -> list[int]:
        return bas_ek + [ilk] + sorted(orta) + [son] + son_ek

    for _ in range(EN_FAZLA_TUR):
        pts, tn = _temiz_rota(osrm, [konumlar[i] for i in sira()])
        cum = _birikimli(pts)
        # Önceki turda ara nokta yapılan öbekler çizgiyi aşırı uzattıysa kol sayılır
        geri_al = False
        for obek, p, q, eski in denenen:
            yeni = abs(_cizgide(pts, cum, konumlar[q]) - _cizgide(pts, cum, konumlar[p]))
            if yeni > KOL_ORANI * eski + KOL_PAYI_M:
                kol.update(obek)
                orta.difference_update(obek)
                geri_al = True
                notlar.append(f"kol (yeniden çekince {adlar[p]}–{adlar[q]} {eski / 1000:.0f} → {yeni / 1000:.0f} km): "
                              + ", ".join(adlar[i] for i in obek))
        denenen = []
        if geri_al:
            continue
        secili = set(sira())
        aday = [i for i in konumlu if i not in kol]
        uzak = {i for i in aday if i not in secili and en_yakin(pts, konumlar[i])[0] > ARA_NOKTA_M}
        if not uzak:
            break
        # Öbekler: tablo sırasında art arda gelen uzak gişeler
        obekler: list[list[int]] = []
        for i in aday:
            if i in uzak:
                if obekler and aday.index(obekler[-1][-1]) == aday.index(i) - 1:
                    obekler[-1].append(i)
                else:
                    obekler.append([i])
        for obek in obekler:
            k0, k1 = aday.index(obek[0]), aday.index(obek[-1])
            p = aday[k0 - 1] if k0 > 0 else None
            q = aday[k1 + 1] if k1 + 1 < len(aday) else None
            if p is None or q is None:          # ilk/son gişe hep ara noktadır; buraya gelinmez
                continue
            # Tablonun ilk (son) gişesi yolun ucunda değilse öbek onun ötesindedir
            if p == ilk and not bas_ek and _otesinde(konumlar[p], konumlar[q], [konumlar[i] for i in obek]):
                bas_ek[:0] = sorted(obek, key=lambda i: -mesafe(konumlar[i], konumlar[p]))
                notlar.append("ilk gişenin ötesine uzatıldı: " + ", ".join(adlar[i] for i in obek))
                continue
            if q == son and not son_ek and _otesinde(konumlar[q], konumlar[p], [konumlar[i] for i in obek]):
                son_ek.extend(sorted(obek, key=lambda i: mesafe(konumlar[i], konumlar[q])))
                notlar.append("son gişenin ötesine uzatıldı: " + ", ".join(adlar[i] for i in obek))
                continue
            eski = abs(_cizgide(pts, cum, konumlar[q]) - _cizgide(pts, cum, konumlar[p]))
            zincir = [konumlar[i] for i in [p, *obek, q]]
            kus = sum(mesafe(a, b) for a, b in zip(zincir, zincir[1:]))
            if kus > KOL_ORANI * eski + KOL_PAYI_M:
                kol.update(obek)
                notlar.append(f"kol ({adlar[p]}–{adlar[q]} çizgide {eski / 1000:.0f} km, öbekten kuş uçuşu "
                              f"{kus / 1000:.0f} km): " + ", ".join(adlar[i] for i in obek))
                continue
            orta.update(obek)
            denenen.append((obek, p, q, eski))
        if not denenen and not (set(sira()) - secili):
            break
    if len(sira()) > 2:
        pts, tn = _cilala(osrm, pts, tn, [konumlar[i] for i in sira()],
                          [konumlar[i] for i in konumlu if i not in kol], notlar)
    notlar.extend(tn)
    cizgi, n, uzakliklar = istasyonlari_yerlestir(pts, konumlar)
    cizgi, n = uclari_kirp(cizgi, n)
    kol_gise = [i for i in konumlu if n[i] is None]
    cizgi, n, kollar, atlanan = kollari_cek(osrm, cizgi, n, {i: konumlar[i] for i in kol_gise})
    return HatSonucu(cizgi, n, uzakliklar, ara_noktalar=[i for i in sira() if i not in (ilk, son)],
                     kol=sorted(kol), notlar=notlar, kollar=kollar, kol_atlanan=atlanan)


def _ayrilma(rota: list[Nokta], ana: list[Nokta]) -> int | None:
    """Rotanın ana hatta yakın kaldığı son noktanın sırası (rota ana hattan başlamıyorsa None)."""
    son = None
    for k, p in enumerate(rota):
        if en_yakin(ana, p)[0] <= KOL_YAKIN_M:
            son = k
    return son


def kol_cizgisi(osrm: Osrm, ana: list[Nokta], gise: Nokta) -> tuple[Nokta, list[Nokta]]:
    """Ana hattan gişeye kol: (ayrılma noktası ana hat üstünde, ayrılma → gişe çizgisi). Çekilemezse hata."""
    cum = _birikimli(ana)
    s = _cizgide(ana, cum, gise)
    adaylar = []
    hatalar = []
    for bas in {max(0.0, s - KOL_ARAMA_M), min(cum[-1], s + KOL_ARAMA_M)}:
        try:
            rota, _ = _temiz_rota(osrm, [_nokta_at(ana, cum, bas), gise])
        except YolGeometriHatasi as exc:
            hatalar.append(str(exc))
            continue
        k = _ayrilma(rota, ana)
        if k is None:
            continue
        _d, _seg, _t, ayrilma = en_yakin(ana, rota[k])
        kol = sadelestir(_tekrarsiz([ayrilma] + rota[k + 1:]), SADE_M)
        if mesafe(kol[-1], gise) < 1.0:
            kol[-1] = gise                # kol tam gişede bitsin
        else:
            kol.append(gise)
        adaylar.append((uzunluk(kol), ayrilma, kol))
    if not adaylar:
        raise YolGeometriHatasi(hatalar[0] if hatalar else "rota ana hattan geçmiyor")
    _l, ayrilma, kol = min(adaylar, key=lambda a: a[0])
    return ayrilma, kol


def kollari_cek(osrm: Osrm, cizgi: list[Nokta], n: list[int | None], giseler: dict[int, Nokta]
                ) -> tuple[list[Nokta], list[int | None], dict[int, tuple[int, list[Nokta]]], list[tuple[int, str]]]:
    """Ana hatta oturmayan gişelerin kollarını çeker; ayrılma noktalarını ana hatta köşe olarak ekler."""
    bulunan: dict[int, tuple[Nokta, list[Nokta]]] = {}
    atlanan: list[tuple[int, str]] = []
    for i, p in giseler.items():
        try:
            ayrilma, kol = kol_cizgisi(osrm, cizgi, p)
        except YolGeometriHatasi as exc:
            atlanan.append((i, f"çekilemedi: {exc}"))
            continue
        if uzunluk(kol) > KOL_EN_UZUN_M:
            atlanan.append((i, f"kol {uzunluk(kol) / 1000:.1f} km (> {KOL_EN_UZUN_M / 1000:.0f} km)"))
            continue
        bulunan[i] = (ayrilma, kol)
    if not bulunan:
        return cizgi, n, {}, atlanan
    # Ayrılma noktalarını ve mevcut gişe köşelerini birlikte yerleştir: köşeler kayar, eşleme korunur
    sirali = sorted(bulunan)
    noktalar: list[Nokta | None] = [None if x is None else cizgi[x] for x in n] + [bulunan[i][0] for i in sirali]
    yeni, yn, _ = istasyonlari_yerlestir(cizgi, noktalar, uzak=math.inf)
    kollar = {}
    for k, i in enumerate(sirali):
        ayrilma_n = yn[len(n) + k]
        kol = bulunan[i][1]
        kol[0] = yeni[ayrilma_n]          # kol tam ana hat köşesinden başlasın
        kollar[i] = (ayrilma_n, kol)
    return yeni, yn[:len(n)], kollar, atlanan


def baglanti_noktalari(b: dict, otoyollar: dict[str, dict], *, ters: bool = False) -> list[Nokta]:
    """Bağlantının a gişesinden ara serbest geçiş noktalarından b gişesine nokta listesi (eksikse hata).

    ters=True: b'den a'ya (ba noktalarından; ba yoksa ab ters sırayla)."""
    oa, ob = otoyollar.get(b["a"]["otoyol"]), otoyollar.get(b["b"]["otoyol"])
    if oa is None or ob is None:
        raise YolGeometriHatasi("otoyol tabloda yok")
    try:
        sa, sb = oa["istasyonlar"][b["a"]["i"]], ob["istasyonlar"][b["b"]["i"]]
    except (IndexError, KeyError, TypeError):
        raise YolGeometriHatasi("gişe sırası tabloda yok") from None
    ara_serbest = b.get("ara_serbest") or {}
    ileri, geri = list(ara_serbest.get("ab") or []), list(ara_serbest.get("ba") or [])
    if ters:
        secim, cevir = (geri, False) if geri else (ileri, True)
    else:
        secim, cevir = (ileri, False) if ileri or b.get("tek_yon") else (geri, True)
    ara: list[Nokta] = []
    for x in secim:
        o = otoyollar.get(x.get("otoyol"))
        try:
            sg = (o or {}).get("serbest_gecis")[x["j"]]
        except (IndexError, KeyError, TypeError):
            raise YolGeometriHatasi(f"serbest geçiş noktası bulunamadı: {x.get('ad')}") from None
        p = _konum(sg)
        if p is None:
            raise YolGeometriHatasi(f"serbest geçiş noktasının konumu yok: {x.get('ad')}")
        ara.append(p)
    if cevir:
        ara.reverse()
    pa, pb = _konum(sa), _konum(sb)
    if pa is None or pb is None:
        eksik = sa["ad"] if pa is None else sb["ad"]
        raise YolGeometriHatasi(f"gişenin konumu yok: {eksik}")
    out: list[Nokta] = []
    for p in ([pb, *ara, pa] if ters else [pa, *ara, pb]):
        if not out or mesafe(out[-1], p) > 1.0:
            out.append(p)
    if len(out) < 2:
        out = [pb, pa] if ters else [pa, pb]
    return out


def _baglanti_yonu(noktalar: list[Nokta], osrm: Osrm) -> list[Nokta]:
    if len(noktalar) == 2 and mesafe(*noktalar) < 1.0:
        return list(noktalar)
    pts, _ = _temiz_rota(osrm, noktalar)
    # Çizgi tam gişeden başlayıp bitsin (OSRM noktaları en yakın yola oturtur)
    if mesafe(pts[0], noktalar[0]) > 1.0:
        pts.insert(0, noktalar[0])
    if mesafe(pts[-1], noktalar[-1]) > 1.0:
        pts.append(noktalar[-1])
    return pts


def baglanti_cizgisi(b: dict, otoyollar: dict[str, dict], osrm: Osrm) -> list[Nokta]:
    """a'dan b'ye bağlantı çizgisi. İleri yön tablodaki yol_km'den belirgin uzunsa ters yön de denenir."""
    pts = _baglanti_yonu(baglanti_noktalari(b, otoyollar), osrm)
    yol_km = b.get("yol_km")
    if isinstance(yol_km, (int, float)) and uzunluk(pts) > TERS_ORANI * yol_km * 1000 + TERS_PAYI_M:
        try:
            geri = _baglanti_yonu(baglanti_noktalari(b, otoyollar, ters=True), osrm)[::-1]
        except YolGeometriHatasi:
            return pts
        if uzunluk(geri) < uzunluk(pts):
            return geri
    return pts


def gecis_cizgisi(b: dict, otoyollar: dict[str, dict], osrm: Osrm, konum: Nokta) -> list[Nokta]:
    """Boğaz bağlantısının bir geçiş seçeneği: a gişesinden geçişin konumundan (köprü/tünel ortası) b gişesine.

    Araç bütün noktalarda a'dan b'ye doğru (doğu ya da batı) gider; köprüde karşı şeride oturmaz."""
    a, bb = baglanti_noktalari(b, otoyollar)[0], baglanti_noktalari(b, otoyollar)[-1]
    yon = 90 if bb[1] >= a[1] else 270
    pts, _ = _temiz_rota(osrm, [a, konum, bb], yon)
    if mesafe(pts[0], a) > 1.0:
        pts.insert(0, a)
    if mesafe(pts[-1], bb) > 1.0:
        pts.append(bb)
    return pts


def _baglanti_anahtari(b: dict, gecis: str | None = None) -> tuple:
    return (b["a"]["otoyol"], b["a"]["ad"], b["b"]["otoyol"], b["b"]["ad"], gecis or b.get("gecis"))


# ---------------------------------------------------------------------------- üretim

@dataclass
class Rapor:
    otoyollar: list[dict] = field(default_factory=list)
    baglantilar: list[dict] = field(default_factory=list)
    hatalar: list[str] = field(default_factory=list)


def _km(m: float) -> float:
    return round(m / 1000, 1)


def _tablo_km(o: dict) -> float | None:
    km = o.get("km") or []
    try:
        v = km[-1][0]
    except (IndexError, TypeError):
        return None
    return float(v) if isinstance(v, (int, float)) else None


def olustur(tablo: dict, osrm: Osrm, *, yalniz: str | None = None, onceki: dict | None = None,
            simdi=None, ilerleme: Callable[[str], None] | None = None,
            gecis_konumlari: dict[str, Nokta] | None = None) -> tuple[dict, Rapor]:
    """Ücret tablosundan geometri dosyasının içeriği. `yalniz` verilirse `onceki`nin geri kalanı korunur.

    gecis_konumlari: Boğaz bağlantısı seçeneklerinin (gecisler) ara noktası, geçiş kimliği → (enlem, boylam)."""
    otoyollar = {o["id"]: o for o in tablo.get("otoyollar") or []}
    if yalniz is not None and yalniz not in otoyollar:
        raise YolGeometriHatasi(f"otoyol tabloda yok: {yalniz} (kimlikler: {', '.join(otoyollar)})")
    onceki = onceki if onceki and onceki.get("schema") == SEMA else {}
    eski_hat = onceki.get("otoyollar") or {}
    eski_bag = {_baglanti_anahtari(b): b for b in onceki.get("baglantilar") or []}
    rapor = Rapor()
    say = ilerleme or (lambda _m: None)

    hatlar: dict[str, dict] = {}
    for oid, o in otoyollar.items():
        if yalniz is not None and oid != yalniz:
            if oid in eski_hat:
                hatlar[oid] = eski_hat[oid]
            continue
        say(f"  {o['ad']} …")
        r = {"id": oid, "ad": o["ad"], "tablo_km": _tablo_km(o), "hata": None}
        try:
            h = ana_hat(o, osrm)
        except YolGeometriHatasi as exc:
            r["hata"] = str(exc)
            rapor.hatalar.append(f"{o['ad']}: {exc}")
            if oid in eski_hat:
                hatlar[oid] = eski_hat[oid]
                r["hata"] += " (önceki çizgi korundu)"
            rapor.otoyollar.append(r)
            continue
        hatlar[oid] = {"cizgi": polyline_kodla(h.cizgi), "istasyon_n": h.istasyon_n, "km": _km(uzunluk(h.cizgi))}
        if h.kollar:
            hatlar[oid]["kollar"] = {str(i): {"n": kn, "cizgi": polyline_kodla(kc)}
                                     for i, (kn, kc) in sorted(h.kollar.items())}
        r.update(_hat_dogrulama(o, h))
        rapor.otoyollar.append(r)

    baglantilar: list[dict] = []
    # Boğaz bağlantısı her geçiş seçeneği için ayrı çizgidir (gecis alanıyla)
    isler = [(b, g, (b.get("gecisler") or {}).get(g, {}).get("yol_km")) for b in tablo.get("baglantilar") or []
             for g in (list(b["gecisler"]) if b.get("gecisler") else [None])]
    for b, gecis, gecis_km in isler:
        key = _baglanti_anahtari(b, gecis)
        if yalniz is not None and yalniz not in (b["a"]["otoyol"], b["b"]["otoyol"]):
            if key in eski_bag:
                baglantilar.append(eski_bag[key])
            continue
        ad = f"{b['a']['ad']} ({b['a']['otoyol']}) → {b['b']['ad']} ({b['b']['otoyol']})" + (f" · {gecis}" if gecis else "")
        r = {"ad": ad, "yol_km": gecis_km if gecis else b.get("yol_km"), "km": None, "durum": None}
        try:
            if gecis:
                konum = (gecis_konumlari or {}).get(gecis)
                if konum is None:
                    raise YolGeometriHatasi(f"{gecis} geçişinin konumu yok (config/crossings.yaml)")
                pts = gecis_cizgisi(b, otoyollar, osrm, konum)
            else:
                pts = baglanti_cizgisi(b, otoyollar, osrm)
            km = _km(uzunluk(pts))
            yol_km = r["yol_km"]
            if isinstance(yol_km, (int, float)) and km > max(3 * yol_km, yol_km + 20):
                raise YolGeometriHatasi(f"çizgi {km} km, beklenen {yol_km} km; OSRM başka yoldan gitmiş")
            r["km"] = km
            if isinstance(yol_km, (int, float)) and yol_km >= 2 and not 0.6 <= km / yol_km <= 1.6:
                r["durum"] = "uzunluk farkı büyük"
            item = {"a": {"otoyol": b["a"]["otoyol"], "ad": b["a"]["ad"]},
                    "b": {"otoyol": b["b"]["otoyol"], "ad": b["b"]["ad"]},
                    "cizgi": polyline_kodla(pts), "km": km}
            if gecis:
                item["gecis"] = gecis
            baglantilar.append(item)
        except YolGeometriHatasi as exc:
            r["durum"] = f"atlandı: {exc}"
        rapor.baglantilar.append(r)

    veri = {"schema": SEMA, "olusturma": to_iso(simdi or tz_now()), "kaynak": KAYNAK,
            "otoyollar": hatlar, "baglantilar": baglantilar}
    return veri, rapor


def _hat_dogrulama(o: dict, h: HatSonucu) -> dict:
    st = o["istasyonlar"]
    konumlu = [(i, _konum(s)) for i, s in enumerate(st) if _konum(s) is not None]
    kus = sum(mesafe(a[1], b[1]) for a, b in zip(konumlu, konumlu[1:]))
    cum = _birikimli(h.cizgi)
    n = h.istasyon_n
    dolu = [(i, x) for i, x in enumerate(n) if x is not None]
    ilk_son = abs(cum[dolu[-1][1]] - cum[dolu[0][1]]) if len(dolu) >= 2 else None
    bozuk = []
    for (i0, n0), (i1, n1) in zip(dolu, dolu[1:]):
        if n1 < n0:
            bozuk.append(f"{st[i0]['ad']} (n={n0}) → {st[i1]['ad']} (n={n1})")
    esit = [f"{st[i0]['ad']} = {st[i1]['ad']}" for (i0, n0), (i1, n1) in zip(dolu, dolu[1:]) if n1 == n0]
    uzakliklar = sorted(((d, st[i]["ad"]) for i, d in enumerate(h.uzakliklar) if d is not None), reverse=True)
    # Tablonun km matrisi varsa ardışık gişeler arası tablo km'si ile çizgi boyu
    parca = []
    km = o.get("km") or []
    for i in range(1, len(st)):
        try:
            t = km[i][i - 1]
        except (IndexError, TypeError):
            t = None
        if isinstance(t, (int, float)) and t >= 2 and n[i] is not None and n[i - 1] is not None:
            c = abs(cum[n[i]] - cum[n[i - 1]]) / 1000
            if not 0.75 <= c / t <= 1.33:
                parca.append(f"{st[i - 1]['ad']}–{st[i]['ad']} çizgide {c:.1f} km, tabloda {t:g} km")
    return {
        "km": _km(uzunluk(h.cizgi)),
        "ilk_son_km": _km(ilk_son) if ilk_son is not None else None,
        "kus_km": _km(kus),
        "en_uzak": [(ad, round(d)) for d, ad in uzakliklar[:3]],
        "konumsuz": [s["ad"] for s, p in zip(st, (_konum(s) for s in st)) if p is None],
        "cizgi_disi": [st[i]["ad"] for i, d in enumerate(h.uzakliklar) if d is not None and n[i] is None],
        "monoton": not bozuk,
        "bozuk": bozuk,
        "esit": esit,
        "parca": parca,
        "ara_nokta": [st[i]["ad"] for i in h.ara_noktalar],
        "kol": [st[i]["ad"] for i in h.kol],
        "notlar": h.notlar,
        "kose": len(h.cizgi),
        "kollar": [f"{st[i]['ad']} ({uzunluk(kc) / 1000:.1f} km, ayrılma n={kn})" for i, (kn, kc) in sorted(h.kollar.items())],
        "kol_atlanan": [f"{st[i]['ad']}: {neden}" for i, neden in h.kol_atlanan],
    }


def dogrulama_satirlari(rapor: Rapor, boyut: int | None = None) -> list[str]:
    out = ["", "Otoyollar (çizgi km · gişeler arası çizgi boyu · tablo km [ilk→son] · gişeler arası kuş uçuşu):"]
    for r in rapor.otoyollar:
        if r.get("hata"):
            out.append(f"  ✗ {r['ad']} [{r['id']}]: {r['hata']}")
            continue
        tkm = f"{r['tablo_km']:.1f}" if r.get("tablo_km") is not None else "—"
        oran = ""
        ref = r.get("tablo_km") or r.get("kus_km")
        if ref and r.get("ilk_son_km"):
            oran = f" (oran {r['ilk_son_km'] / ref:.2f} {'tablo' if r.get('tablo_km') else 'kuş'})"
        out.append(f"  {'✓' if r['monoton'] else '!'} {r['ad']} [{r['id']}]")
        out.append(f"      çizgi {r['km']} km · gişeler arası {r['ilk_son_km']} km · tablo {tkm} km · "
                   f"kuş uçuşu {r['kus_km']} km{oran} · {r['kose']} köşe")
        out.append("      en uzak gişeler: " + ", ".join(f"{ad} {d} m" for ad, d in r["en_uzak"]))
        if r["ara_nokta"]:
            out.append("      ara nokta yapılan: " + ", ".join(r["ara_nokta"]))
        if r["notlar"]:
            out.append("      " + "; ".join(r["notlar"]))
        if r["konumsuz"]:
            out.append("      konumsuz (null): " + ", ".join(r["konumsuz"]))
        if r["cizgi_disi"]:
            out.append(f"      çizgiye {UZAK_M / 1000:.0f} km'den uzak (null): " + ", ".join(r["cizgi_disi"]))
        if r["kollar"]:
            out.append("      kola bağlanan: " + ", ".join(r["kollar"]))
        if r["kol_atlanan"]:
            out.append("      KOL ATLANDI: " + "; ".join(r["kol_atlanan"]))
        if r["esit"]:
            out.append("      aynı köşe: " + ", ".join(r["esit"]))
        if r["parca"]:
            out.append("      tablo km'sinden farklı parçalar: " + "; ".join(r["parca"]))
        if r["kol"] and not r["cizgi_disi"]:
            out.append("      kolda: " + ", ".join(r["kol"]))
        if r["bozuk"]:
            out.append("      SIRA BOZUK (istasyon_n azalıyor): " + "; ".join(r["bozuk"]))
    out.append("")
    out.append("Bağlantılar (çizgi km · tablodaki yol_km):")
    for r in rapor.baglantilar:
        durum = f"  ← {r['durum']}" if r["durum"] else ""
        km = f"{r['km']} km" if r["km"] is not None else "—"
        out.append(f"  {r['ad']}: {km} · {r['yol_km']} km{durum}")
    if boyut is not None:
        out.append("")
        out.append(f"Dosya boyutu: {boyut / 1024:.1f} KB" + ("" if boyut < 400 * 1024 else "  ← hedef 400 KB'ı aşıyor"))
    return out


def calistir(data_dir, *, adres: str = OSRM_VARSAYILAN, yalniz: str | None = None,
             transport: httpx.BaseTransport | None = None, bekleme: float = BEKLEME_SN,
             yazdir: Callable[[str], None] = print, gecis_konumlari: dict[str, Nokta] | None = None) -> int:
    """CLI girişi: tabloyu okur, geometriyi çeker, dosyayı yazar, doğrulamayı yazdırır."""
    store = Store(data_dir)
    tablo = store.read(TABLO, None)
    if not tablo:
        yazdir(f"{TABLO} yok. Önce 'python -m radar ucret-tablosu' çalıştırın.")
        return 1
    onceki = store.read(DOSYA, None)
    yazdir(f"Yol geometrisi OSRM'den çekiliyor ({adres}){f', yalnızca {yalniz}' if yalniz else ''}…")
    try:
        with Osrm(adres, transport=transport, bekleme=bekleme) as osrm:
            veri, rapor = olustur(tablo, osrm, yalniz=yalniz, onceki=onceki, ilerleme=yazdir,
                                  gecis_konumlari=gecis_konumlari)
            istek = osrm.istek_sayisi
    except YolGeometriHatasi as exc:
        yazdir(f"HATA: {exc}")
        return 1
    if not veri["otoyollar"]:
        yazdir("Hiçbir otoyolun çizgisi çekilemedi; dosya yazılmadı.")
        for h in rapor.hatalar:
            yazdir(f"  {h}")
        return 1
    store.write(DOSYA, veri)
    boyut = store.path(DOSYA).stat().st_size
    for line in dogrulama_satirlari(rapor, boyut):
        yazdir(line)
    yazdir(f"\nYazıldı: data/{DOSYA} ({len(veri['otoyollar'])} otoyol, {len(veri['baglantilar'])} bağlantı, "
           f"{istek} OSRM isteği)")
    atlanan = [r for r in rapor.baglantilar if r["km"] is None]
    return 1 if rapor.hatalar or atlanan else 0
