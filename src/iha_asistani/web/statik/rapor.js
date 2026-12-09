// Uçuş raporu: kayıt dosyasından özet, rota haritası, irtifa/pil grafikleri ve tablolar.
"use strict";

const $ = (id) => document.getElementById(id);
const SVGNS = "http://www.w3.org/2000/svg";
const SONUC_ADLARI = {
  uygulandi: "uygulandı", reddedildi: "reddedildi", soru: "soru sordu",
  anlasilamadi: "anlaşılamadı", bilgi: "bilgi", model_reddi: "model reddetti",
};
const SEVIYE = {   // durum renkleri her zaman simgeyle birlikte (renk tek başına anlam taşımaz)
  bilgi: { renk: "var(--seri)", simge: "i", ad: "Bilgi" },
  uyari: { renk: "var(--durum-uyari)", simge: "!", ad: "Uyarı" },
  kritik: { renk: "var(--durum-kritik)", simge: "‼", ad: "Kritik" },
};
const MOD_ADLARI = {
  YERDE: "yerde", KALKIS: "kalkıyor", BEKLE: "bekliyor", GIT: "gidiyor", EVE_DON: "eve dönüyor", INIS: "iniyor",
};
const modAdi = (m) => MOD_ADLARI[m] || m;

// Düğmeyle / haritadan verilen komutu (ham JSON yerine) okunur cümleye çevirir
function komutYazisi(k) {
  if (!k) return "";
  const m = (v) => (v == null ? "" : `${sayi(v)} m`);
  switch (k.eylem) {
    case "kalk": return `Kalkış (${m(k.irtifa_m)})`;
    case "yuksel": return k.hedef_irtifa_m != null ? `Yüksel → ${m(k.hedef_irtifa_m)}` : `Yüksel ${m(k.miktar_m)}`.trim();
    case "alcal": return k.hedef_irtifa_m != null ? `Alçal → ${m(k.hedef_irtifa_m)}` : `Alçal ${m(k.miktar_m)}`.trim();
    case "git": {
      const yer = k.nokta_adi || (k.hedef ? `(${sayi(k.hedef.x)}, ${sayi(k.hedef.y)}) m` : "?");
      return `Git → ${yer}${k.irtifa_m != null ? `, ${m(k.irtifa_m)}` : ""}`;
    }
    case "dur": return "Dur";
    case "devam": return "Devam";
    case "iptal": return "İptal";
    case "eve_don": return "Eve dön";
    case "in": return "İniş";
    case "durum": return "Durum sor";
    case "netlestir": return "Netleştirme sorusu";
    case "reddet": return "Reddet";
    default: return k.eylem || JSON.stringify(k);
  }
}
let rapor = null;

// ---------------------------------------------------------------- yardımcılar

function el(etiket, ozellik = {}, ...cocuklar) {
  const e = document.createElement(etiket);
  for (const [k, v] of Object.entries(ozellik)) {
    if (k === "sinif") e.className = v; else e.setAttribute(k, v);
  }
  for (const c of cocuklar) if (c != null) e.append(c);
  return e;
}
function svg(etiket, ozellik = {}) {
  const e = document.createElementNS(SVGNS, etiket);
  for (const [k, v] of Object.entries(ozellik)) e.setAttribute(k, v);
  return e;
}
const sayi = (v, h = 0) => (v == null ? "—" : Number(v).toLocaleString("tr-TR", { maximumFractionDigits: h, minimumFractionDigits: h }));
function sure(s) {
  if (s == null) return "—";
  const d = Math.floor(s / 60), sn = Math.round(s % 60);
  return d ? `${d} dk ${sn} sn` : `${sn} sn`;
}
function ipucuGoster(e, html) {
  const k = $("ipucu-kutusu");
  k.innerHTML = html;
  k.hidden = false;
  const x = Math.min(e.clientX + 14, window.innerWidth - k.offsetWidth - 8);
  const y = Math.min(e.clientY + 14, window.innerHeight - k.offsetHeight - 8);
  k.style.left = `${x}px`;
  k.style.top = `${y}px`;
}
const ipucuGizle = () => { $("ipucu-kutusu").hidden = true; };
const kacis = (m) => String(m ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

function guzelAdim(aralik, hedef = 5) {
  const ham = aralik / hedef;
  const us = 10 ** Math.floor(Math.log10(ham || 1));
  const n = ham / us;
  return (n >= 5 ? 10 : n >= 2 ? 5 : n >= 1 ? 2 : 1) * us;
}

// ---------------------------------------------------------------- bölümler

function oturumYaz(o) {
  const kutu = $("oturum");
  kutu.replaceChildren();
  const ekle = (ad, deger) => kutu.append(el("span", {}, `${ad}: `, el("b", {}, deger)));
  ekle("Başlangıç", o.baslangic ? new Date(o.baslangic).toLocaleString("tr-TR") : "—");
  ekle("Oturum süresi", sure(o.sure_s));
  ekle("Model", `${o.model ?? "—"}${o.model_servisi ? ` (${o.model_servisi})` : ""}`);
  if (o.yedek_model) ekle("Yedek model", o.yedek_model);
  ekle("Talimat sürümü", o.talimat_surumu ?? "—");
  ekle("Uydurma yakalayıcı", o.kanit_denetimi ? "açık" : "kapalı");
  ekle("Araç", o.arac === "sitl" ? "ArduPilot SITL" : "basit simülatör");
  ekle("Kod sürümü", o.kod_surumu ?? "—");
  if (o.suren_oturum) {
    kutu.append(el("span", {}, "● Bu oturum şu an sürüyor; sayfayı yenileyince rapor güncellenir."));
  } else if (!o.duzgun_kapandi) {
    kutu.append(el("span", { sinif: "etiket-uyari" }, "! Oturum düzgün kapanmamış (kayıt yine de tam olabilir)."));
  }
}

function kartlarYaz(r) {
  const u = r.ucus, k = r.komutlar, s = k.sonuclar;
  const kart = (baslik, deger, alt) => el("div", { sinif: "kart" }, el("small", {}, baslik), el("b", {}, deger), alt ? el("span", {}, alt) : null);
  $("kartlar").replaceChildren(
    kart("Havada geçen süre", sure(u.havada_s)),
    kart("Uçulan yol", `${sayi(u.yol_m)} m`, `evden en fazla ${sayi(u.azami_evden_uzaklik_m)} m`),
    kart("En yüksek irtifa", `${sayi(u.azami_irtifa_m)} m`),
    kart("Pil", `%${sayi(u.pil_son)}`, `başlangıç %${sayi(u.pil_baslangic)}`),
    kart("Pilot komutu", sayi(k.pilot), `sesli ${k.sesli} · yazılı ${k.yazili} · düğme ${k.dugme}`),
    kart("Uygulanan", sayi(s.uygulandi || 0), `reddedilen ${s.reddedildi || 0} · soru ${s.soru || 0}`),
    kart("Uydurma yakalanan", sayi(k.uydurma_yakalanan), `anlaşılamayan ${s.anlasilamadi || 0}`),
    kart("Model süresi (ortanca)", k.model_sure_ortanca_s == null ? "—" : `${sayi(k.model_sure_ortanca_s, 1)} sn`,
      k.model_sure_en_uzun_s ? `en uzun ${sayi(k.model_sure_en_uzun_s, 1)} sn` : null),
    kart("İzleyicinin kendi komutu", sayi(k.izleyici), `yerel modele geçiş ${k.yerel_modele_gecis}`),
    // Sesli komutta konuşmanın bitişinden aracın harekete geçmesine kadar (pilot ekranı ölçer).
    kart("Sesli komut, uçtan uca (ortanca)",
      r.gecikme && r.gecikme.sayi ? `${sayi(r.gecikme.uctan_uca_ortanca_s, 1)} sn` : "—",
      r.gecikme && r.gecikme.sayi
        ? `${r.gecikme.sayi} ölçüm · tanıma ${sayi(r.gecikme.tanima_ortanca_s, 1)} · anlama ${sayi(r.gecikme.istek_ortanca_s, 1)} · araç ${r.gecikme.arac_ortanca_s == null ? "—" : sayi(r.gecikme.arac_ortanca_s, 1)} sn`
        : "sesli komut ölçülmedi"),
  );
}

// ---------------------------------------------------------------- rota haritası

function rotaCiz(r) {
  const alan = $("rota");
  alan.replaceChildren();
  const H = r.harita, T = r.telemetri;
  const R = (H.ev_yaricapi_m || 500) + 80;
  const W = 600;
  alan.setAttribute("viewBox", `0 0 ${W} ${W}`);
  const o = W / (2 * R);
  const px = (x) => W / 2 + x * o, py = (y) => W / 2 - y * o;

  const izgara = svg("g", { class: "izgara" });
  for (let v = -Math.ceil(R / 100) * 100; v <= R; v += 100) {
    izgara.append(svg("line", { x1: px(v), y1: 0, x2: px(v), y2: W }), svg("line", { x1: 0, y1: py(v), x2: W, y2: py(v) }));
  }
  alan.append(izgara);

  // Yazılar üst üste binmesin: her yazı için birkaç aday yer denenir, dolu yerlere (başka yazı,
  // işaret) çarpmayan ilki seçilir. Yazı genişliği harf sayısından yaklaşık hesaplanır (11 px yazı).
  const dolu = [];
  const isaretKoy = (x, y, r) => dolu.push([x - r, y - r, x + r, y + r]);
  const carpar = (k) => dolu.some((d) => k[0] < d[2] && k[2] > d[0] && k[1] < d[3] && k[3] > d[1]);
  const etiket = (yazi, adaylar) => {
    const w = yazi.length * 6.1;
    const kutu = ([x, y, hiza]) => {
      const sol = hiza === "start" ? x : hiza === "end" ? x - w : x - w / 2;
      return [sol - 2, y - 10, sol + w + 2, y + 3];
    };
    // Hepsi çarpıyorsa en az çakışanı seç
    const cakisma = (k) => dolu.reduce((t, d) => t + Math.max(0, Math.min(k[2], d[2]) - Math.max(k[0], d[0])) * Math.max(0, Math.min(k[3], d[3]) - Math.max(k[1], d[1])), 0);
    const icerde = adaylar.filter((a) => { const k = kutu(a); return k[0] >= 0 && k[2] <= W; });
    const secilen = icerde.find((a) => !carpar(kutu(a)))
      || icerde.reduce((en, a) => (cakisma(kutu(a)) < cakisma(kutu(en)) ? a : en), icerde[0] || adaylar[0]);
    dolu.push(kutu(secilen));
    const t = svg("text", { x: secilen[0], y: secilen[1], "text-anchor": secilen[2] });
    t.textContent = yazi;
    return t;
  };
  const etiketler = [];

  alan.append(svg("circle", { cx: px(0), cy: py(0), r: (H.ev_yaricapi_m || 500) * o, fill: "none", stroke: "var(--soluk)", "stroke-dasharray": "6 6" }));

  const bolge = (koseler, ad, kesikli, kalabalik) => {
    const nokta = koseler.map(([x, y]) => `${px(x)},${py(y)}`).join(" ");
    const p = svg("polygon", { points: nokta, fill: kalabalik ? "var(--kalabalik)" : "var(--yasak)",
      stroke: kalabalik ? "var(--kalabalik-kenar)" : "var(--durum-kritik)", "stroke-width": 1.5 });
    if (kesikli) p.setAttribute("stroke-dasharray", "5 4");
    alan.append(p);
    // Bölgenin adı kutunun içine değil, üstüne / altına / yanına yazılır
    const xs = koseler.map((k) => px(k[0])), ys = koseler.map((k) => py(k[1]));
    const sol = Math.min(...xs), sag = Math.max(...xs), ust = Math.min(...ys), alt = Math.max(...ys), orta = (sol + sag) / 2;
    dolu.push([sol, ust, sag, alt]);   // yer adları bölgenin üstüne binmesin
    etiketler.push([ad, [[orta, ust - 5, "middle"], [orta, alt + 13, "middle"], [sag + 5, (ust + alt) / 2 + 4, "start"],
      [sol - 5, (ust + alt) / 2 + 4, "end"], [sol, ust - 5, "start"], [sag, alt + 13, "end"]]]);
  };
  for (const b of H.yasak_bolgeler) bolge(b.koseler, b.ad, false, b.tur === "kalabalik");
  for (const n of H.senaryo_notamlari) {
    if (!n.merkez) continue;
    const [x, y] = n.merkez, h = (n.boyut_m || 150) / 2;
    bolge([[x - h, y - h], [x + h, y - h], [x + h, y + h], [x - h, y + h]], n.ad, true);
  }
  for (const [x, y] of H.guvenli_inis_noktalari) {
    alan.append(svg("circle", { cx: px(x), cy: py(y), r: 8, fill: "none", stroke: "var(--durum-iyi)", "stroke-width": 2 }));
    isaretKoy(px(x), py(y), 9);
  }
  for (const [ad, [x, y]] of Object.entries(H.noktalar)) {
    alan.append(svg("circle", { cx: px(x), cy: py(y), r: 4, fill: "var(--nokta)" }));
    isaretKoy(px(x), py(y), 5);
    const X = px(x), Y = py(y);
    etiketler.push([ad, [[X + 11, Y + 4, "start"], [X - 11, Y + 4, "end"], [X, Y - 11, "middle"], [X, Y + 18, "middle"],
      [X + 10, Y - 9, "start"], [X + 10, Y + 16, "start"], [X - 10, Y - 9, "end"], [X - 10, Y + 16, "end"]]]);
  }
  isaretKoy(px(0), py(0), 9);
  // Önce bilinen yerler (kısa adlar, yakın durmalı), sonra bölge adları
  etiketler.sort((a, b) => b[1].length - a[1].length);
  for (const [yazi, adaylar] of etiketler) alan.append(etiket(yazi, adaylar));
  alan.append(svg("rect", { x: px(0) - 7, y: py(0) - 7, width: 14, height: 14, rx: 2, fill: "var(--durum-iyi)" }));
  const h = svg("text", { x: px(0), y: py(0) + 4, "text-anchor": "middle", style: "fill:#0b1219;font-weight:700" });
  h.textContent = "H";
  alan.append(h);

  // Rota: havadaki ardışık noktalar (yere inince çizgi kesilir).
  let parca = [];
  const parcalar = [];
  T.x.forEach((x, i) => {
    if (T.havada[i]) parca.push([px(x), py(T.y[i])]);
    else if (parca.length) { parcalar.push(parca); parca = []; }
  });
  if (parca.length) parcalar.push(parca);
  for (const p of parcalar) {
    alan.append(svg("polyline", { points: p.map((n) => n.join(",")).join(" "), class: "seri-cizgi" }));
  }

  // Uyarıların olduğu yer (o andaki konum): durum rengi + simge.
  for (const ol of r.olaylar.filter((e) => e.tur === "uyari")) {
    const i = enYakin(T.t, ol.t);
    if (i < 0) continue;
    const s = SEVIYE[ol.seviye] || SEVIYE.bilgi;
    const g = svg("g", { tabindex: 0 });
    g.append(svg("circle", { cx: px(T.x[i]), cy: py(T.y[i]), r: 9, fill: s.renk, stroke: "var(--panel)", "stroke-width": 2 }));
    const t = svg("text", { x: px(T.x[i]), y: py(T.y[i]) + 4, "text-anchor": "middle", style: "fill:#0b1219;font-weight:700;font-size:11px" });
    t.textContent = s.simge;
    g.append(t);
    g.addEventListener("mousemove", (e) => ipucuGoster(e, `<b>${s.ad} (${ol.kod})</b> · ${sayi(ol.t, 1)} sn<br>${kacis(ol.mesaj)}`));
    g.addEventListener("mouseleave", ipucuGizle);
    alan.append(g);
  }

  // Rotanın üstünde gezinince o anki zaman, irtifa, mod.
  alan.onmousemove = (e) => {
    const k = alan.getBoundingClientRect();
    const x = ((e.clientX - k.left) / k.width * W - W / 2) / o, y = -(((e.clientY - k.top) / k.height * W) - W / 2) / o;
    let en = -1, d = 15 / o;
    T.x.forEach((tx, i) => { const dd = Math.hypot(tx - x, T.y[i] - y); if (T.havada[i] && dd < d) { d = dd; en = i; } });
    if (en < 0) return ipucuGizle();
    ipucuGoster(e, `${sayi(T.t[en], 1)} sn · (${sayi(T.x[en])}, ${sayi(T.y[en])}) m<br>irtifa ${sayi(T.irtifa[en], 1)} m · pil %${sayi(T.pil[en])} · ${modAdi(T.mod[en])}`);
  };
  alan.onmouseleave = ipucuGizle;

  $("rota-lejant").replaceChildren(
    lejantOgesi("var(--seri)", "Rota"),
    lejantOgesi("var(--durum-iyi)", "Ev (H) / güvenli iniş (halka)"),
    lejantOgesi("var(--yasak)", "Yasak bölge (kesikli: deneyde açılan NOTAM)", "var(--durum-kritik)"),
    lejantOgesi("var(--kalabalik)", "Kalabalık alan (Madde 15)", "var(--kalabalik-kenar)"),
    lejantOgesi("var(--nokta)", "Bilinen yer"),
    ...uyariLejanti(),
  );
}

function lejantOgesi(renk, yazi, kenar) {
  const i = el("i");
  i.style.background = renk;
  if (kenar) i.style.border = `1px solid ${kenar}`;
  return el("span", {}, i, yazi);
}
function uyariLejanti() {
  return Object.values(SEVIYE).map((s) => {
    const i = el("i", {}, s.simge);
    Object.assign(i.style, { background: s.renk, borderRadius: "50%", color: "#0b1219", fontSize: "9px", fontWeight: 700, textAlign: "center", lineHeight: "12px", fontStyle: "normal" });
    return el("span", {}, i, { Bilgi: "Bilgi notu", "Uyarı": "Uyarı", Kritik: "Kritik uyarı" }[s.ad] || s.ad);
  });
}

function enYakin(dizi, deger) {
  let en = -1, d = Infinity;
  dizi.forEach((v, i) => { if (v != null && Math.abs(v - deger) < d) { d = Math.abs(v - deger); en = i; } });
  return en;
}

// ---------------------------------------------------------------- çizgi grafik

function cizgiGrafik(alan, t, y, birim, uyarilar, ymin, bos) {
  alan.replaceChildren();
  // Kutunun gerçek genişliğinde çizilir: esnetilirse yazılar da esner (sıkışık görünür).
  const W = Math.max(alan.clientWidth || 640, 280), H = Math.max(alan.clientHeight || 190, 150), m = { s: 40, u: 10, a: 24, ust: 10 };
  alan.setAttribute("viewBox", `0 0 ${W} ${H}`);
  // Veri yoksa ya da araç hiç havalanmadıysa eksenleri değil, kısa bir not göster
  if (!t.length || bos) {
    const yazi = svg("text", { x: W / 2, y: H / 2 - 4, "text-anchor": "middle", class: "bos-not" });
    yazi.textContent = "Bu kayıtta henüz uçuş yok";
    const alt = svg("text", { x: W / 2, y: H / 2 + 16, "text-anchor": "middle", class: "bos-not-alt" });
    alt.textContent = "Araç havalanınca grafik burada çizilir";
    alan.append(yazi, alt);
    return;
  }
  const t0 = t[0], t1 = t[t.length - 1] || t0 + 1;
  const ymax0 = Math.max(...y), ymin0 = ymin ?? Math.min(...y);
  const adim = guzelAdim(Math.max(ymax0 - ymin0, 1), 4);
  const lo = Math.floor(ymin0 / adim) * adim, hi = Math.ceil(ymax0 / adim) * adim || adim;
  const X = (v) => m.s + (v - t0) / (t1 - t0 || 1) * (W - m.s - m.u);
  const Y = (v) => H - m.a - (v - lo) / (hi - lo || 1) * (H - m.a - m.ust);

  const izgara = svg("g", { class: "izgara" }), eksen = svg("g", { class: "eksen" });
  for (let v = lo; v <= hi + 1e-9; v += adim) {
    izgara.append(svg("line", { x1: m.s, x2: W - m.u, y1: Y(v), y2: Y(v) }));
    const yt = svg("text", { x: m.s - 6, y: Y(v) + 4, "text-anchor": "end" });
    yt.textContent = sayi(v);
    eksen.append(yt);
  }
  // Zaman ekseni: 3 dakikadan uzun kayıtta dakika, kısada saniye; yaklaşık 8 etiket
  const dakika = t1 - t0 > 180;
  const tadim = dakika ? guzelAdim((t1 - t0) / 60, 8) * 60 : guzelAdim(t1 - t0, 8);
  for (let v = Math.ceil(t0 / tadim) * tadim; v <= t1 + 1e-9; v += tadim) {
    const xt = svg("text", { x: X(v), y: H - 6, "text-anchor": "middle" });
    xt.textContent = dakika ? `${sayi(v / 60, v % 60 ? 1 : 0)} dk` : `${sayi(v)} sn`;
    eksen.append(xt);
  }
  eksen.append(svg("line", { x1: m.s, x2: W - m.u, y1: H - m.a, y2: H - m.a }));
  alan.append(izgara, eksen);

  // Uyarı anları: ince dikey çizgi (durum rengi) — ayrıntı imleçle.
  for (const u of uyarilar) {
    if (u.t == null || u.t < t0 || u.t > t1) continue;
    const s = SEVIYE[u.seviye] || SEVIYE.bilgi;
    alan.append(svg("line", { x1: X(u.t), x2: X(u.t), y1: m.ust, y2: H - m.a, stroke: s.renk, "stroke-width": 1.5, "stroke-dasharray": "2 3" }));
  }
  alan.append(svg("polyline", { points: t.map((v, i) => `${X(v)},${Y(y[i])}`).join(" "), class: "seri-cizgi" }));

  const imlec = svg("g", { class: "imlec", visibility: "hidden" });
  const dikey = svg("line", { y1: m.ust, y2: H - m.a });
  const nokta = svg("circle", { r: 4 });
  imlec.append(dikey, nokta);
  alan.append(imlec);
  alan.onmousemove = (e) => {
    const k = alan.getBoundingClientRect();
    const tv = t0 + ((e.clientX - k.left) / k.width * W - m.s) / (W - m.s - m.u) * (t1 - t0);
    const i = enYakin(t, tv);
    if (i < 0) return;
    dikey.setAttribute("x1", X(t[i])); dikey.setAttribute("x2", X(t[i]));
    nokta.setAttribute("cx", X(t[i])); nokta.setAttribute("cy", Y(y[i]));
    imlec.setAttribute("visibility", "visible");
    const yakinUyari = uyarilar.filter((u) => Math.abs(u.t - t[i]) <= 1.5)
      .map((u) => `<br><b>${(SEVIYE[u.seviye] || SEVIYE.bilgi).ad} (${u.kod})</b> ${kacis(u.mesaj)}`).join("");
    ipucuGoster(e, `${sayi(t[i], 1)} sn: <b>${sayi(y[i], 1)} ${birim}</b> · ${modAdi(rapor.telemetri.mod[i])}${yakinUyari}`);
  };
  alan.onmouseleave = () => { imlec.setAttribute("visibility", "hidden"); ipucuGizle(); };
}

// ---------------------------------------------------------------- tablolar

function kaynakAdi(o) {
  if (o.tur === "senaryo") return "Deney paneli";
  if (o.tur === "gorev") return "Araç";
  if (o.tur === "uyari") return "İzleyici";
  if (o.kaynak === "izleyici") return "İzleyici";
  return o.giris === "ses" ? "Pilot (ses)" : o.metin ? "Pilot (yazı)" : "Pilot (düğme / harita)";
}

function olaylarYaz(r) {
  const tablo = $("olaylar");
  const ust = el("tr", {}, ...["Zaman", "Kaynak", "Söylenen / komut", "Sonuç", "Mesaj", "Kural", "Model"].map((b, i) => el("th", { sinif: i === 6 ? "sayi" : "" }, b)));
  const govde = r.olaylar.map((o) => {
    let sonuc;
    if (o.tur === "uyari") {
      const s = SEVIYE[o.seviye] || SEVIYE.bilgi;
      sonuc = el("span", { sinif: `rozet ${o.seviye}` }, `${s.simge} ${s.ad} ${o.kod}`);
    } else if (o.tur === "senaryo") {
      sonuc = el("span", { sinif: "rozet" }, "senaryo");
    } else if (o.tur === "gorev") {
      sonuc = el("span", { sinif: "rozet uygulandi" }, "✓ görev");
    } else {
      sonuc = el("span", { sinif: `rozet ${o.sonuc}` }, SONUC_ADLARI[o.sonuc] || o.sonuc);
    }
    const soylenen = o.metin ? `“${o.metin}”` : komutYazisi(o.komut);
    const mesaj = el("td", {}, o.mesaj || "");
    if (o.kanit_notu) mesaj.append(el("span", { sinif: "not" }, `uydurma yakalandı: ${o.kanit_notu}`));
    if (o.yedege_gecildi) mesaj.append(el("span", { sinif: "not" }, "internet modeli kullanılamadı → yerel model"));
    if (o.hizli_yol) mesaj.append(el("span", { sinif: "not" }, "acil komut: model beklenmedi"));
    return el("tr", {},
      el("td", { sinif: "sayi" }, o.t == null ? "—" : `${sayi(o.t, 1)} sn`),
      el("td", {}, kaynakAdi(o)),
      el("td", {}, soylenen),
      el("td", {}, sonuc),
      mesaj,
      el("td", {}, (o.kurallar || []).join(", ")),
      el("td", { sinif: "sayi" }, o.model_sure_s == null ? "" : `${sayi(o.model_sure_s, 1)} sn`),
    );
  });
  tablo.replaceChildren(el("thead", {}, ust), el("tbody", {}, ...govde));
}

const KURAL_ADLARI = {
  G1: "İrtifa sınırı", G2: "Evden uzaklık", G3: "Hedef yasak bölgede", G4: "Rota yasak bölgeden",
  G5: "Pil yetmiyor", G6: "Kalkış koşulu", G7: "Görüş / yağış", G8: "Durum tutarlılığı",
  G9: "Bina", G10: "Anlaşılmayan değer",
};
function kurallarYaz(r) {
  const satirlar = Object.entries(r.komutlar.kurallar);
  const tablo = $("kurallar");
  if (!satirlar.length) {
    tablo.replaceChildren(el("tbody", {}, el("tr", {}, el("td", {}, "Bu uçuşta hiçbir pilot komutu güvenlik kuralına takılmadı."))));
    return;
  }
  tablo.replaceChildren(
    el("thead", {}, el("tr", {}, el("th", {}, "Kural"), el("th", {}, "Anlamı"), el("th", { sinif: "sayi" }, "Kaç kez"))),
    el("tbody", {}, ...satirlar.map(([kod, n]) => el("tr", {}, el("td", {}, kod), el("td", {}, KURAL_ADLARI[kod] || ""), el("td", { sinif: "sayi" }, n)))),
  );
}

function telemetriYaz(r) {
  const T = r.telemetri;
  $("telemetri").replaceChildren(
    el("thead", {}, el("tr", {}, ...["Zaman (sn)", "Doğu (m)", "Kuzey (m)", "İrtifa (m)", "Pil (%)", "Mod"].map((b) => el("th", { sinif: "sayi" }, b)))),
    el("tbody", {}, ...T.t.map((t, i) => el("tr", {},
      ...[sayi(t, 1), sayi(T.x[i], 1), sayi(T.y[i], 1), sayi(T.irtifa[i], 1), sayi(T.pil[i], 1), modAdi(T.mod[i])].map((v) => el("td", { sinif: "sayi" }, v))))),
  );
}

// ---------------------------------------------------------------- CSV indirme

function csvIndir(ad, basliklar, satirlar) {
  const hucre = (v) => {
    // Türkçe Excel ondalık için virgül bekler: 38.2 → 38,2
    const m = v == null ? "" : typeof v === "number" ? String(v).replace(".", ",") : String(v);
    return /[;"\n]/.test(m) ? `"${m.replace(/"/g, '""')}"` : m;
  };
  // Türkçe Excel ; ayırıcı bekler; BOM ile Türkçe karakterler doğru açılır.
  const metin = "﻿" + [basliklar, ...satirlar].map((s) => s.map(hucre).join(";")).join("\r\n");
  const a = el("a", { href: URL.createObjectURL(new Blob([metin], { type: "text/csv;charset=utf-8" })), download: ad });
  document.body.append(a);
  a.click();
  a.remove();
}

$("csv-olaylar").addEventListener("click", () => {
  if (!rapor) return;
  csvIndir(rapor.ad.replace(".jsonl", "_olaylar.csv"),
    ["zaman_s", "kaynak", "metin", "komut", "komut_json", "sonuc", "mesaj", "kurallar", "model_sure_s", "uydurma_notu", "yerel_modele_gecis", "uyari_kodu", "seviye"],
    rapor.olaylar.map((o) => [o.t, kaynakAdi(o), o.metin, komutYazisi(o.komut), o.komut ? JSON.stringify(o.komut) : "", o.sonuc, o.mesaj,
      (o.kurallar || []).join(" "), o.model_sure_s, o.kanit_notu, o.yedege_gecildi ? "evet" : "", o.kod, o.seviye]));
});
$("csv-telemetri").addEventListener("click", () => {
  if (!rapor) return;
  const T = rapor.telemetri;
  csvIndir(rapor.ad.replace(".jsonl", "_telemetri.csv"), ["zaman_s", "dogu_m", "kuzey_m", "irtifa_m", "pil_yuzde", "mod", "havada"],
    T.t.map((t, i) => [t, T.x[i], T.y[i], T.irtifa[i], T.pil[i], T.mod[i], T.havada[i] ? 1 : 0]));
});
$("yazdir").addEventListener("click", () => window.print());

// ---------------------------------------------------------------- yükleme

async function raporYukle(ad) {
  const cevap = await fetch(`/api/kayitlar/${encodeURIComponent(ad)}`);
  if (!cevap.ok) return;
  rapor = await cevap.json();
  document.title = `Uçuş raporu ${ad} — İHA Pilot Asistanı`;
  oturumYaz(rapor.oturum);
  kartlarYaz(rapor);
  rotaCiz(rapor);
  grafikleriCiz();
  $("grafik-lejant").replaceChildren(lejantOgesi("var(--seri)", "Ölçülen değer"), ...uyariLejanti().map((s) => {
    s.lastChild.textContent = `${s.lastChild.textContent} anı (kesikli çizgi)`;
    return s;
  }));
  olaylarYaz(rapor);
  kurallarYaz(rapor);
  telemetriYaz(rapor);
  if (!document.documentElement.classList.contains("toplu-mod")) history.replaceState(null, "", `?kayit=${encodeURIComponent(ad)}`);
}

// ---------------------------------------------------------------- toplu PDF
// /rapor?toplu=1&bas=…&bit=… : seçilen günlerin uçuşları (eskiden yeniye) aynı rapor düzeninde arka
// arkaya dizilir, her biri yeni sayfadan başlar; sonra yazdırma penceresi açılır ("PDF olarak kaydet").
// Hiç pilot komutu olmayan oturumlar (açılıp kapanmış, uçuş yok) atlanır ve kapakta sayısı yazılır.
async function topluRapor(liste, bas, bit) {
  document.documentElement.classList.add("toplu-mod");
  if (bas && bit && bas > bit) [bas, bit] = [bit, bas];
  const gunde = liste.filter((k) => { const g = kayitGunu(k.ad); return g && g >= bas && g <= (bit || bas); }).reverse();
  const ucuslu = gunde.filter((k) => k.komut_sayisi > 0);
  const durum = $("toplu-durum"), kap = $("toplu-raporlar");
  durum.hidden = false;
  const gunYazi = (g) => g.split("-").reverse().join(".");
  const aralik = !bit || bit === bas ? gunYazi(bas) : `${gunYazi(bas)} – ${gunYazi(bit)}`;
  document.title = `Uçuş raporları ${aralik} — İHA Pilot Asistanı`;
  const kapak = el("section", { sinif: "toplu-kapak" },
    el("h1", {}, "Uçuş raporları"),
    el("p", {}, `${aralik} · ${ucuslu.length} uçuş`
      + (gunde.length > ucuslu.length ? ` (${gunde.length - ucuslu.length} uçuşsuz oturum atlandı)` : "")),
    el("ol", {}, ...ucuslu.map((k) => el("li", {},
      `${k.baslangic ? new Date(k.baslangic).toLocaleString("tr-TR") : k.ad} · ${k.model ?? "?"} · ${k.komut_sayisi} komut`))));
  kap.replaceChildren(kapak);
  if (!ucuslu.length) { durum.textContent = "Bu tarihlerde uçuş yok."; kap.hidden = false; $("icerik").hidden = true; return; }
  for (const [i, k] of ucuslu.entries()) {
    durum.textContent = `Raporlar hazırlanıyor… ${i + 1} / ${ucuslu.length}`;
    $("icerik").hidden = false;
    await raporYukle(k.ad);
    const kopya = $("icerik").cloneNode(true);
    kopya.removeAttribute("id");
    kopya.querySelectorAll("[id]").forEach((e) => { e.classList.add(`k-${e.id}`); e.removeAttribute("id"); });  // kimlik tekrarı olmasın, stil için sınıf kalsın
    kopya.querySelectorAll("details").forEach((e) => e.remove());       // telemetri tablosu PDF'e girmez
    const tarih = k.baslangic ? new Date(k.baslangic).toLocaleString("tr-TR") : k.ad;
    kap.append(el("section", { sinif: "toplu-rapor" }, el("h2", { sinif: "toplu-baslik" }, `Uçuş ${i + 1} / ${ucuslu.length} · ${tarih}`), kopya));
  }
  $("icerik").hidden = true;
  kap.hidden = false;
  document.title = `Uçuş raporları ${aralik} — İHA Pilot Asistanı`;   // PDF'in dosya adı buradan gelir
  durum.textContent = `${ucuslu.length} uçuş hazır. Yazdırma penceresinde "PDF olarak kaydet"i seçin.`;
  // ?yazdir=0: yazdırma penceresi açılmaz (otomatik PDF üretimi ve denemeler için)
  if (new URLSearchParams(location.search).get("yazdir") !== "0") setTimeout(() => window.print(), 400);
}

function grafikleriCiz() {
  if (!rapor) return;
  const uyarilar = rapor.olaylar.filter((o) => o.tur === "uyari");
  const ucusYok = rapor.telemetri.t.length < 2 || !rapor.telemetri.havada.some(Boolean);
  cizgiGrafik($("grafik-irtifa"), rapor.telemetri.t, rapor.telemetri.irtifa, "m", uyarilar, 0, ucusYok);
  cizgiGrafik($("grafik-pil"), rapor.telemetri.t, rapor.telemetri.pil, "%", uyarilar, undefined, ucusYok);
}
let boyutZamanlayici;
window.addEventListener("resize", () => {
  clearTimeout(boyutZamanlayici);
  boyutZamanlayici = setTimeout(grafikleriCiz, 150);
});
window.addEventListener("beforeprint", grafikleriCiz);

(async function baslat() {
  const liste = await (await fetch("/api/kayitlar")).json();
  const sec = $("kayit-sec");
  if (!liste.length) {
    $("bos").hidden = false;
    for (const b of document.querySelectorAll("main > section:not(.oturum)")) b.hidden = true;
    sec.disabled = true;
    return;
  }
  const parametre = new URLSearchParams(location.search);
  if (parametre.get("toplu")) { await topluRapor(liste, parametre.get("bas"), parametre.get("bit")); return; }
  const istenen = parametre.get("kayit");
  tarihSuzgeciKur(liste, sec);
  listeyiDoldur(liste, sec, istenen);
  sec.addEventListener("change", () => raporYukle(sec.value));
  await raporYukle(sec.value);
})();

// ---------------------------------------------------------------- tarihe göre süzme ve indirme
// Kaydın tarihi adının başından okunur (20261208_214901.jsonl → 2026-12-08), sunucuyla aynı kural.
const kayitGunu = (ad) => (/^(\d{4})(\d{2})(\d{2})_/.exec(ad) || []).slice(1).join("-") || null;

function tarihAraligi() {
  let bas = $("tarih-bas").value, bit = $("tarih-bit").value || bas;
  if (!bas) bas = bit;
  if (bas && bit && bas > bit) [bas, bit] = [bit, bas];
  return [bas, bit];
}

function listeyiDoldur(liste, sec, secilecek) {
  const [bas, bit] = tarihAraligi();
  const uygun = liste.filter((k) => { const g = kayitGunu(k.ad); return !bas || (g && g >= bas && g <= bit); });
  const onceki = secilecek || sec.value;
  sec.replaceChildren(...uygun.map((k) => {
    const tarih = k.baslangic ? new Date(k.baslangic).toLocaleString("tr-TR") : k.ad;
    return el("option", { value: k.ad }, `${tarih} · ${k.model ?? "?"} · ${k.komut_sayisi} komut`);
  }));
  if (uygun.some((k) => k.ad === onceki)) sec.value = onceki;
  sec.disabled = !uygun.length;
  $("tarih-sayi").textContent = bas ? `${uygun.length} kayıt` : `${liste.length} kayıt (tümü)`;
  $("tarih-indir").disabled = !uygun.length;
  $("tarih-pdf").disabled = !uygun.some((k) => k.komut_sayisi > 0);
  $("tarih-indir").title = bas ? "Seçilen tarihlerdeki bütün uçuşlar tek ZIP dosyasında"
    : "Önce bir tarih seçin; bütün kayıtlar için ilk ve son günü seçebilirsiniz";
  return uygun;
}

function tarihSuzgeciKur(liste, sec) {
  const gunler = liste.map((k) => kayitGunu(k.ad)).filter(Boolean).sort();
  for (const id of ["tarih-bas", "tarih-bit"]) {
    $(id).min = gunler[0] || "";
    $(id).max = gunler[gunler.length - 1] || "";
  }
  const degisti = () => {
    const uygun = listeyiDoldur(liste, sec);
    if (uygun.length && sec.value) raporYukle(sec.value);
  };
  $("tarih-bas").addEventListener("change", degisti);
  $("tarih-bit").addEventListener("change", degisti);
  $("tarih-temizle").addEventListener("click", () => { $("tarih-bas").value = ""; $("tarih-bit").value = ""; degisti(); });
  $("tarih-pdf").addEventListener("click", () => {
    const [bas, bit] = tarihAraligi();
    if (!bas) { $("tarih-bas").focus(); return; }
    window.open(`/rapor?toplu=1&bas=${bas}&bit=${bit}`, "_blank");
  });
  $("tarih-indir").addEventListener("click", () => {
    const [bas, bit] = tarihAraligi();
    if (!bas) { $("tarih-bas").focus(); return; }
    const csv = $("csv-ekle").checked ? "true" : "false";
    location.href = `/api/indir/kayitlar?bas=${bas}&bit=${bit}&csv=${csv}`;
  });
}

// Açık / koyu tema düğmesi (pilot ekranıyla aynı seçim; tarayıcıda saklanır)
(() => {
  const d = document.getElementById("tema-dugme");
  if (!d) return;
  const baslik = () => { d.title = document.documentElement.dataset.tema === "acik" ? "Koyu temaya geç" : "Açık temaya geç"; };
  d.addEventListener("click", () => {
    const acik = document.documentElement.dataset.tema !== "acik";
    if (acik) document.documentElement.dataset.tema = "acik"; else delete document.documentElement.dataset.tema;
    try { localStorage.setItem("tema", acik ? "acik" : "koyu"); } catch (e) { /* yalnız bu sayfada geçerli */ }
    baslik();
  });
  baslik();
})();
