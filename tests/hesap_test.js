"use strict";
/*
 * panel/hesap.js rota ve ücret hesabının regresyon testi (Node ile çalışır; tests/test_hesap_js.py çağırır).
 * Gerçek data/ucret-tablosu.json ile çalışır; fiyatlar değiştikçe bozulmasın diye sabit tutar değil,
 * tarifeden bağımsız kurallar sınanır. Kullanım: node tests/hesap_test.js [depo kökü] [parça/toplam]
 * Bütün çiftlerin denendiği 5. bölüm uzun sürer: "0/4" … "3/4" ile dört işleme bölünür (giriş gişesine göre).
 * Öbür bölümler yalnızca 0. parçada (ya da parça verilmeyince) çalışır.
 */
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const repo = process.argv[2] || path.join(__dirname, "..");
const [PARCA, TOPLAM] = (process.argv[3] || "0/1").split("/").map(Number);
if (!(TOPLAM >= 1 && PARCA >= 0 && PARCA < TOPLAM)) throw new Error(`geçersiz parça: ${process.argv[3]}`);
const src = fs.readFileSync(path.join(repo, "panel/hesap.js"), "utf8");
const ctx = { window: { matchMedia: () => ({ matches: false }) }, document: { querySelector: () => null }, Intl, Math, Number, String, Array, Object, Map, Set, JSON };
vm.createContext(ctx);
vm.runInContext(src, ctx, { filename: "hesap.js" });
const T = ctx.window.RadarHesap._test;
const table = JSON.parse(fs.readFileSync(path.join(repo, "data/ucret-tablosu.json"), "utf8"));
let crossings = [];
try { crossings = JSON.parse(fs.readFileSync(path.join(repo, "data/panel.json"), "utf8")).crossings || []; } catch (e) { /* örnek veri yok */ }
T.load(table, crossings);

const CLS = ["1", "2", "3", "4", "5", "6"];
const fails = [];
let checks = 0;
function bitir() {
  if (fails.length) {
    console.error(`${fails.length} hata (${checks} denetim):`);
    fails.slice(0, 40).forEach((f) => console.error(" - " + f));
    process.exit(1);
  }
  console.log(`tamam: ${checks} denetim, ${pairs} rotalı çift, ${multi} iki seçenekli durum`);
  process.exit(0);
}
const ok = (cond, msg) => { checks++; if (!cond) fails.push(msg); };
const st = (road, ad) => T.stations().find((s) => s.road.id === road && s.nameKey === T.fold(ad));
const fmt = (p) => p.legs.map((l) => (l.link ? "~" : l.gx ? "x:" + l.id : l.sgs ? "s:" + l.ad : `${l.a.ad}>${l.b.ad}`)).join(" ");
const best = (a, b, cls) => { const r = T.routes(a, b, cls); return r.length ? r[0] : null; };

// 1. Osmangazi: güneye giderken köprü ücreti de alınır. Aynı gişe çifti için güney (İzmir Yönü → k) ile
//    kuzey (k → İstanbul Yönü) ücreti KGM tarifesinde eşittir (köprü + aynı mesafe).
const GB = table.otoyollar.find((o) => o.id === "gebze-orhangazi-izmir-gebze-bursa");
if (GB) {
  const south = T.stations().find((s) => s.road.id === GB.id && s.i === 0);
  const north = T.stations().find((s) => s.road.id === GB.id && s.i === 1);
  T.stations().filter((s) => s.road.id === GB.id && s.i >= 2).forEach((k) => CLS.forEach((c) => {
    const go = best(south, k, c), back = best(k, north, c);
    ok(go && back && T.planFare(go, c) === T.planFare(back, c),
      `Osmangazi ${c}. sınıf: ${south.ad} → ${k.ad} = ${go && T.planFare(go, c)}, ${k.ad} → ${north.ad} = ${back && T.planFare(back, c)}`);
  }));
  // İzmir Yönü → İstanbul Yönü (U dönüşü) gerçek bir yolculuk değildir.
  ok(!T.routes(south, north, "1").length, `${south.ad} → ${north.ad} rota olarak sunulmamalı`);
}

// 2. Bildirilen hata: Kurnaköy → Akhisar köprü ücretini içerir; en ucuz seçenek iki yönde aynı tutardır.
//    (Doğrudan rota Kuzey Marmara – Mermerciler bağlantısından geçebilir; oradaki serbest geçiş ücretleri KGM
//    tarifesinde yöne göre farklıdır, ör. D100 A 16,5 / D100 B 12 TL. Bu yüzden en ucuz rotalar karşılaştırılır.)
const cheapest = (a, b, cls) => T.routes(a, b, cls).reduce((m, p) => (!m || T.planFare(p, cls) < T.planFare(m, cls) ? p : m), null);
const kur = st("yss-kuzey-cevre", "Kurnaköy"), akh = st("gebze-orhangazi-izmir-bursa-izmir", "Akhisar");
if (kur && akh) CLS.forEach((c) => {
  const go = cheapest(kur, akh, c), back = cheapest(akh, kur, c);
  ok(go && back && T.planFare(go, c) === T.planFare(back, c),
    `Kurnaköy ↔ Akhisar ${c}. sınıf: gidiş ${go && T.planFare(go, c)}, dönüş ${back && T.planFare(back, c)}`);
});

// 3. Bağlantı ucundaki bir gişeden yola çıkılabilir (ilk adım bağlantı).
const linkStart = [
  ["gebze-orhangazi-izmir-gebze-bursa", "Bursa Kuzey", "gebze-orhangazi-izmir-bursa-izmir", "Akhisar", 1],
  ["izmir-aydin", "Aydın Batı", "aydin-denizli", "Nazilli", 1],
  ["gebze-orhangazi-izmir-bursa-izmir", "Bursa Batı", "gebze-orhangazi-izmir-gebze-bursa", "Gemlik", 1],
];
linkStart.forEach(([r1, n1, r2, n2, trips]) => {
  const a = st(r1, n1), b = st(r2, n2);
  if (!a || !b) return;
  const p = best(a, b, "1");
  ok(p && p.trips.length === trips, `${n1} → ${n2}: ${p ? trips + " kalem beklenirdi, rota: " + fmt(p) : "rota yok"}`);
});

// 3b. Bildirilen hatalar: seçilen gişe yolculuğun geçtiği gişedir. Rota, mümkünse giriş gişesinin tarifesinde
//     başlar ve çıkış gişesinin tarifesinde biter; bağlantı yolundan yandaki tarifenin gişesine geçmez
//     (Kuzey Marmara Kınalı ≠ TEM Kınalı; Kuzey Çevre Kurnaköy ≠ Kuzey Marmara Kurnaköy 2). Bağlantıyla
//     başlama/bitme yalnızca başka rota yoksa (Bursa Kuzey, yukarıda) ya da seçilen gişeden başlayan rota en az
//     iki fazla tarifeyle dolanıyorsa (Mermerciler → Bursa Kuzey, aşağıda) kullanılır. "Doğrudan" ve "en ucuz"
//     seçeneklerinin ikisi de bu kurala uyar.
const firstTrip = (p) => p.legs.find((l) => !l.sgs && !l.link);
const lastTrip = (p) => [...p.legs].reverse().find((l) => !l.sgs && !l.link);
const endsOn = [
  ["kmo-kinali-odayeri", "Kınalı", "anadolu-camlica-akinci", "Körfez"],
  ["avrupa-mahmutbey-edirne", "Kınalı", "anadolu-camlica-akinci", "Körfez"],
  ["kmo-kinali-odayeri", "Kınalı", "yss-kuzey-cevre", "Kurnaköy"],
  ["kmo-kurtkoy-akyazi", "Kurnaköy 2", "gebze-orhangazi-izmir-bursa-izmir", "Akhisar"],
  ["yss-kuzey-cevre", "Kurnaköy", "gebze-orhangazi-izmir-bursa-izmir", "Akhisar"],
];
endsOn.forEach(([r1, n1, r2, n2]) => {
  const a = st(r1, n1), b = st(r2, n2);
  if (!a || !b) return;
  CLS.forEach((c) => [[a, b], [b, a]].forEach(([x, y]) => T.routes(x, y, c).forEach((p) => {
    ok(p.legs[0] === firstTrip(p) && firstTrip(p).a === x && lastTrip(p).b === y && !p.legs[p.legs.length - 1].link,
      `${x.ad} (${x.road.id}) → ${y.ad} (${y.road.id}) ${c}. sınıf: seçilen gişelerin tarifesinde başlayıp bitmeli: ${fmt(p)}`);
  })));
});

// 3c. Doğrudan bağlantılı iki gişe arasında ücretli rota yoktur (bağlantı yolu ücretsiz; ör. Kartepe ~ İzmit
//     Doğu arasında 100 km'lik TEM – Kuzey Marmara döngüsü sunulmaz).
table.baglantilar.forEach((l) => {
  const a = T.stations().find((s) => s.road.id === l.a.otoyol && s.i === l.a.i);
  const b = T.stations().find((s) => s.road.id === l.b.otoyol && s.i === l.b.i);
  if (!a || !b || l.gecisler) return;   // Boğaz bağlantısı: geçiş ücretli, aşağıda (10) sınanır
  CLS.forEach((c) => [[a, b], [b, a]].forEach(([x, y]) => {
    const r = T.routes(x, y, c);
    ok(!r.length, `${x.ad} (${x.road.id}) → ${y.ad} (${y.road.id}) ${c}. sınıf: doğrudan bağlantılı, rota olmamalı: ${r.map(fmt).join(" / ")}`);
  }));
});
const strictOk = (p, x, y) => p.legs[0] === firstTrip(p) && firstTrip(p).a === x && lastTrip(p).b === y && !p.legs[p.legs.length - 1].link;

// 4. Kuzey Marmara'dan O-5'e TEM'e girmeden geçilir (Mermerciler bağlantısı).
const mer = st("kmo-kurtkoy-akyazi", "Mermerciler"), bk = st("gebze-orhangazi-izmir-gebze-bursa", "Bursa Kuzey");
if (mer && bk && table.baglantilar.some((l) => l.a.otoyol === "kmo-kurtkoy-akyazi" && l.b.otoyol === "gebze-orhangazi-izmir-gebze-bursa")) {
  const p = best(mer, bk, "1");
  ok(p && p.trips.length === 1, `Mermerciler → Bursa Kuzey tek kalem olmalı: ${p ? fmt(p) : "rota yok"}`);
}

// 5. Bütün çiftler: bir tarifeye ikinci kez girilmez; "en ucuz" seçeneği o sınıf için gerçekten daha ucuzdur;
//    kalemlerin hepsi ücretliyse toplam vardır.
let pairs = 0, multi = 0;
const S_ = T.stations();
S_.filter((a, i) => i % TOPLAM === PARCA).forEach((a) => S_.forEach((b) => {
  if (a.key === b.key) return;
  CLS.forEach((c) => {
    const rs = T.routes(a, b, c);
    if (!rs.length) return;
    if (c === "1") pairs++;
    rs.forEach((p) => {
      const roads = p.trips.map((l) => l.a.road.id);
      if (new Set(roads).size !== roads.length) fails.push(`${a.ad} → ${b.ad}: aynı tarifeye yeniden giriş: ${fmt(p)}`);
      const parts = p.legs.filter((l) => !l.link).map((l) => (l.f ? l.f[Number(c) - 1] : null));
      if (parts.every((x) => typeof x === "number") && T.planFare(p, c) == null) fails.push(`${a.ad} → ${b.ad} ${c}: toplam eksik`);
    });
    if (rs.length > 1) {
      multi++;
      // "En ucuz" da seçilen gişelerin tarifesinde başlayıp biter (doğrudan seçenek uyuyorsa).
      if (strictOk(rs[0], a, b) && !strictOk(rs[1], a, b)) fails.push(`${a.ad} (${a.road.id}) → ${b.ad} (${b.road.id}) ${c}. sınıf: "en ucuz" seçilen gişeden başlamıyor/bitmiyor: ${fmt(rs[1])}`);
      if (!(T.planFare(rs[1], c) < T.planFare(rs[0], c))) fails.push(`${a.ad} → ${b.ad} ${c}. sınıf: "en ucuz" ${T.planFare(rs[1], c)} ≥ doğrudan ${T.planFare(rs[0], c)}`);
    }
  });
}));
checks += pairs;
ok(pairs > 1000 / TOPLAM, `beklenenden az rota: ${pairs}`);
if (PARCA > 0) bitir();

// 6. Köprü/tünel uyarıları: İstanbul'daki bir geçiş Ankara rotasının uzağında sayılır.
const avr = T.extras().find((c) => c.id === "avrasya-tuneli");
const ank = st("ankara-nigde", "Ankara Alın"), aci = T.stations().find((s) => s.road.id === "ankara-nigde" && s.i === 3);
if (avr && ank && aci) ok(T.offRoute(avr, best(ank, aci, "1")), "Avrasya Tüneli Ankara rotasında uzak sayılmalı");

// 7. Yarım kavşak gişeleri ters rolde kullanılamaz: yalnız çıkış olan gişeden yola çıkılmaz, yalnız giriş olan
//    gişede yolculuk bitmez (Osmangazi: aksi hâlde bağlantı üzerinden köprü ücreti atlanıyordu).
S_.forEach((s) => {
  if (s.canEnter === false) ok(S_.every((b) => b.key === s.key || !T.routes(s, b, "1").length), `${s.ad} (yalnız çıkış) başlangıç olmamalı`);
  if (s.canExit === false) ok(S_.every((a) => a.key === s.key || !T.routes(a, s, "1").length), `${s.ad} (yalnız giriş) varış olmamalı`);
});
// 8. Fiziken yapılamayan hareketler (yapilamaz_hareketler: U dönüşü / en uzak mesafe cezası) rota kalemi olamaz.
table.otoyollar.forEach((o) => (o.yapilamaz_hareketler || []).forEach((h) => {
  const a = st(o.id, h.giris), b = st(o.id, h.cikis);
  if (a && b) ok(!T.routes(a, b, "1").some((p) => p.trips.length === 1), `${o.id}: ${h.giris} → ${h.cikis} yapılamaz hareket rota olarak sunuluyor`);
}));

// 9. Çeşme yolundan O-5'e iki ücretsiz bağlantı art arda kullanılabilir (İzmir çevre yolu).
const ces = st("izmir-cesme", "Çeşme");
if (ces && akh) ok(T.routes(ces, akh, "1").length > 0, "Çeşme → Akhisar rotası bulunmalı");

// 10. Harita çizimi: polyline çözümü (Google örneği) ve bağlantıyla başlayan rotanın o parçasının da çizilmesi.
const dec = T.decodePolyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@");
ok(JSON.stringify(dec) === JSON.stringify([[38.5, -120.2], [40.7, -120.95], [43.252, -126.453]]), `polyline çözümü yanlış: ${JSON.stringify(dec)}`);
const bkz = st("gebze-orhangazi-izmir-gebze-bursa", "Bursa Kuzey");
if (bkz && akh) {
  const g = T.geometry(best(bkz, akh, "1"));
  const first = g.segments[0] && g.segments[0].path[0];
  ok(g.segments.length >= 2 && first && Math.abs(first[0] - bkz.lat) < 1e-6 && Math.abs(first[1] - bkz.lon) < 1e-6,
    `Bursa Kuzey → Akhisar çizimi Bursa Kuzey'den başlamalı (${g.segments.length} parça)`);
}
// Geometri dosyası varsa: her kalem çizgisi gişeden başlayıp gişede biter, çizgi boyu kuş uçuşundan kısa olamaz.
let geo = null;
try { geo = JSON.parse(fs.readFileSync(path.join(repo, "data/yol-geometri.json"), "utf8")); } catch (e) { /* henüz yok */ }
if (geo) {
  T.load(table, crossings, geo);
  const m = (p, q) => { const r = Math.PI / 180, x = Math.sin((q[0] - p[0]) * r / 2) ** 2 + Math.cos(p[0] * r) * Math.cos(q[0] * r) * Math.sin((q[1] - p[1]) * r / 2) ** 2; return 12742000 * Math.asin(Math.sqrt(x)); };
  let legs = 0;
  table.otoyollar.forEach((o) => {
    const g = geo.otoyollar && geo.otoyollar[o.id];
    if (!g) { fails.push(`yol-geometri: ${o.id} için çizgi yok`); return; }
    // Tablo sırası her zaman yol sırası değildir (ör. Niğde Güney); bu yüzden sıra değil, gişenin kendi köşesine
    // yakınlığı sınanır.
    const pts = T.decodePolyline(g.cizgi);
    ok(g.istasyon_n.length === o.istasyonlar.length, `yol-geometri: ${o.id} istasyon_n uzunluğu yanlış`);
    g.istasyon_n.forEach((n, i) => {
      const s = o.istasyonlar[i];
      if (n == null || typeof s.lat !== "number") return;
      ok(n >= 0 && n < pts.length && m(pts[n], [s.lat, s.lon]) < 3000, `yol-geometri: ${o.id} ${s.ad} çizgiden uzak`);
    });
  });
  [[kur, akh], [bkz, akh], [ces, akh]].forEach(([a, b]) => {
    if (!a || !b) return;
    const g = T.geometry(best(a, b, "1"));
    g.segments.forEach((s) => {
      legs++;
      const len = s.path.reduce((t, q, k) => (k ? t + m(s.path[k - 1], q) : 0), 0);
      ok(len >= m(s.path[0], s.path[s.path.length - 1]) - 1, `yol-geometri: ${a.ad} → ${b.ad} parçası bozuk`);
    });
  });
  ok(legs > 0, "yol-geometri: rota parçası çizilmedi");
  // Dolambaç uyarısı: yakın gişeler arası döngü de uyarılır (kuş uçuşu 30 km'nin altında olsa da).
  const k2 = st("kmo-kurtkoy-akyazi", "Kurnaköy 2"), orh = st("anadolu-camlica-akinci", "Orhanlı");
  if (k2 && orh) ok(!!T.detour(best(k2, orh, "1"), k2, orh), "Kurnaköy 2 → Orhanlı döngüsü uyarılmalı");
  if (kur && akh) ok(!T.detour(best(kur, akh, "1"), kur, akh), "Kurnaköy → Akhisar dolambaç sayılmamalı");
}

// 11. Ara duraklı yolculuk: her parça ayrı yolculuktur; toplam parçaların toplamı, kalemler parça sırasıyla ve
//     aralarında durak kalemi. Çözülemeyen parça varsa rota yoktur.
const kurn = st("yss-kuzey-cevre", "Kurnaköy"), bKuz = st("gebze-orhangazi-izmir-gebze-bursa", "Bursa Kuzey"), akhi = st("gebze-orhangazi-izmir-bursa-izmir", "Akhisar");
if (kurn && bKuz && akhi) CLS.forEach((c) => {
  const j = T.routesVia([kurn, bKuz, akhi], c);
  const s1 = best(kurn, bKuz, c), s2 = best(bKuz, akhi, c);
  ok(j.length && s1 && s2, `Kurnaköy → Bursa Kuzey → Akhisar ${c}. sınıf: rota yok`);
  if (!j.length || !s1 || !s2) return;
  const t = T.planFare(s1, c) == null || T.planFare(s2, c) == null ? null : Math.round((T.planFare(s1, c) + T.planFare(s2, c)) * 100) / 100;
  ok(T.planFare(j[0], c) === t, `duraklı toplam ${T.planFare(j[0], c)} ≠ parçalar ${t}`);
  ok(j[0].legs.filter((l) => l.stop).length === 1 && j[0].legs.find((l) => l.stop).s === bKuz, "durak kalemi eksik");
  ok(j[0].trips.length === s1.trips.length + s2.trips.length, "duraklı rota kalem sayısı");
  ok(j.every((p) => T.planFare(p, c) == null || T.planFare(p, c) <= T.planFare(j[0], c)), "en ucuz seçenek doğrudandan pahalı");
});
if (kurn && akhi) ok(!T.routesVia([kurn, kurn, akhi], "1").length, "aynı gişe art arda durak olamaz");

// 12. Ücrete dahil köprüler: kalem köprüden geçiyorsa köprü ayrı satırda gösterilir; köprü ücreti kalemin
//     ücretinden büyük olamaz (ayrılan yol ücreti eksi çıkmasın). Köprüden geçmeyen kalemde köprü yok.
const extrasById = new Map(T.extras().map((c) => [c.id, c]));
table.otoyollar.filter((o) => (o.dahil_gecisler || []).length).forEach((o) => {
  const ss = T.stations().filter((s) => s.road.id === o.id);
  let crossed = 0;
  ss.forEach((a) => ss.forEach((b) => {
    if (a === b) return;
    const p = T.routes(a, b, "1")[0];
    if (!p || p.trips.length !== 1) return;
    const l = p.trips[0], br = T.bridgesOf(l);
    if (br.length) crossed++;
    CLS.forEach((c) => br.forEach((x) => {
      const v = l.f ? l.f[Number(c) - 1] : null, bv = T.xFare(x, c);
      ok(v == null || bv == null || bv <= v, `${o.id} ${a.ad} → ${b.ad} ${c}. sınıf: köprü ${bv} > kalem ${v}`);
    }));
  }));
  ok(crossed > 0, `${o.id}: hiçbir kalem dahil köprüden geçmiyor`);
});
const ody = st("yss-kuzey-cevre", "Odayeri"), riva = st("yss-kuzey-cevre", "Riva"), mecid = st("yss-kuzey-cevre", "Mecidiye");
if (ody && riva && mecid && extrasById.has("yavuz-sultan-selim")) {
  ok(T.bridgesOf(best(ody, riva, "1").trips[0]).map((c) => c.id).join() === "yavuz-sultan-selim", "Odayeri → Riva YSS'den geçer");
  ok(!T.bridgesOf(best(riva, mecid, "1").trips[0]).length, "Riva → Mecidiye köprüden geçmez");
}

if (GB) {
  const izmirYonu = T.stations().find((s) => s.road.id === GB.id && s.i === 0);
  const istYonu = T.stations().find((s) => s.road.id === GB.id && s.i === 1);
  ok(izmirYonu.canExit === false && istYonu.canEnter === false, "Osmangazi gişeleri yarım kavşak olarak tanınmalı");
}

// 10. Boğaz geçişi (Mahmutbey ↔ Çamlıca bağlantısı): Avrupa ↔ Asya yolculuğunda geçişi kullanıcı seçer
//     (FSM / 15 Temmuz / Avrasya / YSS). Seçilmediyse en az tarifeli, sonra en az bağlantılı seçenek; eşitlikte
//     Kuzey Marmara / Kuzey Çevre girişinde YSS, değilse FSM. Ücret karşılaştırılmaz.
const mah = st("avrupa-mahmutbey-edirne", "Mahmutbey"), cam = st("anadolu-camlica-akinci", "Anadolu (Çamlıca)");
const CITY = ["fatih-sultan-mehmet", "15-temmuz-sehitler", "avrasya-tuneli"];
const gxById = new Map(T.extras().map((c) => [c.id, c]));
const gxOk = (id, c) => !(gxById.get(id).gecemez_siniflar || []).map(String).includes(c) && T.xFare(gxById.get(id), c) != null;
if (mah && cam && CITY.every((id) => gxById.has(id))) {
  CITY.forEach((id) => CLS.forEach((c) => [[mah, cam], [cam, mah]].forEach(([x, y]) => {
    const p = T.routes(x, y, c, id)[0];
    ok(p && p.trips.length === 0 && p.gx.length === 1 && p.gx[0].id === id,
      `${x.ad} → ${y.ad} ${id} ${c}. sınıf: yalnız Boğaz geçişi olmalı: ${p ? fmt(p) : "rota yok"}`);
    if (p) ok(T.planFare(p, c) === (gxOk(id, c) ? T.xFare(gxById.get(id), c) : null),
      `${x.ad} → ${y.ad} ${id} ${c}. sınıf: toplam ${T.planFare(p, c)} geçiş ücreti olmalı`);
  })));
  const opts = T.bzOptions([mah, cam], "1").map((o) => o.id);
  ok(CITY.every((id) => opts.includes(id)), `Mahmutbey → Çamlıca seçenekleri: ${opts}`);
  ok(T.tripBz([mah, cam], "1", null).bz === "fatih-sultan-mehmet", "Mahmutbey → Çamlıca varsayılanı FSM olmalı (YSS değil)");
  // Geçemeyen sınıfa geçemediği geçiş varsayılan olmaz.
  CLS.forEach((c) => {
    const bz = T.tripBz([mah, cam], c, null).bz;
    ok(bz === "yavuz-sultan-selim" || gxOk(bz, c), `Mahmutbey → Çamlıca ${c}. sınıf varsayılanı geçemediği ${bz}`);
  });
  // Edirne → Çamlıca (FSM) = Edirne → Mahmutbey + FSM.
  const edi = st("avrupa-mahmutbey-edirne", "Edirne");
  if (edi) {
    const p = T.routes(edi, cam, "1", "fatih-sultan-mehmet")[0], q = best(edi, mah, "1");
    ok(p && q && Math.abs(T.planFare(p, "1") - (T.planFare(q, "1") + T.xFare(gxById.get("fatih-sultan-mehmet"), "1"))) < 0.005,
      `Edirne → Çamlıca (FSM) ${p && T.planFare(p, "1")} = Edirne → Mahmutbey ${q && T.planFare(q, "1")} + FSM olmalı`);
  }
  // TEM Avrupa → TEM Anadolu: seçenekler var, şehir içi geçişte hiçbir kalem YSS'den geçmez, varsayılan YSS değil.
  const eu = T.stations().filter((s) => s.road.id === "avrupa-mahmutbey-edirne");
  const as = T.stations().filter((s) => s.road.id === "anadolu-camlica-akinci");
  let crossPairs = 0;
  eu.forEach((x) => as.forEach((y) => [[x, y], [y, x]].forEach(([u, v]) => {
    if (u.canEnter === false || v.canExit === false) return;
    const tb = T.tripBz([u, v], "1", null);
    if (!tb.opts.length) return;
    crossPairs++;
    ok(tb.bz !== "yavuz-sultan-selim", `${u.ad} → ${v.ad}: TEM yolculuğunda varsayılan YSS olmamalı`);
    tb.opts.filter((o) => o.id !== "yavuz-sultan-selim").forEach((o) => o.rs.forEach((p) => {
      ok(!p.trips.some((l) => T.bridgesOf(l).some((c) => c.id === "yavuz-sultan-selim")), `${u.ad} → ${v.ad} ${o.id}: YSS'den geçen kalem: ${fmt(p)}`);
      ok(p.gx.length === 1 && p.legs[0] !== p.gx[0], `${u.ad} → ${v.ad} ${o.id}: tek Boğaz geçişi olmalı: ${fmt(p)}`);
      const gl = p.legs.find((l) => l.gecis);
      ok(gl && gl.gecis === o.id && gl.km > 20 && gl.km < 60, `${u.ad} → ${v.ad} ${o.id}: Boğaz bağlantısının km'si: ${gl && gl.km}`);
    }));
  })));
  ok(crossPairs > 50, `TEM Avrupa ↔ Anadolu Boğaz seçenekli çift sayısı az: ${crossPairs}`);
  // Kuzey Marmara girişinde (Kınalı → Kurnaköy 2) YSS varsayılan; Mahmutbey → Fenertepe (Avrupa → Avrupa) yine rotasız.
  const kin = st("kmo-kinali-odayeri", "Kınalı"), kur2 = st("kmo-kurtkoy-akyazi", "Kurnaköy 2"), fen = st("yss-kuzey-cevre", "Fenertepe");
  if (kin && kur2) ok(T.tripBz([kin, kur2], "1", null).bz === "yavuz-sultan-selim", `Kınalı (KMO) → Kurnaköy 2 varsayılanı YSS olmalı: ${T.tripBz([kin, kur2], "1", null).bz}`);
  if (fen) ok(!T.optRoutes([mah, fen], "1", null).length, "Mahmutbey → Fenertepe rotasız kalmalı");
  // Boğaz geçmeyen yolculukta seçenek yok (Edirne → Mahmutbey).
  if (edi) ok(!T.bzOptions([edi, mah], "1").length, "Edirne → Mahmutbey Boğaz seçeneği göstermemeli");
  // Harita: geometri yoksa geçiş çizgisi gişe – geçiş – gişe.
  const g = T.geometry(T.routes(mah, cam, "1", "15-temmuz-sehitler")[0]);
  ok(g.segments.length === 1 && g.segments[0].path.length >= 3, `Mahmutbey → Çamlıca çizgisi: ${JSON.stringify(g.segments.map((x) => x.path.length))}`);
}

// Aynı yerin iki yönü ayrı gişe: Batı Hereke yalnız batısıyla, Doğu Hereke yalnız doğusuyla ücretli (KGM sorgusu da
// ikisini ayrı listeler). Hangisi seçilirse seçilsin yolculuğun yönüne uyan gişe kullanılır.
{
  const bh = st("anadolu-camlica-akinci", "Batı Hereke"), dh = st("anadolu-camlica-akinci", "Doğu Hereke");
  const es = T.stations().filter((s) => s.es).map((s) => s.ad).sort();
  ok(bh && dh && bh.es === dh && dh.es === bh, "Batı ve Doğu Hereke birbirinin eşi olmalı");
  ok(es.length === 2, `yalnızca Hereke eş gişe olmalı (Karacabey, Kumkısık, Pozantı değil): ${es}`);
  if (bh && dh) {
    const yonler = [
      [bh, [["anadolu-camlica-akinci", "Gebze"], ["avrupa-mahmutbey-edirne", "Mahmutbey"], ["kmo-kinali-odayeri", "Kınalı"],
        ["yss-kuzey-cevre", "Kurnaköy"], ["kmo-kurtkoy-akyazi", "Kurnaköy 2"], ["gebze-orhangazi-izmir-bursa-izmir", "Akhisar"]]],
      [dh, [["anadolu-camlica-akinci", "Körfez"], ["anadolu-camlica-akinci", "Akıncı"], ["ankara-nigde", "Ankara Alın"],
        ["kmo-kurtkoy-akyazi", "TEM Akyazı"]]],
    ];
    yonler.forEach(([dogru, uclar]) => uclar.forEach(([road, ad]) => CLS.forEach((c) => {
      const x = st(road, ad);
      if (!x) return;
      [bh, dh].forEach((h) => {
        const go = T.optRoutes([x, h], c, null)[0], back = T.optRoutes([h, x], c, null)[0];
        ok(go && T.lastGise(go) === dogru && T.firstGise(go) === x, `${ad} → ${h.ad} ${c}. sınıf: ${dogru.ad} gişesinden çıkılmalı: ${go && fmt(go)}`);
        ok(back && T.firstGise(back) === dogru && T.lastGise(back) === x, `${h.ad} → ${ad} ${c}. sınıf: ${dogru.ad} gişesinden girilmeli: ${back && fmt(back)}`);
      });
    })));
    ok(!T.routes(bh, dh, "1").length && !T.routes(dh, bh, "1").length, "iki Hereke arasında rota olmamalı");
    // Durakta Batı Hereke'den çıkılır, Doğu Hereke'den yeniden girilir
    const geb = st("anadolu-camlica-akinci", "Gebze"), aki = st("anadolu-camlica-akinci", "Akıncı");
    const via = T.optRoutes([geb, bh, aki], "1", null)[0];
    const parca = T.planFare(T.routes(geb, bh, "1")[0], "1") + T.planFare(T.routes(dh, aki, "1")[0], "1");
    ok(via && Math.abs(T.planFare(via, "1") - parca) < 0.01, `Gebze → Hereke (durak) → Akıncı: ${via && T.planFare(via, "1")} / ${parca}`);
  }
}

// Yürürlüğe girmeden yayımlanan tarife: tutar yeni ücrettir, ne zaman başladığı yazılır.
{
  const gun = (n) => new Date(Date.now() + n * 864e5).toISOString();
  const yol = (ad, n) => ({ ad, yol: "O-9", gecerlilik: n == null ? null : gun(n) });
  const metin = (roads, mixed) => T.soonText(roads, mixed, (iso) => iso.slice(0, 10));
  const tarih = (n) => gun(n).slice(0, 10);
  ok(metin([yol("A Otoyolu", -1), yol("B Otoyolu", null)], false) === "", "yürürlükteki tarifede not yazılmamalı");
  ok(metin([yol("A Otoyolu", 3)], false) === `Bu tutar yeni tarifeye göredir, ${tarih(3)} itibarıyla geçerli olacak. O zamana kadar eski ücret ödenir.`, `erken tarife notu: ${metin([yol("A Otoyolu", 3)], false)}`);
  // Yolun bir kısmı ya da eklenen köprü bugünkü tarifedeyse yalnızca yeni tarifeli otoyol adıyla yazılır
  const biri = metin([yol("Ankara – Niğde Otoyolu", 3), yol("B Otoyolu", -1)], false);
  ok(/Niğde/.test(biri) && !/B Otoyolu|Bu tutar/.test(biri), `kısmen yeni tarife: ${biri}`);
  ok(!/Bu tutar/.test(metin([yol("A Otoyolu", 3)], true)), "köprü/tünel eklenince tutarın tamamı yeni tarife sayılmamalı");
  ok(metin([yol("A Otoyolu", 3), yol("B Otoyolu", 5)], false).includes(tarih(5)), "tamamı en geç başlayan tarifeyle geçerli olur");
  const ayni = metin([yol("C Otoyolu (X – Y)", 3), yol("C Otoyolu (Y – Z)", 3), yol("B Otoyolu", -1)], false);
  ok(ayni.startsWith("C Otoyolu ücreti"), `aynı adlı kesimler bir kez yazılmalı: ${ayni}`);
}

// Ücretsiz geçiş (bayram kararı) sürerken yolun ücretsiz kısmı ve bitişi yazılır. Kararda olmayan yol ve köprü
// (yap-işlet-devret) ücretlidir: adı notta geçmez, yol yalnız onlardan oluşuyorsa not yazılmaz.
{
  const an = (n) => new Date(Date.now() + n * 864e5).toISOString();
  const gun = (n) => an(n).slice(0, 10);
  const KGM = ["anadolu-camlica-akinci", "avrupa-mahmutbey-edirne", "cukurova-nigde-mersin-adana", "cukurova-adana-gaziantep",
    "cukurova-gaziantep-sanliurfa", "izmir-aydin", "izmir-cesme"];
  const karar = (ek) => ({ crossings: ["15-temmuz-sehitler", "fatih-sultan-mehmet", "kgm-otoyollari"], otoyollar: KGM, valid_from: an(-1), valid_to: an(2), ...ek });
  const not = (ps, xs = [], rules = [karar()]) => T.freeText(ps, xs, rules, (iso) => iso.slice(0, 10));
  const rota = (x, y, bz = null) => T.optRoutes([x, y], "1", bz)[0];
  const gecis = (id) => T.extras().find((c) => c.id === id) || crossings.find((c) => c.id === id);
  const SON = "Tutar normal tarifeye göredir; ", KISMEN = `${SON}ücretsiz kısım bu süre içinde ödenmez.`;
  const TAMAMI = `Bu yolculuğun tamamı · bitiş ${gun(2)}. ${SON}bu süre içinde ödenmez.`;
  const geb = st("anadolu-camlica-akinci", "Gebze"), aki = st("anadolu-camlica-akinci", "Akıncı"), edi = st("avrupa-mahmutbey-edirne", "Edirne");
  const anks = T.stations().filter((s) => s.road.id === "ankara-nigde");
  const fsm = gecis("fatih-sultan-mehmet"), avrasya = gecis("avrasya-tuneli");

  const kgm = rota(geb, aki);
  ok(not([kgm]) === TAMAMI, `yalnız KGM otoyolu: ${not([kgm])}`);
  ok(not([kgm], [], []) === "", "karar yokken not yazılmamalı");
  ok(not([kgm], [], [karar({ valid_from: an(1) })]) === "", "başlamamış karar yazılmamalı");
  ok(not([kgm], [], [karar({ valid_to: an(-0.01) })]) === "", "biten kararın notu kalkmalı");
  ok(not([kgm], [], [karar({ valid_to: null })]) === "", "bitişi bilinmeyen karar yazılmamalı");
  ok(not([kgm], [], [karar({ otoyollar: undefined })]) === "", "otoyol listesi olmayan (eski) veride otoyol ücretsiz sayılmamalı");

  // Yap-işlet-devret: kendi başına not yok; karışık yolda yalnız KGM kısmı yazılır
  const yid = rota(anks[0], anks[3]) || rota(anks[3], anks[0]);
  ok(yid && not([yid]) === "", `yap-işlet-devret yolunda not olmamalı: ${yid && not([yid])}`);
  const karisik = anks.map((s) => rota(geb, s)).find((p) => p && p.trips.length === 2);
  ok(karisik && not([karisik]) === `Anadolu Otoyolu · bitiş ${gun(2)}. ${KISMEN}`, `karışık yol: ${karisik && not([karisik])}`);

  // Boğaz: kararda adı geçen köprü ücretsiz, Avrasya Tüneli değil
  if (edi && fsm && avrasya) {
    const koprulu = rota(edi, geb, "fatih-sultan-mehmet"), tunelli = rota(edi, geb, "avrasya-tuneli");
    ok(koprulu && koprulu.gx.length === 1 && not([koprulu]) === TAMAMI, `FSM'li yol: ${koprulu && not([koprulu])}`);
    ok(tunelli && not([tunelli]) === `Avrupa Otoyolu, Anadolu Otoyolu · bitiş ${gun(2)}. ${KISMEN}`, `Avrasya'lı yol: ${tunelli && not([tunelli])}`);
    ok(not([koprulu], [], [karar({ otoyollar: undefined })]) === `Fatih Sultan Mehmet Köprüsü · bitiş ${gun(2)}. ${KISMEN}`, "yalnız köprü ücretsizse otoyol yazılmamalı");
    // Listeden eklenen köprü/tünel (gişe seçilmeden de)
    ok(not([], [fsm]) === `Fatih Sultan Mehmet Köprüsü · bitiş ${gun(2)}. ${SON}bu süre içinde ödenmez.`, `yalnız köprü: ${not([], [fsm])}`);
    ok(not([kgm], [avrasya]) === `Anadolu Otoyolu · bitiş ${gun(2)}. ${KISMEN}`, `KGM otoyolu + Avrasya: ${not([kgm], [avrasya])}`);
    ok(not([], [avrasya]) === "", "Avrasya Tüneli'nde not olmamalı");
    // İki ayrı karar: bitişler ayrı yazılır; aynı yer iki kararda da varsa geç biten geçerlidir
    const iki = not([koprulu], [], [karar({ crossings: ["kgm-otoyollari"] }), karar({ crossings: ["fatih-sultan-mehmet"], otoyollar: [], valid_to: an(5) })]);
    ok(iki === `Avrupa Otoyolu, Anadolu Otoyolu · bitiş ${gun(2)}; Fatih Sultan Mehmet Köprüsü · bitiş ${gun(5)}. ${SON}bu süre içinde ödenmez.`, `iki karar: ${iki}`);
    ok(not([koprulu], [], [karar({ valid_to: an(5) }), karar()]).includes(`tamamı · bitiş ${gun(5)}`), "uzatılan kararda geç biten yazılmalı");
  }

  // Aynı adlı kesimler (Çukurova) bir kez yazılır
  const cuk = (id) => T.stations().filter((s) => s.road.id === id);
  const uzun = cuk("cukurova-nigde-mersin-adana").map((x) => cuk("cukurova-gaziantep-sanliurfa").map((y) => rota(x, y)).find((p) => p && p.trips.length === 3)).find(Boolean);
  ok(uzun && not([uzun]) === TAMAMI, `Çukurova'nın üç kesimi: ${uzun && not([uzun])}`);
  if (uzun && avrasya) ok(not([uzun], [avrasya]) === `Çukurova Otoyolu · bitiş ${gun(2)}. ${KISMEN}`, `aynı ad yinelenmemeli: ${not([uzun], [avrasya])}`);

  // Ücreti otoyola dahil köprü (Osmangazi) tek başına ücretsiz yapılırsa otoyol ücretli kalır
  if (GB) {
    const osm = rota(T.stations().find((s) => s.road.id === GB.id && s.i === 0), st(GB.id, "Bursa Kuzey"));
    const metin = not([osm], [], [karar({ crossings: ["osmangazi"], otoyollar: [] })]);
    ok(osm && T.crossesIncluded(osm).length === 1 && metin === `Osmangazi Köprüsü · bitiş ${gun(2)}. ${KISMEN}`, `dahil köprü: ${metin}`);
    ok(not([osm]) === "", "bayram kararı Osmangazi yolunu kapsamaz");
  }
}

bitir();
