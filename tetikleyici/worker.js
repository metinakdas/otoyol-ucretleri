// Tarife Radarı dış zamanlayıcısı (Cloudflare Workers, ücretsiz plan).
//
// GitHub'ın kendi cron'u yoğunlukta seyreltildiği için (gerçekte günde 3-4 tur) radar turu
// buradan 10 dakikada bir workflow_dispatch ile başlatılır. Worker'ın herkese açık bir adresi
// yoktur (wrangler.toml: workers_dev = false, rota yok); yalnızca zamanlayıcıyla çalışır.
//
// GH_TOKEN: yalnızca bu depoya, yalnızca "Actions: Read and write" yetkili fine-grained anahtar.
// Cloudflare'de şifreli secret olarak durur (wrangler secret put GH_TOKEN); hiçbir yere yazılmaz.
//
// Nöbetçi: radar başlatılamıyorsa ya da son başarılı tur DURUS_DK'dan eskiyse Telegram'a doğrudan yazar. Grafana'dan
// bağımsızdır (ücretsiz Grafana yığını kullanılmayınca uykuya geçebiliyor). TELEGRAM_BOT_TOKEN ve TELEGRAM_CHAT_ID
// secret'ları tanımlı değilse nöbetçi yalnızca günlüğe yazar.

const DEPO = "metinakdas/otoyol-ucretleri";
const IS_AKISI = "radar.yml";
const DAL = "main";

const ARALIK_DK = 10;          // wrangler.toml'daki cron aralığı
const DURUS_DK = 45;           // son başarılı tur bundan eskiyse radar durmuş sayılır
const YINELE_DK = 360;         // sürerse uyarı bu aralıkla yinelenir

function github(env, yol, secenek = {}) {
  return fetch(`https://api.github.com/repos/${DEPO}/actions/workflows/${IS_AKISI}/${yol}`, {
    ...secenek,
    headers: {
      Authorization: `Bearer ${env.GH_TOKEN}`,
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
      "User-Agent": "tarife-radari-zamanlayici",
      "Content-Type": "application/json",
    },
    signal: AbortSignal.timeout(20000),
  });
}

async function githubHatasi(yanit) {
  // Yalnızca durum kodu ve GitHub'ın kısa hata iletisi yazılır; anahtar asla yazılmaz.
  let ileti = "";
  try {
    ileti = ((await yanit.json()).message || "").slice(0, 200);
  } catch (_) {
    // gövde JSON değil
  }
  return new Error(`GitHub ${yanit.status}: ${ileti}`);
}

async function tetikle(env) {
  if (!env.GH_TOKEN) throw new Error("GH_TOKEN tanımlı değil; tur başlatılmadı.");
  const yanit = await github(env, "dispatches", {
    method: "POST",
    body: JSON.stringify({ ref: DAL, inputs: { tetik: "zamanlayici" } }),
  });
  if (yanit.status !== 204) throw await githubHatasi(yanit);
  console.log("Radar turu başlatıldı.");
}

// Worker bellek tutmaz: uyarı, duruş süresi bir aralık penceresine girince gider (önce DURUS_DK, sonra YINELE_DK'da bir)
export function uyariZamani(dakika) {
  return dakika >= DURUS_DK && (dakika - DURUS_DK) % YINELE_DK < ARALIK_DK;
}

async function sonBasariliTur(env) {
  const yanit = await github(env, "runs?status=success&per_page=1");
  if (!yanit.ok) throw await githubHatasi(yanit);
  const [tur] = (await yanit.json()).workflow_runs || [];
  return tur ? new Date(tur.updated_at) : null;
}

async function telegram(env, metin) {
  if (!env.TELEGRAM_BOT_TOKEN || !env.TELEGRAM_CHAT_ID) {
    console.error("Nöbetçi uyarısı gönderilemedi (Telegram secret'ları tanımlı değil): " + metin);
    return;
  }
  const yanit = await fetch(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/sendMessage`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ chat_id: env.TELEGRAM_CHAT_ID, text: metin }),
    signal: AbortSignal.timeout(20000),
  });
  if (!yanit.ok) console.error(`Nöbetçi uyarısı gönderilemedi: Telegram ${yanit.status}`);
}

export async function nobet(env, simdi) {
  let hata = null;
  try {
    await tetikle(env);
  } catch (e) {
    hata = String(e.message || e);
  }
  let son = null;
  try {
    son = await sonBasariliTur(env);
  } catch (e) {
    hata = hata || String(e.message || e);
  }
  if (son) {
    const dakika = (simdi - son) / 60000;
    if (uyariZamani(dakika)) {
      await telegram(env, `[RADAR DURDU] Son başarılı tur ${Math.round(dakika)} dakika önce bitti. Bu sürede ücret `
        + `değişikliği görülemez.${hata ? ` Hata: ${hata}` : ""}\nhttps://github.com/${DEPO}/actions`);
    }
  } else if (simdi.getUTCMinutes() < ARALIK_DK) {
    // GitHub hiç yanıt vermiyor (ör. anahtarın süresi doldu): son turun zamanı bilinmez, saatte bir yazılır
    await telegram(env, `[RADAR BAŞLATILAMIYOR] ${hata || "Başarılı tur bulunamadı."}`);
  }
  if (hata) throw new Error(hata);
}

export default {
  async scheduled(olay, env, ctx) {
    ctx.waitUntil(nobet(env, new Date(olay.scheduledTime)));
  },
};
