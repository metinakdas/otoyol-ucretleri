// Dış zamanlayıcının nöbetçisi (tetikleyici/worker.js): radar durunca Telegram'a yazar. İnternete çıkmaz.
import assert from "node:assert";
import { nobet, uyariZamani } from "../tetikleyici/worker.js";

const env = { GH_TOKEN: "g", TELEGRAM_BOT_TOKEN: "b", TELEGRAM_CHAT_ID: "1" };
const an = (dk) => new Date(Date.UTC(2027, 0, 1, 0, 5) + dk * 60000);
let mesajlar = [], baslatma = 204, son = an(0);
globalThis.fetch = async (adres, s = {}) => {
  const u = String(adres);
  if (u.includes("api.telegram.org")) { mesajlar.push(JSON.parse(s.body).text); return new Response("{}"); }
  if (baslatma !== 204) return Response.json({ message: "Bad credentials" }, { status: baslatma });
  if (u.endsWith("/dispatches")) return new Response(null, { status: 204 });
  assert(u.includes("runs?status=success"));
  return Response.json({ workflow_runs: [{ updated_at: son.toISOString() }] });
};

// Sağlam düzende sessiz; durunca 45. dakikadan sonraki ilk turda bir kez, sonra 6 saatte bir
for (let dk = 0; dk <= 40; dk += 10) await nobet(env, an(dk));
assert.deepEqual(mesajlar, []);
for (let dk = 50; dk < 45 + 360; dk += 10) await nobet(env, an(dk));
assert.equal(mesajlar.length, 1);
assert.match(mesajlar[0], /RADAR DURDU.*50 dakika/);
await nobet(env, an(410));
assert.equal(mesajlar.length, 2);
assert(!uyariZamani(44) && uyariZamani(45) && !uyariZamani(55));

// Anahtar geçersizse: saatte bir yazar, hata günlüğe de düşer
mesajlar = []; baslatma = 401;
for (let dk = 0; dk < 120; dk += 10) await assert.rejects(nobet(env, an(dk)), /GitHub 401/);
assert.equal(mesajlar.length, 2);
assert.match(mesajlar[0], /BAŞLATILAMIYOR.*401: Bad credentials/);

// Telegram secret'ı yoksa radar yine başlatılır, mesaj denenmez
mesajlar = []; baslatma = 204;
await nobet({ GH_TOKEN: "g" }, an(50));
assert.deepEqual(mesajlar, []);
console.log("tamam");
