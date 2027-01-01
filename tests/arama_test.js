"use strict";
/*
 * Gişe listesindeki ve haritadaki aramanın testi (Node ile çalışır; tests/test_hesap_js.py çağırır).
 * Tarifede kısaltılmış ya da başka yazılmış adlar bilinen adlarıyla da bulunmalıdır. Kullanım: node tests/arama_test.js [depo kökü]
 */
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const repo = process.argv[2] || path.join(__dirname, "..");
const oku = (p) => fs.readFileSync(path.join(repo, p), "utf8");
const ctx = { window: { matchMedia: () => ({ matches: false }) }, document: { querySelector: () => ({}) }, Intl };
vm.createContext(ctx);
["panel/hesap.js", "panel/harita.js"].forEach((p) => vm.runInContext(oku(p), ctx, { filename: p }));
const T = ctx.window.RadarHesap._test, M = ctx.window.RadarMap;
const table = JSON.parse(oku("data/ucret-tablosu.json")), data = JSON.parse(oku("data/panel.json"));
T.load(table, data.crossings);
M.init({ helpers: {}, data, stations: T.stations(), roads: table.otoyollar });   // Leaflet yok: yalnızca arama verisi kurulur

const fails = [];
let checks = 0;
const ok = (cond, msg) => { checks++; if (!cond) fails.push(msg); };
const liste = (q) => T.stations().filter((s) => T.fold(q).split(" ").every((t) => s.search.includes(t))).map((s) => s.ad);
const harita = (q) => M.search(q).map((p) => p.name);

[["Şekerpınar", "Ş.Pınar"], ["kumburgaz", "K.Burgaz"], ["KÜÇÜKKILIÇLI", "Küçükılıçlı"], ["Dilovası", "Dil İskelesi"],
  ["gebze osb", "Gebze Org. San. Bölgeleri"], ["düzce organize sanayi", "Düzce Organize San."], ["osmaniye osb", "Osmaniye Org.San."],
  ["tarsus organize sanayi", "Tarsus OSB"], ["serbest bölge", "Yumurtalık Serbest B."], ["Ş.Pınar", "Ş.Pınar"]].forEach(([q, ad]) => {
  ok(liste(q).includes(ad), `gişe listesi: "${q}" → ${liste(q).join(", ") || "sonuç yok"}`);
  ok(harita(q).some((n) => n.split(" / ").includes(ad)), `harita: "${q}" → ${harita(q).join(", ") || "sonuç yok"}`);
});
[["fsm", "Fatih Sultan Mehmet Köprüsü"], ["yss", "Yavuz Sultan Selim Köprüsü"], ["3. köprü", "Yavuz Sultan Selim Köprüsü"],
  ["boğaziçi", "15 Temmuz Şehitler Köprüsü"]].forEach(([q, ad]) => ok(harita(q)[0] === ad, `harita: "${q}" → ${harita(q).join(", ") || "sonuç yok"}`));
ok(!liste("olmayan gişe").length && !harita("olmayan gişe").length, "olmayan ad sonuç vermemeli");

if (fails.length) {
  console.error(`${fails.length} hata (${checks} denetim):`);
  fails.forEach((f) => console.error(" - " + f));
  process.exit(1);
}
console.log(`tamam: ${checks} denetim`);
