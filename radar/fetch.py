"""Nazik HTTP istemcisi: robots.txt'e uyar, aynı siteye istekleri aralıklı gönderir, koşullu GET kullanır."""

from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass, field
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx

log = logging.getLogger(__name__)


class FetchError(Exception):
    pass


@dataclass
class FetchResult:
    url: str
    final_url: str
    status: int
    content: bytes = b""
    headers: dict = field(default_factory=dict)
    not_modified: bool = False
    encoding: str | None = None

    @property
    def text(self) -> str:
        """Başlıkta karakter seti varsa onu, yoksa UTF-8'i, o da olmazsa Windows-1254'ü (Türkçe) dener."""
        if self.encoding:
            try:
                return self.content.decode(self.encoding)
            except (LookupError, UnicodeDecodeError):
                pass
        try:
            return self.content.decode("utf-8")
        except UnicodeDecodeError:
            return self.content.decode("windows-1254", errors="replace")

    @property
    def content_type(self) -> str:
        return (self.headers.get("content-type") or "").split(";")[0].strip().lower()

    @property
    def is_pdf(self) -> bool:
        return self.content_type == "application/pdf" or self.content[:5] == b"%PDF-"


#: Aktarıcı (vekil) üzerinden okunan siteler. KGM ve Avrasya Tüneli sunucuları 11 Aralık 2026'dan beri
#: GitHub Actions'ın IP adreslerinden gelen bağlantıları düşürüyor; bu sitelere giden istekler, VEKIL_URL ve
#: VEKIL_ANAHTAR tanımlıysa Cloudflare'deki aktarıcıya (tetikleyici/vekil/) gönderilir. Tanımlı değilse
#: (ör. yerelde) istekler doğrudan gider. Aktarıcının kendi izin listesi de aynı siteleri içermelidir.
VEKIL_SITELERI = frozenset({
    "www.kgm.gov.tr", "kgm.gov.tr", "vatandas.kgm.gov.tr",
    "www.avrasyatuneli.com", "avrasyatuneli.com",
})


class VekilTransport(httpx.BaseTransport):
    """Belirli sitelere giden istekleri aktarıcıya yönlendirir; diğerlerini olduğu gibi iç taşıyıcıya verir.

    Hedef adres X-Vekil-Hedef başlığıyla gider, yanıt (yönlendirmeler dahil) hedeften gelmiş gibi döner;
    httpx yönlendirmeyi izlerken yeni istek yine buradan geçer. Aktarıcının kendi hatası (X-Vekil-Hata)
    bağlantı hatası sayılır ki hata kaydında gerçek neden görünsün."""

    def __init__(self, vekil_url: str, anahtar: str, siteler=VEKIL_SITELERI,
                 ic: httpx.BaseTransport | None = None):
        self.vekil_url = vekil_url
        self.anahtar = anahtar
        self.siteler = frozenset(siteler)
        self.ic = ic or httpx.HTTPTransport()

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        if request.url.host not in self.siteler:
            return self.ic.handle_request(request)
        request.read()
        basliklar = [(k, v) for k, v in request.headers.raw if k.lower() not in (b"host", b"content-length")]
        basliklar += [(b"X-Vekil-Hedef", str(request.url).encode()), (b"X-Vekil-Anahtar", self.anahtar.encode())]
        aktarilan = httpx.Request(request.method, self.vekil_url, headers=basliklar, content=request.content,
                                  extensions=request.extensions)
        yanit = self.ic.handle_request(aktarilan)
        if yanit.headers.get("x-vekil-hata"):
            yanit.read()
            ileti = yanit.text.strip()[:200]
            yanit.close()
            raise httpx.ConnectError(f"aktarıcı {yanit.status_code}: {ileti}", request=request)
        return yanit

    def close(self) -> None:
        self.ic.close()


def vekil_transport_ortamdan() -> VekilTransport | None:
    """VEKIL_URL ve VEKIL_ANAHTAR ortam değişkenleri tanımlıysa aktarıcı taşıyıcısını döndürür."""
    url = os.environ.get("VEKIL_URL", "").strip()
    anahtar = os.environ.get("VEKIL_ANAHTAR", "").strip()
    if not url or not anahtar:
        return None
    if not url.startswith("https://"):
        raise ValueError("VEKIL_URL https:// ile başlamalı.")
    return VekilTransport(url, anahtar)


class Fetcher:
    def __init__(
        self,
        user_agent: str,
        *,
        timeout: float = 30.0,
        min_delay: float = 2.0,
        retries: int = 2,
        respect_robots: bool = True,
        transport: httpx.BaseTransport | None = None,
        max_bytes: int = 15_000_000,
    ):
        self.client = httpx.Client(
            headers={
                "User-Agent": user_agent,
                "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.5",
            },
            timeout=timeout,
            follow_redirects=True,
            transport=transport if transport is not None else vekil_transport_ortamdan(),
        )
        self.user_agent = user_agent
        self.min_delay = min_delay
        self.retries = retries
        self.respect_robots = respect_robots
        self.max_bytes = max_bytes
        self._last_request: dict[str, float] = {}
        self._robots: dict[str, RobotFileParser | None] = {}

    def close(self) -> None:
        self.client.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    # -- yardımcılar --------------------------------------------------------

    def _wait_turn(self, host: str) -> None:
        last = self._last_request.get(host)
        if last is not None and self.min_delay > 0:
            remaining = self.min_delay - (time.monotonic() - last)
            if remaining > 0:
                time.sleep(remaining)
        self._last_request[host] = time.monotonic()

    def allowed(self, url: str) -> bool:
        if not self.respect_robots:
            return True
        parsed = urlparse(url)
        host = f"{parsed.scheme}://{parsed.netloc}"
        if host not in self._robots:
            parser: RobotFileParser | None = None
            try:
                self._wait_turn(parsed.netloc)
                resp = self.client.get(host + "/robots.txt")
                if resp.status_code == 200 and "text" in resp.headers.get("content-type", "text"):
                    parser = RobotFileParser()
                    parser.parse(resp.text.splitlines())
            except httpx.HTTPError as exc:
                log.debug("robots.txt okunamadı (%s): %s", host, exc)
            self._robots[host] = parser
        parser = self._robots[host]
        return True if parser is None else parser.can_fetch(self.user_agent, url)

    # -- ana işlev ----------------------------------------------------------

    def get(self, url: str, *, etag: str | None = None, last_modified: str | None = None,
            headers: dict | None = None) -> FetchResult:
        headers = dict(headers or {})
        if etag:
            headers["If-None-Match"] = etag
        if last_modified:
            headers["If-Modified-Since"] = last_modified
        return self._request("GET", url, headers=headers)

    def post(self, url: str, data: dict, *, headers: dict | None = None) -> FetchResult:
        """Form gönderimi (ör. KGM ücret sorgulama). Yalnızca sorgu yapan, bir şey değiştirmeyen formlar için;
        GET ile aynı kurallar: robots.txt, site başına bekleme, sunucu hatasında yeniden deneme."""
        return self._request("POST", url, headers=dict(headers or {}), data=data)

    def _request(self, method: str, url: str, *, headers: dict, data: dict | None = None) -> FetchResult:
        if not self.allowed(url):
            raise FetchError(f"robots.txt bu adrese erişime izin vermiyor: {url}")
        host = urlparse(url).netloc
        last_exc: Exception | None = None
        for attempt in range(self.retries + 1):
            self._wait_turn(host)
            try:
                resp = self.client.request(method, url, headers=headers, data=data)
            except httpx.HTTPError as exc:
                last_exc = exc
                log.debug("İstek hatası (%s, deneme %d): %s", url, attempt + 1, exc)
                if attempt < self.retries and self.min_delay > 0:
                    time.sleep(self.min_delay * (attempt + 1))
                continue
            if resp.status_code == 304:
                return FetchResult(url=url, final_url=str(resp.url), status=304,
                                   headers=dict(resp.headers), not_modified=True)
            if resp.status_code >= 500 and attempt < self.retries:
                last_exc = FetchError(f"Sunucu hatası {resp.status_code}")
                if self.min_delay > 0:
                    time.sleep(self.min_delay * (attempt + 1))
                continue
            if resp.status_code >= 400:
                raise FetchError(f"HTTP {resp.status_code}: {url}")
            content = resp.content
            if len(content) > self.max_bytes:
                raise FetchError(f"Yanıt çok büyük ({len(content)} bayt): {url}")
            ctype = resp.headers.get("content-type", "")
            charset = None
            if "charset=" in ctype.lower():
                charset = ctype.lower().split("charset=", 1)[1].split(";")[0].strip().strip('"') or None
            return FetchResult(
                url=url,
                final_url=str(resp.url),
                status=resp.status_code,
                content=content,
                headers={k.lower(): v for k, v in resp.headers.items()},
                encoding=charset,
            )
        raise FetchError(f"Erişilemedi: {url} ({last_exc})")
