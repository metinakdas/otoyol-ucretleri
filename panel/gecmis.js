"use strict";

/*
 * Ücret geçmişi penceresi: köprü, tünel ve otoyolların eski ve yeni ücretleri, hangi gün değiştikleri.
 * Köprü ve tünellerin tarihli ücretleri panel.json'dan, otoyolların son tarifesi ucret-tablosu.json'dan, önceki
 * tarifeleri data/ucret-gecmisi.json'dan gelir (radar/ucret_gecmisi.py; pencere ilk açıldığında yüklenir).
 */
window.RadarGecmis = (function () {
  const TZ = "Europe/Istanbul";
  const CLASSES = ["1", "2", "3", "4", "5", "6"];
  // day: seçilen değişiklik günü; boşsa her geçişin kendi son değişikliği gösterilir
  const S = { h: null, data: null, table: null, gecmis: null, failed: false, onClass: null, cls: "1", items: [], day: "", item: null, giris: "", scroll: 0 };
  const $ = (sel) => document.querySelector(sel);
  const H = () => window.RadarHesap;
  const esc = (s) => S.h.esc(s);
  const fmtDay = new Intl.DateTimeFormat("en-CA", { year: "numeric", month: "2-digit", day: "2-digit", timeZone: TZ });
  const fmtShort = new Intl.DateTimeFormat("tr-TR", { day: "numeric", month: "short", year: "numeric", timeZone: TZ });
  const shortDay = (d) => fmtShort.format(noon(d)).replace(/ /g, "\u00a0");   // "1 Oca 2027" satır sonunda bölünmez
  const fmtNoYear = new Intl.DateTimeFormat("tr-TR", { day: "numeric", month: "long", timeZone: TZ });
  const fmtTime = new Intl.DateTimeFormat("tr-TR", { hour: "2-digit", minute: "2-digit", timeZone: TZ });
  const fmtPct = (n) => new Intl.NumberFormat("tr-TR", { maximumFractionDigits: n < 1 ? 1 : 0 }).format(n);
  const day = (iso) => fmtDay.format(new Date(iso));          // İstanbul günü: 2027-01-01
  const noon = (d, add) => new Date(Date.parse(d + "T09:00:00Z") + (add || 0) * 86400000);
  const BACK = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 6l-6 6 6 6"/></svg>';
  const GO = '<svg class="ug-go" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 6l6 6-6 6"/></svg>';

  // ------------------------------------------------------------ dönemler

  // Geçişin dönemi { bas, bit, kayit, belge, f, gece }; otoyolunki { bas, bit, kayit, belge, kalkti, o }.
  // f: sınıf sırasıyla ücretler; o: o dönemin gişe tablosu. kayit: radarın ücreti kaydettiği an (bilinmiyorsa boş).
  const byClass = (classes) => CLASSES.map((k) => (classes && classes[k] != null ? Number(classes[k]) : null));

  function build(data, table, gecmis) {
    const kopru = (data.crossings || []).map((c) => ({
      id: "gecis:" + c.id, tur: c.tur === "tunel" ? "tunel" : "kopru", ad: c.name, no: (c.gecemez_siniflar || []).map(String),
      donem: (c.history || []).filter((h) => h.classes).map((h) => ({
        bas: h.valid_from, bit: h.valid_to, kayit: h.recorded_at, belge: h.source_url, f: byClass(h.classes),
        gece: h.gece && h.gece.classes ? byClass(h.gece.classes) : null, saat: [h.gunduz_saat, h.gece && h.gece.saat],
      })),
    })).filter((x) => x.donem.length);
    const kayit = (gecmis && gecmis.otoyollar) || {};
    const once = (id) => ((kayit[id] && kayit[id].donemler) || []).map((d) => ({ bas: d.baslangic, bit: d.bitis, kayit: d.kayit, kalkti: d.kalkti, o: d }));
    const yol = (id, o, donem) => ({ id: "yol:" + id, tur: "yol", ad: H().roadShort(o), tam: o.ad, yol: o.yol, no: [], donem });
    const roads = ((table && table.otoyollar) || []).map((o) => {
      // Geçmiş bu tarifeyi henüz bilmiyorsa (dosya eski ya da yazılamamış) başlangıç tarifenin kendi tarihidir
      const g = (kayit[o.id] && kayit[o.id].guncel) || {};
      const bilinen = g.gecerlilik === o.gecerlilik ? g : {};
      return yol(o.id, o, [...once(o.id), { bas: bilinen.baslangic || o.gecerlilik, bit: null, kayit: bilinen.kayit, belge: o.belge, o }]);
    });
    const kalkan = Object.keys(kayit).filter((id) => !roads.some((r) => r.id === "yol:" + id) && once(id).length)
      .map((id) => { const d = once(id); return { ...yol(id, d[d.length - 1].o, d), kalkti: true }; });
    return [...kopru, ...roads, ...kalkan];
  }

  // Ücretin değiştiği günler, yeniden eskiye. Her kaydın ilk dönemi değişiklik değildir: öncesi bilinmiyor.
  const days = (items) => [...new Set(items.flatMap((x) => x.donem.slice(1).map((d) => day(d.bas))))].sort().reverse();
  // Geçişin gösterilecek değişikliği: seçilen gün, seçilmediyse son değişikliği, hiç değişmediyse bugün
  // (tarifeden kalkmış otoyolda son günü)
  function view(x, g) {
    const gun = g || days([x])[0] || day(x.kalkti ? x.donem[x.donem.length - 1].bit : new Date()), v = at(x, gun);
    return v && { ...v, gun };
  }

  // g günü geçerli olan ücret (yeni) ve o gün değiştiyse bir önceki (eski); o gün kaydı yoksa null
  function at(x, g) {
    const last = (ok) => x.donem.filter((d) => !d.bas || ok(day(d.bas))).pop() || null;
    const yeni = last((b) => b <= g);
    if (!yeni || (yeni.kalkti && day(yeni.bit) < g)) return null;
    return { yeni, eski: yeni.bas && day(yeni.bas) === g ? last((b) => b < g) : null };
  }

  // Gişenin o dönemin tablosundaki sırası: aynı ad, yoksa iki taraftan birinin öbür adı (config/giseler.yaml → diger_adlar)
  function gise(d, s) {
    if (!d.sira) {
      d.sira = new Map(d.o.istasyonlar.map((x, i) => [H().fold(x.ad || x), i]));
      d.o.istasyonlar.forEach((x, i) => (x.diger_adlar || []).map(H().fold).forEach((ad) => { if (!d.sira.has(ad)) d.sira.set(ad, i); }));
    }
    const k = [s.ad || s, ...(s.diger_adlar || [])].map(H().fold).find((ad) => d.sira.has(ad));
    return k === undefined ? -1 : d.sira.get(k);
  }
  function fares(d, a, b) {
    const i = d ? gise(d, a) : -1, j = d ? gise(d, b) : -1;
    return i < 0 || j < 0 || i === j ? null : H().tariff(d.o, i, j);
  }
  // O günkü tarifenin gişeleri; tarifeden çıkmış olanlar sonda (yalnızca eski ücretleri var)
  const stations = (v) => v.yeni.o.istasyonlar.concat(v.eski ? v.eski.o.istasyonlar.filter((s) => gise(v.yeni, s) < 0) : []);

  // a'dan girilince çıkılabilen gişeler: { s, yeni, eski }. Bugün yapılamayan hareketin eski ücreti yazılmaz.
  function exits(v, a) {
    return stations(v).map((s) => ({ s, yeni: fares(v.yeni, a, s), eski: fares(v.eski, a, s) }))
      .filter((r) => r.yeni || (r.eski && (gise(v.yeni, a) < 0 || gise(v.yeni, r.s) < 0)));
  }

  // Otoyolun listede gösterilen güzergâhı: 1. sınıfta en pahalı çift, eşitlikte araları en uzak olan
  function topPair(d) {
    let best = null;
    d.o.istasyonlar.forEach((a, i) => d.o.istasyonlar.forEach((b, j) => {
      const f = i === j ? null : H().tariff(d.o, i, j);
      if (!f || f[0] == null) return;
      const n = Math.abs(i - j);
      if (!best || f[0] > best.v || (f[0] === best.v && n > best.n)) best = { a, b, v: f[0], n };
    }));
    return best;
  }

  function change(eski, yeni) {
    if (eski == null || yeni == null) return null;
    if (eski === yeni) return { cls: "", text: "Aynı" };
    if (!eski) return { cls: "up", text: "Ücretli oldu" };
    const p = (yeni / eski - 1) * 100;
    return { cls: p > 0 ? "up" : "down", text: `${p > 0 ? "+" : "−"}%${fmtPct(Math.abs(p))}` };
  }

  // ------------------------------------------------------------ görünüm

  const gecis = (ad) => String(ad).replace(/\s+Köprüsü$/, "");
  const giseAd = (s) => (s.yon ? `${s.ad} · ${s.yon}` : s.ad || s);

  // rows: { head } ya da { ad (HTML), yeni, eski, no, id }. gun: değişiklik günü (satırlarda farklıysa boş).
  // tek: değişiklik kaydı yok, yalnızca geçerli ücret yazılır.
  function tableHtml(first, rows, gun, tek) {
    const cell = (x) => (x == null ? "—" : esc(S.h.money(x)));
    const when = (add) => (gun ? `<small>${esc(fmtShort.format(noon(gun, add)))}</small>` : "");
    const cols = tek ? '<th scope="col">Ücret</th>' : `<th scope="col">Eski${when(-1)}</th><th scope="col">Yeni${when()}</th><th scope="col" class="ug-w">Fark</th>`;
    return `<table class="ug-table"><thead><tr><th scope="col">${esc(first)}</th>${cols}</tr></thead><tbody>${rows.map((r) => {
      if (r.head) return `<tr class="ug-grp"><th colspan="${tek ? 2 : 4}" scope="colgroup">${r.head}</th></tr>`;
      const c = r.no ? null : change(r.eski, r.yeni);
      const fark = c ? `<span class="ug-c ${c.cls}">${esc(c.text)}</span>` : "";
      const yeni = r.no ? '<span class="tag no">Geçemez</span>' : cell(r.yeni) + (fark && `<span class="ug-n">${fark}</span>`);
      return `<tr${r.id ? ` data-ug="${esc(r.id)}"` : ""}><th scope="row">${r.ad}</th>${tek ? "" : `<td class="o">${r.no ? "" : cell(r.eski)}</td>`}
        <td>${yeni}</td>${tek ? "" : `<td class="ug-w">${fark}</td>`}</tr>`;
    }).join("")}</tbody></table>`;
  }

  // "1 Ocak 2027 03:06 – 12:33": radarın bu değişiklikleri kaydettiği zaman
  function savedText(list) {
    const t = list.filter(Boolean).sort((a, b) => new Date(a) - new Date(b));
    if (!t.length) return "";
    const a = t[0], b = t[t.length - 1];
    const son = S.h.dateTime(a) === S.h.dateTime(b) ? "" : " – " + (day(a) === day(b) ? fmtTime.format(new Date(b)) : S.h.dateTime(b));
    return `Sitede güncelleme: ${S.h.dateTime(a)}${son}`;
  }

  // "5 köprü ve 17 otoyol ücreti değişti": o gün değişenlerin özeti ve ne zaman kaydedildikleri
  function sumHtml(gun, rows) {
    const count = [["kopru", "köprü"], ["tunel", "tünel"], ["yol", "otoyol"]].map(([t, l]) => [rows.filter((r) => r.x.tur === t).length, l])
      .filter(([n]) => n).map(([n, l]) => `${n} ${l}`);
    const neler = count.length > 1 ? `${count.slice(0, -1).join(", ")} ve ${count[count.length - 1]}` : count[0];
    const soon = rows.some((r) => new Date(r.v.yeni.bas) > new Date());
    return `<p class="ug-sum"><b>${esc(S.h.date(noon(gun)))}</b> ${esc(neler)} ücreti ${soon ? "değişecek" : "değişti"}.
      <span>${esc(savedText(rows.map((r) => r.v.yeni.kayit)))}</span></p>`;
  }

  function listHtml() {
    const rows = S.items.map((x) => ({ x, v: view(x, S.day) })).filter((r) => r.v);
    const changed = rows.filter((r) => r.v.eski);
    const gunler = [...new Set(changed.map((r) => r.v.gun))].sort().reverse();
    const k = Number(S.cls) - 1;
    const btn = (r, sub) => {
      const ad = esc(r.x.tur === "yol" ? r.x.ad : gecis(r.x.ad)), i = ad.lastIndexOf(" ") + 1;   // ok son kelimeyle aynı satırda kalır
      return `<button type="button" class="ug-row"><span class="ug-nm">${r.x.yol ? `<span class="shield sm"><span>${esc(r.x.yol)}</span></span>` : ""}${ad.slice(0, i)}<span class="ug-last">${ad.slice(i)}${GO}</span></span>
      <span class="ug-sub">${esc(sub)}</span></button>`;
    };
    const note = (r) => (r.v.eski ? (gunler.length > 1 ? shortDay(r.v.gun) : "")
      : S.failed && r.x.tur === "yol" ? "Eski ücret yüklenemedi" : S.day ? "Bu tarihte kayıtlı değişiklik yok" : "Kayıtlı değişiklik yok");
    const join = (...t) => t.filter(Boolean).join(" · ");
    const line = (r) => {
      if (r.x.tur !== "yol") return { id: r.x.id, ad: btn(r, note(r)), no: r.x.no.includes(S.cls), yeni: r.v.yeni.f[k], eski: r.v.eski && r.v.eski.f[k] };
      const p = topPair(r.v.yeni);
      if (!p) return null;
      const f = (d) => { const x = fares(d, p.a, p.b); return x && x[k]; };
      return { id: r.x.id, ad: btn(r, join(`${p.a.ad || p.a} → ${p.b.ad || p.b}`, note(r), r.x.kalkti ? "KGM sayfasından kalktı" : "")), yeni: f(r.v.yeni), eski: f(r.v.eski) };
    };
    const group = (head, test) => { const l = rows.filter(test).map(line).filter(Boolean); return l.length ? [{ head }, ...l] : []; };
    const first = S.items.flatMap((x) => x.donem.map((d) => d.kayit)).filter(Boolean).sort((a, b) => new Date(a) - new Date(b))[0];
    return `${gunler.map((g) => sumHtml(g, changed.filter((r) => r.v.gun === g))).join("") || '<p class="ug-sum">Henüz kayıtlı bir ücret değişikliği yok.</p>'}
      ${S.failed ? `<div class="ug-fail"><span>Otoyolların eski ücretleri yüklenemedi.</span><button type="button" class="tz-ebtn" data-ug-retry>Yeniden dene</button></div>` : ""}
      ${tableHtml("Geçiş", [...group("Köprü ve tüneller", (r) => r.x.tur !== "yol"),
        ...group(`Otoyollar <small>en pahalı güzergâh; bütün gişeler için otoyola dokun</small>`, (r) => r.x.tur === "yol")],
        gunler.length === 1 ? gunler[0] : "")}
      <p class="footnote">${first ? `İlk kayıt ${esc(S.h.date(first))}; daha eski tarifeler yok. ` : ""}Kaynak: KGM tarifeleri, Avrasya Tüneli ücret sayfası.</p>`;
  }

  // Dönem listesi: hangi tarihler arasında hangi ücret (otoyolda yalnızca tarihler; ücretler aşağıdaki tabloda)
  function periodsHtml(x) {
    const k = Number(S.cls) - 1, now = new Date();
    return `<ol class="ug-hist">${[...x.donem].reverse().map((d) => {
      const bas = new Date(d.bas), saatli = d.bas && fmtTime.format(bas) !== "00:00";
      const ayniYil = d.bas && d.bit && day(d.bas).slice(0, 4) === day(d.bit).slice(0, 4);
      const range = `${!d.bas ? "" : ayniYil ? fmtNoYear.format(bas) : S.h.date(d.bas)} – ${d.bit ? S.h.date(d.bit) : bas > now ? "" : "bugün"}`;
      const alt = [savedText([d.kayit]), saatli ? "Başlangıç tarihi kaynakta yazmıyor; ücreti ilk gördüğümüz gün" : "", d.kalkti ? "KGM sayfasından kalktı" : ""].filter(Boolean).map(esc);
      if (!d.bit && /^https?:\/\//i.test(d.belge || "")) alt.push(`<a href="${esc(d.belge)}" target="_blank" rel="noopener noreferrer">Kaynak ↗</a>`);
      return `<li class="${d.bit ? "" : "on"}"><span class="ug-rng">${esc(range.trim())}${bas > now ? ' <span class="tag warn">Başlamadı</span>' : ""}</span>
        ${d.f ? `<b>${x.no.includes(S.cls) ? '<span class="tag no">Geçemez</span>' : d.f[k] == null ? "—" : esc(S.h.money(d.f[k]))}</b>` : ""}
        ${alt.length ? `<small>${alt.join(" · ")}</small>` : ""}</li>`;
    }).join("")}</ol>`;
  }

  function exitsHtml(v) {
    const k = Number(S.cls) - 1;
    const a = stations(v).find((s) => (s.ad || s) === S.giris);
    return tableHtml("Çıkış gişesi", exits(v, a).map((r) => ({ ad: esc(giseAd(r.s)), yeni: r.yeni && r.yeni[k], eski: r.eski && r.eski[k] })), v.gun, !v.eski);
  }

  function itemHtml(x, v) {
    const k = Number(S.cls) - 1;
    if (x.tur !== "yol") {
      const satir = (alan) => CLASSES.map((c, i) => ({ ad: `${c} · ${esc(H().className(c))}`, no: x.no.includes(c), yeni: v.yeni[alan][i], eski: v.eski && v.eski[alan] && v.eski[alan][i] }));
      const saat = (i) => (v.yeni.saat[i] ? ` <small>${esc(v.yeni.saat[i].replace("-", "–"))}</small>` : "");
      const rows = v.yeni.gece ? [{ head: "Gündüz" + saat(0) }, ...satir("f"), { head: "Gece" + saat(1) }, ...satir("gece")] : satir("f");
      return periodsHtml(x) + tableHtml("Araç sınıfı", rows, v.gun, !v.eski);
    }
    const list = stations(v).filter((s) => exits(v, s).length);
    if (!list.some((s) => (s.ad || s) === S.giris)) { const p = topPair(v.yeni); S.giris = p ? p.a.ad || p.a : ""; }
    const sgs = (v.yeni.o.serbest_gecis || []).map((s) => {
      const e = v.eski && (v.eski.o.serbest_gecis || []).find((y) => y.ad === s.ad && y.yon === s.yon);
      return { ad: `${esc(s.ad)}${s.yon ? `<span class="ug-sub">${esc(s.yon)}</span>` : ""}`, yeni: s.ucret && s.ucret[k], eski: e && e.ucret && e.ucret[k] };
    });
    return `${periodsHtml(x)}
      <label class="ug-in"><span>Giriş gişesi</span><select id="ug-giris">${list.map((s) => `<option value="${esc(s.ad || s)}"${(s.ad || s) === S.giris ? " selected" : ""}>${esc(giseAd(s))}</option>`).join("")}</select></label>
      <div id="ug-exits">${exitsHtml(v)}</div>
      ${sgs.length ? `<h3 class="ug-h">Serbest geçiş noktaları</h3>${tableHtml("Nokta", sgs, v.gun, !v.eski)}` : ""}`;
  }

  // Açık geçiş ya da otoyol ve gösterilen değişikliği. Listede seçilen gün onda değişiklik yoksa son değişikliği gösterilir.
  function opened() {
    const x = S.item && S.items.find((i) => i.id === S.item);
    return { x, v: x && view(x, days([x]).includes(S.day) ? S.day : "") };
  }

  function render() {
    const { x, v } = opened();
    if (!v) S.item = null;
    const all = days(v ? [x] : S.items);
    $("#ug-back").hidden = !v;
    $("#ug-title").textContent = v ? x.tam || x.ad : "Ücret geçmişi";
    $("#ug-sub").textContent = v ? (x.tur === "yol" ? [x.yol, `${v.yeni.o.istasyonlar.length} gişe`].filter(Boolean).join(" · ") : "") : "Eski ve yeni ücretler";
    const sel = $("#ug-day");
    sel.parentElement.hidden = all.length < 2;
    sel.innerHTML = (v ? "" : '<option value="">Son değişiklikler</option>') +
      all.map((d) => `<option value="${d}"${d === (v ? v.gun : S.day) ? " selected" : ""}>${esc(S.h.date(noon(d)))}</option>`).join("");
    const chip = $("#ug-veh");
    chip.innerHTML = H().clsChipHtml(S.cls);
    chip.setAttribute("aria-label", `Araç: ${S.h.className(S.cls)}. Değiştir`);
    $("#ug-classes").innerHTML = H().clsGridHtml(S.cls, "data-ugcls");
    $("#ug-body").innerHTML = S.gecmis || S.failed ? (v ? itemHtml(x, v) : listHtml()) : '<p class="ug-sum">Yükleniyor…</p>';
  }

  // ------------------------------------------------------------ olaylar

  async function load() {
    S.failed = false;
    render();
    S.gecmis = await S.fetch();
    S.failed = !S.gecmis;
    S.items = build(S.data, S.table, S.gecmis);
    render();
  }
  function open() {
    const dlg = $("#ug-dialog");
    if (!dlg.open) dlg.showModal();
    document.querySelectorAll(".ug-btn").forEach((b) => b.setAttribute("aria-expanded", "true"));
    S.item = null;
    S.day = "";
    if (S.gecmis) { render(); $("#ug-scroll").scrollTop = 0; } else load();
  }
  // id: listeden açılan geçiş ya da otoyol; null: listeye dön (kaldığı yere)
  function show(id) {
    const box = $("#ug-scroll"), from = S.item;
    if (id) S.scroll = box.scrollTop;
    S.item = id;
    S.giris = "";
    render();
    box.scrollTop = id ? 0 : S.scroll;
    const f = id ? $("#ug-back") : document.querySelector(`#ug-body [data-ug="${CSS.escape(from)}"] button`);
    if (f) f.focus({ preventScroll: true });
  }
  function bind() {
    const dlg = $("#ug-dialog"), chip = $("#ug-veh"), grid = $("#ug-classes");
    const toggle = (on) => { grid.hidden = !on; chip.setAttribute("aria-expanded", String(on)); };
    document.addEventListener("click", (e) => { if (e.target.closest("[data-ug-open]")) open(); });
    dlg.addEventListener("close", () => { toggle(false); document.querySelectorAll(".ug-btn").forEach((b) => b.setAttribute("aria-expanded", "false")); });
    dlg.addEventListener("click", (e) => {
      const t = e.target;
      if (t === dlg || t.closest("[data-ug-close]")) { dlg.close(); return; }
      if (t.closest("#ug-back")) { show(null); return; }
      if (t.closest("[data-ug-retry]")) { load(); return; }
      if (t.closest("#ug-veh")) { toggle(grid.hidden); return; }
      const c = t.closest("[data-ugcls]");
      if (c) { S.onClass(c.dataset.ugcls); toggle(false); chip.focus(); return; }
      const row = t.closest("tr[data-ug]");
      if (row) show(row.dataset.ug);
    });
    H().radioKeys(grid, (k) => S.onClass(k), "data-ugcls");
    dlg.addEventListener("change", (e) => {
      if (e.target.id === "ug-day") { S.day = e.target.value; render(); }
      if (e.target.id === "ug-giris") {
        S.giris = e.target.value;
        $("#ug-exits").innerHTML = exitsHtml(opened().v);
      }
    });
    $("#ug-back").innerHTML = BACK;
    document.querySelectorAll("[data-ug-open]").forEach((b) => { b.hidden = false; });
  }

  return {
    // fetch: geçmiş dosyasını getirir (bulunamazsa null); onClass: araç sınıfı pencereden değiştirildi
    init: ({ data, table, helpers, cls, fetch, onClass }) => { Object.assign(S, { h: helpers, data, table, cls, fetch, onClass }); bind(); },
    setClass: (k) => { S.cls = k; if (S.h && $("#ug-dialog").open) render(); },
    _test: { build, days, at, view, fares, exits, stations, topPair, change },
  };
})();
