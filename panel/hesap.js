"use strict";

/*
 * Ücret hesabı: giriş ve çıkış gişesi + araç sınıfı → KGM tarifesindeki ücret ve mesafe.
 * Veri: data/ucret-tablosu.json (KGM tarife PDF'lerindeki gişe-gişe tablolar; gişe konumları config/giseler.yaml).
 * Seçim adres çubuğunda tutulur (#hesap=otoyol/giriş/otoyol/çıkış/sınıf[/köprü,tünel]), bağlantı paylaşılabilir.
 * Görünüm "Tabela dili": toplam plakası, güzergâh şeridi, gidiş-dönüş ve aylık maliyet, son rotalar (yalnızca bu cihazda).
 */
window.RadarHesap = (function () {
  const CLASSES = {
    "1": { l: "Otomobil", d: "aks aralığı 3,20 m'den küçük, iki akslı", i: '<path d="M3 15.5h1.5M9.5 15.5h11M25.5 15.5H27v-3.2c0-.9-.6-1.6-1.4-1.8l-3.6-.9-2.6-3a2.5 2.5 0 0 0-1.9-.9H11a2.5 2.5 0 0 0-2 1l-2.2 3.1-2.4.6A1.8 1.8 0 0 0 3 12.2v3.3"/><circle cx="7" cy="15.5" r="2.2"/><circle cx="23" cy="15.5" r="2.2"/>' },
    "2": { l: "Minibüs", d: "aks aralığı 3,20 m ve üzeri, iki akslı", i: '<path d="M3 15.5h1.5M9.5 15.5h11M25.5 15.5H27v-4l-3-5.5H5a2 2 0 0 0-2 2v7.5M17 6v4.5h8.6M3 10.5h14"/><circle cx="7" cy="15.5" r="2.2"/><circle cx="23" cy="15.5" r="2.2"/>' },
    "3": { l: "3 akslı", d: "üç akslı araçlar", i: '<path d="M2 15.5h1.5M8.5 15.5h4M17.5 15.5h1M23.5 15.5H28v-4.5l-2.5-4H20v9M2 15.5V5h18"/><circle cx="6" cy="15.5" r="2"/><circle cx="15" cy="15.5" r="2"/><circle cx="21" cy="15.5" r="2"/>' },
    "4": { l: "4-5 akslı", d: "dört ve beş akslı araçlar", i: '<path d="M1 15.5h1M6 15.5h1.5M11.5 15.5h4M19.5 15.5h1M24.5 15.5H29v-4.5l-2-3.5h-5v8M1 15.5V5h19v10.5"/><circle cx="4" cy="15.5" r="1.8"/><circle cx="9.5" cy="15.5" r="1.8"/><circle cx="17.5" cy="15.5" r="1.8"/><circle cx="22.5" cy="15.5" r="1.8"/>' },
    "5": { l: "6+ akslı", d: "altı ve daha fazla akslı araçlar", i: '<path d="M1 15.5h.5M10 15.5h3M24 15.5H29v-4.5l-2-3.5h-4v8M1 15.5V5h20v10.5"/><circle cx="3" cy="15.5" r="1.5"/><circle cx="6.5" cy="15.5" r="1.5"/><circle cx="15" cy="15.5" r="1.5"/><circle cx="18.5" cy="15.5" r="1.5"/><circle cx="22" cy="15.5" r="1.5"/>' },
    "6": { l: "Motosiklet", d: "motosikletler", i: '<circle cx="7" cy="14.5" r="3"/><circle cx="23" cy="14.5" r="3"/><path d="M7 14.5l4.5-6h5l3 6M16.5 8.5l1.5-3h3M11.5 8.5 10 6H7.5M20 14.5h-3l-2-3"/>' },
  };
  const S = {
    h: null, table: null, roads: [], stations: [], byKey: new Map(), entry: null, exit: null, cls: "1", onClass: null, onChange: null, map: null,
    links: new Map(), linkKeys: [], planCache: new Map(), bzCache: new Map(), alt: 0, stops: [], addStop: false, bz: null, gxId: null,
    extras: [], extra: new Set(), rules: [], reg: "", vehOpen: false, xOpen: false, more: "", view: "main", days: 5,
  };
  const $ = (sel) => document.querySelector(sel);
  const narrow = () => window.matchMedia("(max-width: 900px)").matches;
  const I = {
    chev: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>',
    plus: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg>',
    check: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12l4 4 10-10"/></svg>',
    info: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/></svg>',
    swap: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 8h13l-3-3M20 16H7l3 3"/></svg>',
    cal: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="5" width="16" height="15" rx="2"/><path d="M4 10h16M9 3v4M15 3v4"/></svg>',
    link: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10 14a4 4 0 0 0 5.66 0l3-3a4 4 0 0 0-5.66-5.66l-1 1"/><path d="M14 10a4 4 0 0 0-5.66 0l-3 3a4 4 0 0 0 5.66 5.66l1-1"/></svg>',
    card: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v12M8 7l4-4 4 4M5 13v6h14v-6"/></svg>',
    back: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 6l-6 6 6 6"/></svg>',
    save: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 4h12v16l-6-4-6 4z"/></svg>',
    clock: '<svg class="q-ic" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8"/><path d="M12 8v4l3 2"/></svg>',
    x: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>',
    bridge: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 16h18M5 16V9M19 16V9M5 9c3 4 11 4 14 0"/></svg>',
    tunnel: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 19V12a8 8 0 0 1 16 0v7M4 19h16"/></svg>',
    tunnelNo: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 19V12a8 8 0 0 1 16 0v7M4 19h16"/><path d="M6 6l12 12"/></svg>',
  };

  // ------------------------------------------------------------ yardımcılar

  const FOLD = { "ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u", "â": "a", "î": "i", "û": "u" };
  function fold(s) {
    return String(s || "").toLocaleLowerCase("tr").replace(/[çğıöşüâîû]/g, (c) => FOLD[c]).replace(/[^a-z0-9]+/g, " ").trim();
  }
  function distM(a, b) {
    const r = Math.PI / 180;
    const x = Math.sin((b.lat - a.lat) * r / 2) ** 2 + Math.cos(a.lat * r) * Math.cos(b.lat * r) * Math.sin((b.lon - a.lon) * r / 2) ** 2;
    return 12742000 * Math.asin(Math.sqrt(x));
  }
  const hasPos = (s) => s && typeof s.lat === "number" && typeof s.lon === "number";
  const fmtKm = new Intl.NumberFormat("tr-TR", { maximumFractionDigits: 2 });
  const fmtNum = new Intl.NumberFormat("tr-TR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const tl = (v) => (typeof v === "number" ? fmtNum.format(v) + " ₺" : "—");
  const esc = (s) => S.h.esc(s);
  // "Anadolu Otoyolu (Çamlıca – Akıncı)" → "Anadolu Otoyolu"; "Yavuz Sultan Selim Köprüsü ve Kuzey Çevre Otoyolu" → "Kuzey Çevre Otoyolu"
  const roadShort = (o) => {
    const ad = String(o.ad || "").replace(/\s*\(.*\)\s*$/, "").replace(/:.*$/, "").trim();
    const m = /\bve\s+(.+Otoyolu)$/.exec(ad);
    return m ? m[1] : ad;
  };
  const shield = (o, sm) => (o && o.yol ? `<span class="shield${sm ? " sm" : ""}"><span>${esc(o.yol)}</span></span>` : "");
  function store(key, value) {
    try {
      if (value === undefined) return localStorage.getItem(key);
      localStorage.setItem(key, value);
    } catch (e) { /* tarayıcı depolaması kapalı olabilir */ }
    return null;
  }

  // ------------------------------------------------------------ tablo

  function index(table) {
    S.roads = (table.otoyollar || []).filter((o) => Array.isArray(o.istasyonlar) && o.istasyonlar.length > 1);
    S.stations = [];
    S.byKey.clear();
    S.roads.forEach((o, oi) => o.istasyonlar.forEach((st, i) => {
      const diger = st.diger_adlar || [];   // yalnızca aramada geçer (ör. Ş.Pınar → Şekerpınar): config/giseler.yaml
      const s = { key: `${oi}:${i}`, oi, i, ad: st.ad, lat: st.lat, lon: st.lon, il: st.il || null, bolge: st.bolge || null, road: o, serbest: !!st.serbest,
        yon: st.yon || null, diger,
        search: fold([st.ad, ...diger, st.yon, st.il, o.ad, o.yol].join(" ")), nameKey: fold(st.ad) };
      S.stations.push(s);
      S.byKey.set(s.key, s);
    }));
    // Tarifeler arası bağlantılar (aynı kavşakta bir ücret sisteminden diğerine geçiş): config/giseler.yaml → baglantilar
    S.links.clear();
    S.planCache.clear();
    S.bzCache.clear();
    const find = (end) => {
      const oi = S.roads.findIndex((o) => o.id === (end && end.otoyol));
      if (oi < 0) return null;
      let s = S.byKey.get(`${oi}:${end.i}`);
      if (!s || (end.ad && s.nameKey !== fold(end.ad))) s = S.stations.find((x) => x.oi === oi && x.nameKey === fold(end.ad));
      return s || null;
    };
    // Bağlantı arasında geçilen serbest geçiş noktalarının (ara_serbest) ücretleri toplama eklenir;
    // tek_yon bağlantılar yalnızca a → b yönünde kullanılır. gecisler: Boğaz bağlantısı (Mahmutbey ↔ Çamlıca); şehir
    // içinden geçilir, hangi köprü/tünelden geçileceğini kullanıcı seçer (planWith → bz), geçiş ücreti ayrıca eklenir.
    const sgsRow = (r) => {
      const o = S.roads.find((x) => x.id === (r && r.otoyol));
      const row = o && (o.serbest_gecis || [])[r.j];
      return row ? { road: o, ad: row.ad, yon: row.yon || r.yon || "", f: Array.isArray(row.ucret) ? row.ucret : null,
        lat: row.lat, lon: row.lon, il: row.il || null } : null;
    };
    (table.baglantilar || []).forEach((l) => {
      const a = find(l.a), b = find(l.b);
      if (!a || !b || a.oi === b.oi) return;
      const ara = l.ara_serbest || {};
      const dirs = [[a, b, ara.ab]];
      if (!l.tek_yon) dirs.push([b, a, ara.ba]);
      dirs.forEach(([x, y, rows]) => {
        const sgs = (rows || []).map(sgsRow).filter(Boolean);
        if (!S.links.has(x.key)) S.links.set(x.key, []);
        if (!S.links.get(x.key).some((e) => e.to === y.key)) S.links.get(x.key).push({ to: y.key, sgs, km: typeof l.yol_km === "number" ? l.yol_km : null,
          gecis: l.gecisler && typeof l.gecisler === "object" && !Array.isArray(l.gecisler) ? l.gecisler : null });
      });
      [a, b].forEach((s) => { if (!S.links.has(s.key)) S.links.set(s.key, []); });
    });
    S.linkKeys = [...S.links.keys()];
    // Yarım kavşak gişeleri: tablosunda hiç giriş ücreti olmayan gişeden yola çıkılmaz (ör. Osmangazi İstanbul Yönü,
    // yalnız kuzeye çıkış), hiç çıkış ücreti olmayan gişede yolculuk bitmez (ör. Osmangazi İzmir Yönü, yalnız
    // güneye giriş). Aksi hâlde bağlantı üzerinden bu gişelere varılıp köprü ücreti atlanabilir.
    S.stations.forEach((s) => {
      const same = S.stations.filter((x) => x.oi === s.oi && x.key !== s.key);
      s.canEnter = same.some((x) => fares(s, x));
      s.canExit = same.some((x) => fares(x, s));
    });
    // Aynı yerin iki yönü ayrı gişe olabilir: Batı Hereke'nin yalnız tablodaki önceki, Doğu Hereke'nin yalnız sonraki
    // gişelerle ücreti vardır. es: öbür yönün gişesi; rota, yolculuğun yönüne uyan gişeden kurulur (routes).
    const YON = /\b(bati|dogu|kuzey|guney)\b/;
    const stem = (s) => (YON.test(s.nameKey) ? s.nameKey.replace(YON, "") : null);
    const paid = (s, side) => S.stations.some((x) => x.oi === s.oi && side(x.i) && (fares(s, x) || fares(x, s)));
    S.stations.forEach((s) => {
      const t = S.byKey.get(`${s.oi}:${s.i + 1}`);
      if (!t || stem(s) === null || stem(s) !== stem(t) || paid(s, (i) => i > s.i) || paid(t, (i) => i < t.i)) return;
      s.es = t; t.es = s;
    });
  }

  function cell(grid, a, b) {
    const row = grid && grid[Math.max(a, b)];
    const v = row ? row[Math.min(a, b)] : null;
    return v == null ? null : v;
  }
  // Bir tarifede (o: tablodaki otoyol ya da geçmişteki dönemi) g'den girip c'den çıkmanın ücretleri.
  // ucret[i][j] (j < i): "j'den gir, i'den çık"; yöne bağlıysa ters yön ucret_geri[i][j].
  function tariff(o, g, c) {
    const f = cell(o.yonlu && g > c && Array.isArray(o.ucret_geri) ? o.ucret_geri : o.ucret, g, c);
    return Array.isArray(f) ? f : null;
  }
  // a = giriş, b = çıkış
  function fares(a, b) {
    return !a || !b || a.oi !== b.oi || a.i === b.i ? null : tariff(a.road, a.i, b.i);
  }
  function fare(a, b, cls) {
    const f = fares(a, b);
    const v = f ? f[Number(cls) - 1] : null;
    return typeof v === "number" ? v : null;
  }
  function km(a, b) {
    if (!a || !b || a.oi !== b.oi || a.i === b.i) return null;
    const v = cell(a.road.km, a.i, b.i);
    return typeof v === "number" ? v : null;
  }

  // Güzergâh planı: aynı tarifedeyse tek kalem; değilse bağlantı noktalarından geçen en az aktarmalı,
  // eşitlikte en ucuz yol (seçili sınıfın ücretine göre). Ücret, kalemlerin ayrı ayrı tarifelerinin toplamıdır.
  // Kalem maliyeti: sınıfın ücreti; o sınıf için tarifede ücret yoksa yol bulunsun diye 1. sınıf ücreti
  // (toplam yine o sınıf için hesaplanamaz ve öyle gösterilir).
  const legCost = (f, cls) => (f ? (typeof f[Number(cls) - 1] === "number" ? f[Number(cls) - 1] : typeof f[0] === "number" ? f[0] : null) : null);
  // bz: Boğaz'ın şehir içinden geçildiği geçiş (FSM, 15 Temmuz, Avrasya). Verilirse Boğaz bağlantısı o geçişle
  // kullanılır (ücreti "gx" kalemi olarak eklenir) ve YSS'den geçen tarife kalemleri kapanır; verilmezse (ya da YSS)
  // Boğaz bağlantısı kullanılmaz, Boğaz YSS'den (Kuzey Çevre / Kuzey Marmara tablosu) geçilir.
  function planWith(a, b, penalty, cls, bz) {
    if (!a || !b || a.key === b.key || a.canEnter === false || b.canExit === false) return null;
    cls = CLASSES[cls] ? cls : "1";
    bz = bz && bz !== YSS && BOSPHORUS.has(bz) ? bz : "";
    const id = a.key + ">" + b.key + "@" + penalty + "#" + cls + "~" + bz;
    if (S.planCache.has(id)) return S.planCache.get(id);
    const gf = bz ? gxFares(bz) : null;
    const shut = (x, y) => !!bz && bridgesOf({ a: x, b: y }).some((c) => BOSPHORUS.has(c.id));
    let legs = null;
    if (a.oi === b.oi && !shut(a, b)) {
      legs = fares(a, b) ? [{ a, b }] : null;
    } else if (S.linkKeys.length) {
      // Durumlu en kısa yol. Durum: düğüm | varış biçimi | kullanılan tarifeler (sıralı otoyol sıraları,
      // nokta ayrımlı). Bir düğüme ya bir tarife yolculuğuyla ("L") ya da bağlantı geçişiyle ("T") varılır.
      // Yolculuk yalnızca "T" durumundan başlar (aynı tarifede arka arkaya iki kalem olmaz); bağlantılar art
      // arda açılabilir. Bir tarifeye ikinci kez girilmez (çıkıp yeniden girme döngüleri).
      // Maliyet: kalemlerin seçili sınıf ücreti + kalem başına ceza. Boğaz bağlantısından ("G" varışı) sonra yolculuk
      // başlayabilir ya da rota bitebilir; sıkı aramada bile ilk adım olabilir (Mahmutbey'den girip FSM'den geçmek).
      // Seçilen gişeler yolculuğun geçtiği gişelerdir: rota giriş gişesinin tarifesinde başlar ve çıkış
      // gişesinin tarifesinde biter (ör. Kuzey Marmara'nın Kınalı gişesinden giren, bağlantı yolundan TEM'in
      // Kınalı gişesine geçmez; Kuzey Çevre'nin Kurnaköy gişesinden giren Kuzey Marmara'nın Kurnaköy 2
      // gişesinden girmiş sayılmaz). Seçilen gişenin yalnızca bağlantı ucu olduğu rota (bağlantıyla başlar ya da
      // biter) yalnızca böyle bir rota hiç yoksa ya da o rota en az iki fazla tarifeyle dolanıyorsa (döngü)
      // kullanılır; sonuçta not olarak yazılır. Ör. Bursa Kuzey → Akhisar (Bursa Batı'dan girilir), Mermerciler →
      // Bursa Kuzey (Kuzey Marmara'ya girmeden bağlantı yolundan Osmangazi'ye; yoksa İzmit Doğu – TEM döngüsü).
      const nodes = [...new Set([a.key, b.key, ...S.linkKeys])].map((k) => S.byKey.get(k));
      const used = (ms, oi) => ms.split(".").includes(String(oi));
      const addRoad = (ms, oi) => (ms ? ms.split(".").map(Number) : []).concat(oi).sort((x, y) => x - y).join(".");
      const search = (loose, pen) => {
      const dist = new Map(), prev = new Map(), done = new Set();
      const set = (state, c, from) => { if (c < (dist.has(state) ? dist.get(state) : Infinity)) { dist.set(state, c); prev.set(state, from); } };
      set(a.key + "|T|", 0, null);
      if (loose) set(a.key + "|L|", 0, null);
      let goal = null;
      while (true) {
        let u = null, du = Infinity;
        dist.forEach((c, st) => { if (!done.has(st) && c < du) { du = c; u = st; } });
        if (u === null) break;
        const [key, mode, ms] = u.split("|");
        if (key === b.key && (loose || mode !== "T")) { goal = u; break; }
        done.add(u);
        const su = S.byKey.get(key);
        if (mode !== "L") {
          if (used(ms, su.oi)) continue;
          nodes.forEach((v) => {
            if (v.oi !== su.oi || v.key === su.key || shut(su, v)) return;
            const f = legCost(fares(su, v), cls);
            if (f != null) set(v.key + "|L|" + addRoad(ms, su.oi), du + f + pen, { from: u, leg: true });
          });
        }
        // Bağlantılar art arda da kullanılabilir (ör. Çeşme yolu → İzmir çevre yolu → Işıkkent → O-5); yalnızca
        // az önce gelinen bağlantıdan geri dönülmez (aynı kavşakta U dönüşü).
        const pu = prev.get(u);
        const start = !pu && !loose;
        const back = pu && pu.link ? pu.from.split("|")[0] : null;
        (S.links.get(key) || []).forEach((e) => {
          if (e.to === back || (start && !e.gecis)) return;
          if (e.gecis && !(gf && e.gecis[bz])) return;
          const c = du + e.sgs.reduce((t, g) => t + (legCost(g.f, cls) || 0), 0) + (e.gecis ? legCost(gf, cls) : 0);
          set(e.to + (e.gecis ? "|G|" : "|T|") + ms, c, { from: u, leg: false, link: e });
        });
      }
      if (!goal) return null;
      let trips = 0;
      for (let st = goal; prev.get(st); st = prev.get(st).from) if (prev.get(st).leg) trips++;
      return { goal, prev, trips };
      };
      // Gevşek rota, sıkı rotaların EN AZ tarifelisinden en az iki tarife az ise kullanılır (seçilen sıkı rota
      // "en ucuz" aramasında daha çok tarifeli olabilir; karşılaştırma yine en az tarifeli sıkı rotayla yapılır).
      // Gevşek rotada hiç tarife yoksa (iki gişe doğrudan bağlantılı) rota yoktur: bağlantı yolu ücretsizdir.
      const strict = search(false, penalty);
      const minTrips = !strict ? Infinity : penalty === DIRECT ? strict.trips : search(false, DIRECT).trips;
      const loose = !strict || minTrips >= 2 ? search(true, penalty) : null;
      const found = strict && !(loose && loose.trips <= minTrips - 2) ? strict : loose;
      if (found) {
        const { goal, prev } = found;
        legs = [];
        for (let st = goal; prev.get(st); st = prev.get(st).from) {
          const p = prev.get(st);
          const to = S.byKey.get(st.split("|")[0]), from = S.byKey.get(p.from.split("|")[0]);
          if (p.leg) legs.unshift({ a: from, b: to });
          else {
            [...p.link.sgs].reverse().forEach((g) => legs.unshift({ sgs: true, road: g.road, ad: g.ad, yon: g.yon, f: g.f, km: null, lat: g.lat, lon: g.lon, il: g.il }));
            if (p.link.gecis) {
              const c = S.extras.find((x) => x.id === bz);
              const at = Array.isArray(c.konum) ? { lat: Number(c.konum[0]), lon: Number(c.konum[1]) } : {};
              legs.unshift(Object.assign({ gx: true, c, id: bz, ad: c.name, f: gf, km: null }, at));
            }
            legs.unshift({ link: true, gecis: p.link.gecis ? bz : null, km: p.link.gecis ? p.link.gecis[bz].yol_km : p.link.km, from, to });
          }
        }
        if (!legs.some((l) => (!l.sgs && !l.link) || l.gx)) legs = null;
      }
    }
    const result = legs && legs.length ? {
      legs: legs.map((l) => (l.sgs || l.link || l.gx ? l : Object.assign(l, { f: fares(l.a, l.b), km: km(l.a, l.b) }))),
    } : null;
    if (result) {
      const paid = result.legs.filter((l) => !l.link);
      result.trips = result.legs.filter((l) => !l.sgs && !l.link && !l.gx);
      result.gx = result.legs.filter((l) => l.gx);
      result.sgs = result.legs.filter((l) => l.sgs);
      result.total = Object.keys(CLASSES).map((k) => {
        const parts = paid.map((l) => (l.f ? l.f[k - 1] : null));
        return parts.every((x) => typeof x === "number") ? Math.round(parts.reduce((t, x) => t + x, 0) * 100) / 100 : null;
      });
      const kms = result.legs.filter((l) => !l.sgs && !l.gx).map((l) => l.km);
      result.km = kms.every((x) => typeof x === "number") ? kms.reduce((t, x) => t + x, 0) : null;
    }
    S.planCache.set(id, result);
    return result;
  }
  const planFare = (p, cls) => (p && typeof p.total[Number(cls) - 1] === "number" ? p.total[Number(cls) - 1] : null);

  // Güzergâh seçenekleri: "doğrudan" (en az kalem, eşitlikte en ucuz) ve varsa farklı bir "en ucuz" yol.
  // İkisi de verilen sınıfa göre seçilir; "en ucuz" yalnızca o sınıf için gerçekten daha ucuzsa sunulur.
  const DIRECT = 1e5, CHEAP = 15;
  const sig = (p) => p.legs.map((l) => (l.gx ? "x:" + l.id : l.sgs ? "s:" + l.ad : l.link ? "" : l.a.key + ">" + l.b.key)).join(",");
  function routesOf(a, b, cls, bz) {
    const d = planWith(a, b, DIRECT, cls, bz), c = a && b && a.oi !== b.oi ? planWith(a, b, CHEAP, cls, bz) : null;
    if (!d) return c ? [c] : [];
    if (!c || sig(c) === sig(d) || !(planFare(c, cls) < planFare(d, cls))) return [d];
    return [d, c];
  }
  // İki yönü ayrı gişe olan yerde (es) yolculuğun yönüne uyan gişe kullanılır: daha az tarifeli, eşitse daha ucuz rota.
  // Batı'dan gelip Doğu Hereke'yi seçen, Kuzey Marmara'dan dolanıp geri dönen rotayla değil Batı Hereke'yle hesaplanır.
  function routes(a, b, cls, bz) {
    cls = cls || S.cls;
    if (!a || !b || !(a.es || b.es) || a.es === b) return routesOf(a, b, cls, bz);
    const cost = (r) => { const v = planFare(r[0], cls); return v == null ? Infinity : v; };
    let best = [];
    [a, a.es].filter(Boolean).forEach((x) => [b, b.es].filter(Boolean).forEach((y) => {
      const r = routesOf(x, y, cls, bz);
      if (!r.length) return;
      const less = best.length ? r[0].trips.length - best[0].trips.length : -1;
      if (less < 0 || (less === 0 && cost(r) < cost(best))) best = r;
    }));
    return best;
  }
  // Rotanın gerçekten başladığı ve bittiği gişe (seçilen gişenin öbür yöndeki eşi olabilir)
  const firstGise = (p) => { const l = p.legs.find((x) => x.link || x.a); return l.link ? l.from : l.a; };
  const lastGise = (p) => { const l = [...p.legs].reverse().find((x) => x.link || x.b); return l.link ? l.to : l.b; };

  // Ara duraklı yolculuk: giriş → durak 1 → … → çıkış. Her durakta çıkılıp yeniden girilir; her parça kendi
  // başına bir yolculuktur ve ücretler toplanır. Birleşik plan tek parçalı planla aynı biçimdedir; parçalar
  // arasına durak kalemi ({ stop: true, s, n }) girer. "Doğrudan" = her parçanın doğrudan rotası, "en ucuz" =
  // her parçanın en ucuz rotası (toplamda daha ucuzsa sunulur).
  function joinPlans(ps, stops) {
    const legs = [];
    ps.forEach((p, k) => { if (k) legs.push({ stop: true, s: stops[k - 1], n: k }); legs.push(...p.legs); });
    const sum = (f) => (ps.every((p) => typeof f(p) === "number") ? Math.round(ps.reduce((t, p) => t + f(p), 0) * 100) / 100 : null);
    return {
      legs, segs: ps,
      trips: ps.flatMap((p) => p.trips), sgs: ps.flatMap((p) => p.sgs), gx: ps.flatMap((p) => p.gx || []),
      total: Object.keys(CLASSES).map((k, n) => sum((p) => p.total[n])),
      km: sum((p) => p.km),
    };
  }
  function routesVia(pts, cls, bz) {
    cls = cls || S.cls;
    if (pts.length < 2 || pts.some((x) => !x)) return [];
    if (pts.length === 2) return routes(pts[0], pts[1], cls, bz);
    const segs = [];
    for (let k = 1; k < pts.length; k++) {
      const r = pts[k - 1].key === pts[k].key ? [] : routes(pts[k - 1], pts[k], cls, bz);
      if (!r.length) return [];
      segs.push(r);
    }
    const stops = pts.slice(1, -1);
    const d = joinPlans(segs.map((r) => r[0]), stops);
    if (!segs.some((r) => r.length > 1)) return [d];
    const c = joinPlans(segs.map((r) => r[r.length - 1]), stops);
    return planFare(c, cls) < planFare(d, cls) ? [d, c] : [d];
  }
  const tripPoints = () => [S.entry, ...S.stops, S.exit];

  // ------------------------------------------------------------ Boğaz geçişi
  // Avrupa ↔ Asya yolculuğunda Boğaz ya YSS'den (Kuzey Çevre / Kuzey Marmara tablosu, ücrete dahil) ya da şehir
  // içinden (FSM, 15 Temmuz, Avrasya; Mahmutbey ↔ Çamlıca bağlantısı, ücreti ayrıca) geçilir. Rota giriş ve çıkış
  // gişesine göre kurulur; geçişi kullanıcı seçer (S.bz). Seçmediyse: sınıfının geçebildiği seçenekler arasında
  // en az tarifeli, sonra en az bağlantılı olan; eşitlikte giriş Kuzey Marmara / Kuzey Çevre'deyse YSS, değilse FSM.
  // Ücret karşılaştırılmaz (en ucuz seçilmez).
  const YSS = "yavuz-sultan-selim";
  const BZ_ORDER = [YSS, "fatih-sultan-mehmet", "15-temmuz-sehitler", "avrasya-tuneli"];
  const BZ_SHORT = { [YSS]: "YSS", "fatih-sultan-mehmet": "FSM", "15-temmuz-sehitler": "15 Temmuz", "avrasya-tuneli": "Avrasya" };
  const BZ_FROM = { [YSS]: "YSS'den", "fatih-sultan-mehmet": "FSM'den", "15-temmuz-sehitler": "15 Temmuz'dan", "avrasya-tuneli": "Avrasya'dan" };
  // Geçişin sınıf ücretleri; geçemeyen sınıf boş (gecemez_siniflar). Hiçbir sınıf için ücret yoksa kullanılmaz.
  function gxFares(id) {
    const c = (S.extras || []).find((x) => x.id === id);
    if (!c) return null;
    const no = (c.gecemez_siniflar || []).map(String);
    const f = Object.keys(CLASSES).map((k) => (no.includes(k) ? null : xFare(c, k)));
    return f.some((v) => typeof v === "number") ? f : null;
  }
  const crossesYss = (p) => !!p && p.trips.some((l) => bridgesOf(l).some((c) => c.id === YSS));
  // Rotanın Boğaz seçenekleri: [{ id, c, rs }] (rs: o geçişle rota seçenekleri). Boğaz'ı geçmeyen yolculukta boş.
  function bzOptions(pts, cls) {
    cls = cls || S.cls;
    if (pts.length < 2 || pts.some((x) => !x)) return [];
    const id = pts.map((s) => s.key).join(",") + "#" + cls;
    if (S.bzCache.has(id)) return S.bzCache.get(id);
    const out = [];
    const base = routesVia(pts, cls);
    if (!base.length || crossesYss(base[0])) {
      BZ_ORDER.forEach((bz) => {
        if (bz === YSS) {
          const c = (S.included || []).find((x) => x.id === YSS) || { id: YSS, name: "Yavuz Sultan Selim Köprüsü" };
          if (base.length) out.push({ id: YSS, c, rs: base });
          return;
        }
        const c = S.extras.find((x) => x.id === bz);
        if (!c) return;
        const rs = routesVia(pts, cls, bz);
        if (rs.length && rs[0].gx.length) out.push({ id: bz, c, rs });
      });
    }
    S.bzCache.set(id, out);
    return out;
  }
  function autoBz(opts, cls, entry) {
    const ok = opts.filter((o) => planFare(o.rs[0], cls) != null);
    let c = ok.length ? ok : opts;
    const links = (p) => p.legs.filter((l) => l.link).length;
    const mt = Math.min(...c.map((o) => o.rs[0].trips.length));
    c = c.filter((o) => o.rs[0].trips.length === mt);
    const ml = Math.min(...c.map((o) => links(o.rs[0])));
    c = c.filter((o) => links(o.rs[0]) === ml);
    const north = entry && /^(kmo-|yss-kuzey-cevre)/.test(entry.road.id || "");
    return (c.find((o) => o.id === (north ? YSS : "fatih-sultan-mehmet")) || c.find((o) => o.id !== YSS) || c[0]).id;
  }
  // Yolculuğun geçişi: istenen (want; verilmezse kullanıcının seçimi) seçeneklerdeyse o, değilse otomatik.
  function tripBz(pts, cls, want) {
    cls = cls || S.cls;
    const opts = bzOptions(pts, cls);
    if (!opts.length) return { opts, bz: null };
    want = want === undefined ? S.bz : want;
    return { opts, bz: want && opts.some((o) => o.id === want) ? want : autoBz(opts, cls, pts[0]) };
  }
  function optRoutes(pts, cls, want) {
    const { opts, bz } = tripBz(pts, cls, want);
    const o = bz && opts.find((x) => x.id === bz);
    return o ? o.rs : routesVia(pts, cls);
  }
  const plan = (a, b, cls) => optRoutes([a, b], cls)[0] || null;
  const tripRoutes = (cls) => (S.entry && S.exit ? optRoutes(tripPoints(), cls) : []);

  // ------------------------------------------------------------ köprü ve tüneller
  // KGM gişe tablolarına dahil olmayan geçişler (Avrasya Tüneli, Boğaz köprüleri) rotaya ayrıca eklenir.
  // Tabloya dahil olanlar (YSS, Osmangazi, 1915 Çanakkale) gişe ücretinin içindedir, iki kez sayılmaz.
  // 15 Temmuz ve FSM köprülerinden 1 Ocak 2022'den beri iki yönde de ücret alınır (KGM tarifesi notu).
  // Bir sınıfın geçemediği geçişlerde (gecemez_siniflar) o sınıfın ücreti panelde boş sayılır (app.js).
  function indexExtras(crossings, table) {
    const inTable = new Set();
    ((table && table.otoyollar) || []).forEach((o) => (o.dahil_gecisler || []).forEach((id) => inTable.add(id)));
    S.extras = (crossings || []).filter((c) => !inTable.has(c.id) && c.current && c.current.classes);
    S.included = (crossings || []).filter((c) => inTable.has(c.id));
    S.planCache.clear();   // Boğaz geçişi ücretleri planın parçası
    S.bzCache.clear();
  }
  // Geçiş seçilen rotanın uzağındaysa (ör. İstanbul'daki tünel Ankara rotasında) uyarı verilir.
  const FAR_KM = 30;
  function routePoints(p) {
    const pts = [];
    if (!p) return pts;
    p.legs.forEach((l) => {
      if (l.link || l.stop) return;
      if (l.sgs || l.gx) { if (hasPos(l)) pts.push(l); return; }
      const step = l.a.i < l.b.i ? 1 : -1;
      for (let i = l.a.i; i !== l.b.i + step; i += step) { const st = l.a.road.istasyonlar[i]; if (hasPos(st)) pts.push(st); }
    });
    return pts;
  }
  // Dolambaç: rota gişe konumları boyunca kuş uçuşunun DETOUR katından uzunsa ve en az MIN_EXTRA_KM fazlaysa
  // (yalnızca otoyol kullanan yol gerçek dışı uzunsa) uyarılır. Yakın gişeler arası döngüler de yakalanır
  // (ör. Kurnaköy 2 → Orhanlı: kuş uçuşu 2 km, otoyol 54 km); kısa ve hafif kıvrımlı yollar uyarılmaz.
  const DETOUR = 2, MIN_EXTRA_KM = 30;
  function detour(p, a, b) {
    if (!p || !hasPos(a) || !hasPos(b)) return null;
    // Tek tarifeli, bağlantısız yolculuk otoyolun kendisidir: dolanılacak başka otoyol yok.
    if (p.trips.length === 1 && !p.legs.some((l) => l.link)) return null;
    const line = distM(a, b) / 1000;
    // Yol boyu: her kalemin harita çizgisi (kola sapan gişeler atlanmış), kalemler arası düz geçiş.
    const pts = [];
    p.legs.forEach((l) => {
      if (l.link || l.stop) return;
      if (l.sgs || l.gx) { if (hasPos(l)) pts.push([l.lat, l.lon]); return; }
      if (hasPos(l.a) && hasPos(l.b)) routePath(l.a, l.b).forEach((x) => pts.push(x));
    });
    let path = 0;
    for (let k = 1; k < pts.length; k++) path += distM({ lat: pts[k - 1][0], lon: pts[k - 1][1] }, { lat: pts[k][0], lon: pts[k][1] }) / 1000;
    return path > line * DETOUR && path - line >= MIN_EXTRA_KM ? { path, line } : null;
  }
  function offRoute(c, p) {
    if (!p || !Array.isArray(c.konum) || c.konum.length < 2) return false;
    const pts = routePoints(p);
    if (!pts.length) return false;
    const at = { lat: Number(c.konum[0]), lon: Number(c.konum[1]) };
    return pts.every((s) => distM(at, s) > FAR_KM * 1000);
  }
  // Rota YSS (ya da tabloya dahil başka bir Boğaz geçişi) üzerinden Boğaz'ı zaten geçiyorsa ve kullanıcı ayrıca
  // 15 Temmuz / FSM / Avrasya eklediyse iki Boğaz geçişi sayılır: uyarılır.
  const BOSPHORUS = new Set(["15-temmuz-sehitler", "fatih-sultan-mehmet", "avrasya-tuneli", "yavuz-sultan-selim"]);
  function crossesIncluded(p) {
    if (!p) return [];
    return (S.included || []).filter((c) => p.trips.some((l) => bridgesOf(l).includes(c)));
  }
  // Kalemin geçtiği, ücrete dahil köprüler (Osmangazi, YSS, 1915). Köprünün yeri tabloda yazılıysa (köprünün bir
  // yakasındaki istasyonlar, dahil_gecis_yerleri) uçlarından tam biri o yakadadır; yazılı değilse (eski tablo)
  // köprünün boylamı iki gişenin arasındadır.
  function bridgesOf(l) {
    if (!l || !l.a || !l.b) return [];
    const road = l.a.road, yer = road.dahil_gecis_yerleri || {};
    return (S.included || []).filter((c) => {
      if (!(road.dahil_gecisler || []).includes(c.id)) return false;
      if (Array.isArray(yer[c.id])) return yer[c.id].includes(l.a.i) !== yer[c.id].includes(l.b.i);
      if (!Array.isArray(c.konum) || !hasPos(l.a) || !hasPos(l.b)) return false;
      const lon = Number(c.konum[1]);
      return (l.a.lon - lon) * (l.b.lon - lon) < 0;
    });
  }
  function xFare(c, cls) {
    const v = c.current.classes[cls];
    return v != null && v !== "" && !Number.isNaN(Number(v)) ? Number(v) : null;
  }
  const picked = () => S.extras.filter((c) => S.extra.has(c.id));
  function xTotal(cls) {
    let t = 0;
    for (const c of picked()) { const v = xFare(c, cls); if (v == null) return null; t += v; }
    return Math.round(t * 100) / 100;
  }
  const addFare = (base, cls) => { const x = xTotal(cls); return base == null || x == null ? null : Math.round((base + x) * 100) / 100; };
  // Geçilemeyenler: eklenen köprü/tüneller ve rotanın Boğaz geçişi (sınıf değişince seçili geçiş geçilemez olabilir).
  const blockedBy = (cls) => {
    const gx = S.gxId ? S.extras.find((c) => c.id === S.gxId) : null;
    return picked().concat(gx ? [gx] : []).filter((c) => xFare(c, cls) == null);
  };
  const xNote = (c) => (c.current && c.current.gece && c.current.gece.classes && c.current.gece.classes[S.cls] != null
    ? `Gece ${c.current.gece.saat || ""}: ${tl(Number(c.current.gece.classes[S.cls]))}` : c.operator || "");
  const xIcon = (c, no) => (no ? I.tunnelNo : c.tur === "tunel" ? I.tunnel : I.bridge);
  // Ücreti boş sınıf kısıtlıysa geçemez; değilse (Göcek Tüneli, 5. sınıf) yalnızca tarifede yazmıyor.
  const barred = (c, cls) => (c.gecemez_siniflar || []).map(String).includes(cls);
  const allowedText = (c) => {
    if (!barred(c, S.cls)) return `Tarifesinde ${S.cls}. sınıf ücreti yok`;
    const no = Object.keys(CLASSES).filter((k) => xFare(c, k) == null);
    const list = no.length > 1 ? no.slice(0, -1).join(", ") + " ve " + no[no.length - 1] : no[0];
    return `${list}. sınıf araçlar giremez${c.kisit_notu ? ` (${c.kisit_notu})` : ""}`;
  };
  const passName = (c) => (/Tüneli$/.test(c.name) ? `${c.name}'nden` : /Köprüsü$/.test(c.name) ? `${c.name}'nden` : c.name);

  function toggleExtra(id, on) {
    if (on === undefined) on = !S.extra.has(id);
    // Boğaz'ı geçen rotada şehir içi geçiş eklenmez, rotanın Boğaz geçişi olarak seçilir (iki kez sayılmaz).
    const tb = S.entry && S.exit ? tripBz(tripPoints()) : null;
    if (tb && tb.opts.some((o) => o.id === id)) {
      if (on) { S.bz = id; S.alt = 0; }
      S.extra.delete(id);
    } else if (on) S.extra.add(id); else S.extra.delete(id);
    renderExtras();
    update(true);
  }

  function renderExtras() {
    const box = $("#trip-extras");
    if (!box) return;
    box.innerHTML = S.extras.map((c) => {
      const v = xFare(c, S.cls), route = c.id === S.gxId, on = S.extra.has(c.id) || route;
      const opt = !route && (S.bzIds || []).includes(c.id);
      const note = route ? "Rotanın Boğaz geçişi" : opt && v != null ? "Seçersen Boğaz buradan geçilir" : v != null ? c.kisit_notu || c.ucret_notu || "" : "";
      return `<label class="x-row${v == null ? " is-off" : ""}${route ? " is-route" : ""}">
        <input type="checkbox" data-extra="${esc(c.id)}" ${on ? "checked" : ""} ${route || (v == null && !on) ? "disabled" : ""}><span class="x-box" aria-hidden="true">${I.check}</span>
        <span class="x-n">${esc(c.name)}${note ? `<small>${esc(note)}</small>` : ""}</span>
        ${route && v != null ? `<span class="tag ok">Rotada</span>` : v != null ? `<span class="x-v">${esc(tl(v))}</span>` : `<span class="tag no">${esc(S.cls)}. sınıf ${barred(c, S.cls) ? "geçemez" : "tarifede yok"}</span>`}</label>`;
    }).join("");
    // Otoyol ücretine dahil geçişler listede yok: neden olmadıkları not olarak yazılır.
    const note = $("#extras-note");
    if (note) {
      const ns = (S.included || []).map((c) => c.name.replace(/\s+Köprüsü$/, ""));
      note.hidden = !ns.length;
      if (ns.length) {
        const list = ns.length > 1 ? `${ns.slice(0, -1).join(", ")} ve ${ns[ns.length - 1]}` : ns[0];
        note.innerHTML = `${I.info}<span><b>${esc(list)}</b> ${ns.length > 1 ? "köprüleri" : "köprüsü"} otoyol ücretine dahildir. Rotanız geçerse özette kendiliğinden görünür, ayrıca eklenmez. Avrupa ↔ Asya rotalarında Boğaz'ı nereden geçeceğini sonuçtan seçersin.</span>`;
      }
    }
    const xs = picked(), t = xTotal(S.cls);
    // Geçilemeyen varsa yalnızca o(nlar) "geçemez" yazılır; diğerleri geçilebilir.
    const short = (c) => c.name.replace(/\s+(Şehitler\s+)?(Köprüsü|Tüneli)$/, "");
    const bad = xs.filter((c) => xFare(c, S.cls) == null);
    const badTxt = !bad.length ? "" : !bad.every((c) => barred(c, S.cls)) ? " · ücreti yok" : bad.length === xs.length ? " · geçemez" : bad.length === 1 ? ` · ${short(bad[0])} geçemez` : ` · ${bad.length}'i geçemez`;
    const sumTxt = (name) => (!xs.length ? "" : `${xs.length === 1 ? name(xs[0]) : xs.length + " geçiş"}${t != null ? ` · +${fmtNum.format(t)} ₺` : badTxt}`);
    const sum = $("#extras-sum");
    if (sum) {
      sum.textContent = !xs.length ? "Eklenmedi" : sumTxt(bad.length ? short : (c) => c.name);
      sum.classList.toggle("is-set", xs.length > 0 && t != null);
      sum.classList.toggle("is-bad", xs.length > 0 && t == null);
    }
    const chip = $("#x-chip");
    if (chip) {
      chip.innerHTML = !xs.length ? `${I.plus}Köprü / tünel` : esc(sumTxt(short));
      chip.classList.toggle("is-set", xs.length > 0 && t != null);
      chip.classList.toggle("is-bad", xs.length > 0 && t == null);
      chip.setAttribute("aria-expanded", String(S.xOpen));
    }
  }

  // ------------------------------------------------------------ araç sınıfı

  const clsGridHtml = (sel, attr) => Object.keys(CLASSES).map((k) => `<button type="button" role="radio" class="c${k}" ${attr || "data-cls"}="${k}" aria-checked="${k === sel}" tabindex="${k === sel ? 0 : -1}" aria-label="${k}. sınıf, ${CLASSES[k].l}" title="${k}. sınıf · ${CLASSES[k].l}"><svg class="cls-ic" viewBox="0 0 30 20" aria-hidden="true">${CLASSES[k].i}</svg><span class="cls-n">${k}</span></button>`).join("");
  const clsChipHtml = (k) => `<span class="n c${esc(k)}">${esc(k)}</span>${esc(CLASSES[k].l)}${I.chev}`;

  function renderClasses() {
    $("#trip-classes").innerHTML = clsGridHtml(S.cls);
    $("#veh-desc").innerHTML = `<b>${esc(CLASSES[S.cls].l)}</b> · ${esc(CLASSES[S.cls].d)}`;
    const chip = $("#veh-chip");
    chip.innerHTML = clsChipHtml(S.cls);
    chip.setAttribute("aria-label", `Araç: ${S.cls}. sınıf, ${CLASSES[S.cls].l}. Değiştir`);
    chip.setAttribute("aria-expanded", String(S.vehOpen));
    chip.classList.toggle("is-warn", blockedBy(S.cls).length > 0);
  }

  // Ok tuşlarıyla radyo grubunda gezinme (tek sekme durağı)
  function radioKeys(el, onPick, attr) {
    el.addEventListener("keydown", (e) => {
      if (!["ArrowRight", "ArrowLeft", "ArrowDown", "ArrowUp"].includes(e.key)) return;
      const btns = [...el.querySelectorAll(`[${attr}]`)];
      const i = btns.indexOf(document.activeElement);
      if (i < 0) return;
      e.preventDefault();
      const n = btns[(i + (e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : btns.length - 1)) % btns.length];
      onPick(n.getAttribute(attr), true);
      const again = el.querySelector(`[${attr}="${n.getAttribute(attr)}"]`);
      if (again) again.focus();
    });
  }

  // ------------------------------------------------------------ seçenekler (gişe listesi)

  function optionsFor(role, q) {
    const other = role === "giris" ? S.exit : S.entry;
    const current = role === "giris" ? S.entry : S.exit;
    const tokens = fold(q).split(" ").filter(Boolean);
    const qk = fold(q);
    const rank = (s) => (s.nameKey === qk ? -1 : s.nameKey.startsWith(qk) ? 0 : s.nameKey.split(" ").some((w) => w.startsWith(tokens[0])) ? 1 : s.nameKey.includes(qk) ? 2 : 3);
    const inReg = (s) => !S.reg || s.bolge === S.reg;
    const items = [{ regions: true }];
    const head = (o) => ({ head: roadShort(o), road: o });
    if (role === "durak") {
      // Ara durak: son noktadan (giriş ya da son durak) ulaşılan ve çıkışa devam edilebilen gişeler; fiyat yeni toplam.
      const pts = tripPoints(), prev = pts[pts.length - 2], b = S.exit;
      if (!prev || !b) return items.concat({ note: "Önce giriş ve çıkış gişesini seç" });
      const before = pts.length > 2 ? optRoutes(pts.slice(0, -1)) : null;
      const base = before ? (before.length ? planFare(before[0], S.cls) : null) : 0;
      const pool = S.stations.filter((s) => s.key !== prev.key && s.key !== b.key && inReg(s) && s.canEnter !== false && s.canExit !== false
        && (!tokens.length || tokens.every((t) => s.search.includes(t))));
      const rows = pool.map((s) => {
        const p1 = plan(prev, s), p2 = p1 ? plan(s, b) : null;
        if (!p1 || !p2) return null;
        const f1 = planFare(p1, S.cls), f2 = planFare(p2, S.cls);
        return { s, v: base == null || f1 == null || f2 == null ? null : addFare(base + f1 + f2, S.cls) };
      }).filter(Boolean);
      if (tokens.length) rows.sort((x, y) => rank(x.s) - rank(y.s));
      else rows.sort((x, y) => x.s.oi - y.s.oi || x.s.i - y.s.i);
      let last = -1;
      rows.slice(0, 400).forEach(({ s, v }) => {
        if (!tokens.length && s.oi !== last) { items.push(head(s.road)); last = s.oi; }
        items.push({ key: s.key, name: s.ad, sub: [s.yon, tokens.length ? roadShort(s.road) : s.il].filter(Boolean).join(" · "), price: v != null ? "Toplam " + tl(v) : "" });
      });
      if (!rows.length) items.push({ note: "Eşleşen gişe yok" });
      items.push({ foot: "Durakta otoyoldan çıkılır ve yeniden girilir; her parçanın ücreti ayrı hesaplanır." });
      return items;
    }
    if (!tokens.length && !other) {
      const all = recents().map((r, n) => ({ r, n, p: recentPlan(r) })).filter((x) => x.p);
      [["Rotalarım", all.filter((x) => x.r.pin).slice(0, 3)], ["Son rotalar · bu cihazda", all.filter((x) => !x.r.pin).slice(0, 3)]].forEach(([title, rec]) => {
        if (!rec.length) return;
        items.push({ head: title });
        rec.forEach(({ r, n, p }) => items.push({ recent: n, name: `${p.a.ad} → ${p.b.ad}${p.n ? ` · ${p.n} durak` : ""}`, sub: CLASSES[r.cls] ? CLASSES[r.cls].l : "", price: tl(p.v) }));
      });
    }
    if (other) {
      // Diğer uç seçiliyse: ona ulaşılabilen bütün gişeler (önce aynı otoyol, sonra bağlantılı otoyollar), ücretleriyle.
      // Durak varsa fiyat duraklı toplamdır; komşu durak gişesi uç olamaz (durak → aynı gişe).
      const near = S.stops.length ? (role === "cikis" ? S.stops[S.stops.length - 1] : S.stops[0]) : other;
      const pool = S.stations.filter((s) => s.key !== other.key && s.key !== near.key && inReg(s) && (!tokens.length || tokens.every((t) => s.search.includes(t))));
      const via = (s) => (role === "cikis" ? [other, ...S.stops, s] : [s, ...S.stops, other]);
      const rows = pool.map((s) => ({ s, p: optRoutes(via(s), S.cls)[0] })).filter((x) => x.p);
      if (tokens.length) rows.sort((x, y) => rank(x.s) - rank(y.s) || (x.s.oi !== other.oi) - (y.s.oi !== other.oi));
      else rows.sort((x, y) => (x.s.oi !== other.oi) - (y.s.oi !== other.oi) || x.s.oi - y.s.oi || x.s.i - y.s.i);
      let last = -1;
      rows.forEach(({ s, p }) => {
        if (!tokens.length && s.oi !== last) { items.push(head(s.road)); last = s.oi; }
        const f = addFare(planFare(p, S.cls), S.cls);
        const ts = [p.trips.length > 1 ? `${p.trips.length} tarife` : "", p.gx.length ? BZ_FROM[p.gx[0].id] : ""].filter(Boolean).join(" · ");
        const used = role === "cikis" ? lastGise(p) : firstGise(p);
        items.push({ key: s.key, name: s.ad, current: current && current.key === s.key,
          sub: [used.key === s.key ? s.yon : `bu yönde ${used.ad} kullanılır`, tokens.length ? roadShort(s.road) : s.il, p.km != null ? fmtKm.format(p.km) + " km" : "", ts].filter(Boolean).join(" · "),
          price: S.stops.length ? "Toplam " + tl(f) : tl(f) });
      });
      if (!rows.length) items.push({ note: tokens.length && pool.length ? `${other.ad} ile bu gişe arasında bağlantılı tarife yok` : "Eşleşen gişe yok" });
      return items;
    }
    let pool = S.stations.filter((s) => inReg(s) && (role === "giris" ? s.canEnter !== false : s.canExit !== false));
    if (tokens.length) pool = pool.filter((s) => tokens.every((t) => s.search.includes(t))).sort((a, b) => rank(a) - rank(b));
    let last = -1;
    pool.slice(0, 400).forEach((s) => {
      if (!tokens.length && s.oi !== last) { items.push(head(s.road)); last = s.oi; }
      items.push({ key: s.key, name: s.ad, il: s.il || "", current: current && current.key === s.key,
        sub: [s.yon, tokens.length ? roadShort(s.road) : ""].filter(Boolean).join(" · ") });
    });
    if (!pool.length) items.push({ note: "Eşleşen gişe yok" });
    if (role === "giris") items.push({ foot: "Çıkış listesinde her gişenin ücreti yazar." });
    return items;
  }

  function regionsHtml() {
    const regs = [];
    S.stations.forEach((s) => { if (s.bolge && !regs.includes(s.bolge)) regs.push(s.bolge); });
    const names = S.h.regionName || ((id) => id);
    return `<button type="button" class="chipbtn" data-reg="" aria-pressed="${!S.reg}">Tümü</button>` +
      regs.map((id) => `<button type="button" class="chipbtn" data-reg="${esc(id)}" aria-pressed="${S.reg === id}">${esc(names(id))}</button>`).join("");
  }

  // ------------------------------------------------------------ açılır liste (gişe arama)

  function combo(role) {
    const input = $(`#trip-${role}`);
    const list = $(`#trip-${role}-list`);
    const box = $(`#combo-${role}`);
    if (!input || !list || !box || !$(`#${role}-clear`)) return;   // önbellekteki eski sayfada alan yok
    let items = [], active = -1;
    const picks = () => items.filter((x) => x.key || x.recent !== undefined);

    function render() {
      let n = 0;
      list.innerHTML = items.map((x) => {
        if (x.regions) return `<li class="o-regions" role="presentation">${regionsHtml()}</li>`;
        if (x.head) return `<li class="o-head" role="presentation">${x.road ? shield(x.road, true) : ""}${esc(x.head)}</li>`;
        if (x.note) return `<li class="o-note" role="presentation">${esc(x.note)}</li>`;
        if (x.foot) return `<li class="o-foot" role="presentation">${I.info}${esc(x.foot)}</li>`;
        const idx = n++;
        if (x.recent !== undefined) {
          return `<li role="option" class="opt" id="${role}-opt-${idx}" data-recent="${x.recent}" aria-selected="${idx === active}">
            ${I.clock}<span class="o-t"><span class="o-name">${esc(x.name)}</span><span class="o-sub">${esc(x.sub)}</span></span><span class="o-price">${esc(x.price)}</span></li>`;
        }
        return `<li role="option" class="opt${x.current ? " is-current" : ""}" id="${role}-opt-${idx}" data-key="${esc(x.key)}" aria-selected="${idx === active}">
          <span class="o-dot" aria-hidden="true"></span><span class="o-t"><span class="o-name">${esc(x.name)}</span>${x.sub ? `<span class="o-sub">${esc(x.sub)}</span>` : ""}</span>
          ${x.price ? `<span class="o-price">${esc(x.price)}</span>` : x.il ? `<span class="o-il">${esc(x.il)}</span>` : ""}${x.current ? `<svg class="o-check" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12l4 4 10-10"/></svg>` : ""}</li>`;
      }).join("");
      list.hidden = false;
      input.setAttribute("aria-expanded", "true");
      if (active >= 0) input.setAttribute("aria-activedescendant", `${role}-opt-${active}`); else input.removeAttribute("aria-activedescendant");
      const el = active >= 0 && list.querySelector(`#${role}-opt-${active}`);
      if (el) el.scrollIntoView({ block: "nearest" });
    }
    const open = (all) => {
      items = optionsFor(role, all ? "" : input.value); active = -1; render();
      if (narrow()) {
        $("#panel").classList.add("is-search");
        box.classList.add("is-active");
        $("#search-title").textContent = role === "giris" ? "Giriş gişesi seç" : role === "durak" ? "Durak seç" : "Çıkış gişesi seç";
      }
    };
    const close = () => {
      list.hidden = true; input.setAttribute("aria-expanded", "false"); input.removeAttribute("aria-activedescendant");
      box.classList.remove("is-active");
      if (!document.querySelector("#trip .combo.is-active")) $("#panel").classList.remove("is-search");
    };
    const choose = (key) => { close(); input.blur(); pick(role, key); };
    const chooseRecent = (n) => { close(); input.blur(); applyRecent(recents()[n]); };

    // ×: bu noktayı temizler. Masaüstünde yeni seçim için liste açılır; telefonda tam ekran arama açılmaz.
    const clr = $(`#${role}-clear`);
    clr.addEventListener("mousedown", (e) => e.preventDefault());   // yazarken odak kaçmasın
    clr.addEventListener("click", (e) => {
      e.preventDefault(); e.stopPropagation();
      const typing = document.activeElement === input;
      if (role === "durak") { input.value = ""; close(); S.addStop = false; syncInputs(); return; }
      if (role === "giris") S.entry = null; else S.exit = null;
      S.alt = 0; S.more = ""; S.view = "main";
      input.value = "";
      update();
      if (typing) open(true);
      else if (!narrow()) input.focus();
      else { close(); clr.hidden = true; }
    });

    input.addEventListener("focus", () => { input.select(); open(true); });
    input.addEventListener("input", () => { clr.hidden = role !== "durak" && !input.value && !(role === "giris" ? S.entry : S.exit); open(false); });
    input.addEventListener("blur", () => setTimeout(() => {
      if (document.activeElement === input) return;
      close();
      if (role === "durak" && !input.value) S.addStop = false;   // boş durak alanı kapanır
      syncInputs();
    }, 150));
    input.addEventListener("keydown", (e) => {
      const n = picks().length;
      if (e.key === "ArrowDown") { e.preventDefault(); if (list.hidden) open(false); active = Math.min(n - 1, active + 1); render(); }
      else if (e.key === "ArrowUp") { e.preventDefault(); active = Math.max(0, active - 1); render(); }
      else if (e.key === "Enter") {
        e.preventDefault();
        const x = picks()[active >= 0 ? active : 0];
        if (x && x.key) choose(x.key); else if (x) chooseRecent(x.recent);
      } else if (e.key === "Escape") { close(); input.blur(); }
    });
    list.addEventListener("mousedown", (e) => e.preventDefault());
    list.addEventListener("click", (e) => {
      const r = e.target.closest("[data-reg]");
      if (r) { S.reg = r.dataset.reg; items = optionsFor(role, input.value); active = -1; render(); input.focus(); return; }
      const li = e.target.closest("[data-key]");
      if (li) { choose(li.dataset.key); return; }
      const rc = e.target.closest("[data-recent]");
      if (rc) chooseRecent(Number(rc.dataset.recent));
    });
  }

  function syncInputs() {
    const gi = $("#trip-giris"), ci = $("#trip-cikis");
    if (document.activeElement !== gi) gi.value = S.entry ? S.entry.ad : "";
    if (document.activeElement !== ci) ci.value = S.exit ? S.exit.ad : "";
    const tiny = (s) => roadShort(s.road).replace(/\s+Otoyolu$/, "") + (s.yon ? " · " + s.yon : "");
    $("#giris-road").textContent = S.entry ? tiny(S.entry) : "";
    $("#cikis-road").textContent = S.exit ? tiny(S.exit) : "";
    $("#giris-clear").hidden = !S.entry && !gi.value;
    $("#cikis-clear").hidden = !S.exit && !ci.value;
    const list = $("#stop-rows");
    if (list) {
      list.innerHTML = S.stops.map((s, n) => `<div class="stop-row"><span class="f-dot is-v ov" aria-hidden="true">${n + 1}</span>
        <span class="sr-n">${esc(s.ad)}</span><span class="f-road">${esc(tiny(s))}</span>
        <button type="button" class="f-clear" data-stop-remove="${n}" aria-label="${n + 1}. durağı (${esc(s.ad)}) çıkar">${I.x}</button></div>`).join("");
      const cd = $("#combo-durak"), ts = $("#trip-stops"), di = $("#trip-durak");
      if (cd) cd.hidden = !S.addStop;
      if (ts) ts.hidden = !(S.entry && S.exit) && !S.stops.length;
      const sa = $("#stop-add");
      if (sa) sa.hidden = S.addStop || !(S.entry && S.exit) || S.stops.length >= MAX_STOPS;
      if (di && !S.addStop && document.activeElement !== di) di.value = "";
    }
    const sc = $("#stop-chip");
    if (sc) sc.hidden = !(S.entry && S.exit) || S.stops.length >= MAX_STOPS;
  }

  // ------------------------------------------------------------ seçim

  const MAX_STOPS = 8;
  function pick(role, key) {
    const s = S.byKey.get(key);
    if (!s) return false;
    if (role === "durak") {
      if (!S.entry || !S.exit || S.stops.length >= MAX_STOPS) return false;
      const pts = tripPoints();
      if (s.key === pts[pts.length - 2].key || s.key === S.exit.key) return false;
      S.stops.push(s); S.addStop = false; S.alt = 0; S.more = ""; S.view = "main";
      update();
      return true;
    }
    // Yeni uç komşu durakla aynıysa (durak → aynı gişe) o durak kalkar.
    if (role === "giris") while (S.stops.length && S.stops[0].key === s.key) S.stops.shift();
    else while (S.stops.length && S.stops[S.stops.length - 1].key === s.key) S.stops.pop();
    const other = role === "giris" ? S.exit : S.entry;
    if (other && !S.stops.length && (other.key === s.key || !(role === "giris" ? plan(s, other) : plan(other, s)))) {
      if (role === "giris") S.exit = null; else S.entry = null;
    }
    // Yeni uç yeni yolculuktur: Boğaz geçişi seçimi otomatiğe döner (önceki rotanın seçimi taşınmaz).
    if ((role === "giris" ? S.entry : S.exit) !== s) S.bz = null;
    if (role === "giris") S.entry = s; else S.exit = s;
    S.alt = 0; S.more = ""; S.view = "main";
    update();
    // Giriş seçilince çıkış listesi açılır (ücretleriyle)
    if (role === "giris" && !S.exit && !narrow()) setTimeout(() => $("#trip-cikis").focus(), 0);
    return !!(S.entry && S.exit);
  }
  function swap() { [S.entry, S.exit] = [S.exit, S.entry]; S.stops.reverse(); S.alt = 0; update(); }
  // Yeni hesap: rota ve eklenen köprü/tüneller birlikte temizlenir (eski geçiş yeni rotaya taşınmasın).
  function reset() { S.entry = null; S.exit = null; S.stops = []; S.addStop = false; S.extra.clear(); S.bz = null; S.alt = 0; S.more = ""; S.view = "main"; S.vehOpen = false; S.xOpen = false; update(); }
  function setClass(cls, silent) {
    if (!CLASSES[cls]) return;
    S.cls = cls;
    // Bu sınıf için tek seçenek varsa seçim "doğrudan"a döner (gizli "en ucuz" seçimi kalmasın).
    if (S.alt && !(tripRoutes().length > S.alt)) S.alt = 0;
    renderClasses();
    renderExtras();
    if (!silent && S.onClass) S.onClass(cls);
    update(true);
  }

  // ------------------------------------------------------------ son rotalar (yalnızca bu cihazda)

  // Kayıt biçimi: { ga, gi, gn, ca, ci, cn, cls, alt, x, pin, d, bz }. d: ara duraklar [{ a, i, n }] (otoyol, sıra, ad);
  // bz: kullanıcının seçtiği Boğaz geçişi (yoksa otomatik). gn/cn gişe adının katlanmış hâlidir: tablo
  // değişip sıra kayarsa gişe adla yeniden bulunur, bulunamazsa kayıt yok sayılır (yanlış gişe gösterilmez).
  const MAX_RECENT = 8, MAX_PINNED = 5;   // ana ekran sabitlenmişlerin hepsini gösterir
  const validRecent = (r) => r && typeof r === "object" && !Array.isArray(r)
    && typeof r.ga === "string" && typeof r.ca === "string" && Number.isInteger(r.gi) && Number.isInteger(r.ci)
    && typeof r.cls === "string" && !!CLASSES[r.cls]
    && (r.x === undefined || (Array.isArray(r.x) && r.x.every((id) => typeof id === "string")))
    && (r.alt === undefined || Number.isInteger(r.alt)) && (r.bz === undefined || typeof r.bz === "string")
    && (r.d === undefined || (Array.isArray(r.d) && r.d.every((x) => x && typeof x.a === "string" && Number.isInteger(x.i))));
  // Sabitlenmiş (Rotalarıma kaydet) kayıtlar önce gelir.
  function recents() {
    let v;
    try { v = JSON.parse(store("radar.rotalar") || "[]"); } catch (e) { return []; }
    if (!Array.isArray(v)) return [];
    const ok = v.filter(validRecent);
    return ok.filter((r) => r.pin).concat(ok.filter((r) => !r.pin));
  }
  // Eski kayıtlar (gn/cn yok): tablo henüz değişmediğinden sıradaki gişenin adı yazılır; sonraki kaymalarda ad korur.
  function migrateRecents() {
    let v;
    try { v = JSON.parse(store("radar.rotalar") || "[]"); } catch (e) { return; }
    if (!Array.isArray(v)) return;
    let changed = false;
    v.forEach((r) => {
      if (!validRecent(r)) return;
      [["ga", "gi", "gn"], ["ca", "ci", "cn"]].forEach(([rid, i, n]) => {
        if (r[n]) return;
        const s = stationOf(r[rid], r[i]);
        if (s) { r[n] = s.nameKey; changed = true; }
      });
    });
    if (changed) store("radar.rotalar", JSON.stringify(v));
  }
  const stopsKey = (d) => (d || []).map((x) => x.a + ":" + x.i).join(",");
  const sameRoute = (x, r) => x.ga === r.ga && x.gi === r.gi && x.ca === r.ca && x.ci === r.ci && stopsKey(x.d) === stopsKey(r.d);
  const curStops = () => S.stops.map((s) => ({ a: s.road.id, i: s.i, n: s.nameKey }));
  function remember(pin) {
    if (!S.entry || !S.exit || !tripRoutes().length) return;
    const r = { ga: S.entry.road.id, gi: S.entry.i, gn: S.entry.nameKey, ca: S.exit.road.id, ci: S.exit.i, cn: S.exit.nameKey,
      cls: S.cls, alt: S.alt, x: [...S.extra], pin: pin === undefined ? false : !!pin };
    if (S.stops.length) r.d = curStops();
    if (S.bz) r.bz = S.bz;
    const old = recents();
    const prev = old.find((x) => sameRoute(x, r));
    if (pin === undefined && prev && prev.pin) r.pin = true;   // otomatik kayıt sabitlemeyi kaldırmaz
    const rest = old.filter((x) => !sameRoute(x, r));
    const all = [r].concat(rest);
    const list = all.filter((x) => x.pin).slice(0, MAX_PINNED).concat(all.filter((x) => !x.pin).slice(0, MAX_RECENT));
    store("radar.rotalar", JSON.stringify(list));
  }
  const isPinned = () => !!(S.entry && S.exit && recents().some((x) => x.pin && sameRoute(x, { ga: S.entry.road.id, gi: S.entry.i, ca: S.exit.road.id, ci: S.exit.i, d: curStops() })));
  // Gişe: otoyol + sıra; ad verilmişse doğrulanır, uyuşmazsa aynı otoyolda adla aranır.
  function stationOf(rid, i, name) {
    const oi = S.roads.findIndex((o) => o.id === rid);
    if (oi < 0) return null;
    const n = Number(i);
    const s = Number.isInteger(n) ? S.byKey.get(`${oi}:${n}`) || null : null;
    if (!name) return s;
    const k = fold(String(name).replace(/-/g, " "));
    if (s && s.nameKey === k) return s;
    return S.stations.find((x) => x.oi === oi && x.nameKey === k) || null;
  }
  const recentStops = (r) => (r.d || []).map((x) => stationOf(x.a, x.i, x.n));
  function recentPlan(r) {
    const a = stationOf(r.ga, r.gi, r.gn), b = stationOf(r.ca, r.ci, r.cn), ds = recentStops(r);
    if (!a || !b || a.key === b.key || !ds.every(Boolean)) return null;
    const all = optRoutes([a, ...ds, b], r.cls, r.bz || null);
    const p = all[Math.min(r.alt || 0, all.length - 1)];
    if (!p) return null;
    let v = planFare(p, r.cls);
    (r.x || []).forEach((id) => { const c = S.extras.find((e) => e.id === id); const f = c ? xFare(c, r.cls) : null; v = v == null || f == null ? null : v + f; });
    return { a, b, p, n: ds.length, v: v == null ? null : Math.round(v * 100) / 100 };
  }
  // Kayıtlı/son rota ve hazır örnekler sınıfı yalnızca bu hesap için değiştirir; kullanıcının kayıtlı araç
  // sınıfı yalnızca sınıf seçiciyle değişir.
  function applyRecent(r) {
    if (!r) return;
    const a = stationOf(r.ga, r.gi, r.gn), b = stationOf(r.ca, r.ci, r.cn), ds = recentStops(r);
    if (!a || !b || a.key === b.key || !ds.every(Boolean)) return;
    S.entry = a; S.exit = b; S.stops = ds; S.addStop = false; S.alt = r.alt || 0; S.more = ""; S.view = "main";
    S.bz = r.bz && BOSPHORUS.has(r.bz) ? r.bz : null;
    S.extra = new Set((r.x || []).filter((id) => S.extras.some((c) => c.id === id)));
    if (CLASSES[r.cls] && r.cls !== S.cls) { S.cls = r.cls; if (S.onClass) S.onClass(r.cls, true); }
    renderClasses(); renderExtras(); update();
  }

  // Hızlı başla: doğrulanmış örnek rotalar (ücretleri canlı tablodan hesaplanır)
  const PRESETS = [
    { ga: "anadolu-camlica-akinci", gn: "Adapazarı", ca: "anadolu-camlica-akinci", cn: "Akyazı", cls: "1", alt: 0 },
    { ga: "kmo-kurtkoy-akyazi", gn: "İzmit Kuzey", ca: "yss-kuzey-cevre", cn: "Paşaköy", cls: "1", alt: 1, sub: "en ucuz", tone: "ok" },
    { ga: "anadolu-camlica-akinci", gn: "Kurtköy", ca: "anadolu-camlica-akinci", cn: "Gerede", cls: "5", alt: 0, sub: "5. sınıf", tone: "c5" },
  ];
  function presetRows() {
    return PRESETS.map((x) => {
      const a = S.stations.find((s) => s.road.id === x.ga && s.nameKey === fold(x.gn));
      const b = S.stations.find((s) => s.road.id === x.ca && s.nameKey === fold(x.cn));
      if (!a || !b) return null;
      const all = optRoutes([a, b], x.cls, null);
      const p = all[Math.min(x.alt, all.length - 1)];
      if (!p) return null;
      const alt = Math.min(x.alt, all.length - 1);
      if (x.alt > 0 && alt !== x.alt) return null;   // "en ucuz" örneği artık iki seçenekli değilse gösterilmez
      return { r: { ga: a.road.id, gi: a.i, gn: a.nameKey, ca: b.road.id, ci: b.i, cn: b.nameKey, cls: x.cls, alt, x: [] }, a, b, v: planFare(p, x.cls), sub: x.sub || "", tone: x.tone || "" };
    }).filter(Boolean);
  }
  function renderQuick() {
    const q = $("#quick");
    if (S.entry || S.exit || S.extra.size || !S.table) { q.innerHTML = ""; return; }
    const all = recents().map((r) => ({ r, p: recentPlan(r) })).filter((x) => x.p);
    const pinned = all.filter((x) => x.r.pin).slice(0, 5), rec = all.filter((x) => !x.r.pin).slice(0, 3);
    if (pinned.length || rec.length) {
      const row = ({ r, p }) => `<button type="button" class="q-row" data-recent-q="${all.findIndex((x) => x.r === r)}">
        ${r.pin ? I.save.replace("<svg ", '<svg class="q-ic" ') : I.clock}<span class="q-n">${esc(p.a.ad)} → ${esc(p.b.ad)}${p.n ? ` · ${p.n} durak` : ""}</span><span class="q-s c${esc(r.cls)}">${esc(CLASSES[r.cls] ? CLASSES[r.cls].l : "")}</span><span class="q-p">${esc(tl(p.v))}</span></button>`;
      q.innerHTML = (pinned.length ? `<h3>Rotalarım</h3>` + pinned.map(row).join("") : "")
        + (rec.length ? `<h3>Son rotalar</h3>` + rec.map(row).join("") : "");
      q.dataset.mode = "recent";
      return;
    }
    const rows = presetRows();
    q.dataset.mode = "preset";
    q._rows = rows;
    q.innerHTML = rows.length ? `<h3>Hızlı başla</h3>` + rows.map((x, n) => `<button type="button" class="q-row" data-preset="${n}">
      ${shield(x.a.road, true)}<span class="q-n">${esc(x.a.ad)} → ${esc(x.b.ad)}</span>${x.sub ? `<span class="q-s ${esc(x.tone)}">${esc(x.sub)}</span>` : ""}<span class="q-p">${esc(tl(x.v))}</span></button>`).join("") : "";
  }

  // ------------------------------------------------------------ sonuç

  // Güzergâh dökümü: tarife kalemleri, bağlantılardaki serbest geçişler (mor), ücrete dahil köprüler (kalemin
  // ücretinden ayrı satırda; toplam değişmez), aktarmalar ve ara duraklar.
  function stripHtml(a, b, p) {
    const k = Number(S.cls) - 1;
    const rows = [`<li class="st-end"><span class="st-pin a">A</span><span>${esc(a.ad)}</span><span></span></li>`];
    let started = false;
    p.legs.forEach((l) => {
      if (l.stop) {
        rows.push(`<li class="st-end st-stop"><span class="st-pin v">${l.n}</span><span>${esc(l.s.ad)}</span><span class="st-tag">Çık · yeniden gir<button type="button" class="st-rm" data-stop-remove="${l.n - 1}" aria-label="${l.n}. durağı (${esc(l.s.ad)}) çıkar">${I.x}</button></span></li>`);
        started = false;
        return;
      }
      if (l.gx) {
        const v = l.f ? l.f[k] : null, tun = l.c.tur === "tunel";
        rows.push(`<li class="st-br st-gx"><span class="br-ic" aria-hidden="true">${tun ? I.tunnel : I.bridge}</span><span class="st-road"><span><span class="nm">${esc(l.ad)}</span></span><span class="st-sub">Boğaz geçişi · ayrı ücret${tun ? " · gündüz tarifesi" : ""}</span></span><span class="st-p${typeof v === "number" ? "" : " na"}">${typeof v === "number" ? esc(tl(v)) : "Geçemez"}</span></li>`);
        started = true;
        return;
      }
      if (l.link) {
        if (started && !l.gecis) rows.push(`<li class="st-x" title="${esc(l.from.ad)} → ${esc(l.to.ad)}${l.km != null ? " · " + esc(fmtKm.format(l.km)) + " km" : ""}"><span class="ring" aria-hidden="true"></span><span>Aktarma · ${esc(l.to.ad)}</span><span></span></li>`);
        return;
      }
      if (l.sgs) {
        const v = l.f ? l.f[k] : null;
        rows.push(`<li class="st-sgs"><span class="dia" aria-hidden="true"></span><span class="st-road"><span><span class="nm">${esc(l.ad)}</span></span><span class="st-sub">Serbest geçiş · HGS'den otomatik</span></span><span class="st-p">${esc(tl(v))}</span></li>`);
        started = true;
        return;
      }
      const v = l.f ? l.f[k] : null;
      // Köprü ücreti kalemin ücretinden ayrılır; köprünün ücreti bilinmiyor ya da kalemden büyükse ayrılmaz.
      const br = bridgesOf(l).map((c) => ({ c, v: xFare(c, S.cls) }));
      const split = typeof v === "number" && br.length && br.every((x) => typeof x.v === "number") && br.reduce((t, x) => t + x.v, 0) <= v;
      const road = split ? Math.round((v - br.reduce((t, x) => t + x.v, 0)) * 100) / 100 : v;
      const brRows = split ? br.map((x) => `<li class="st-br"><span class="br-ic" aria-hidden="true">${I.bridge}</span><span class="st-road"><span><span class="nm">${esc(x.c.name)}</span></span><span class="st-sub">Otoyol ücretine dahil</span></span><span class="st-p">${esc(tl(x.v))}</span></li>`) : [];
      const roadRow = `<li class="st-leg" title="${esc(l.a.ad)} → ${esc(l.b.ad)}${l.km != null ? " · " + esc(fmtKm.format(l.km)) + " km" : ""}"><span class="st-bar" aria-hidden="true"></span><span class="st-road"><span>${shield(l.a.road, true)}<span class="nm">${esc(roadShort(l.a.road))}</span></span>${split ? `<span class="st-sub">Köprü hariç</span>` : ""}</span>
        <span class="st-p${typeof road === "number" ? "" : " na"}">${typeof road === "number" ? esc(tl(road)) : "Tarifede yok"}</span></li>`;
      // Köprü, girişe çıkıştan yakınsa önce gelir (ör. Osmangazi'den güneye), değilse sonra.
      const first = split && br.some((x) => Array.isArray(x.c.konum) && hasPos(l.a) && hasPos(l.b)
        && distM(l.a, { lat: Number(x.c.konum[0]), lon: Number(x.c.konum[1]) }) < distM(l.b, { lat: Number(x.c.konum[0]), lon: Number(x.c.konum[1]) }));
      rows.push(...(first ? brRows.concat(roadRow) : [roadRow].concat(brRows)));
      started = true;
    });
    rows.push(`<li class="st-end"><span class="st-pin b">B</span><span>${esc(b.ad)}</span><span></span></li>`);
    return `<ol class="strip" aria-label="Güzergâh dökümü">${rows.join("")}</ol>`;
  }

  function addedHtml(p) {
    const xs = picked();
    if (!xs.length) return "";
    const twice = crossesIncluded(p).filter((c) => BOSPHORUS.has(c.id));
    return `<div class="added"><h3>Eklenen geçişler</h3>${xs.map((c) => {
      const v = xFare(c, S.cls);
      const warn = v == null ? "" : offRoute(c, p) ? "Seçilen rotanın üzerinde değil; gerekmiyorsa çıkar"
        : twice.length && BOSPHORUS.has(c.id) ? `Rota Boğaz'ı zaten ${twice[0].name}'nden geçiyor; iki geçiş sayılıyor` : "";
      return `<div class="ad-row${v == null ? " is-bad" : warn ? " is-warn" : ""}">
        <span class="ad-ic">${xIcon(c, v == null)}</span>
        <span class="ad-t"><b>${esc(c.name)}</b><span>${esc(v == null ? allowedText(c).replace(" araçlar giremez", " geçemez") : warn || xNote(c))}</span></span>
        ${v != null ? `<span class="ad-p">${esc(tl(v))}</span>` : `<span class="no-tag">${barred(c, S.cls) ? "Geçemez" : "Tarifede yok"}</span>`}
        <button type="button" class="ad-x" data-xremove="${esc(c.id)}" aria-label="${esc(c.name)} rotadan çıkar">${I.x}</button></div>`;
    }).join("")}</div>`;
  }

  function blockAlertHtml() {
    const bad = blockedBy(S.cls);
    if (!bad.length) return "";
    const c = bad[0];
    if (c.id === S.gxId) {
      // Rotanın Boğaz geçişi bu sınıfa kapalı: geçebildiği başka bir geçiş önerilir.
      const alt = tripBz(tripPoints()).opts.find((o) => o.id !== c.id && planFare(o.rs[0], S.cls) != null);
      return `<div class="block-alert" role="alert">
      <div class="ba-top"><span class="ba-ic">${I.tunnelNo}</span><div><b>${esc(passName(c))} geçemezsin</b>
        <p>${esc(allowedText(c))}. Toplam bu yüzden hesaplanmadı.</p></div></div>
      <div class="ba-acts">${alt ? `<button type="button" class="btn primary" data-bz-go="${esc(alt.id)}">${esc(BZ_FROM[alt.id])} geç</button>` : ""}
        <button type="button" class="btn" data-open-veh="1">Aracı değiştir</button></div></div>`;
    }
    return `<div class="block-alert" role="alert">
      <div class="ba-top"><span class="ba-ic">${I.tunnelNo}</span><div><b>${barred(c, S.cls) ? `${esc(passName(c))} geçemezsin` : `${esc(c.name)} ücreti bilinmiyor`}</b>
        <p>${esc(allowedText(c))}. Toplam bu yüzden hesaplanmadı.</p></div></div>
      <div class="ba-acts"><button type="button" class="btn primary" data-xremove="${esc(c.id)}">Rotadan çıkar</button>
        <button type="button" class="btn" data-open-veh="1">Aracı değiştir</button></div></div>`;
  }

  function actsHtml() {
    return `<div class="acts">
      <button type="button" data-act="swap">${I.swap}Ters yön</button>
      <button type="button" data-act="aylik">${I.cal}Aylık</button>
      <button type="button" data-act="copy">${I.link}<span>Bağlantı</span></button>
      <button type="button" data-act="card">${I.card}<span>Kart</span></button></div>`;
  }

  function moreHtml(p, roads) {
    if (S.more === "cls") {
      return `<ul class="more" aria-label="Tüm sınıflar">${Object.keys(CLASSES).map((k) => {
        const t = p ? (typeof p.total[k - 1] === "number" ? addFare(p.total[k - 1], k) : null) : xTotal(k);
        const no = picked().some((c) => xFare(c, k) == null && barred(c, k)) || (p && p.gx.some((l) => !l.f || l.f[k - 1] == null));
        return `<li class="${k === S.cls ? "is-on" : ""}"><span class="ov">${k}</span><span class="grow">${esc(CLASSES[k].l)}</span><b>${t != null ? esc(tl(t)) : no ? "Geçemez" : "—"}</b></li>`;
      }).join("")}</ul>`;
    }
    if (S.more === "docs") {
      const links = roads.filter((r) => r.belge && /^https?:\/\//i.test(r.belge)).map((r) => `<li><a href="${esc(r.belge)}" target="_blank" rel="noopener noreferrer">${esc(r.yol ? r.yol + " · " : "")}${esc(roadShort(r))} ↗</a></li>`)
        .concat(picked().concat(p ? p.gx.map((l) => l.c) : []).filter((c) => c.current && c.current.source_url && /^https?:\/\//i.test(c.current.source_url)).map((c) => `<li><a href="${esc(c.current.source_url)}" target="_blank" rel="noopener noreferrer">${esc(c.name)} ↗</a></li>`));
      return `<ul class="more" aria-label="Tarife belgeleri">${links.join("") || `<li>Belge bağlantısı yok</li>`}</ul>`;
    }
    return "";
  }

  // Aynı adı taşıyan kesimler (Çukurova Otoyolu) bir kez yazılır.
  const roadNames = (roads) => [...new Set(roads.map(roadShort))].join(", ");
  // KGM yeni tarifeyi yürürlüğe girmeden yayımlarsa tablo yeni ücreti hemen gösterir; ne zaman başladığı da yazılsın.
  // mixed: toplamda bugünkü ücretiyle eklenen köprü/tünel de var, tutarın tamamı yeni tarifeden değil.
  function soonText(roads, mixed, when = S.h.dateTime) {
    const soon = roads.filter((r) => r.gecerlilik && new Date(r.gecerlilik) > new Date());
    if (!soon.length) return "";
    const last = soon.map((r) => r.gecerlilik).sort((x, y) => new Date(y) - new Date(x))[0];
    const what = soon.length === roads.length && !mixed ? "Bu tutar" : `${roadNames(soon)} ücreti`;
    return `${what} yeni tarifeye göredir, ${when(last)} itibarıyla geçerli olacak. O zamana kadar eski ücret ödenir.`;
  }
  const routeRoads = (ps) => [...new Set(ps.filter(Boolean).flatMap((p) => p.trips.map((l) => l.a.road).concat(p.sgs.map((l) => l.road))))];

  // Ücretsiz geçiş (bayram kararı) sürerken yolun hangi kısmının ne zamana kadar ücretsiz olduğu yazılır; tutar normal
  // tarifede kalır. Kararda adı geçmeyen yol ve köprü ücretlidir, adı yazılmaz. Süre dolunca not kendiliğinden kalkar.
  function freeText(ps, xs, rules = S.rules, when = S.h.dateTime) {
    const now = new Date();
    const live = rules.filter((r) => r.valid_to && new Date(r.valid_from) <= now && now < new Date(r.valid_to));
    const end = (key, id) => live.filter((r) => (r[key] || []).includes(id)).map((r) => r.valid_to)
      .sort((x, y) => new Date(y) - new Date(x))[0] || null;
    const routes = ps.filter(Boolean);
    const paid = routeRoads(routes).map((r) => ({ ad: roadShort(r), end: end("otoyollar", r.id) }))
      .concat([...new Set(routes.flatMap((p) => p.gx.map((l) => l.c)).concat(xs))].map((c) => ({ ad: c.name, end: end("crossings", c.id) })));
    // Ücreti otoyolun içinde olan köprü (ör. Osmangazi) tek başına da ücretsiz yapılabilir.
    const inner = [...new Set(routes.flatMap(crossesIncluded))].map((c) => ({ ad: c.name, end: end("crossings", c.id) }));
    const free = paid.concat(inner).filter((x) => x.end);
    if (!free.length) return "";
    const ends = [...new Set(free.map((x) => x.end))];
    const all = paid.every((x) => x.end);
    const what = all && routes.length && ends.length === 1 ? [`Bu yolculuğun tamamı · bitiş ${when(ends[0])}`]
      : ends.map((e) => `${[...new Set(free.filter((x) => x.end === e).map((x) => x.ad))].join(", ")} · bitiş ${when(e)}`);
    return `${what.join("; ")}. Tutar normal tarifeye göredir; ${all ? "" : "ücretsiz kısım "}bu süre içinde ödenmez.`;
  }
  const freeHtml = (text) => (text ? `<div class="result-empty is-free"><strong>Şu an ücretsiz</strong>${esc(text)}</div>` : "");

  function resultHtml(a, b) {
    const all = tripRoutes();
    const idx = Math.min(S.alt, Math.max(0, all.length - 1));
    const p = all.length ? all[idx] : null;
    if (!p && S.stops.length) {
      const pts = tripPoints();
      const bad = pts.findIndex((x, k) => k > 0 && (x.key === pts[k - 1].key || !optRoutes([pts[k - 1], x]).length));
      return `<div class="result-empty"><strong>${esc(pts[bad - 1].ad)} → ${esc(pts[bad].ad)}</strong>Bu durak ile sonraki nokta arasında bağlantılı bir tarife bulunamadı. Durağı çıkar ya da başka bir gişe seç.</div>`;
    }
    if (!p) {
      const linked = (S.links.get(a.key) || []).some((e) => e.to === b.key);
      return `<div class="result-empty"><strong>${esc(a.ad)} → ${esc(b.ad)}</strong>${a.oi === b.oi
        ? "KGM tarifesinde bu yönde bu iki gişe arasında ücret yazılmamış."
        : linked ? "Bu iki gişe bağlantı yoluyla birbirine bağlı; aralarında ücretli otoyol kesimi yok."
        : "Bu iki gişe arasında bağlantılı bir tarife bulunamadı."}</div>`;
    }
    const v = addFare(planFare(p, S.cls), S.cls);
    const blocked = blockedBy(S.cls).length > 0;
    const xs = picked();
    const roads = routeRoads([p]);
    // Doğrudan / En ucuz
    const label = (r, i) => {
      const t = r.trips.length - (r.segs ? r.segs.length : 1);
      return `${i === 0 ? "Doğrudan" : "En ucuz"}${t > 0 ? ` · ${t} aktarma` : ""}`;
    };
    // Boğaz geçişi: Avrupa ↔ Asya yolculuğunda geçişi kullanıcı seçer; seçmediyse önerilen (en az aktarmalı) seçilidir.
    const tb = tripBz(tripPoints());
    const bzPick = tb.opts.length > 1 ? `<div class="bz-pick"><div class="bz-h">${I.bridge}<span>Boğaz'ı nereden geçiyorsun?</span>${S.bz ? "" : "<small>önerilen seçili</small>"}</div>
      <div class="route-choice bz" role="radiogroup" aria-label="Boğaz geçişi">${tb.opts.map((o) => {
        const t = addFare(planFare(o.rs[0], S.cls), S.cls), on = o.id === tb.bz;
        const no = o.id !== YSS && xFare(o.c, S.cls) == null;
        return `<button type="button" role="radio" data-bz="${esc(o.id)}" aria-checked="${on}" tabindex="${on ? 0 : -1}" title="${esc(o.c.name)}"${no && !on ? " disabled" : ""}><span class="rc-k">${esc(BZ_SHORT[o.id])}</span><span class="rc-v${no ? " na" : ""}">${no ? "Geçemez" : esc(tl(t))}</span></button>`;
      }).join("")}</div></div>` : "";
    const chooser = all.length > 1 ? `<div class="route-choice" role="radiogroup" aria-label="Rota seçeneği">${all.map((r, i) => {
      const t = addFare(planFare(r, S.cls), S.cls);
      return `<button type="button" role="radio" data-route="${i}" aria-checked="${i === idx}"><span class="rc-k">${esc(label(r, i))}</span><span class="rc-v">${esc(tl(t))}</span></button>`;
    }).join("")}</div>` : "";
    // Plaka
    let side, note = "";
    if (all.length > 1) side = `<span class="o">tek yön · ${esc(CLASSES[S.cls].l.toLocaleLowerCase("tr"))}${xs.length ? " + köprü/tünel" : ""}</span>`;
    else side = `${p.km != null ? `<span class="km">${esc(fmtKm.format(p.km))} km</span>` : ""}<span class="o">${S.stops.length ? S.stops.length + " durak · " : ""}${p.trips.length > 1 ? p.trips.length + " tarife" : p.trips.length ? "tek tarife" : "yalnız Boğaz geçişi"}${p.trips.length && p.gx.length ? " + " + esc(BZ_SHORT[p.gx[0].id]) : ""}${xs.length ? " + köprü/tünel" : ""}</span>`;
    if (all.length > 1 && !blocked) {
      const d = all[0], c = all[1];
      const diff = (planFare(d, S.cls) != null && planFare(c, S.cls) != null) ? Math.round((planFare(d, S.cls) - planFare(c, S.cls)) * 100) / 100 : null;
      const dx = c.trips.length - d.trips.length, ds = c.sgs.length - d.sgs.length;
      if (diff != null && diff > 0) {
        note = idx === 1
          ? `<div class="plate-note">${I.check}<span><b>${esc(tl(diff))}</b> daha ucuz${dx > 0 ? ` · +${dx} aktarma` : ""}${ds > 0 ? ` · +${ds} serbest geçiş` : ""}</span></div>`
          : `<div class="plate-note">${I.info}<span>En ucuz seçenek <b>${esc(tl(diff))}</b> daha ucuz</span></div>`;
      }
    }
    const plate = blocked
      ? `<div class="plate-off"><span class="plate-amount">— ₺</span><span class="plate-side">${esc(CLASSES[S.cls].l)} · tek yön<br>${esc(blockedBy(S.cls)[0].name)} ${blockedBy(S.cls)[0].id === S.gxId ? "değişince" : "çıkınca"} hesaplanır</span></div>`
      : `<div class="plate" aria-label="Toplam ücret"><div class="plate-in"><div class="plate-top"><span class="plate-amount">${v != null ? esc(fmtNum.format(v)) + " ₺" : "—"}</span><span class="plate-side">${side}</span></div>${note}</div></div>`;
    const noFare = !blocked && v == null ? `<div class="result-empty">Tarifede ${esc(S.cls)}. sınıf için ücret yazılmamış.</div>` : "";
    const soon = soonText(roads, xs.length + p.gx.length > 0);
    const soonNote = soon ? `<div class="result-empty">${esc(soon)}</div>` : "";
    const freeNote = blocked || v == null ? "" : freeHtml(freeText([p], xs));
    const far = S.stops.length ? null : detour(p, a, b);
    const detourNote = far ? `<div class="result-empty">Bu otoyol güzergâhı yaklaşık ${esc(fmtKm.format(Math.round(far.path)))} km; gişeler arası kuş uçuşu ${esc(fmtKm.format(Math.round(far.line)))} km. Otoyol dışı yollar çok daha kısa olabilir.</div>` : "";
    // Seçilen gişe yalnızca bağlantının ucuysa (otoyola o gişeden girilmiyor / o gişeden çıkılmıyor) yazılır.
    const ends = [], pts = tripPoints();
    (p.segs || [p]).forEach((q, k) => {
      const from = firstGise(q), to = lastGise(q);
      if (from.key !== pts[k].key) ends.push(`${pts[k].ad} gişesinden bu yöne girilmez: ${from.ad} gişesinden girilir.`);
      if (to.key !== pts[k + 1].key) ends.push(`${pts[k + 1].ad} gişesinden bu yönde çıkılmaz: ${to.ad} gişesinden çıkılır.`);
      // Boğaz bağlantısı (gecis) bir geçiştir, girilmeyen gişe notu yazılmaz.
      const first = q.legs[0], last = q.legs.filter((l) => !l.sgs && !l.gx).slice(-1)[0];
      if (first && first.link && !first.gecis) ends.push(`${first.from.ad} gişesinden otoyola girilmez: bağlantı yolundan ${first.to.ad} gişesine geçilir.`);
      if (last && last.link && !last.gecis) ends.push(`${last.to.ad} gişesinden çıkılmaz: ${last.from.ad} gişesinden çıkılıp bağlantı yolundan gelinir.`);
    });
    const endNote = ends.length ? `<div class="result-empty">${ends.map(esc).join("<br>")}</div>` : "";
    const noPos = tripPoints().some((s) => !hasPos(s)) ? `<div class="result-empty">Gişelerden birinin konumu kayıtlı değil; güzergâh haritada çizilemedi.</div>` : "";
    return `${blockAlertHtml()}${bzPick}${chooser}${plate}${noFare}${freeNote}${soonNote}${detourNote}${endNote}${stripHtml(firstGise(p), lastGise(p), p)}${addedHtml(p)}${noPos}${actsHtml()}
      <div class="res-links"><button type="button" class="linkbtn" data-more="cls" aria-expanded="${S.more === "cls"}">Diğer sınıflar</button>
        <button type="button" class="linkbtn" data-more="docs" aria-expanded="${S.more === "docs"}">Tarife belgeleri ↗</button></div>
      ${moreHtml(p, roads)}`;
  }

  function extrasOnlyHtml() {
    const v = xTotal(S.cls);
    const blocked = blockedBy(S.cls).length > 0;
    return `${blockAlertHtml()}${blocked ? "" : `<div class="plate"><div class="plate-in"><div class="plate-top"><span class="plate-amount">${esc(tl(v))}</span>
      <span class="plate-side"><span class="o">tek yön · ${esc(CLASSES[S.cls].l.toLocaleLowerCase("tr"))}</span></span></div></div></div>`}
      ${blocked ? "" : freeHtml(freeText([], picked()))}${addedHtml(null)}<div class="result-empty">Otoyol ücretini de eklemek için giriş ve çıkış gişesini seç.</div>`;
  }

  function emptyHtml() {
    if (!S.table) return `<div class="result-empty"><strong>Ücret tablosu hazırlanıyor</strong>KGM tarifeleri okunduğunda hesap açılır.</div>`;
    const one = S.entry || S.exit;
    if (one) return `<div class="result-empty"><strong>${esc(one.ad)}</strong>${S.entry ? "Çıkış" : "Giriş"} gişesini seç ya da haritada bir gişeye dokun.</div>`;
    return "";
  }

  // ------------------------------------------------------------ gidiş-dönüş ve aylık maliyet

  function aylikHtml() {
    const a = S.entry, b = S.exit;
    const xs = picked();
    const cards = [];
    let goT = 0, backT = 0, ok = true, soon = "", ways = [];
    const add = (go, back) => { if (go == null || back == null) ok = false; else { goT += go; backT += back; } };
    if (a && b) {
      // Dönüş ayrıca hesaplanır (yöne bağlı tarifeler); seçenek varsa gidişteki seçimle aynı tür (doğrudan / en ucuz).
      // Dönüşte de Boğaz aynı geçişten geçilir.
      const pts = tripPoints(), there = optRoutes(pts), back = optRoutes(pts.slice().reverse(), S.cls, tripBz(pts).bz);
      const go = there.length ? there[Math.min(S.alt, there.length - 1)] : null;
      const pb = back.length ? back[Math.min(S.alt, back.length - 1)] : null;
      const vg = planFare(go, S.cls), vb = planFare(pb, S.cls);
      add(vg, vb);
      ways = [go, pb];
      soon = soonText(routeRoads(ways), xs.length > 0 || ways.some((p) => p && p.gx.length));
      const via = S.stops.length ? ` · ${S.stops.length} durak` : "";
      cards.push(`<section class="ay-card"><div class="ay-t">${shield(a.road, true)}<span>${esc(a.ad)} ↔ ${esc(b.ad)}${esc(via)}</span></div>
        <div class="ay-row"><span class="k">Gidiş</span><span class="d">${esc(a.ad)} → ${esc(b.ad)}</span><span class="v">${esc(tl(vg))}</span></div>
        <div class="ay-row"><span class="k">Dönüş</span><span class="d">${esc(b.ad)} → ${esc(a.ad)}</span><span class="v">${esc(tl(vb))}</span></div></section>`);
    }
    xs.forEach((c) => {
      const v = xFare(c, S.cls);
      add(v, v);
      cards.push(`<section class="ay-card"><div class="ay-t"><span class="ad-ic">${xIcon(c)}</span><span>${esc(c.name)}</span></div>
        <div class="ay-row"><span class="k">Gidiş</span><span class="d">Bir yön</span><span class="v">${esc(tl(v))}</span></div>
        <div class="ay-row"><span class="k">Dönüş</span><span class="d">Diğer yön</span><span class="v">${esc(tl(v))}</span></div></section>`);
    });
    const round = ok ? goT + backT : null;
    const weekly = round != null ? round * S.days : null;
    const yearly = weekly != null ? weekly * 52 : null;
    const monthly = yearly != null ? yearly / 12 : null;
    const days = [1, 2, 3, 4, 5, 6, 7].map((n) => `<button type="button" role="radio" data-day="${n}" aria-checked="${n === S.days}" tabindex="${n === S.days ? 0 : -1}" aria-label="Haftada ${n} gün">${n}</button>`).join("");
    const upcoming = soon || (S.h.upcomingText ? S.h.upcomingText() : "");
    return `<div class="ay-head"><button type="button" class="icon-btn" data-ay="back" aria-label="Sonuca dön">${I.back}</button>
        <h2>Gidiş-dönüş</h2><span class="veh-chip" aria-label="${esc(S.cls)}. sınıf, ${esc(CLASSES[S.cls].l)}"><span class="n c${esc(S.cls)}">${esc(S.cls)}</span>${esc(CLASSES[S.cls].l)}</span></div>
      ${cards.join("")}${round != null ? freeHtml(freeText(ways, xs)) : ""}
      <section class="ay-days" aria-labelledby="ay-gun"><h3 id="ay-gun">Haftada kaç gün?</h3><div class="cls-grid" role="radiogroup" aria-labelledby="ay-gun" id="ay-days">${days}</div></section>
      <div class="plate ay-plate"><div class="plate-in">
        <span class="ay-lbl">Aylık yaklaşık</span><span class="big">${esc(tl(monthly))}</span>
        <div class="grid2"><span>Haftalık<b>${esc(tl(weekly))}</b></span><span>Yıllık<b>${esc(tl(yearly))}</b></span></div></div></div>
      <p class="ay-note">Gidiş-dönüş ${esc(tl(round))}. Ay = 52 hafta ÷ 12.${upcoming ? " " + esc(upcoming) : ""}</p>
      ${a && b ? `<div class="ay-save"><button type="button" class="btn primary" data-ay="save" aria-pressed="${isPinned()}">${isPinned() ? I.check + "Rotalarımda · çıkar" : I.save + "Rotalarıma kaydet"}</button>
        <span>Yalnızca bu cihazda saklanır, hesap gerekmez. Kayıtlı rotalar ana ekranda "Rotalarım" altında durur.</span></div>` : ""}`;
  }

  // ------------------------------------------------------------ paylaşım kartı (PNG, tarayıcıda üretilir)

  async function makeCard(btn) {
    const a = S.entry, b = S.exit;
    if (!a || !b) return;
    const all = tripRoutes(), idx = Math.min(S.alt, all.length - 1), p = all[idx];
    if (!p) return;
    const v = addFare(planFare(p, S.cls), S.cls);
    try { await Promise.all([document.fonts.load('800 120px "Overpass"'), document.fonts.load('600 32px "Inter"')]); } catch (e) { /* yedek yazı tipi */ }
    const W = 1200, H = 630, c = document.createElement("canvas");
    c.width = W; c.height = H;
    const g = c.getContext("2d");
    const rr = (x, y, w, h, r) => { g.beginPath(); g.moveTo(x + r, y); g.arcTo(x + w, y, x + w, y + h, r); g.arcTo(x + w, y + h, x, y + h, r); g.arcTo(x, y + h, x, y, r); g.arcTo(x, y, x + w, y, r); g.closePath(); };
    g.fillStyle = "#f2f5f3"; g.fillRect(0, 0, W, H);
    g.fillStyle = "#0d5546"; rr(60, 60, W - 120, 400, 40); g.fill();
    g.strokeStyle = "rgba(255,255,255,.92)"; g.lineWidth = 6; rr(78, 78, W - 156, 364, 28); g.stroke();
    g.fillStyle = "#fff";
    g.font = '600 32px "Inter", sans-serif';
    g.fillText(`${all.length > 1 ? (idx === 0 ? "Doğrudan" : "En ucuz") + " · " : ""}${S.cls}. sınıf · ${CLASSES[S.cls].l}`, 120, 150);
    g.font = '800 140px "Overpass", sans-serif';
    g.fillText(v != null ? fmtNum.format(v) + " ₺" : "—", 112, 300);
    g.font = '800 40px "Overpass", sans-serif';
    g.fillText(`${a.ad} → ${b.ad}${S.stops.length ? ` · ${S.stops.length} durak` : ""}`, 120, 380);
    g.font = '500 28px "Inter", sans-serif';
    g.globalAlpha = 0.9;
    const meta = [p.trips.length > 1 ? `${p.trips.length} tarife` : p.trips.length ? "tek tarife" : "", p.gx.length ? p.gx[0].ad : "", p.sgs.length ? `${p.sgs.length} serbest geçiş` : "", picked().length ? `${picked().length} köprü/tünel` : "", p.km != null ? fmtKm.format(p.km) + " km" : ""].filter(Boolean).join(" · ");
    g.fillText(meta, 120, 420);
    g.globalAlpha = 1;
    g.fillStyle = "#33443e";
    g.font = '700 30px "Overpass", sans-serif';
    g.fillText("Otoyol Ücretleri", 60, 540);
    g.fillStyle = "#5f716b";
    g.font = '500 24px "Inter", sans-serif';
    const today = new Intl.DateTimeFormat("tr-TR", { day: "numeric", month: "long", year: "numeric", timeZone: "Europe/Istanbul" }).format(new Date());
    g.fillText(`KGM resmî tarifesi · ${today} · tek yön`, 60, 580);
    c.toBlob((blob) => {
      if (!blob) return;
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `otoyol-ucreti-${fold(a.ad).replace(/ /g, "-")}-${fold(b.ad).replace(/ /g, "-")}.png`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 4000);
      flash(btn, "İndirildi", "Kart");
    }, "image/png");
  }

  function flash(btn, text, back) {
    const label = btn.querySelector("span");
    if (!label) return;
    label.textContent = text;
    setTimeout(() => { label.textContent = back; }, 1600);
  }
  async function copyLink(btn) {
    const url = location.origin + location.pathname + location.search + shareHash();
    try { await navigator.clipboard.writeText(url); flash(btn, "Kopyalandı", "Bağlantı"); }
    catch (e) { flash(btn, "Kopyalanamadı", "Bağlantı"); }
  }

  // ------------------------------------------------------------ çizim

  function update(keepView) {
    syncInputs();
    const hasResult = !!(S.entry && S.exit);
    // Boğaz geçişi: rota Boğaz'ı geçiyorsa önceden eklenmiş şehir içi geçiş (eski bağlantı/kayıt) rotanın seçimine
    // taşınır; rotadaki şehir içi geçiş S.gxId (köprü/tünel listesinde "Rotada"), seçenekler S.bzIds.
    S.gxId = null; S.bzIds = []; S.bzEff = null;
    if (hasResult) {
      let tb = tripBz(tripPoints());
      const moved = tb.opts.filter((o) => o.id !== YSS && S.extra.has(o.id));
      if (moved.length) {
        if (!S.bz) S.bz = moved[0].id;
        moved.forEach((o) => S.extra.delete(o.id));
        tb = tripBz(tripPoints());
      }
      S.bzIds = tb.opts.map((o) => o.id);
      S.bzEff = tb.bz;
      S.gxId = tb.bz && tb.bz !== YSS ? tb.bz : null;
    }
    const panel = $("#panel");
    if (hasResult && !keepView && window.RadarSheet) window.RadarSheet.open();  // kapatılmışsa sonucu göster
    $("#route-fields").classList.toggle("is-compact", hasResult);
    $("#opt-chips").hidden = !hasResult;
    const veh = $("#veh-block");
    veh.hidden = hasResult && !S.vehOpen;
    veh.classList.toggle("is-open", S.vehOpen);
    const xb = $("#opt-extras");
    xb.hidden = !S.extras.length || (hasResult && !S.xOpen);
    xb.classList.toggle("is-open", S.xOpen);
    if (S.xOpen) xb.open = true;
    $("#x-chip").hidden = !S.extras.length;
    renderClasses();
    renderExtras();
    if (S.view === "aylik" && (hasResult || S.extra.size)) {
      $("#rota-main").hidden = true;
      $("#aylik").hidden = false;
      $("#aylik").innerHTML = aylikHtml();
    } else {
      S.view = "main";
      $("#rota-main").hidden = false;
      $("#aylik").hidden = true;
      $("#trip-result").innerHTML = hasResult ? resultHtml(S.entry, S.exit) : !S.entry && !S.exit && S.extra.size ? extrasOnlyHtml() : emptyHtml();
    }
    panel.classList.toggle("has-result", hasResult || S.extra.size > 0);
    panel.classList.toggle("has-trip", hasResult);
    $("#m-res-head").hidden = !hasResult;
    if (hasResult) {
      const sub = [S.stops.length ? `${S.stops.length} ara durak` : "", S.bzIds.length > 1 && S.bzEff ? `Boğaz: ${BZ_SHORT[S.bzEff]}` : ""].filter(Boolean).join(" · ");
      $("#m-res-title").innerHTML = `<span class="m-t">${esc(S.entry.ad)} → ${esc(S.exit.ad)}</span>${sub ? `<span class="m-sub">${esc(sub)}</span>` : ""}`;
      const mc = $("#m-veh-chip");
      mc.innerHTML = clsChipHtml(S.cls);
      mc.setAttribute("aria-expanded", String(S.vehOpen));
      mc.setAttribute("aria-label", `Araç: ${S.cls}. sınıf, ${CLASSES[S.cls].l}. Değiştir`);
      mc.classList.toggle("is-warn", blockedBy(S.cls).length > 0);
    }
    document.body.classList.toggle("has-route", hasResult);
    renderQuick();
    drawRoute(keepView);
    clearHash();
    if (hasResult) remember();
    if (S.onChange) S.onChange({ hasResult, hasAny: !!(S.entry || S.exit || S.extra.size) });
  }

  // ------------------------------------------------------------ harita

  // Yol geometrisi (data/yol-geometri.json, OpenStreetMap'ten bir kez üretilir): otoyolların gerçek çizgisi ve her
  // gişenin çizgi üzerindeki köşe sırası (istasyon_n); bağlantı yollarının çizgileri. Dosya yoksa ya da bir gişe
  // çizgiye oturmamışsa (null) o parça gişe noktalarından çizilir.
  function decodePolyline(str) {
    const out = [];
    let i = 0, lat = 0, lon = 0;
    const next = () => {
      let r = 0, sh = 0, b;
      do { b = str.charCodeAt(i++) - 63; r |= (b & 0x1f) << sh; sh += 5; } while (b >= 0x20 && i < str.length);
      return r & 1 ? ~(r >> 1) : r >> 1;
    };
    while (i < str.length) { lat += next(); lon += next(); out.push([lat / 1e5, lon / 1e5]); }
    return out;
  }
  function indexGeometry(geo) {
    S.geoRoads = new Map();
    S.geoLinks = new Map();
    if (!geo || typeof geo !== "object") return;
    try {
      Object.entries(geo.otoyollar || {}).forEach(([id, g]) => {
        if (!g || typeof g.cizgi !== "string" || !Array.isArray(g.istasyon_n)) return;
        const pts = decodePolyline(g.cizgi);
        // Kollar: ana hatta oturmayan gişeler için ayrılma köşesi (n) ve ayrılma noktasından gişeye çizgi.
        const kollar = new Map();
        Object.entries(g.kollar || {}).forEach(([i, k]) => {
          if (k && Number.isInteger(k.n) && k.n >= 0 && k.n < pts.length && typeof k.cizgi === "string") {
            const kp = decodePolyline(k.cizgi);
            if (kp.length > 1) kollar.set(Number(i), { n: k.n, pts: kp });
          }
        });
        if (pts.length > 1) S.geoRoads.set(id, { pts, n: g.istasyon_n, kollar });
      });
      const find = (end) => {
        const oi = S.roads.findIndex((o) => o.id === (end && end.otoyol));
        return oi < 0 ? null : S.stations.find((x) => x.oi === oi && x.nameKey === fold(end.ad)) || null;
      };
      (geo.baglantilar || []).forEach((l) => {
        const a = find(l.a), b = find(l.b);
        if (!a || !b || typeof l.cizgi !== "string") return;
        const pts = decodePolyline(l.cizgi);
        // Boğaz bağlantısının her geçiş için ayrı çizgisi vardır: anahtar "a>b#geçiş".
        if (pts.length > 1) S.geoLinks.set(a.key + ">" + b.key + (typeof l.gecis === "string" ? "#" + l.gecis : ""), pts);
      });
    } catch (e) { S.geoRoads.clear(); S.geoLinks.clear(); }   // bozuk dosya: düz çizime dön
  }
  const near = (p, s) => distM({ lat: p[0], lon: p[1] }, s) < 60;
  // Gişe kavşak kolundaysa ana hatla arasındaki kısa parça da çizilir (plazadan ana hatta).
  function withEnds(a, path, b) {
    const out = path.slice();
    if (hasPos(a) && !near(out[0], a)) out.unshift([a.lat, a.lon]);
    if (hasPos(b) && !near(out[out.length - 1], b)) out.push([b.lat, b.lon]);
    return out;
  }
  // Gişenin çizgideki yeri: ana hattaki köşesi ya da kol gişesiyse kolun ayrıldığı köşe + kol çizgisi.
  function anchor(g, s) {
    const n = g.n[s.i];
    if (Number.isInteger(n) && n >= 0 && n < g.pts.length) return { n, kol: null };
    const k = g.kollar && g.kollar.get(s.i);
    return k ? { n: k.n, kol: k.pts } : null;
  }
  function routePath(a, b) {
    const g = S.geoRoads && S.geoRoads.get(a.road.id);
    const ea = g ? anchor(g, a) : null, eb = g ? anchor(g, b) : null;
    // Aynı köşeden ayrılan iki gişe arasında (ör. aynı kol üstünde) ana hat yoktur: düz çizime dönülür.
    if (ea && eb && ea.n !== eb.n) {
      const main = ea.n < eb.n ? g.pts.slice(ea.n, eb.n + 1) : g.pts.slice(eb.n, ea.n + 1).reverse();
      const path = (ea.kol ? ea.kol.slice().reverse() : []).concat(main, eb.kol || []);
      return withEnds(a, path, b);
    }
    // Geometri yoksa: tablo sırası yol boyuncadır; kola sapan gişeler çizgiyi saptırmasın diye atlanır.
    const o = a.road, step = a.i < b.i ? 1 : -1;
    const pts = [];
    for (let i = a.i; i !== b.i + step; i += step) {
      const st = o.istasyonlar[i];
      if (hasPos(st)) pts.push({ lat: st.lat, lon: st.lon, end: i === a.i || i === b.i });
    }
    let changed = true;
    while (changed && pts.length > 2) {
      changed = false;
      for (let k = 1; k < pts.length - 1; k++) {
        if (pts[k].end) continue;
        const direct = distM(pts[k - 1], pts[k + 1]);
        if (direct > 200 && (distM(pts[k - 1], pts[k]) + distM(pts[k], pts[k + 1])) / direct > 1.45) { pts.splice(k, 1); changed = true; break; }
      }
    }
    return pts.map((p) => [p.lat, p.lon]);
  }
  // Bağlantı yolu: geometri dosyasındaki çizgi (ters yönde ters çevrilir); yoksa gişeden serbest geçiş noktalarından
  // (Boğaz bağlantısında seçilen geçişten) geçerek öbür gişeye düz çizgi.
  function linkPath(from, to, sgs, gx) {
    const tag = gx ? "#" + gx.id : "";
    const fw = S.geoLinks && S.geoLinks.get(from.key + ">" + to.key + tag);
    const bw = !fw && S.geoLinks && S.geoLinks.get(to.key + ">" + from.key + tag);
    if (fw || bw) return withEnds(from, fw || bw.slice().reverse(), to);
    return [from].concat(sgs, gx ? [gx] : [], [to]).filter(hasPos).map((x) => [x.lat, x.lon]);
  }
  // Rota parçaları: tarife yolculukları (sedir) ve bağlantılar; bağlantıda serbest geçiş varsa mor kesik çizgi.
  // Rota bir bağlantıyla başlayıp bitebilir (ör. Bursa Kuzey → Bursa Batı → Akhisar); o parça da çizilir.
  function geometry(p) {
    const segments = [], transfers = [], keys = [], roadIds = new Set();
    let link = null, trips = 0;
    const flush = () => {
      if (!link) return;
      const path = linkPath(link.from, link.to, link.sgs, link.gx);
      if (path.length >= 2) segments.push({ path, kind: link.sgs.length ? "sgs" : "trip" });
      keys.push(link.from.key, link.to.key);
      link = null;
    };
    p.legs.forEach((l) => {
      if (l.stop) { flush(); trips = 0; return; }
      if (l.link) { flush(); link = { from: l.from, to: l.to, sgs: [], gx: null }; return; }
      if (l.gx) { if (link) link.gx = l; return; }
      if (l.sgs) { if (link) link.sgs.push(l); return; }
      flush();
      const path = hasPos(l.a) && hasPos(l.b) ? routePath(l.a, l.b) : [];
      if (path.length) {
        if (trips) transfers.push({ lat: path[0][0], lon: path[0][1] });
        segments.push({ path, kind: "trip" });
      }
      trips++;
      keys.push(l.a.key, l.b.key);
      roadIds.add(l.a.road.id);
    });
    flush();
    return { segments, transfers, keys: [...new Set(keys)], roadIds: [...roadIds] };
  }

  function drawRoute(keepView) {
    if (!S.map || !S.map.showRoute) return;
    const a = S.entry, b = S.exit;
    const stop = (s, role) => (hasPos(s) ? { lat: s.lat, lon: s.lon, name: s.ad, role } : null);
    if (!a && !b) { S.map.clearRoute(); return; }
    const all = tripRoutes();
    const idx = Math.min(S.alt, Math.max(0, all.length - 1));
    const p = all[idx] || null;
    const g = p ? geometry(p) : { segments: [], transfers: [], keys: [a, b].filter(Boolean).map((s) => s.key), roadIds: [] };
    let alt = null;
    if (all.length > 1) {
      const oi = idx === 0 ? 1 : 0, o = all[oi];
      const og = geometry(o);
      alt = {
        path: og.segments.reduce((t, s) => t.concat(s.path), []),
        label: `${oi === 0 ? "Doğrudan" : "En ucuz"} · ${tl(addFare(planFare(o, S.cls), S.cls))}`,
        onClick: () => { S.alt = oi; update(); },
      };
    }
    S.map.showRoute({ segments: g.segments, transfers: g.transfers, stationKeys: g.keys, roadIds: g.roadIds, alt,
      entry: a ? stop(p ? firstGise(p) : a, "in") : null, exit: b ? stop(p ? lastGise(p) : b, "out") : null,
      vias: S.stops.map((s, n) => (hasPos(s) ? { lat: s.lat, lon: s.lon, name: s.ad, n: n + 1 } : null)).filter(Boolean), fit: !keepView });
  }

  // ------------------------------------------------------------ adres çubuğu

  // Rota adres çubuğunda tutulmaz (sayfa açılınca alanlar boş gelsin); paylaşım bağlantısı kopyalanırken üretilir.
  function shareHash() {
    // Biçim: #hesap=<giriş otoyolu>/<giriş sırası>~<ad>/<çıkış otoyolu>/<çıkış sırası>~<ad>/<sınıf>[/<köprü,tünel>[/<seçenek>[/<duraklar>[/<Boğaz geçişi>]]]]
    // Ad (katlanmış, tireli) tablo değişip sıra kayarsa gişeyi doğrulamak içindir. Seçenek: 1 = "en ucuz".
    // Duraklar: <otoyol>:<sıra>~<ad>, virgülle ayrılır.
    const a = S.entry, b = S.exit, x = picked().map((c) => encodeURIComponent(c.id)).join(",");
    const key = (s) => `${s.i}~${encodeURIComponent(s.nameKey.replace(/ /g, "-"))}`;
    const end = (s) => (s ? `${encodeURIComponent(s.road.id || "")}/${key(s)}` : "/");
    const ds = a && b ? S.stops.map((s) => `${encodeURIComponent(s.road.id)}:${key(s)}`).join(",") : "";
    const altN = a && b && S.alt > 0 && tripRoutes().length > 1 ? S.alt : 0;
    // Boğaz geçişi yalnızca kullanıcı seçtiyse yazılır (otomatik seçim açan tarafta yeniden yapılır).
    const bz = a && b && S.bz && tripBz(tripPoints()).opts.some((o) => o.id === S.bz) ? encodeURIComponent(S.bz) : "";
    const parts = [x, altN ? String(altN) : "", ds, bz];
    while (parts.length && !parts[parts.length - 1]) parts.pop();
    const tail = parts.map((v) => "/" + v).join("");
    return a || b || x ? `#hesap=${end(a)}/${end(b)}/${S.cls}${tail}` : "";
  }
  // Paylaşılan bağlantıyla gelindiyse rota okunduktan sonra adres temizlenir; yenileyince boş açılır.
  function clearHash() {
    try {
      if (!/(?:^#|&)hesap=/.test(location.hash || "")) return;
      const rest = location.hash.slice(1).split("&").filter((p) => !p.startsWith("hesap=")).join("&");
      history.replaceState(null, "", location.pathname + location.search + (rest ? "#" + rest : ""));
    } catch (e) { /* önemli değil */ }
  }
  // Adres çözülür; geçerliyse durum yazılır ve sınıf değiştiyse eski sınıf döner. Bozuk ya da boş bir adres
  // durumu değiştirmez (null döner). Eski biçimler (adsız sıra, 4 parçalı aynı otoyol) de okunur.
  function parseHash() {
    const m = /(?:^#|&)hesap=([^&]*)/.exec(location.hash || "");
    if (!m) return null;
    let parts;
    try { parts = m[1].split("/").map((x) => decodeURIComponent(x)); } catch (e) { return null; }
    const [ga, gi, ca, ci, cls, xs, alt, ds, bz] = parts.length === 4 ? [parts[0], parts[1], parts[0], parts[2], parts[3]] : parts;
    const get = (id, ref) => {
      if (ref === "" || ref == null) return null;
      const [i, name] = String(ref).split("~");
      return /^\d+$/.test(i) ? stationOf(id, Number(i), name || null) : null;
    };
    const st = { cls: CLASSES[cls] ? cls : null, entry: get(ga, gi), exit: get(ca, ci),
      extra: new Set((xs || "").split(",").filter((id) => S.extras.some((c) => c.id === id))), alt: /^\d$/.test(alt || "") ? Number(alt) : 0,
      bz: BOSPHORUS.has(bz) ? bz : null,
      stops: (ds || "").split(",").filter(Boolean).map((t) => { const k = t.lastIndexOf(":"); return k > 0 ? get(t.slice(0, k), t.slice(k + 1)) : null; }) };
    if (st.entry && st.exit && st.entry.key === st.exit.key) st.exit = null;
    // Durak çözülemezse (tablo değişmiş) duraklar bırakılır: eksik duraklı bir rota yanlış ücret gösterir.
    st.stops = st.entry && st.exit && st.stops.every(Boolean) ? st.stops : [];
    return st.entry || st.exit || st.extra.size ? st : null;
  }
  function readHash() {
    const st = parseHash();
    if (!st) return false;
    const before = S.cls;
    if (st.cls) S.cls = st.cls;
    S.entry = st.entry; S.exit = st.exit; S.extra = st.extra; S.stops = st.stops; S.addStop = false; S.bz = st.bz;
    S.alt = st.alt; S.more = ""; S.view = "main"; S.vehOpen = false; S.xOpen = false;
    return { classChanged: S.cls !== before };
  }

  // ------------------------------------------------------------ dışa açık

  function popupHtml(p) {
    const list = Array.isArray(p.stations) ? p.stations.map((k) => S.byKey.get(k)).filter(Boolean) : [];
    if (!list.length) return "";
    return list.map((s) => `${list.length > 1 ? `<span class="pp-road">${esc(s.road.yol ? s.road.yol + " · " : "")}${esc(roadShort(s.road))}</span>` : ""}
      <button type="button" class="btn" data-trip-role="giris" data-trip-key="${esc(s.key)}"${s.canEnter === false ? ' disabled title="Bu gişeden yalnızca çıkılır"' : ""}><span class="ab a">A</span>Giriş</button>
      <button type="button" class="btn" data-trip-role="cikis" data-trip-key="${esc(s.key)}"${s.canExit === false ? ' disabled title="Bu gişeden yalnızca girilir"' : ""}><span class="ab b">B</span>Çıkış</button>${S.entry && S.exit && s.canEnter !== false && s.canExit !== false && S.stops.length < MAX_STOPS && s.key !== S.entry.key && s.key !== S.exit.key
        ? `<button type="button" class="btn wide" data-trip-role="durak" data-trip-key="${esc(s.key)}"><span class="ab v">+</span>Ara durak olarak ekle</button>` : ""}`).join("");
  }

  function init(opts) {
    S.h = opts.helpers;
    S.table = opts.table && Array.isArray(opts.table.otoyollar) ? opts.table : null;
    S.cls = opts.cls || "1";
    S.onClass = opts.onClass;
    S.onChange = opts.onChange || null;
    S.map = opts.map || null;
    S.rules = opts.rules || [];
    const d = Number(store("radar.gun"));
    if (d >= 1 && d <= 7) S.days = d;
    if (S.table) index(S.table);
    if (!S.stations.length) S.table = null;
    indexExtras(opts.crossings, S.table);
    indexGeometry(opts.geometri);
    if (S.table) migrateRecents();
    const fromHash = S.table ? !!readHash() : false;

    $("#trip-extras").addEventListener("change", (e) => {
      const b = e.target.closest("[data-extra]");
      if (b) toggleExtra(b.dataset.extra, b.checked);
    });
    if (S.table) { combo("giris"); combo("cikis"); combo("durak"); }
    else { $("#trip-giris").disabled = true; $("#trip-cikis").disabled = true; }
    $("#trip-swap").addEventListener("click", swap);
    const openStop = () => {
      S.addStop = true; S.vehOpen = false; S.xOpen = false;
      update(true);
      // Telefonda sonuç varken alanlar gizlidir: durak araması tam ekran açılır.
      if (narrow()) { $("#panel").classList.add("is-search"); $("#combo-durak").classList.add("is-active"); }
      $("#trip-durak").focus();
    };
    // Geniş ekranda "Durak ekle" rota kutusunun içinde, B'nin hemen üstünde; telefonda çip satırında.
    if ($("#trip-stops")) ["#stop-chip", "#stop-add"].forEach((id) => { if ($(id)) $(id).addEventListener("click", openStop); });
    if ($("#trip-stops")) $("#trip-stops").addEventListener("click", (e) => {
      const r = e.target.closest("[data-stop-remove]");
      if (!r) return;
      e.preventDefault();
      S.stops.splice(Number(r.dataset.stopRemove), 1); S.alt = 0; S.more = "";
      update(true);
    });
    $("#search-back").addEventListener("click", () => {
      document.querySelectorAll("#trip .combo-list").forEach((l) => { l.hidden = true; });
      document.querySelectorAll("#trip .combo").forEach((c) => c.classList.remove("is-active"));
      $("#panel").classList.remove("is-search");
      if (document.activeElement && document.activeElement.blur) document.activeElement.blur();
    });
    const pickCls = (k) => {
      setClass(k);
      if (S.entry && S.exit || narrow()) { S.vehOpen = false; update(true); }
    };
    $("#trip-classes").addEventListener("click", (e) => { const b = e.target.closest("[data-cls]"); if (b) pickCls(b.dataset.cls); });
    radioKeys($("#trip-classes"), (k) => setClass(k), "data-cls");
    const vehToggle = () => { S.vehOpen = !S.vehOpen; S.xOpen = false; update(true); };
    $("#veh-chip").addEventListener("click", vehToggle);
    $("#m-veh-chip").addEventListener("click", vehToggle);
    $("#x-chip").addEventListener("click", () => { S.xOpen = !S.xOpen; S.vehOpen = false; update(true); });
    $("#quick").addEventListener("click", (e) => {
      const r = e.target.closest("[data-recent-q]");
      if (r) { applyRecent(recents().filter((x) => recentPlan(x))[Number(r.dataset.recentQ)]); return; }
      const p = e.target.closest("[data-preset]");
      if (p && $("#quick")._rows) { const row = $("#quick")._rows[Number(p.dataset.preset)]; if (row) applyRecent(row.r); }
    });
    $("#trip-result").addEventListener("click", (e) => {
      const z = e.target.closest("[data-bz], [data-bz-go]");
      if (z) {
        if (z.disabled) return;
        S.bz = z.dataset.bz || z.dataset.bzGo; S.alt = 0; S.more = "";
        update();
        const f = $(`#trip-result [data-bz="${S.bz}"]`);
        if (f && z.getAttribute("role") === "radio") f.focus();
        return;
      }
      const r = e.target.closest("[data-route]");
      if (r) { S.alt = Number(r.dataset.route) || 0; update(); return; }
      const sr = e.target.closest("[data-stop-remove]");
      if (sr) { S.stops.splice(Number(sr.dataset.stopRemove), 1); S.alt = 0; S.more = ""; update(true); return; }
      const x = e.target.closest("[data-xremove]");
      if (x) { toggleExtra(x.dataset.xremove, false); return; }
      if (e.target.closest("[data-open-veh]")) { S.vehOpen = true; S.xOpen = false; update(true); $("#trip-classes [aria-checked='true']").focus(); return; }
      const m = e.target.closest("[data-more]");
      if (m) { S.more = S.more === m.dataset.more ? "" : m.dataset.more; update(true); return; }
      const b = e.target.closest("[data-act]");
      if (!b) return;
      const act = b.dataset.act;
      if (act === "swap") swap();
      else if (act === "copy") copyLink(b);
      else if (act === "card") makeCard(b);
      else if (act === "aylik") { S.view = "aylik"; update(true); $("#aylik").scrollIntoView({ block: "start" }); }
    });
    $("#aylik").addEventListener("click", (e) => {
      const d = e.target.closest("[data-day]");
      if (d) { S.days = Number(d.dataset.day); store("radar.gun", String(S.days)); update(true); const f = $(`#ay-days [data-day="${S.days}"]`); if (f) f.focus(); return; }
      const a = e.target.closest("[data-ay]");
      if (!a) return;
      if (a.dataset.ay === "back") { S.view = "main"; update(true); }
      else if (a.dataset.ay === "save") { remember(!isPinned()); update(true); }
    });
    radioKeys($("#trip-result"), (k) => { S.bz = k; S.alt = 0; S.more = ""; update(); }, "data-bz");
    radioKeys($("#aylik"), (k) => { S.days = Number(k); store("radar.gun", k); update(true); }, "data-day");
    $("#trip").addEventListener("submit", (e) => e.preventDefault());
    update();   // adresteki hesap= (geçerli ya da bozuk) burada temizlenir
    // Paylaşılan bağlantının sınıfı bu hesap için geçerlidir; kayıtlı araç sınıfı değişmez (temp).
    if (fromHash && S.cls !== opts.cls && S.onClass) S.onClass(S.cls, true);
    return { ready: !!S.table, fromHash };
  }

  return {
    init, pick, popupHtml, fold, reset,
    setClass: (c) => setClass(c, true),
    allStations: () => S.stations,
    roads: () => S.roads,
    // Aynı sekmede açılan paylaşım bağlantısı: geçerliyse hesap ve (değiştiyse) sınıf her yerde güncellenir;
    // geçersizse ekran olduğu gibi kalır, adres temizlenir. Hesaba dokunulduysa true döner.
    reload: () => {
      if (!S.table) return false;
      const r = readHash();
      if (!r) { clearHash(); return false; }
      renderClasses(); renderExtras();
      update();
      if (r.classChanged && S.onClass) S.onClass(S.cls, true);
      return true;
    },
    redraw: () => drawRoute(false),
    className: (k) => (CLASSES[k] ? CLASSES[k].l : ""),
    classes: () => CLASSES,
    clsGridHtml, clsChipHtml, radioKeys, roadShort, tariff,
    canAddExtra: (id) => S.extras.some((c) => c.id === id),
    isIncluded: (id) => (S.included || []).some((c) => c.id === id),
    addExtra: (id) => { if (S.extras.some((c) => c.id === id)) { S.view = "main"; toggleExtra(id, true); } },
    hasExtra: (id) => S.extra.has(id) || S.gxId === id,
    // Yalnızca testler için (tests/hesap_test.js): sayfa olmadan tabloyu yükleyip rota hesaplatır.
    _test: {
      load: (table, crossings, geo) => { S.table = table; index(table); indexExtras(crossings, table); indexGeometry(geo); },
      routes, routesVia, bridgesOf, planFare, fold, xFare, offRoute, crossesIncluded, detour, geometry, decodePolyline,
      bzOptions, tripBz, optRoutes, soonText, freeText, firstGise, lastGise,
      stations: () => S.stations, extras: () => S.extras,
    },
  };
})();
