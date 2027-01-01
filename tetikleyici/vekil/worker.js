// Tarife Radarı aktarıcısı (Cloudflare Workers, ücretsiz plan).
//
// KGM ve Avrasya Tüneli sunucuları 11 Aralık 2026'dan beri GitHub Actions'ın IP adreslerinden gelen
// bağlantıları ağ düzeyinde düşürüyor (TCP bağlantısı hiç kurulmuyor; UAB ve Resmî Gazete etkilenmedi).
// Radar bu sitelere giden isteklerini buraya gönderir, worker isteği hedefe iletip yanıtı olduğu gibi döndürür.
//
// Güvenlik:
// - Yalnızca X-Vekil-Anahtar başlığı VEKIL_ANAHTAR secret'ıyla eşleşen istekler işlenir.
// - Yalnızca aşağıdaki sitelere, yalnızca https ile, yalnızca GET/HEAD/POST iletilir (açık vekil değildir).
// - Yönlendirmeler izlenmez, olduğu gibi döner: radar yeni adresi yine buradan ister ve izin denetimi
//   her istekte yeniden yapılır.

import { adresBul, adresUnut } from "./adres.js";
import { soketleGetir } from "./soket.js";

const IZINLI_SITELER = new Set([
  "www.kgm.gov.tr",
  "kgm.gov.tr",
  "vatandas.kgm.gov.tr",
  "www.avrasyatuneli.com",
  "avrasyatuneli.com",
]);
const IZINLI_YONTEMLER = new Set(["GET", "HEAD", "POST"]);
// Hedefe iletilmeyen başlıklar: aktarıcının kendi başlıkları ve Cloudflare'in eklediği bilgiler
const ATLANAN_BASLIKLAR = /^(host|content-length|x-vekil-.*|cf-.*|x-forwarded-.*|x-real-ip|cdn-loop)$/i;

function hata(durum, ileti) {
  return new Response(ileti + "\n", {
    status: durum,
    headers: { "Content-Type": "text/plain; charset=utf-8", "X-Vekil-Hata": "1" },
  });
}

function esit(a, b) {
  // Sabit süreli karşılaştırma
  if (typeof a !== "string" || typeof b !== "string" || a.length !== b.length) return false;
  let fark = 0;
  for (let i = 0; i < a.length; i++) fark |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return fark === 0;
}

export default {
  async fetch(istek, env) {
    if (!env.VEKIL_ANAHTAR || env.VEKIL_ANAHTAR.length < 32) return hata(503, "Aktarıcı yapılandırılmamış.");
    if (!esit(istek.headers.get("X-Vekil-Anahtar") || "", env.VEKIL_ANAHTAR)) return hata(403, "Yetkisiz.");
    if (!IZINLI_YONTEMLER.has(istek.method)) return hata(405, "Yönteme izin verilmiyor.");

    let hedef;
    try {
      hedef = new URL(istek.headers.get("X-Vekil-Hedef") || "");
    } catch (_) {
      return hata(400, "X-Vekil-Hedef geçersiz.");
    }
    if (hedef.protocol !== "https:" || !IZINLI_SITELER.has(hedef.hostname) || hedef.port) {
      return hata(403, "Bu adrese aktarım yapılmaz.");
    }

    const basliklar = new Headers();
    for (const [ad, deger] of istek.headers) {
      if (!ATLANAN_BASLIKLAR.test(ad)) basliklar.set(ad, deger);
    }

    const secenek = {
      method: istek.method,
      headers: basliklar,
      body: istek.method === "POST" ? await istek.arrayBuffer() : undefined,
      redirect: "manual",
      signal: AbortSignal.timeout(25000),
    };
    let yanit;
    try {
      yanit = await fetch(hedef.toString(), secenek);
      // 530: Cloudflare'in DNS'i adı çözemedi (soket.js)
      if (yanit.status === 530 && /(^|\.)kgm\.gov\.tr$/.test(hedef.hostname)) {
        const ip = await adresBul(hedef.hostname, secenek.signal);
        try {
          yanit = await soketleGetir(hedef, ip, secenek);
        } catch (e) {
          adresUnut(hedef.hostname);
          throw e;
        }
      }
    } catch (e) {
      return hata(502, `Hedefe ulaşılamadı: ${String(e).slice(0, 200)}`);
    }
    return new Response(yanit.body, yanit);
  },
};
