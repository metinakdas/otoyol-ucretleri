// tetikleyici/vekil/adres.js: KGM adresi DNS yanıt vermese de bulunur.
import assert from "node:assert/strict";
import { adresBul, adresUnut, BILINEN } from "../tetikleyici/vekil/adres.js";

const AD = "vatandas.kgm.gov.tr";
const sinyal = () => new AbortController().signal;
const yanit = (ip) => ({ ok: true, json: async () => (ip ? { Answer: [{ type: 5, data: "x." }, { type: 1, data: ip }] } : { Status: 2 }) });
const sahte = (...yanitlar) => {
  const f = async () => { f.n++; const y = yanitlar.shift(); if (y instanceof Error) throw y; return y; };
  f.n = 0;
  return f;
};

// Boş yanıttan sonra ikinci deneme tutar; adres 10 dakika saklanır
let g = sahte(yanit(null), yanit("1.2.3.4"));
assert.equal(await adresBul(AD, sinyal(), { getir: g, simdi: 0 }), "1.2.3.4");
assert.equal(await adresBul(AD, sinyal(), { getir: g, simdi: 9 * 60e3 }), "1.2.3.4");
assert.equal(g.n, 2);
// Süresi dolunca yeniden sorulur; DNS susarsa son öğrenilen adres kullanılır
g = sahte(yanit(null), new Error("zaman aşımı"));
assert.equal(await adresBul(AD, sinyal(), { getir: g, simdi: 11 * 60e3 }), "1.2.3.4");
assert.equal(g.n, 2);
// Unutulan adres + susan DNS: bilinen adres
adresUnut(AD);
assert.equal(await adresBul(AD, sinyal(), { getir: sahte(yanit(null), yanit(null)), simdi: 0 }), BILINEN[AD]);
// Bilinmeyen ad: hata gizlenmez
await assert.rejects(adresBul("x.kgm.gov.tr", sinyal(), { getir: sahte(yanit(null), yanit(null)), simdi: 0 }), /adres döndürmedi/);
console.log("vekil adres: tamam");
