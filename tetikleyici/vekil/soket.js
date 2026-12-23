// Cloudflare'in DNS'i kgm.gov.tr'yi çözemediğinde (HTTP 530) kullanılan yedek yol.
// 21 Aralık 2026'dan beri KGM'nin DNS sunucuları Cloudflare'e yanıt vermiyor (EDE 22: No Reachable Authority).
// Adres Google DNS'ten alınır, IP'ye TCP ile bağlanılır. Cloudflare'in kendi TLS'i sertifikayı IP'ye göre denetlediği
// için (expectedServerHostname canlıda desteklenmiyor) TLS burada kurulur; sertifika hedef ada göre doğrulanır.
import { connect } from "cloudflare:sockets";
import { makeTLSClient, setCryptoImplementation } from "@reclaimprotocol/tls";
import { webcryptoCrypto } from "@reclaimprotocol/tls/webcrypto";

setCryptoImplementation(webcryptoCrypto);

const EN_BUYUK = 20 * 1024 * 1024;

export async function adresBul(ad, sinyal) {
  const y = await fetch(`https://dns.google/resolve?name=${encodeURIComponent(ad)}&type=A`, { signal: sinyal });
  if (!y.ok) throw new Error(`Google DNS ${y.status}`);
  const kayit = ((await y.json()).Answer || []).find((k) => k.type === 1);
  if (!kayit) throw new Error("Google DNS adres döndürmedi");
  return kayit.data;
}

function birlestir(parcalar) {
  const cikti = new Uint8Array(parcalar.reduce((t, p) => t + p.length, 0));
  let i = 0;
  for (const p of parcalar) { cikti.set(p, i); i += p.length; }
  return cikti;
}

function satirSonu(b, bas) {
  for (let i = bas; i + 1 < b.length; i++) if (b[i] === 13 && b[i + 1] === 10) return i;
  return -1;
}

function parcaliCoz(b) {
  const parcalar = [];
  let i = 0;
  for (;;) {
    const s = satirSonu(b, i);
    const metin = s < 0 ? "" : new TextDecoder().decode(b.subarray(i, s)).split(";")[0].trim();
    if (!/^[0-9a-f]+$/i.test(metin)) throw new Error("yanıt yarım kaldı");
    const uzunluk = parseInt(metin, 16);
    if (uzunluk === 0) return birlestir(parcalar);
    if (s + 2 + uzunluk > b.length) throw new Error("yanıt yarım kaldı");
    parcalar.push(b.subarray(s + 2, s + 2 + uzunluk));
    i = s + 2 + uzunluk + 2;
  }
}

function yanitCoz(b, yontem) {
  let bas = 0;
  for (;;) {
    let son = bas;
    for (;;) {
      son = satirSonu(b, son);
      if (son < 0) throw new Error(`yanıt başlığı eksik (${b.length} bayt: ${JSON.stringify(new TextDecoder().decode(b.subarray(0, 110)))})`);
      if (b[son + 2] === 13 && b[son + 3] === 10) break;
      son += 2;
    }
    const [ilk, ...satirlar] = new TextDecoder().decode(b.subarray(bas, son)).split("\r\n");
    const durum = Number((/^HTTP\/1\.[01] (\d{3})/.exec(ilk) || [])[1]);
    if (!durum) throw new Error("yanıt HTTP değil");
    bas = son + 4;
    if (durum < 200) continue; // 100 Continue
    const basliklar = new Headers();
    for (const s of satirlar) {
      const i = s.indexOf(":");
      if (i > 0) basliklar.append(s.slice(0, i).trim(), s.slice(i + 1).trim());
    }
    let govde = b.subarray(bas);
    if (yontem === "HEAD" || durum === 204 || durum === 304) govde = null;
    else if (/chunked/i.test(basliklar.get("transfer-encoding") || "")) govde = parcaliCoz(govde);
    else if (basliklar.has("content-length")) {
      const n = Number(basliklar.get("content-length"));
      if (govde.length < n) throw new Error("yanıt yarım kaldı");
      govde = govde.subarray(0, n);
    }
    for (const ad of ["transfer-encoding", "content-length", "connection", "keep-alive"]) basliklar.delete(ad);
    return new Response(govde, { status: durum, headers: basliklar });
  }
}

const sessiz = { trace() {}, debug() {}, info() {}, warn() {}, error() {} };

function yetkiliMi(sertifika) {
  // basicConstraints (2.5.29.19): ara sertifikalar CA olmalı; kütüphane bunu denetlemez
  const uzanti = sertifika.internal.extensions.find((u) => u.type === "2.5.29.19");
  return Boolean(uzanti && uzanti.ca);
}

export async function soketleGetir(hedef, ip, { method, headers, body, signal }) {
  const b = new Headers(headers);
  b.delete("Host");
  b.set("Connection", "close");
  b.set("Accept-Encoding", "identity");
  if (body) b.set("Content-Length", String(body.byteLength));
  const istek = new TextEncoder().encode(
    `${method} ${hedef.pathname}${hedef.search} HTTP/1.1\r\nHost: ${hedef.hostname}\r\n` +
    [...b].map(([ad, d]) => `${ad.replace(/(^|-)[a-z]/g, (h) => h.toUpperCase())}: ${d}\r\n`).join("") + "\r\n");

  let asama = "TCP";
  const soket = connect({ hostname: ip, port: 443 }, { secureTransport: "off", allowHalfOpen: false });
  soket.closed.catch(() => {});
  try {
    return await new Promise((coz, reddet) => {
      const iptal = () => reddet(signal.reason);
      if (signal.aborted) iptal();
      signal.addEventListener("abort", iptal, { once: true });
      const parcalar = [];
      let toplam = 0;
      const bitir = (hata) => {
        if (hata) return reddet(hata);
        if (!toplam) return reddet(new Error("sunucu yanıt vermeden kapattı"));
        try { coz(yanitCoz(birlestir(parcalar), method)); } catch (e) { reddet(e); }
      };
      (async () => {
        await soket.opened;
        asama = "TLS";
        const yazici = soket.writable.getWriter();
        const tls = makeTLSClient({
          host: hedef.hostname,
          verifyServerCertificate: true,
          namedCurves: ["X25519", "SECP256R1", "SECP384R1"],
          applicationLayerProtocols: ["http/1.1"],
          logger: sessiz,
          fetchCertificateBytes() { throw new Error("sunucu ara sertifikayı göndermedi"); },
          onRecvCertificates({ certificates }) {
            if (!certificates.slice(1).every(yetkiliMi)) throw new Error("ara sertifika yetkili değil");
          },
          write: ({ header, content }) => yazici.write(birlestir([header, content])),
          onHandshake() {
            asama = "yanıt";
            (async () => {
              await tls.write(istek);
              if (body && body.byteLength) await tls.write(new Uint8Array(body));
            })().catch(reddet);
          },
          onApplicationData(veri) {
            parcalar.push(veri);
            if ((toplam += veri.length) > EN_BUYUK) reddet(new Error("yanıt çok büyük"));
          },
          onTlsEnd: bitir,
        });
        await tls.startHandshake();
        const okuyucu = soket.readable.getReader();
        for (;;) {
          const { value, done } = await okuyucu.read();
          if (done) break;
          await tls.handleReceivedBytes(value);
        }
        bitir();
      })().catch(reddet);
    });
  } catch (e) {
    throw new Error(`${ip} ${asama}: ${(e && e.message) || e}`);
  } finally {
    soket.close().catch(() => {});
  }
}
