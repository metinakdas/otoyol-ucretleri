"use strict";
/*
 * Ücret geçmişi penceresinin testi (Node ile çalışır; tests/test_hesap_js.py çağırır). Önce küçük, uydurma bir
 * geçmişle kurallar, sonra depodaki verilerle bütün gişe çiftleri sınanır. Kullanım: node tests/gecmis_test.js [depo kökü]
 */
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const repo = process.argv[2] || path.join(__dirname, "..");
const oku = (p) => fs.readFileSync(path.join(repo, p), "utf8");

// Pencerenin kullandığı kadar sahte sayfa: her seçici tek bir öğeye karşılık gelir
const ogeler = new Map();
const sayfa = {};
function oge() {
  const o = { hidden: false, innerHTML: "", textContent: "", value: "", open: false, scrollTop: 0, parentElement: { hidden: false }, olay: {},
    addEventListener: (t, f) => { o.olay[t] = f; }, setAttribute: () => {}, focus: () => {},
    showModal: () => { o.open = true; }, close: () => { o.open = false; } };
  return o;
}
const $ = (s) => ogeler.get(s) || ogeler.set(s, oge()).get(s);
const ctx = { window: { matchMedia: () => ({ matches: false }) }, Intl, CSS: { escape: (s) => s },
  document: { querySelector: $, querySelectorAll: () => [], addEventListener: (t, f) => { sayfa[t] = f; } } };
vm.createContext(ctx);
["panel/hesap.js", "panel/gecmis.js"].forEach((p) => vm.runInContext(oku(p), ctx, { filename: p }));
const H = ctx.window.RadarHesap, G = ctx.window.RadarGecmis, T = G._test;

const fails = [];
let checks = 0;
const ok = (cond, msg) => { checks++; if (!cond) fails.push(msg); };
const esit = (a, b, msg) => ok(JSON.stringify(a) === JSON.stringify(b), `${msg}: ${JSON.stringify(a)} (beklenen ${JSON.stringify(b)})`);

// ------------------------------------------------------------------ uydurma geçmiş
const gun = (d, saat) => `${d}T${saat || "00:00:00"}+03:00`;
const son = (d) => gun(d, "23:59:59");
const alti = (v) => (v == null ? null : [v, v + 1, v + 2, v + 3, v + 4, v + 5]);
const tablo = (m) => m.map((r) => r.map(alti));
const sinif = (v) => ({ 1: `${v}.00`, 2: null, 6: `${v / 2}` });

const data = { crossings: [
  { id: "a", name: "Açık <Köprü> Köprüsü", tur: "kopru", gecemez_siniflar: ["3"], history: [
    { valid_from: gun("2020-01-01"), valid_to: son("2020-12-31"), classes: sinif(100), recorded_at: null },
    { valid_from: gun("2021-01-01"), valid_to: null, classes: sinif(125), recorded_at: gun("2021-01-01", "11:32:46"), source_url: "https://ornek.test/a.pdf" }] },
  { id: "t", name: "Dalgıç Tüneli", tur: "tunel", history: [
    { valid_from: gun("2020-11-09", "03:28:32"), valid_to: son("2021-01-31"), classes: sinif(330), gunduz_saat: "05:00-23:59", gece: { saat: "00:00-04:59", classes: sinif(165) } },
    { valid_from: gun("2021-02-01"), valid_to: null, classes: sinif(300), gunduz_saat: "05:00-23:59", gece: { saat: "00:00-04:59", classes: sinif(150) } }] },
  { id: "y", name: "Yeni Köprü", tur: "kopru", history: [{ valid_from: gun("2020-11-09", "03:28:32"), valid_to: null, classes: sinif(50) }] },
  { id: "g", name: "Gelecek Köprüsü", tur: "kopru", history: [
    { valid_from: gun("2020-07-01"), valid_to: son("2099-06-30"), classes: sinif(10) }, { valid_from: gun("2099-07-01"), valid_to: null, classes: sinif(20) }] },
] };
const table = { otoyollar: [
  { id: "x", ad: "X Otoyolu: Kuzey", yol: "O-9", gecerlilik: gun("2021-01-01"), yonlu: true, belge: "javascript:alert(1)",
    istasyonlar: [{ ad: "Ada" }, { ad: "Yeni Bor", diger_adlar: ["Bor"] }, { ad: "Cam" }, { ad: "Dal" }],
    ucret: tablo([[], [12], [0, 30], [90, 40, 20]]), ucret_geri: tablo([[], [13], [26, 31], [91, 41, null]]),
    serbest_gecis: [{ ad: "Nokta", yon: "Ankara yönü", ucret: alti(8) }, { ad: "Nokta", yon: "İstanbul yönü", ucret: alti(9) }] },
  { id: "z", ad: "Z Otoyolu", yol: "O-1", gecerlilik: gun("2021-01-01"), yonlu: false, ucret_geri: null,
    istasyonlar: [{ ad: "K" }, { ad: "L" }], ucret: tablo([[], [70]]), serbest_gecis: [] },
] };
const donem = (o) => ({ kayit: gun("2020-11-09", "02:04:42"), yonlu: false, ucret_geri: null, serbest_gecis: [], ...o });
const gecmis = { schema: 1, otoyollar: {
  x: { guncel: { baslangic: gun("2021-01-01"), kayit: gun("2021-01-01", "03:06:19"), gecerlilik: gun("2021-01-01") }, donemler: [donem({
    baslangic: gun("2020-07-01"), bitis: son("2020-12-31"), ad: "X", yol: "O-9", yonlu: true, istasyonlar: ["Ada", "Bor", "Cam", "Eski Gişe"],
    ucret: tablo([[], [10], [0, 33], [60, 50, 40]]), ucret_geri: tablo([[], [11], [20, 31], [61, 51, 42]]),
    serbest_gecis: [{ ad: "Nokta", yon: "İstanbul yönü", ucret: alti(6) }] })] },
  // Tablodaki tarife geçmişe işlenememiş: eski kaydın başlangıcı yeni ücrete yazılmaz
  z: { guncel: { baslangic: gun("2019-01-01"), kayit: gun("2020-11-09"), gecerlilik: gun("2019-01-01") }, donemler: [] },
  k: { guncel: null, donemler: [donem({ baslangic: gun("2020-01-01"), bitis: gun("2021-03-10", "14:00:00"), kalkti: true, ad: "Kalkan Otoyolu (A – B)", yol: "O-7",
    istasyonlar: ["A", "B"], ucret: tablo([[], [5]]) })] },
} };

const items = T.build(data, table, gecmis);
const oge_ = (id) => items.find((x) => x.id === id);
esit(items.map((x) => [x.id, x.tur, x.donem.length]), [["gecis:a", "kopru", 2], ["gecis:t", "tunel", 2], ["gecis:y", "kopru", 1], ["gecis:g", "kopru", 2],
  ["yol:x", "yol", 2], ["yol:z", "yol", 1], ["yol:k", "yol", 1]], "kayıtlar");
// İlk dönem değişiklik sayılmaz; her geçiş kendi son değişikliğini gösterir, seçilen günde o günkü değişikliğini
esit(T.days(items), ["2099-07-01", "2021-02-01", "2021-01-01"], "değişiklik günleri");
const ozet = (id, g) => { const v = T.view(oge_(id), g); return v && [v.gun, v.eski && v.eski.f[0], v.yeni.f[0]]; };
esit(ozet("gecis:a", ""), ["2021-01-01", 100, 125], "köprünün son değişikliği");
esit(ozet("gecis:t", ""), ["2021-02-01", 330, 300], "tünelin son değişikliği");
esit(ozet("gecis:t", "2021-01-01"), ["2021-01-01", null, 330], "tünel o gün değişmedi");
esit(ozet("gecis:a", "2020-06-01"), ["2020-06-01", null, 100], "ilk ücretin eskisi bilinmiyor");
esit(ozet("gecis:t", "2020-06-01"), null, "kayıttan önceki gün");
ok(ozet("gecis:y", "")[1] === null && ozet("gecis:y", "")[2] === 50, "hiç değişmeyen geçişte yalnızca geçerli ücret");
esit([oge_("yol:z").donem[0].bas, oge_("yol:z").donem[0].kayit], [gun("2021-01-01"), null], "geçmişin bilmediği tarifenin başlangıcı");
esit([T.view(oge_("yol:k"), "").gun, T.at(oge_("yol:k"), "2021-03-11")], ["2021-03-10", null], "kalkan otoyol");

// Gişe eşleşmesi: ad, öbür ad, yalnızca yeni ve yalnızca eski tarifede olan gişe; yöne göre ücret
const X = T.view(oge_("yol:x"), "");
const gise = (ad) => T.stations(X).find((s) => (s.ad || s) === ad);
const cikis = (ad) => T.exits(X, gise(ad)).map((r) => [r.s.ad || r.s, r.eski && r.eski[0], r.yeni && r.yeni[0]]);
esit(T.stations(X).map((s) => s.ad || s), ["Ada", "Yeni Bor", "Cam", "Dal", "Eski Gişe"], "adı değişen gişe bir kez yazılır");
esit(cikis("Ada"), [["Yeni Bor", 10, 12], ["Cam", 0, 0], ["Dal", null, 90], ["Eski Gişe", 60, null]], "Ada'dan girilince");
esit(cikis("Yeni Bor"), [["Ada", 11, 13], ["Cam", 33, 30], ["Dal", null, 40], ["Eski Gişe", 50, null]], "öbür adıyla eşleşen gişe");
esit(cikis("Dal"), [["Ada", null, 91], ["Yeni Bor", null, 41]], "ters yönde ücreti olmayan çift yazılmaz");
esit(cikis("Eski Gişe"), [["Ada", 61, null], ["Yeni Bor", 51, null], ["Cam", 42, null]], "tarifeden çıkan gişe");
const enUst = T.topPair(X.yeni);
esit([enUst.a.ad, enUst.b.ad, enUst.v], ["Dal", "Ada", 91], "en pahalı güzergâh");

[[100, 125, "up", "+%25"], [153, 164, "up", "+%7"], [73, 72, "down", "−%1"], [200, 201, "up", "+%0,5"], [5, 5, "", "Aynı"], [0, 0, "", "Aynı"],
  [0, 5, "up", "Ücretli oldu"]].forEach(([a, b, cls, text]) => esit(T.change(a, b), { cls, text }, `${a} → ${b}`));
ok(T.change(null, 5) === null && T.change(5, null) === null, "eskisi ya da yenisi olmayanın farkı yazılmaz");

// ------------------------------------------------------------------ pencere
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const tarih = (d) => new Intl.DateTimeFormat("tr-TR", { day: "numeric", month: "long", year: "numeric", timeZone: "Europe/Istanbul" }).format(new Date(d));
const helpers = { esc, money: (v) => `${v} ₺`, date: tarih, className: (k) => `${k}. sınıf`,
  dateTime: (d) => `${tarih(d)} ${new Intl.DateTimeFormat("tr-TR", { hour: "2-digit", minute: "2-digit", timeZone: "Europe/Istanbul" }).format(new Date(d))}` };
const metin = (html) => html.replace(/\s+/g, " ").replace(/<option value="([^"]*)"( selected)?>/g, (_, v, s) => (s ? " *" : " ")).replace(/<\/?(tr|p|li)\b[^>]*>/g, "\n").replace(/<[^>]+>/g, " ")
  .replace(/[ \t]+/g, " ").split("\n").map((s) => s.trim()).filter(Boolean);
const tikla = (sec, dataset) => $("#ug-dialog").olay.click({ target: { closest: (s) => (s === sec ? { dataset } : null) } });
const sec = (id, value) => $("#ug-dialog").olay.change({ target: { id, value } });
const bekle = () => new Promise((r) => setTimeout(r));

(async () => {
  let sonuc = null, istek = 0;
  try { H.init({ helpers }); } catch (e) { /* araç düğmesi için yalnızca yardımcılar gerekir; rota alanları sahte sayfada yok */ }
  G.init({ data, table, helpers, cls: "1", fetch: async () => { istek++; return sonuc; }, onClass: (k) => G.setClass(k) });
  const ac = async () => { sayfa.click({ target: { closest: (s) => s === "[data-ug-open]" } }); await bekle(); };
  const govde = () => metin($("#ug-body").innerHTML);

  // Geçmiş dosyası gelmezse köprüler yine görünür, yeniden denenebilir
  await ac();
  ok(govde().some((s) => s.startsWith("Açık &lt;Köprü&gt;")), "geçmiş gelmeyince köprüler görünmeli");
  ok(govde().some((s) => /^O-9 X Otoyolu Dal → Ada · Eski ücret yüklenemedi — 91 ₺$/.test(s)), `geçmiş gelmeyince otoyol: ${govde().join(" | ")}`);
  sonuc = gecmis;
  tikla("[data-ug-retry]");
  await bekle();
  esit(govde(), [
    "1 Temmuz 2099 1 köprü ücreti değişecek.",
    "1 Şubat 2021 1 tünel ücreti değişti.",
    "1 Ocak 2021 1 köprü ve 1 otoyol ücreti değişti. Sitede güncelleme: 1 Ocak 2021 03:06 – 11:32",
    "Geçiş Eski Yeni Fark", "Köprü ve tüneller",
    "Açık &lt;Köprü&gt; 1 Oca 2021 100 ₺ 125 ₺ +%25 +%25",
    "Dalgıç Tüneli 1 Şub 2021 330 ₺ 300 ₺ −%9 −%9",
    "Yeni Köprü Kayıtlı değişiklik yok — 50 ₺",
    "Gelecek 1 Tem 2099 10 ₺ 20 ₺ +%100 +%100",
    "Otoyollar en pahalı güzergâh; bütün gişeler için otoyola dokun",
    "O-9 X Otoyolu Dal → Ada · 1 Oca 2021 — 91 ₺",
    "O-1 Z Otoyolu K → L · Kayıtlı değişiklik yok — 70 ₺",
    "O-7 Kalkan Otoyolu A → B · Kayıtlı değişiklik yok · KGM sayfasından kalktı — 5 ₺",
    "İlk kayıt 9 Kasım 2020; daha eski tarifeler yok. Kaynak: KGM tarifeleri, Avrasya Tüneli ücret sayfası.",
  ], "liste");
  esit(metin($("#ug-day").innerHTML), ["Son değişiklikler 1 Temmuz 2099 1 Şubat 2021 1 Ocak 2021"], "gün seçenekleri");
  ok($("#ug-day").parentElement.hidden === false && $("#ug-back").hidden, "listede gün seçilir, geri düğmesi yok");

  // Gün seçilince yalnızca o günkü değişiklik; sütun başlıklarında tarihler
  sec("ug-day", "2021-01-01");
  ok(govde()[1] === "Geçiş Eski 31 Ara 2020 Yeni 1 Oca 2021 Fark", `başlık: ${govde()[1]}`);
  ok(govde().includes("Dalgıç Tüneli Bu tarihte kayıtlı değişiklik yok — 330 ₺"), "o gün değişmeyen geçiş");
  G.setClass("6");
  ok(govde().includes("Açık &lt;Köprü&gt; 50 ₺ 62.5 ₺ +%25 +%25"), "araç sınıfı değişince ücretler değişir");
  G.setClass("3");
  ok(govde().includes("Açık &lt;Köprü&gt; Geçemez"), "geçemeyen sınıf");
  G.setClass("1");

  // Köprü: dönemler ve bütün sınıflar. Seçilen gün onda değişiklik yoksa kendi son değişikliği
  tikla("tr[data-ug]", { ug: "gecis:a" });
  esit(govde(), ["1 Ocak 2021 – bugün 125 ₺ Sitede güncelleme: 1 Ocak 2021 11:32 · Kaynak ↗", "1 Ocak – 31 Aralık 2020 100 ₺",
    "Araç sınıfı Eski 31 Ara 2020 Yeni 1 Oca 2021 Fark", ...["1", "2", "3", "4", "5", "6"].map((k) => `${k} · ${H.className(k)} ` +
      ({ 1: "100 ₺ 125 ₺ +%25 +%25", 3: "Geçemez", 6: "50 ₺ 62.5 ₺ +%25 +%25" }[k] || "— —"))], "köprü ayrıntısı");
  ok($("#ug-day").parentElement.hidden && !$("#ug-back").hidden, "tek değişikliği olan köprüde gün seçilmez");
  tikla("#ug-back");
  tikla("tr[data-ug]", { ug: "gecis:t" });
  const tunel = govde();
  ok(tunel[1].startsWith("9 Kasım 2020 – 31 Ocak 2021 330 ₺ Başlangıç tarihi kaynakta yazmıyor"), `tünelin ilk dönemi: ${tunel[1]}`);
  ok(tunel.includes("Gündüz 05:00–23:59") && tunel.includes("Gece 00:00–04:59") && tunel.includes("1 · Otomobil 165 ₺ 150 ₺ −%9 −%9"), "tünelin gece ücreti");
  tikla("#ug-back");
  tikla("tr[data-ug]", { ug: "gecis:y" });
  ok(govde().includes("Araç sınıfı Ücret"), "değişmeyen geçişte tek ücret sütunu");
  tikla("#ug-back");
  tikla("tr[data-ug]", { ug: "gecis:g" });
  esit(govde().slice(0, 2), ["1 Temmuz 2099 – Başlamadı 20 ₺", "1 Temmuz 2020 – 30 Haziran 2099 10 ₺"], "başlamamış tarife");
  tikla("#ug-back");

  // Otoyol: giriş gişesi en pahalı güzergâhınkiyle açılır, seçilince çıkışlar değişir
  tikla("tr[data-ug]", { ug: "yol:x" });
  ok($("#ug-title").textContent === "X Otoyolu: Kuzey" && $("#ug-sub").textContent === "O-9 · 4 gişe", "otoyol başlığı");
  ok(metin($("#ug-body").innerHTML).some((s) => s.startsWith("Giriş gişesi Ada Yeni Bor Cam *Dal Eski Gişe")), `giriş gişeleri: ${govde().join(" | ")}`);
  ok(!$("#ug-body").innerHTML.includes("javascript:"), "http dışındaki adrese bağlantı verilmez");
  ok(govde().includes("Nokta Ankara yönü — 8 ₺") && govde().includes("Nokta İstanbul yönü 6 ₺ 9 ₺ +%50 +%50"), "serbest geçiş noktaları");
  sec("ug-giris", "Ada");
  esit(metin($("#ug-exits").innerHTML), ["Çıkış gişesi Eski 31 Ara 2020 Yeni 1 Oca 2021 Fark", "Yeni Bor 10 ₺ 12 ₺ +%20 +%20", "Cam 0 ₺ 0 ₺ Aynı Aynı",
    "Dal — 90 ₺", "Eski Gişe 60 ₺ —"], "Ada'nın çıkışları");

  tikla("#ug-back");
  tikla("tr[data-ug]", { ug: "yol:z" });
  ok(govde().includes("Çıkış gişesi Ücret") && govde().includes("L 70 ₺"), "değişmeyen otoyolda tek ücret sütunu");
  tikla("#ug-back");
  tikla("tr[data-ug]", { ug: "yol:k" });
  ok(govde()[0] === "1 Ocak 2020 – 10 Mart 2021 Sitede güncelleme: 9 Kasım 2020 02:04 · KGM sayfasından kalktı", `kalkan otoyolun dönemi: ${govde()[0]}`);

  // Yeniden açılınca liste baştan gösterilir, dosya bir daha istenmez
  tikla("[data-ug-close]");
  ok(!$("#ug-dialog").open, "pencere kapanmalı");
  await ac();
  ok($("#ug-dialog").open && $("#ug-title").textContent === "Ücret geçmişi" && govde()[0].startsWith("1 Temmuz 2099") && istek === 2, "yeniden açılış");

  // Aynı gün yürürlüğe girenler ayrı günlerde kaydedildiyse iki tarih de yazılır (erken yayımlanan yılbaşı tarifesi)
  data.crossings[0].history[1].recorded_at = gun("2020-12-31", "21:40:00");
  tikla("[data-ug-retry]");
  await bekle();
  esit(govde()[2], "1 Ocak 2021 1 köprü ve 1 otoyol ücreti değişti. Sitede güncelleme: 31 Aralık 2020 21:40 – 1 Ocak 2021 03:06", "ayrı günlerde kayıt");

  // ------------------------------------------------------------------ depodaki veriler
  const gercekTablo = JSON.parse(oku("data/ucret-tablosu.json")), gercekGecmis = JSON.parse(oku("data/ucret-gecmisi.json"));
  const gercek = T.build(JSON.parse(oku("data/panel.json")), gercekTablo, gercekGecmis);
  const ham = (o, a, b) => {        // tablodan, pencerenin kodunu kullanmadan
    const ad = o.istasyonlar.map((s) => s.ad || s), i = ad.indexOf(a), j = ad.indexOf(b);
    if (i < 0 || j < 0) return null;
    return (o.yonlu && i > j ? o.ucret_geri : o.ucret)[Math.max(i, j)][Math.min(i, j)] || null;
  };
  let cift = 0, eskili = 0;
  for (const o of gercekTablo.otoyollar) {
    const x = gercek.find((y) => y.id === "yol:" + o.id), kayit = gercekGecmis.otoyollar[o.id];
    ok(x && x.donem.length === kayit.donemler.length + 1 && x.donem.every((d) => d.bas), `${o.id}: dönemler`);
    kayit.donemler.forEach((d, n) => {
      const v = T.view(x, T.days([{ donem: x.donem.slice(n, n + 2) }])[0]);
      ok(v.eski === x.donem[n] && v.yeni === x.donem[n + 1], `${o.id}: ${n + 1}. değişiklik`);
      if (n !== kayit.donemler.length - 1) return;
      const yanlis = [], diger = (s) => [s.ad, ...(s.diger_adlar || [])];
      for (const a of o.istasyonlar) {
        const satir = T.exits(v, a);
        const beklenen = o.istasyonlar.filter((b) => b !== a && ham(o, a.ad, b.ad)).map((b) => b.ad);
        if (JSON.stringify(satir.filter((r) => r.yeni).map((r) => r.s.ad)) !== JSON.stringify(beklenen)) yanlis.push(`${a.ad}: çıkış listesi`);
        for (const r of satir.filter((y) => y.yeni)) {
          cift++;
          const e = diger(a).flatMap((p) => diger(r.s).map((q) => ham(d, p, q))).find(Boolean) || null;
          if (r.eski) eskili++;
          if (JSON.stringify(r.yeni) !== JSON.stringify(ham(o, a.ad, r.s.ad)) || JSON.stringify(r.eski) !== JSON.stringify(e)) yanlis.push(`${a.ad} → ${r.s.ad}`);
        }
      }
      ok(!yanlis.length, `${o.id}: ${yanlis.slice(0, 5).join(", ")}`);
    });
  }
  ok(!cift || eskili > cift / 2, `eski ücreti bulunan gişe çifti az: ${eskili}/${cift}`);

  if (fails.length) {
    console.error(`${fails.length} hata (${checks} denetim):`);
    fails.forEach((f) => console.error(" - " + f));
    process.exit(1);
  }
  console.log(`tamam: ${checks} denetim, ${cift} gişe çifti (${eskili} çiftin eski ücreti var)`);
})();
