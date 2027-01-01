// KGM adlarının IP adresi (soket.js'in kullandığı yedek yol için).
// KGM'nin DNS sunucuları yabancı çözücülere zaman zaman yanıt vermiyor; Google DNS o anlarda boş dönüyor ve
// 25 Aralık 2026 - 1 Ocak 2027 arasında doğruluk denetimi bu yüzden hiç yapılamadı. Bu nedenle sırayla:
// bu worker'ın yakın zamanda öğrendiği adres, Google DNS (iki deneme), son çare bilinen adres.
// Eski ya da yanlış bir adres güvenlik sorunu yaratmaz: TLS sertifikası her bağlantıda hedef ada göre doğrulanır.

export const BILINEN = {   // 1 Ocak 2027
  "www.kgm.gov.tr": "212.175.108.10",
  "kgm.gov.tr": "212.175.108.10",
  "vatandas.kgm.gov.tr": "95.0.225.178",
};
const SAKLAMA = 10 * 60 * 1000;
const DNS_SURESI = 3000;
const bellek = new Map();

async function googledanSor(ad, sinyal, getir) {
  const y = await getir(`https://dns.google/resolve?name=${encodeURIComponent(ad)}&type=A`,
    { signal: AbortSignal.any([sinyal, AbortSignal.timeout(DNS_SURESI)]) });
  if (!y.ok) throw new Error(`Google DNS ${y.status}`);
  const kayit = ((await y.json()).Answer || []).find((k) => k.type === 1);
  if (!kayit) throw new Error("Google DNS adres döndürmedi");
  return kayit.data;
}

export async function adresBul(ad, sinyal, { getir = (...a) => fetch(...a), simdi = Date.now() } = {}) {
  const eski = bellek.get(ad);
  if (eski && simdi - eski.zaman < SAKLAMA) return eski.ip;
  let hata;
  for (let i = 0; i < 2; i++) {
    try {
      const ip = await googledanSor(ad, sinyal, getir);
      bellek.set(ad, { ip, zaman: simdi });
      return ip;
    } catch (e) {
      if (sinyal.aborted) throw e;
      hata = e;
    }
  }
  const yedek = (eski && eski.ip) || BILINEN[ad];
  if (!yedek) throw hata;
  return yedek;
}

// Öğrenilen adrese bağlanılamadıysa unutulur: sonraki istek DNS'e yeniden sorar
export function adresUnut(ad) { bellek.delete(ad); }
