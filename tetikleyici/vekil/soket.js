// Cloudflare'in DNS'i kgm.gov.tr'yi çözemediğinde (HTTP 530) kullanılan yedek yol.
// 21 Aralık 2026'dan beri KGM'nin DNS sunucuları Cloudflare'e yanıt vermiyor (EDE 22: No Reachable Authority).
// Adres Google DNS'ten alınır, IP'ye TCP ile bağlanılır; TLS sertifikası yine hedef ada göre doğrulanır.
import { connect } from "cloudflare:sockets";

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

export async function soketleGetir(hedef, ip, { method, headers, body, signal }) {
  const duz = connect({ hostname: ip, port: 443 }, { secureTransport: "starttls", allowHalfOpen: false });
  const soket = duz.startTls({ expectedServerHostname: hedef.hostname });
  for (const s of [duz, soket]) { s.closed.catch(() => {}); s.opened.catch(() => {}); }
  const iptal = new Promise((_, ret) => {
    if (signal.aborted) ret(signal.reason);
    signal.addEventListener("abort", () => ret(signal.reason), { once: true });
  });
  iptal.catch(() => {});
  let asama = "TCP";
  const oku = async () => {
    await duz.opened;
    asama = "TLS";
    await soket.opened;
    asama = "istek";
    const b = new Headers(headers);
    b.delete("Host");
    b.set("Connection", "close");
    b.set("Accept-Encoding", "identity");
    if (body) b.set("Content-Length", String(body.byteLength));
    // Bazı güvenlik duvarları küçük harfli başlık adlarını ve sonda duran Host'u reddeder
    const istek = `${method} ${hedef.pathname}${hedef.search} HTTP/1.1\r\nHost: ${hedef.hostname}\r\n` +
      [...b].map(([ad, d]) => `${ad.replace(/(^|-)[a-z]/g, (h) => h.toUpperCase())}: ${d}\r\n`).join("") + "\r\n";
    const yazici = soket.writable.getWriter();
    await yazici.write(new TextEncoder().encode(istek));
    if (body && body.byteLength) await yazici.write(new Uint8Array(body));
    asama = "yanıt";
    const parcalar = [];
    let toplam = 0;
    const okuyucu = soket.readable.getReader();
    for (;;) {
      const { value, done } = await okuyucu.read();
      if (done) break;
      parcalar.push(value);
      if ((toplam += value.length) > EN_BUYUK) throw new Error("yanıt çok büyük");
    }
    if (!toplam) throw new Error("sunucu yanıt vermeden kapattı");
    return yanitCoz(birlestir(parcalar), method);
  };
  try {
    return await Promise.race([oku(), iptal]);
  } catch (e) {
    throw new Error(`${ip} ${asama}: ${e && e.message || e}`);
  } finally {
    soket.close().catch(() => {});
  }
}
