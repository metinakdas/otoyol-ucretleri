// Geçici: soket yolunun denemesi
import vekil from "../tetikleyici/vekil/worker.js";
import { adresBul, soketleGetir } from "../tetikleyici/vekil/soket.js";
export default { async fetch() {
  const c = {}; const asil = globalThis.fetch;
  for (const [u, ad] of [["https://www.uab.gov.tr/haberler/"], ["https://github.com/robots.txt"], ["https://pypi.org/simple/httpx/"], ["https://www.resmigazete.gov.tr/"], ["https://expired.badssl.com/"], ["https://self-signed.badssl.com/"], ["https://untrusted-root.badssl.com/"], ["https://tls-v1-2.badssl.com/"], ["https://github.com/robots.txt", "www.kgm.gov.tr"]]) {
    const t0 = Date.now(); const h = new URL(u); const k = u + (ad ? " yanlis ad" : "");
    try { const s = AbortSignal.timeout(12000); const ip = await adresBul(h.hostname, s); if (ad) h.hostname = ad;
      const y = await soketleGetir(h, ip, { method: "GET", headers: { "User-Agent": "Mozilla/5.0" }, signal: s });
      const g = await y.arrayBuffer(); c[k] = [y.status, g.byteLength, new TextDecoder().decode(g.slice(0, 40))];
      c[k].push(Date.now() - t0 + " ms"); if (!ad) c[k].push("fetch:" + (await (await asil(u, { headers: { "User-Agent": "Mozilla/5.0" } })).arrayBuffer()).byteLength);
    } catch (e) { c[k] = "HATA " + e; } }
  globalThis.fetch = (u, o) => String(u).includes("dns.google") ? asil(u, o) : Promise.resolve(new Response("x", { status: 530 }));
  const a = "a".repeat(40);
  const y = await vekil.fetch(new Request("https://v/", { headers: { "X-Vekil-Anahtar": a, "X-Vekil-Hedef": "https://www.kgm.gov.tr/" } }), { VEKIL_ANAHTAR: a });
  c.vekil_530_yolu = [y.status, await y.text()]; globalThis.fetch = asil;
  return Response.json(c); } };
