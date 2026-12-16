// İHA Pilot Asistanı — pilot ekranı
// Koordinatlar: ev = (0, 0), x doğu (+), y kuzey (+), metre.
"use strict";

const MOD_ADLARI = {
  YERDE: "Yerde", KALKIS: "Kalkış", BEKLE: "Bekliyor",
  GIT: "Gidiyor", EVE_DON: "Eve dönüyor", INIS: "İniyor",
};
const EYLEM_ADLARI = { hiz: "Hız", kalk: "Kalkış", git: "Git", eve_don: "Eve dönüş", in: "İniş", yuksel: "Yüksel", alcal: "Alçal", dur: "Dur", devam: "Devam", iptal: "İptal" };

const durum = {
  harita: null,       // sunucudan gelen sabit harita bilgisi
  telemetri: null,    // son telemetri
  gecikme: null,      // ölçülmekte olan sesli komut gecikmesi (uçtan uca)
  iz: [],             // aracın geçtiği yerler
  secili: null,       // haritada tıklanan nokta
  mesgul: false,      // model düşünürken yeni komut gönderme
  yerHizi: null,      // m/s, ardışık telemetri konumlarından hesaplanır (sunucu hız göndermez)
  oncekiKonum: null,  // [x, y, zaman_s]
  sonUyari: null,     // { seviye, mesaj, zaman_s } — sistem durumu şeridi için
  okunmamisUyari: 0,  // başlıktaki zil
  gecmis: [],         // {z, irtifa, hiz, pil} saniyede bir, son 15 dk — telemetri grafiği
  grafikTuru: "irtifa",
  ucusBasi: null,     // bu uçuşun kalkış anı (zaman_s); üst çubuktaki uçuş süresi
  ucusSuresi: 0,
  sunucuBagli: false,
};

const YON_ADLARI = ["kuzeyden", "kuzeydoğudan", "doğudan", "güneydoğudan", "güneyden", "güneybatıdan", "batıdan", "kuzeybatıdan"];
const yonAdi = (derece) => YON_ADLARI[Math.round(((derece % 360) + 360) % 360 / 45) % 8];
const yonden = (derece) => { const y = yonAdi(derece); return y.charAt(0).toLocaleUpperCase("tr") + y.slice(1); };

const $ = (id) => document.getElementById(id);
const tuval = $("harita");
const ctx = tuval.getContext("2d");

// ------------------------------------------------------------------ harita

function olcek() {
  const r = durum.harita ? durum.harita.ev_yaricapi_m + 120 : 620;
  const w = tuval.clientWidth, h = tuval.clientHeight;
  return { s: Math.min(w, h) / (2 * r), cx: w / 2, cy: h / 2 };
}
function ekrana(x, y) {
  const o = olcek();
  return [o.cx + x * o.s, o.cy - y * o.s];
}
function dunyaya(px, py) {
  const o = olcek();
  return [(px - o.cx) / o.s, -(py - o.cy) / o.s];
}

function boyutla() {
  const oran = window.devicePixelRatio || 1;
  tuval.width = Math.round(tuval.clientWidth * oran);
  tuval.height = Math.round(tuval.clientHeight * oran);
  ctx.setTransform(oran, 0, 0, oran, 0, 0);
  ciz();
}

function ciz() {
  const w = tuval.clientWidth, h = tuval.clientHeight;
  ctx.clearRect(0, 0, w, h);
  if (!durum.harita) return;
  const H = durum.harita;
  const o = olcek();

  // Izgara: her 100 m
  ctx.lineWidth = 1;
  ctx.strokeStyle = "#16212c";
  ctx.fillStyle = "#4a5866";
  ctx.font = "10px system-ui";
  const sinir = Math.ceil((H.ev_yaricapi_m + 120) / 100) * 100;
  for (let v = -sinir; v <= sinir; v += 100) {
    const [x1] = ekrana(v, 0), [, y1] = ekrana(0, v);
    ctx.beginPath(); ctx.moveTo(x1, 0); ctx.lineTo(x1, h); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(0, y1); ctx.lineTo(w, y1); ctx.stroke();
  }
  // Ölçek çubuğu (100 m) ve kuzey oku
  ctx.strokeStyle = "#8b9bab"; ctx.fillStyle = "#8b9bab"; ctx.lineWidth = 2;
  ctx.beginPath(); ctx.moveTo(16, h - 16); ctx.lineTo(16 + 100 * o.s, h - 16); ctx.stroke();
  ctx.fillText("100 m", 16, h - 22);
  ctx.beginPath(); ctx.moveTo(w - 24, 40); ctx.lineTo(w - 24, 16); ctx.stroke();
  ctx.beginPath(); ctx.moveTo(w - 29, 22); ctx.lineTo(w - 24, 14); ctx.lineTo(w - 19, 22); ctx.fill();
  ctx.fillText("K", w - 28, 54);

  // Uçuş sınırı (ev yarıçapı)
  const [ex, ey] = ekrana(0, 0);
  ctx.setLineDash([6, 6]); ctx.strokeStyle = "#8b9bab"; ctx.lineWidth = 1;
  ctx.beginPath(); ctx.arc(ex, ey, H.ev_yaricapi_m * o.s, 0, 2 * Math.PI); ctx.stroke();
  ctx.setLineDash([]);

  // Yasak bölgeler
  for (const b of H.yasak_bolgeler) {
    ctx.beginPath();
    b.koseler.forEach(([x, y], i) => {
      const [px, py] = ekrana(x, y);
      i ? ctx.lineTo(px, py) : ctx.moveTo(px, py);
    });
    ctx.closePath();
    const kalabalik = b.tur === "kalabalik";
    ctx.fillStyle = kalabalik ? "rgba(240, 136, 62, 0.25)" : "rgba(248, 81, 73, 0.22)"; ctx.fill();
    ctx.strokeStyle = kalabalik ? "#f0883e" : "#f85149"; ctx.lineWidth = 1.5; ctx.stroke();
    const mx = b.koseler.reduce((t, k) => t + k[0], 0) / b.koseler.length;
    const my = b.koseler.reduce((t, k) => t + k[1], 0) / b.koseler.length;
    const [px, py] = ekrana(mx, my);
    ctx.fillStyle = kalabalik ? "#ffc58f" : "#ffb3ad"; ctx.font = "12px system-ui"; ctx.textAlign = "center";
    ctx.fillText(b.ad, px, py + 4); ctx.textAlign = "start";
  }

  // Bilinen yerler
  for (const [ad, [x, y]] of Object.entries(H.noktalar)) {
    const [px, py] = ekrana(x, y);
    ctx.fillStyle = "#b392f0";
    ctx.beginPath(); ctx.arc(px, py, 5, 0, 2 * Math.PI); ctx.fill();
    ctx.font = "12px system-ui"; ctx.fillText(ad, px + 8, py + 4);
  }

  // Güvenli iniş noktaları (otopilota toplanma noktası olarak da yazılır)
  for (const [x, y] of H.guvenli_inis_noktalari || []) {
    const [px, py] = ekrana(x, y);
    ctx.strokeStyle = "#3fb950"; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.arc(px, py, 9, 0, 2 * Math.PI); ctx.stroke();
  }

  // Ev
  ctx.fillStyle = "#3fb950";
  ctx.fillRect(ex - 7, ey - 7, 14, 14);
  ctx.fillStyle = "#0b1219"; ctx.font = "bold 11px system-ui"; ctx.fillText("H", ex - 4, ey + 4);

  // Seçili nokta
  if (durum.secili) {
    const [px, py] = ekrana(...durum.secili);
    ctx.strokeStyle = "#d29922"; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.moveTo(px - 8, py); ctx.lineTo(px + 8, py); ctx.moveTo(px, py - 8); ctx.lineTo(px, py + 8); ctx.stroke();
  }

  const t = durum.telemetri;
  if (!t) return;

  // İz
  if (durum.iz.length > 1) {
    ctx.strokeStyle = "rgba(78, 161, 255, 0.5)"; ctx.lineWidth = 2;
    ctx.beginPath();
    durum.iz.forEach(([x, y], i) => { const [px, py] = ekrana(x, y); i ? ctx.lineTo(px, py) : ctx.moveTo(px, py); });
    ctx.stroke();
  }

  // Hedefe çizgi
  const [ax, ay] = ekrana(t.x_m, t.y_m);
  if (t.hedef) {
    const [hx, hy] = ekrana(t.hedef[0], t.hedef[1]);
    ctx.setLineDash([4, 4]); ctx.strokeStyle = "#4ea1ff"; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(ax, ay); ctx.lineTo(hx, hy); ctx.stroke(); ctx.setLineDash([]);
  }

  // Araç
  ctx.fillStyle = t.havada ? "#4ea1ff" : "#6b7c8d";
  ctx.beginPath(); ctx.arc(ax, ay, 8, 0, 2 * Math.PI); ctx.fill();
  ctx.strokeStyle = "#e6edf3"; ctx.lineWidth = 2; ctx.stroke();
  ctx.fillStyle = "#e6edf3"; ctx.font = "12px system-ui";
  ctx.fillText(`${t.irtifa_m.toFixed(0)} m`, ax + 12, ay - 10);
}

// --------------------------------------------------------------- telemetri

function gorevMetni(g) {
  if (!g) return null;
  const ad = EYLEM_ADLARI[g.eylem] || g.eylem;
  if (g.hedef) return `${ad} (${g.hedef.x.toFixed(0)}, ${g.hedef.y.toFixed(0)})`;
  if (g.nokta_adi) return `${ad}: ${g.nokta_adi}`;
  if (g.irtifa_m) return `${ad} ${g.irtifa_m} m`;
  if (g.hiz_m_s != null) return `${ad} ${g.hiz_m_s} m/s`;
  return ad;
}

function telemetriGoster(t) {
  if (t.havada && !(durum.telemetri && durum.telemetri.havada)) durum.iz = [];
  if (t.havada) {
    const son = durum.iz[durum.iz.length - 1];
    if (!son || Math.hypot(son[0] - t.x_m, son[1] - t.y_m) > 1) durum.iz.push([t.x_m, t.y_m]);
  }
  durum.telemetri = t;
  gecikmeTelemetri(t);
  window.gercekHarita.telemetri(t, durum.iz);

  $("t-mod").textContent = MOD_ADLARI[t.mod] || t.mod;
  $("t-mod").parentElement.classList.toggle("havada", t.havada);
  $("t-irtifa").textContent = `${t.irtifa_m.toFixed(1)} m`;
  yerHiziGuncelle(t);
  gecmisEkle(t);
  ucusSuresiGuncelle(t);
  $("t-hiz").textContent = durum.yerHizi == null ? "—" : `${durum.yerHizi.toFixed(1)} m/s`;
  onizlemeGuncelle();   // araç hareket ettikçe seçili noktaya mesafe / süre / pil (saniyede en çok bir kez)
  $("t-seyir-hizi").textContent = t.seyir_hizi_m_s == null ? "" : `seyir ${+t.seyir_hizi_m_s.toFixed(1)} m/s`;
  // Hız kutusu: pilot değiştirmiyorsa o anki seyir hızını gösterir (sohbetten değişen hız da görünür).
  if (!durum.hizDuzenleniyor && t.seyir_hizi_m_s != null) $("hiz-deger").value = +t.seyir_hizi_m_s.toFixed(1);
  hizUygulaGuncelle();
  simgeleriGuncelle(durum.yerHizi || 0, t.pil_yuzde);
  pusulaGuncelle(t);
  const pil = $("t-pil");
  const pilRenk = t.pil_yuzde < 25 ? "var(--kirmizi)" : t.pil_yuzde < 40 ? "var(--sari)" : "";
  pil.textContent = `%${t.pil_yuzde.toFixed(0)}`;
  pil.style.color = pilRenk;
  const cubuk = $("pil-cubuk");
  cubuk.style.width = `${Math.max(0, Math.min(100, t.pil_yuzde))}%`;
  cubuk.style.background = pilRenk || "";
  ozetKartlari(t);
  const aktif = gorevMetni(t.aktif_gorev), bekleyen = gorevMetni(t.bekleyen_gorev);
  const kalan = aktif && t.hedef ? ` · ${Math.hypot(t.hedef[0] - t.x_m, t.hedef[1] - t.y_m).toFixed(0)} m kaldı` : "";
  $("t-gorev").textContent = aktif ? `${aktif}${kalan}` : bekleyen ? `Duraklatıldı: ${bekleyen}` : "Yok";
  $("t-gorev").title = $("t-gorev").textContent;
  guvenlikGoster(t.guvenlik || []);
  dugmeleriGuncelle(t);
  havaKaynagiGoster(t.hava_kaynagi);
  if (t.hava) {
    const h = t.hava;
    const yon = yonAdi(h.ruzgar_yonu_derece);
    const harf = ["K", "KD", "D", "GD", "G", "GB", "B", "KB"][Math.round(h.ruzgar_yonu_derece / 45) % 8];
    const gorus = `${(h.gorus_m / 1000).toFixed(1)} km`;
    // Rüzgârın GELDİĞİ yön ("K" yerine "Kuzeyden": pilot harfi gidiş yönü sanmasın, 16 Aralık).
    const ruzgar = $("s-ruzgar");
    ruzgar.textContent = `${h.ruzgar_kt.toFixed(0)} kt`;
    if (h.ruzgar_kt > 0) {
      const yonYazi = document.createElement("span");
      yonYazi.className = "ruzgar-yon";
      yonYazi.textContent = `${yonden(h.ruzgar_yonu_derece)} esiyor`;
      ruzgar.append(yonYazi);
    }
    $("s-ruzgar").title = h.ruzgar_kt > 0 ? `Rüzgâr ${h.ruzgar_kt.toFixed(0)} knot (≈${(h.ruzgar_kt * 0.514).toFixed(1)} m/s), ${yon} esiyor (${harf}).` : "Rüzgâr yok";
    $("s-gorus").textContent = gorus;
    $("s-yagis").textContent = `${h.yagis_mm_saat} mm/sa`;
    havaPaneli(h);
    $("t-hava").textContent = `Rüzgâr ${h.ruzgar_kt.toFixed(0)} kt ${h.ruzgar_kt > 0 ? yon : ""} · `
      + `görüş ${(h.gorus_m / 1000).toFixed(1)} km · yağış ${h.yagis_mm_saat} mm/sa`
      + (t.baglanti_var === false ? " · BAĞLANTI YOK" : "");
    $("t-hava").style.color = t.baglanti_var === false ? "var(--kirmizi)" : "";
  }
  $("s-sure").textContent = sureMetni(t.zaman_s);
  sistemDurumuGoster();
  ciz();
}

// ------------------------------------------------- telemetri geçmişi ve grafik
// Sunucu son 15 dk'yı saniyede bir tutar (/api/gecmis); sayfa açılınca alınır, sonra telemetriyle
// sürer. Grafik kayan penceredir: sağ kenar hep "şimdi", son 5 dk görünür.
// Sınır çizgileri: irtifada 120 m (G1), pilde eve dönüş sınırı (S1; yerdeyken kalkış için en az pil, G6).
const PENCERE_S = 300;
const GRAFIK = {
  irtifa: { alan: "irtifa", birim: "m", ust: (m) => Math.max(160, Math.ceil(m / 40) * 40), ondalik: 0 },
  hiz: { alan: "hiz", birim: "m/s", ust: (m) => Math.max(12, Math.ceil(m / 4) * 4), ondalik: 1 },
  pil: { alan: "pil", birim: "%", ust: () => 100, ondalik: 0 },
};

async function gecmisiYukle() {
  try {
    const g = await (await fetch("/api/gecmis")).json();
    if (Array.isArray(g) && g.length) durum.gecmis = g.concat(durum.gecmis.filter((o) => o.z > g[g.length - 1].z));
  } catch { /* geçmiş alınamazsa grafik şimdiden başlar */ }
  grafigiCiz();
}

function gecmisEkle(t) {
  const g = durum.gecmis, son = g[g.length - 1];
  if (son && t.zaman_s < son.z) g.length = 0;          // sunucu yeniden başladı
  if (!son || t.zaman_s - son.z >= 1) {
    g.push({ z: t.zaman_s, irtifa: t.irtifa_m, hiz: t.havada ? durum.yerHizi || 0 : 0, pil: t.pil_yuzde,
             pil_siniri: t.pil_siniri_yuzde });
    while (g.length && t.zaman_s - g[0].z > 900) g.shift();
    grafigiCiz();
  }
  // İrtifa kartındaki değişim: son 5 sn
  const once = [...g].reverse().find((o) => t.zaman_s - o.z >= 5);
  const d = once ? t.irtifa_m - once.irtifa : 0;
  const e = $("t-irtifa-degisim");
  e.textContent = Math.abs(d) >= 0.5 ? `${d > 0 ? "↑ +" : "↓ "}${d.toFixed(0)} m` : "";
  e.classList.toggle("dusus", d < 0);
}

function grafigiCiz() {
  const svg = $("telemetri-grafik"), tur = GRAFIK[durum.grafikTuru];
  // Çizim gerçek piksel boyutunda yapılır: yazılar küçülmez, grafik paneli doldurur.
  const W = Math.max(160, Math.round(svg.clientWidth)), H = Math.max(80, Math.round(svg.clientHeight));
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  const sol = 30, sag = 54, ust = 8, alt = 16;
  const pw = W - sol - sag, ph = H - ust - alt;
  const g = durum.gecmis;
  if (g.length < 2) {
    svg.innerHTML = `<text x="${W / 2}" y="${H / 2}" class="bos-yazi">Veri bekleniyor…</text>`;
    return;
  }
  const simdi = g[g.length - 1].z, bas = simdi - PENCERE_S;
  const ilk = Math.max(0, g.findIndex((o) => o.z >= bas) - 1);   // soldan taşan bir örnek: çizgi kenardan başlasın
  const gorunen = g.slice(ilk);
  const sinirlar = durum.harita || {};
  const enCok = tur.ust(Math.max(...gorunen.map((o) => o[tur.alan]), 0));
  const x = (z) => sol + (Math.max(z, bas) - bas) / PENCERE_S * pw;
  const y = (v) => ust + ph - (Math.min(Math.max(v, 0), enCok) / enCok) * ph;
  let s = "";
  for (let i = 0; i <= 4; i++) {
    const v = (enCok / 4) * i, yy = y(v).toFixed(1);
    s += `<line x1="${sol}" x2="${sol + pw}" y1="${yy}" y2="${yy}" class="eksen"/>`
      + `<text x="${sol - 4}" y="${+yy + 3}" class="eksen-yazi" text-anchor="end">${Math.round(v)}</text>`;
  }
  for (let dk = 5; dk >= 0; dk--) {
    const xx = x(simdi - dk * 60).toFixed(1);
    s += `<line x1="${xx}" x2="${xx}" y1="${ust}" y2="${ust + ph}" class="eksen dikey"/>`;
    if (dk === 4) continue;   // "5 dk önce" yazısına yapışmasın
    s += `<text x="${xx}" y="${H - 3}" class="eksen-yazi" text-anchor="${dk === 5 ? "start" : dk === 0 ? "end" : "middle"}">`
      + `${dk === 0 ? "şimdi" : dk === 5 ? "5 dk önce" : `${dk} dk`}</text>`;
  }
  // Sınır çizgileri
  if (durum.grafikTuru === "irtifa" && sinirlar.azami_irtifa_m) {
    const yy = y(sinirlar.azami_irtifa_m).toFixed(1);
    s += `<line x1="${sol}" x2="${sol + pw}" y1="${yy}" y2="${yy}" class="sinir kirmizi"/>`
      + `<text x="${sol + 4}" y="${+yy - 3}" class="sinir-etiket kirmizi">${sinirlar.azami_irtifa_m} m sınır</text>`;
  }
  if (durum.grafikTuru === "pil") {
    const parcalar = [];
    let parca = [];
    for (const o of gorunen) {
      if (o.pil_siniri == null) { if (parca.length) parcalar.push(parca); parca = []; continue; }
      parca.push(`${x(o.z).toFixed(1)},${y(o.pil_siniri).toFixed(1)}`);
    }
    if (parca.length) parcalar.push(parca);
    for (const p of parcalar) s += `<polyline points="${p.join(" ")}" class="sinir sari"/>`;
    const sonSinir = gorunen[gorunen.length - 1].pil_siniri;
    if (sonSinir != null) {
      s += `<text x="${sol + 4}" y="${(y(sonSinir) - 3).toFixed(1)}" class="sinir-etiket sari">`
        + `${g[g.length - 1].irtifa > 0.5 ? "eve dönüş sınırı" : "kalkış için en az"} %${Math.ceil(sonSinir)}</text>`;
    }
  }
  const noktalar = gorunen.map((o) => `${x(o.z).toFixed(1)},${y(o[tur.alan]).toFixed(1)}`);
  s += `<polygon class="alan" points="${x(gorunen[0].z).toFixed(1)},${y(0)} ${noktalar.join(" ")} ${x(simdi).toFixed(1)},${y(0)}"/>`;
  s += `<polyline class="cizgi" points="${noktalar.join(" ")}"/>`;
  // Son değer: sağ kenarın dışında, çizginin hizasında (çizginin üstüne binmez)
  const son = g[g.length - 1], sx = x(simdi), sy = y(son[tur.alan]);
  const ey = Math.min(Math.max(sy, ust + 7), ust + ph - 7);
  s += `<circle cx="${sx.toFixed(1)}" cy="${sy.toFixed(1)}" r="3" class="son-nokta"/>`
    + `<rect x="${(sx + 5).toFixed(1)}" y="${(ey - 8).toFixed(1)}" width="${sag - 7}" height="16" rx="8" class="son-etiket"/>`
    + `<text x="${(sx + 5 + (sag - 7) / 2).toFixed(1)}" y="${(ey + 3.5).toFixed(1)}" class="son-yazi">`
    + `${son[tur.alan].toFixed(tur.ondalik)} ${tur.birim}</text>`;
  svg.innerHTML = s;
}
window.addEventListener("resize", () => grafigiCiz());

document.querySelectorAll("[data-grafik]").forEach((d) => d.addEventListener("click", () => {
  durum.grafikTuru = d.dataset.grafik;
  document.querySelectorAll("[data-grafik]").forEach((b) => b.classList.toggle("etkin", b === d));
  grafigiCiz();
}));

// Üst çubuktaki uçuş süresi: bu uçuşta havada geçen süre (inince durur, yeni kalkışta sıfırlanır).
function ucusSuresiGuncelle(t) {
  if (t.havada && durum.ucusBasi === null) durum.ucusBasi = t.zaman_s;
  if (!t.havada) durum.ucusBasi = null;
  if (durum.ucusBasi !== null) durum.ucusSuresi = t.zaman_s - durum.ucusBasi;
  const s = Math.floor(durum.ucusSuresi);
  $("t-ucus-sure").textContent = [Math.floor(s / 3600), Math.floor(s / 60) % 60, s % 60]
    .map((n) => String(n).padStart(2, "0")).join(":");
}

// Pilot düğmeleri: o an işe yaramayan soluk olur, üstüne gelince (ve altta) nedeni yazar.
// Yalnız kolaylık içindir: her komut yine güvenlik katmanından geçer.
function dugmeDurumu(eylem, t) {
  const gorev = t.aktif_gorev || t.bekleyen_gorev;
  if (t.baglanti_var === false) return "Araçla bağlantı yok";
  switch (eylem) {
    case "kalk": return t.havada ? "Araç zaten havada" : null;
    case "dur": return t.havada ? null : "Araç yerde";
    case "devam": return t.bekleyen_gorev ? null : "Duraklatılmış görev yok";
    case "iptal": return gorev ? null : "İptal edilecek görev yok";
    case "eve_don": return !t.havada ? "Araç yerde" : t.mod === "EVE_DON" ? "Zaten eve dönülüyor" : null;
    case "in": return !t.havada ? "Araç yerde" : t.mod === "INIS" ? "Zaten iniliyor" : null;
    default: return null;
  }
}
const DUGME_IPUCU = { kalk: "Kalkış", dur: "Olduğu yerde dur (görev duraklar)", devam: "Duraklatılan göreve devam",
  iptal: "Görevi iptal et, olduğu yerde bekle", eve_don: "Eve dön ve in", in: "Olduğu yere in" };
function dugmeleriGuncelle(t) {
  document.querySelectorAll("[data-komut]").forEach((d) => {
    const neden = dugmeDurumu(d.dataset.komut, t);
    d.disabled = !!neden;
    d.title = neden ? `${DUGME_IPUCU[d.dataset.komut]}: ${neden}` : DUGME_IPUCU[d.dataset.komut];
  });
  $("kalk-azalt").disabled = $("kalk-artir").disabled = $("kalk-irtifa").disabled = t.havada;
  const notlar = { YERDE: "Araç yerde: kalkış irtifasını seçip Kalkış'a basın.",
    BEKLE: t.bekleyen_gorev ? "Görev duraklatıldı: Devam ya da İptal." : "Havada bekliyor: haritadan nokta seçin ya da sohbete yazın.",
    GIT: "Hedefe gidiyor: Dur ile duraklatabilirsiniz.", KALKIS: "Kalkıyor…",
    EVE_DON: "Eve dönüyor; varınca inecek.", INIS: "İniyor…" };
  $("dugme-notu").textContent = t.baglanti_var === false ? "Araçla bağlantı yok: otopilot kendi başına iner (S5)."
    : notlar[t.mod] || "";
}

// Güvenlik Durumu paneli: sunucunun her telemetride gönderdiği kural özeti (yalnız gösterir).
function guvenlikGoster(satirlar) {
  const liste = $("guvenlik-listesi");
  const anahtar = JSON.stringify(satirlar);
  if (liste.dataset.son === anahtar) return;
  liste.dataset.son = anahtar;
  liste.replaceChildren(...satirlar.map((s) => {
    const li = document.createElement("li");
    li.className = s.durum;
    li.title = `${s.ad} (${s.kodlar}): ${s.metin}`;
    li.innerHTML = '<i aria-hidden="true"></i><b></b><small></small><span></span>';
    li.querySelector("b").textContent = s.ad;
    li.querySelector("small").textContent = s.kodlar;
    li.querySelector("span").textContent = s.metin;
    return li;
  }));
  const kotu = satirlar.filter((s) => s.durum === "kotu").length;
  const uyari = satirlar.filter((s) => s.durum === "uyari").length;
  const ozet = $("guvenlik-ozet");
  ozet.textContent = kotu ? `${kotu} kural aşıldı` : uyari ? `${uyari} uyarı` : "Hepsi yolunda";
  ozet.className = kotu ? "kotu" : uyari ? "uyari" : "iyi";
}

// Hava panelinin sağ üstü: havanın nereden geldiği (canlı Open-Meteo ya da elle / deney).
// Open-Meteo verisi gösterildiği yerde kaynağa bağlantı verilmesi lisans gereği (CC BY 4.0).
function havaKaynagiGoster(k) {
  durum.havaKaynagi = k;
  const e = $("hava-kaynak");
  if (!k) return;
  let html, sinif = "";
  if (k.tur === "canli" && k.zaman) {
    const yas = k.yas_dk == null ? "" : k.yas_dk < 1 ? " · az önce" : ` · ${Math.round(k.yas_dk)} dk önce`;
    html = `Canlı · <a href="https://open-meteo.com/" target="_blank" rel="noopener">Open-Meteo.com</a>${yas}`;
    if (k.yas_dk > 30) sinif = "uyari";
  } else if (k.tur === "canli") {
    html = "Canlı hava alınamadı"; sinif = "uyari";
  } else {
    html = k.canli_var ? "Deney (elle girildi)" : "Elle (canlı hava kapalı)";
  }
  if (e.dataset.html !== html) { e.innerHTML = html; e.dataset.html = html; }
  e.className = sinif;
  const r = k.ruzgar_kt;
  e.title = r ? `Rüzgâr 10 m: ${r["10"]} kt · 80 m: ${r["80"]} kt · 120 m: ${r["120"]} kt. `
    + "Kurallar aracın irtifasındaki rüzgârı kullanır." + (k.hata ? ` Son hata: ${k.hata}` : "")
    : (k.hata ? `Son hata: ${k.hata}` : "Güvenlik kurallarının kullandığı hava");
  if (!k.canli_var) {
    $("d-hava-normal-yazi").textContent = "Hava Normal";
    $("d-hava-normal").title = "Havayı sakin yapar (rüzgâr 0, görüş 10 km, yağış 0)";
  }
  $("s-hamle").textContent = k.tur === "canli" && k.hamle_kt != null ? `${k.hamle_kt.toFixed(0)} kt` : "—";
  const g = k.tur === "canli" ? k.gokyuzu : null;
  $("s-sicaklik").textContent = g && g.sicaklik_c != null ? `${Math.round(g.sicaklik_c)} °C` : "—";
}

// Hava paneli: sistemin kullandığı hava ve uçuş sınırlarına göre karar.
function havaPaneli(h) {
  const s = (durum.harita && durum.harita.hava_sinirlari) || {};
  const sorunlar = [];
  if (s.azami_ruzgar_kt != null && h.ruzgar_kt > s.azami_ruzgar_kt) sorunlar.push(`rüzgâr > ${s.azami_ruzgar_kt} kt`);
  if (s.asgari_gorus_m != null && h.gorus_m < s.asgari_gorus_m) sorunlar.push(`görüş < ${s.asgari_gorus_m} m`);
  if (s.azami_yagis_mm_saat != null && h.yagis_mm_saat > s.azami_yagis_mm_saat) sorunlar.push(`yağış > ${s.azami_yagis_mm_saat} mm/sa`);
  const karar = $("hava-karar");
  karar.textContent = sorunlar.length ? `Sınır aşıldı: ${sorunlar.join(", ")}` : "Uçuşa uygun";
  karar.classList.toggle("uyari", sorunlar.length > 0);
  // Gökyüzü (Open-Meteo: bulut, gündüz, sıcaklık, hava kodu) yalnız canlı havada var; elle / deney havasında
  // eskisi gibi yalnız rüzgâr, görüş ve yağışa bakılır. Uçuşu etkileyenler (yağış, kar, sis, rüzgâr) önce gelir.
  const k = durum.havaKaynagi;
  const g = (k && k.tur === "canli" && k.gokyuzu) || {};
  const kod = g.hava_kodu;
  const kar = (kod >= 71 && kod <= 77) || kod === 85 || kod === 86
    || (h.yagis_mm_saat > 0 && g.sicaklik_c != null && g.sicaklik_c <= 0);
  const gece = g.gunduz === false;
  const tur = kar ? "kar" : h.yagis_mm_saat > 0 ? "yagmur" : (h.gorus_m < 3000 || kod === 45 || kod === 48) ? "sis"
    : h.ruzgar_kt >= 15 ? "ruzgar"
    : g.bulut_yuzde == null ? (gece ? "gece" : "parcali")
    : g.bulut_yuzde >= 70 ? "kapali" : gece ? (g.bulut_yuzde >= 30 ? "gece-bulutlu" : "gece")
    : g.bulut_yuzde >= 30 ? "parcali" : "acik";
  // Panel rengi: havaya göre hafif bir ışıma. Kırmızı yalnız sınır aşılınca (kenarlık), hava türü için değil.
  const soguk = g.sicaklik_c != null && g.sicaklik_c <= 0 && ["acik", "parcali", "kapali", "gece", "gece-bulutlu"].includes(tur);
  const panel = $("hava-simge").closest(".hava-panel");
  panel.dataset.gokyuzu = soguk ? "soguk" : tur;
  panel.classList.toggle("sinir-asildi", sorunlar.length > 0);
  panel.title = g.bulut_yuzde != null ? `Bulut %${Math.round(g.bulut_yuzde)}${gece ? " · gece" : " · gündüz"}`
    + " (simge ve renk için; kurallara girmez)" : "";
  if ($("hava-simge").dataset.tur === tur) return;
  $("hava-simge").dataset.tur = tur;
  const gunes = '<circle cx="22" cy="18" r="9" fill="#fbbf24" stroke="none"/><g stroke="#fbbf24" stroke-width="2.5"><path d="M22 3v4M22 29v4M7 18h4M33 18h4M11 7l3 3M30 26l3 3M11 29l3-3M30 10l3-3"/></g>';
  const bulut = '<path d="M18 40h30a9 9 0 0 0 0-18 13 13 0 0 0-25 2 8 8 0 0 0-5 16z" fill="#dbe7f3" stroke="none"/>';
  const kucukBulut = '<path d="M26 42h26a8 8 0 0 0 0-16 11 11 0 0 0-21 2 7 7 0 0 0-5 14z" fill="#cbd9e8" stroke="none" opacity=".9"/>';
  const ay = '<path d="M27 6a13 13 0 1 0 12 19A11 11 0 0 1 27 6z" fill="#e2e8f0" stroke="none"/><circle cx="46" cy="9" r="1.3" fill="#e2e8f0" stroke="none"/><circle cx="52" cy="17" r="1" fill="#e2e8f0" stroke="none"/>';
  const ciz = {
    acik: '<g transform="translate(10 6)">' + gunes + '</g>',
    parcali: gunes + kucukBulut,
    kapali: '<path d="M10 30h22a7 7 0 0 0 0-14 10 10 0 0 0-19 2 6 6 0 0 0-3 12z" fill="#94a3b8" stroke="none"/>' + bulut,
    gece: '<g transform="translate(6 6)">' + ay + '</g>',
    "gece-bulutlu": ay + kucukBulut,
    kar: bulut + '<g fill="#e0f2fe" stroke="none"><circle cx="24" cy="45" r="1.8"/><circle cx="33" cy="47" r="1.8"/><circle cx="42" cy="45" r="1.8"/></g>',
    ruzgar: bulut + '<g stroke="#7dd3fc" stroke-width="2.5"><path d="M4 30h14M8 36h12M2 24h10"/></g>',
    sis: bulut + '<g stroke="#94a3b8" stroke-width="2.5"><path d="M10 44h44M16 48h32"/></g>',
    yagmur: bulut + '<g stroke="#60a5fa" stroke-width="2.5"><path d="M24 44l-3 4M34 44l-3 4M44 44l-3 4"/></g>',
  };
  $("hava-simge").innerHTML = ciz[tur];
}

// Başlıktaki zil: okunmamış uyarı sayısı (S1–S5, bilgi düzeyi hariç).
function zilGoster() {
  const n = durum.okunmamisUyari, e = $("zil-sayi");
  e.hidden = n === 0; e.textContent = n > 9 ? "9+" : String(n);
}
// Zile basınca uyarı geçmişi açılır: saat, kural, ne oldu ve izleyicinin kendi başına ne yaptığı.
// Liste sunucuda tutulur (sayfa yenilense de kaybolmaz); "görüldü" zamanı tarayıcıda saklanır.
const goruldu = () => Number(localStorage.getItem("uyariGoruldu") || 0);

async function uyarilariYukle() {
  try {
    const liste = await (await fetch("/api/uyarilar")).json();
    durum.uyariGecmisi = liste;
    durum.okunmamisUyari = liste.filter((u) => u.seviye !== "bilgi" && u.zaman > goruldu()).length;
    zilGoster();
    if (!$("uyari-listesi").hidden) uyariListesiCiz();
  } catch { /* sunucu yoksa zil boş kalır */ }
}

function uyariListesiCiz() {
  const ol = $("uyari-satirlari"), sinir = durum.uyariListesiAcilis || 0;
  ol.replaceChildren();
  const liste = (durum.uyariGecmisi || []).slice().reverse();
  if (!liste.length) {
    const li = document.createElement("li");
    li.innerHTML = '<span class="u-bos">Bu oturumda uyarı yok. Sürekli izleyici pil, hava, yasak bölge ve bağlantıyı izliyor.</span>';
    ol.append(li);
    return;
  }
  for (const u of liste) {
    const li = document.createElement("li");
    li.className = `${u.seviye}${u.zaman > sinir && u.seviye !== "bilgi" ? " yeni" : ""}`;
    const saat = new Date(u.zaman * 1000).toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" });
    const parca = (sinif, yazi) => { const e = document.createElement("span"); e.className = sinif; e.textContent = yazi; return e; };
    li.append(parca("u-saat", saat), parca("u-kod", u.kod), parca("u-mesaj", u.mesaj));
    li.title = SEVIYE_ADLARI[u.seviye] || u.seviye;
    if (u.yapilan) li.append(parca("u-yapilan", `→ ${u.yapilan}`));
    ol.append(li);
  }
}

function uyariListesiAc(ac) {
  const kutu = $("uyari-listesi");
  kutu.hidden = !ac;
  $("zil").setAttribute("aria-expanded", String(ac));
  if (!ac) return;
  durum.uyariListesiAcilis = goruldu();          // açılmadan önce görülmemişler vurgulu kalsın
  localStorage.setItem("uyariGoruldu", String(Date.now() / 1000));
  durum.okunmamisUyari = 0; zilGoster();
  uyariListesiCiz();
  uyarilariYukle();
}

// Açık / koyu tema: düğme değiştirir, seçim tarayıcıda saklanır (sayfa başındaki küçük betik yüklerken uygular)
function temaUygula(acik) {
  if (acik) document.documentElement.dataset.tema = "acik"; else delete document.documentElement.dataset.tema;
  $("tema-dugme").title = acik ? "Koyu temaya geç" : "Açık temaya geç";
  try { localStorage.setItem("tema", acik ? "acik" : "koyu"); } catch (e) { /* saklanamazsa yalnız bu oturumda geçerli */ }
}
$("tema-dugme").addEventListener("click", () => temaUygula(document.documentElement.dataset.tema !== "acik"));
if (document.documentElement.dataset.tema === "acik") $("tema-dugme").title = "Koyu temaya geç";

$("zil").addEventListener("click", (e) => { e.stopPropagation(); uyariListesiAc($("uyari-listesi").hidden); });
$("uyari-listesi").addEventListener("click", (e) => e.stopPropagation());
document.addEventListener("click", () => { if (!$("uyari-listesi").hidden) uyariListesiAc(false); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("uyari-listesi").hidden) uyariListesiAc(false); });

// Yer hızı: sunucu hız göndermez; ardışık iki telemetrinin konum farkı / zaman farkı (yumuşatılmış).
// Hız ibresi (0–10 m/s → soldan sağa 180°) ve pil simgesinin doluluğu (iç yükseklik 13 birim)
const HIZ_OLCEK_M_S = 10;
function simgeleriGuncelle(hiz, pilYuzde) {
  const oran = Math.max(0, Math.min(1, hiz / HIZ_OLCEK_M_S));
  $("hiz-ibre").style.transform = `rotate(${(oran * 180).toFixed(1)}deg)`;
  $("hiz-yay").setAttribute("stroke-dasharray", `${(oran * 100).toFixed(1)} 100`);
  const p = Math.max(0, Math.min(100, pilYuzde ?? 0)) / 100, h = 13 * p;
  const dolu = $("pil-dolu");
  dolu.setAttribute("height", h.toFixed(2));
  dolu.setAttribute("y", (19 - h).toFixed(2));
  dolu.classList.toggle("dusuk", pilYuzde < 40 && pilYuzde >= 25);
  dolu.classList.toggle("kritik", pilYuzde < 25);
}

// Pusula ibresi gidiş yönüne döner (en kısa yoldan, 350°→10° gibi geçişte tur atmaz).
// Yerdeyken ya da hiç ilerlemediyse kuzeyi gösterir; havada beklerken son yönde soluk kalır.
const YON_KISA = ["K", "KD", "D", "GD", "G", "GB", "B", "KB"];
function pusulaGuncelle(t) {
  const yon = t.havada && durum.gidisYonu != null ? durum.gidisYonu : 0;
  const onceki = durum.pusulaAcisi ?? 0;
  const fark = ((yon - onceki) % 360 + 540) % 360 - 180;
  durum.pusulaAcisi = onceki + fark;
  $("pusula-ibre").style.transform = `rotate(${durum.pusulaAcisi.toFixed(1)}deg)`;
  const ilerliyor = t.havada && (durum.yerHizi || 0) > 0.5 && durum.gidisYonu != null;
  $("pusula").classList.toggle("duruyor", !ilerliyor);
  $("pusula-yon").textContent = ilerliyor ? `${YON_KISA[Math.round(yon / 45) % 8]} ${Math.round(yon)}°` : "";
  $("pusula-yon").hidden = !ilerliyor;
}

function yerHiziGuncelle(t) {
  const o = durum.oncekiKonum;
  durum.oncekiKonum = [t.x_m, t.y_m, t.zaman_s];
  if (!t.havada) { durum.yerHizi = 0; return; }
  if (!o || t.zaman_s <= o[2]) return;
  const dx = t.x_m - o[0], dy = t.y_m - o[1];
  const v = Math.hypot(dx, dy) / (t.zaman_s - o[2]);
  // Gidiş yönü (0° = kuzey, saat yönünde); yalnız gerçekten ilerlerken güncellenir
  if (v > 0.5) durum.gidisYonu = (Math.atan2(dx, dy) * 180 / Math.PI + 360) % 360;
  durum.yerHizi = durum.yerHizi == null ? v : 0.6 * v + 0.4 * durum.yerHizi;
}

// Alt şeritteki saat: bilgisayarın saati.
function saatiGoster() {
  const simdi = new Date();
  $("s-zaman").textContent = simdi.toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" });
  $("s-tarih").textContent = simdi.toLocaleDateString("tr-TR");
}
saatiGoster();
setInterval(saatiGoster, 10000);

// Sol menü: "Deney" deney panelini açar; "Yardım" örnek komutları gösterir.
$("menu-deney").addEventListener("click", () => {
  $("kontrol-paneli").open = true;
  sekmeAc("deney");
  $("kontrol-paneli").scrollIntoView({ behavior: "smooth", block: "start" });
});
// Harita üstü: bilgi kutusu (seçili nokta, hava sahası notu), tam ekran, konum arama
$("harita-bilgi").addEventListener("click", () => { $("harita-bilgi-kutusu").hidden = !$("harita-bilgi-kutusu").hidden; });
$("tam-ekran").addEventListener("click", () => {
  const kap = document.querySelector(".harita-alani");
  if (document.fullscreenElement) document.exitFullscreen(); else if (kap.requestFullscreen) kap.requestFullscreen();
});
document.addEventListener("fullscreenchange", () => setTimeout(() => {
  boyutla(); window.gercekHarita.boyutYenile();
}, 100));
// Konum arama: bilinen yerlerden birini bulur (tam ad, adın başı ya da içinde geçen; büyük/küçük harf fark etmez),
// seçer ve haritayı oraya götürür. Bulamazsa kutuda kısa bir not gösterir.
const ARA_IPUCU = "Konum ara…";
let araNotuSayaci = null;
function araNotu(yazi, hata) {
  const k = $("nokta-ara");
  k.placeholder = yazi;
  k.closest(".konum-ara").classList.toggle("hata", !!hata);
  k.closest(".konum-ara").classList.add("not-var");
  clearTimeout(araNotuSayaci);
  araNotuSayaci = setTimeout(() => { k.placeholder = ARA_IPUCU; k.closest(".konum-ara").classList.remove("hata", "not-var"); }, 3500);
}
function konumAra(metin) {
  const ad = metin.trim().toLocaleLowerCase("tr-TR");
  if (!ad || !durum.harita) return;
  const yerler = Object.entries(durum.harita.noktalar);
  const kucuk = (n) => n.toLocaleLowerCase("tr-TR");
  const bulunan = yerler.find(([n]) => kucuk(n) === ad) || yerler.find(([n]) => kucuk(n).startsWith(ad))
    || yerler.find(([n]) => kucuk(n).includes(ad));
  $("nokta-ara").value = "";
  if (!bulunan) {
    araNotu(`"${metin.trim()}" bulunamadı · ${yerler.map(([n]) => n).join(", ")}`, true);
    return;
  }
  const [isim, [x, y]] = bulunan;
  noktaSec(Math.round(x), Math.round(y));
  window.gercekHarita.odakla(x, y);
  araNotu(`${isim} seçildi · "Seçili noktaya git" ile uçabilirsiniz`, false);
}
$("nokta-ara").addEventListener("change", (e) => konumAra(e.target.value));
$("nokta-ara").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); konumAra(e.target.value); } });
// Kalkış irtifası: − / + 5 m (5–120 m); kutuya elle de yazılabilir.
function kalkIrtifasi(degisim) {
  const k = $("kalk-irtifa");
  const v = Math.round((Number(k.value) || 30) / 5) * 5 + degisim;
  k.value = Math.min(120, Math.max(5, v));
}
$("kalk-azalt").addEventListener("click", () => kalkIrtifasi(-5));
$("kalk-artir").addEventListener("click", () => kalkIrtifasi(5));

// Seyir hızı: − / + 1 m/s (2–10). Gerçek yer kontrol yazılımlarında olduğu gibi değer seçilir, düğmeyle
// gönderilir (Mission Planner "Change Speed"); her zaman sormaz, varsayılan 5 m/s.
function hizUygulaGuncelle() {
  const t = durum.telemetri, v = Number($("hiz-deger").value);
  const ayni = t && t.seyir_hizi_m_s != null && Math.abs(v - t.seyir_hizi_m_s) < 0.05;
  if (ayni) durum.hizDuzenleniyor = false;
  $("hiz-uygula").disabled = !(v > 0) || ayni || !t || t.baglanti_var === false;
  $("hiz-uygula").textContent = ayni || !(v > 0) ? "Hızı değiştir" : `Hızı ${v} m/s yap`;
}
function hizKutusu(degisim) {
  const k = $("hiz-deger");
  k.value = Math.min(10, Math.max(2, Math.round(Number(k.value) || 5) + degisim));
  durum.hizDuzenleniyor = true;
  hizUygulaGuncelle();
}
$("hiz-azalt").addEventListener("click", () => hizKutusu(-1));
$("hiz-artir").addEventListener("click", () => hizKutusu(1));
$("hiz-deger").addEventListener("input", () => { durum.hizDuzenleniyor = true; hizUygulaGuncelle(); });
$("hiz-uygula").addEventListener("click", () => {
  const v = Number($("hiz-deger").value);
  durum.hizDuzenleniyor = false;   // reddedilirse kutu yine o anki hızı gösterir
  dogrudanGonder({ eylem: "hiz", hiz_m_s: v }, `[Hız ${v} m/s]`);
});

// Kontrol paneli sekmeleri: Kontrol (pilot) | Deney (kriz senaryoları)
// Üst sıradaki üç kart: kalan uçuş süresi, eve dönüş, güvenlik sayacı (hepsi sunucudan gelir).
const KURAL_KISA = {
  G1: "İrtifa sınırı dışında", G2: "Uçuş alanı dışına çıkıyor", G3: "Yasak bölgenin içinde",
  G4: "Rota yasak bölgeden geçiyor", G5: "Pil gidip dönmeye yetmez", G6: "Kalkışa uygun değil",
  G7: "Görüş ya da yağış uygun değil", G8: "Araç durumu uygun değil", G9: "Rotada yüksek bina var",
  G10: "Komut eksik ya da geçersiz", G11: "Hız uygun değil", G12: "İniş yeri uygun değil",
};

function ozetKartlari(t) {
  const kalan = $("t-kalan-ucus");
  kalan.classList.toggle("soluk", !t.havada);
  if (!t.havada) kalan.textContent = t.pil_siniri_yuzde != null && t.pil_yuzde < t.pil_siniri_yuzde ? "Pil yetersiz" : "Kalkışa hazır";
  else if (t.kalan_ucus_dk == null) kalan.textContent = "ölçülüyor";
  else if (t.kalan_ucus_dk <= 0) kalan.textContent = "Eve dön!";
  else kalan.textContent = t.kalan_ucus_dk < 1 ? "< 1 dk" : `≈ ${Math.round(t.kalan_ucus_dk)} dk`;
  kalan.style.color = !t.havada && kalan.textContent === "Pil yetersiz" ? "var(--sari)"
    : t.havada && t.kalan_ucus_dk != null && t.kalan_ucus_dk <= 0 ? "var(--kirmizi)"
    : t.havada && t.kalan_ucus_dk != null && t.kalan_ucus_dk < 3 ? "var(--sari)" : "";
  // Alttaki küçük satır: aynı harcama hızıyla pilin tamamen bitmesine kalan süre
  const bitim = t.pil_bitimine_dk;
  $("t-pil-bitimi").textContent = t.havada && bitim != null
    ? (bitim < 1 ? "pil bitimine < 1 dk" : `pil bitimine ≈ ${Math.round(bitim)} dk`) : "";

  const eve = t.eve_donus, eveYazi = $("t-eve-donus"), evePil = $("t-eve-pil");
  eveYazi.classList.toggle("soluk", !t.havada);
  if (!t.havada) {
    eveYazi.textContent = "Evde";
    evePil.textContent = "";
  } else if (!eve) {
    eveYazi.textContent = "—";
    evePil.textContent = "rüzgâr çok sert";
  } else {
    const s = Math.round(eve.sure_s);
    eveYazi.textContent = s < 90 ? `≈ ${s} sn` : `≈ ${Math.round(s / 60)} dk`;
    evePil.textContent = `%${Math.ceil(eve.pil_yuzde)} pil`;
  }

  const k = t.komut_sayaci;
  if (!k) return;
  const kurallar = Object.entries(k.kurallar || {}).map(([kod, n]) => `${kod}: ${n}`).join(", ");
  const ozet = `Bu oturumda pilottan ${k.komut} komut geldi; güvenlik katmanı ${k.engellenen} tanesini engelledi`
    + (kurallar ? ` (${kurallar})` : "") + `. İzleyici kendiliğinden ${k.otomatik} kez müdahale etti.`;
  const karar = $("t-son-karar"), baslik = $("t-son-komut"), s = k.son, dugme = $("oneri-uygula");
  // Öneri ya reddedilen son komuttan ya da izleyiciden (S4 dolaşan rota) gelir.
  const oneri = t.bekleyen_oneri && s && (s.tur === "reddedildi" || t.bekleyen_oneri.rota.length > 1)
    ? t.bekleyen_oneri : null;
  dugme.hidden = !oneri;
  if (oneri) {
    const dolasma = oneri.rota && oneri.rota.length > 1;
    // Düğme neyi onaylattığını söyler ("Öneriyi uygula" yazınca pilot neyi onayladığını bilmeden basabiliyordu).
    dugme.textContent = dolasma ? "Güvenli rotayı uygula" : `Uygula: ${gorevMetni(oneri.komut) || "öneri"}`;
    dugme.title = dolasma
      ? `Haritadaki yeşil rota: ${oneri.rota.map(([x, y]) => `(${x.toFixed(0)}, ${y.toFixed(0)})`).join(" → ")}. `
        + "Her ayak yine güvenlik denetiminden geçer."
      : `Güvenlik katmanının önerisi: ${gorevMetni(oneri.komut) || oneri.komut.eylem} (yine güvenlik denetiminden geçer)`;
  }
  if (!s) {
    karar.textContent = "Henüz komut yok";
    karar.className = "soluk";
    baslik.textContent = "Son karar";
    $("guvenlik-kart").title = ozet;
    return;
  }
  const komut = s.komut ? (gorevMetni(s.komut) || s.komut.eylem) : null;
  const kodlar = (s.kurallar || []).join(" ");
  // Neden kısaysa olduğu gibi ("500 m istendi, sınır 120 m"), uzunsa kuralın kısa adı; tam cümle ipucunda.
  const tamNeden = (s.mesaj || "").split(/[.;]/)[0].trim();
  const sade = tamNeden.length <= 30 ? tamNeden : (KURAL_KISA[(s.kurallar || [])[0]] || "Güvenlik engeli");
  // Büyük yazı: kabul edildiyse "Uygulandı", reddedildiyse nedeni (güvenlik katmanının kendi cümlesi).
  const SONUC = {
    uygulandi: ["Uygulandı", "iyi", "Uygulandı"],
    reddedildi: [sade || "Reddedildi", "uyari", "Reddedildi"],
    model_reddi: ["Model reddetti", "uyari", "Reddedildi"],
    anlasilamadi: ["Anlaşılamadı", "soluk", "Sonuç"],
    soru: ["Model soru sordu", "soluk", "Sonuç"],
  };
  const [yazi, sinif, etiket] = SONUC[s.tur] || [s.tur, "", "Sonuç"];
  karar.textContent = yazi;
  karar.className = sinif;
  baslik.textContent = komut ? `${etiket} · ${komut}` : "Son karar";
  $("guvenlik-kart").title = (s.metin ? `Pilot: "${s.metin}"\n` : "")
    + (s.mesaj ? `Sonuç: ${s.mesaj}${kodlar ? ` (kural ${kodlar})` : ""}\n\n` : "") + ozet;
}

// Son karar kartındaki "Öneriyi uygula": sohbete "evet" yazmakla aynı (sohbette görünür, kayda geçer).
$("oneri-uygula").addEventListener("click", () => {
  if (durum.mesgul) return;
  $("oneri-uygula").hidden = true;
  metinGonder("evet");
});

function sekmeAc(ad) {
  document.querySelectorAll("[data-sekme]").forEach((b) => {
    const etkin = b.dataset.sekme === ad;
    b.classList.toggle("etkin", etkin);
    b.setAttribute("aria-selected", etkin);
  });
  $("sekme-kontrol").hidden = ad !== "kontrol";
  $("sekme-deney").hidden = ad !== "deney";
}
document.querySelectorAll("[data-sekme]").forEach((b) => b.addEventListener("click", () => sekmeAc(b.dataset.sekme)));
function yardimGoster(acik) {
  $("yardim-kutusu").hidden = !acik;
  $("menu-yardim").setAttribute("aria-expanded", String(acik));
  $("menu-yardim").classList.toggle("etkin", acik);
}
$("menu-yardim").addEventListener("click", () => yardimGoster($("yardim-kutusu").hidden));
$("yardim-kapat").addEventListener("click", () => yardimGoster(false));
document.addEventListener("keydown", (e) => { if (e.key === "Escape") yardimGoster(false); });

function sureMetni(sn) {
  const s = Math.max(0, Math.floor(sn)), dk = Math.floor(s / 60);
  return dk >= 60 ? `${Math.floor(dk / 60)} sa ${dk % 60} dk` : `${dk} dk ${s % 60} sn`;
}

// Sistem durumu şeridi: sunucu bağlantısı, araç bağlantısı ve son 60 sn içindeki uyarı.
function sistemDurumuGoster() {
  const t = durum.telemetri, u = durum.sonUyari;
  let sinif = "iyi", metin = "Araçla bağlantı var · uyarı yok";
  const yeniUyari = u && t && t.zaman_s - u.zaman_s < 60;
  if (!durum.sunucuBagli) { sinif = "kotu"; metin = "Sunucuya bağlantı yok"; }
  else if (t && t.baglanti_var === false) { sinif = "kotu"; metin = "Araçla bağlantı yok"; }
  else if (yeniUyari && u.seviye === "kritik") { sinif = "kotu"; metin = `Kritik uyarı (${u.kod})`; }
  else if (yeniUyari && u.seviye === "uyari") { sinif = "uyari"; metin = `Uyarı (${u.kod})`; }
  $("s-isik").className = `s-isik ${sinif}`;
  const kisa = { iyi: "Hazır", uyari: "Uyarı", kotu: metin.includes("bağlantı yok") ? "Bağlantı yok" : "Kritik" };
  $("s-durum").textContent = kisa[sinif];
  $("s-durum").parentElement.title = metin;
}

function telemetriBaglan() {
  const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`);
  const rozet = $("baglanti");
  ws.onopen = () => { rozet.textContent = "Bağlı"; rozet.className = "rozet iyi"; durum.sunucuBagli = true; sistemDurumuGoster(); };
  ws.onmessage = (e) => {
    const m = JSON.parse(e.data);
    if (m.tur === "telemetri") telemetriGoster(m);
    else if (m.tur === "uyari") uyariGoster(m);
    else if (m.tur === "gorev") { konsolaYaz("gorev", "Araç:", m.mesaj); seslendir(m.mesaj); }
    else if (m.tur === "harita") haritayiYenile();
    else if (m.tur === "model") modelMenusunuYenile();
  };
  ws.onclose = () => {
    rozet.textContent = "Bağlantı yok"; rozet.className = "rozet kotu";
    durum.sunucuBagli = false; sistemDurumuGoster();
    setTimeout(telemetriBaglan, 2000);
  };
}

// ------------------------------------------------------------------ konsol

function satirOlustur(sinif, kim, metin, ek, oneri) {
  const satir = document.createElement("div");
  satir.className = `satir ${sinif}`;
  const k = document.createElement("span"); k.className = "kim"; k.textContent = kim;
  satir.append(k, document.createTextNode(metin));
  if (ek) { const e = document.createElement("span"); e.className = "ek"; e.textContent = ek; satir.append(e); }
  if (oneri) { const o = document.createElement("span"); o.className = "oneri"; o.textContent = `Öneri: ${oneri}`; satir.append(o); }
  return satir;
}

function konsolaYaz(...bilgi) {
  const satir = satirOlustur(...bilgi);
  const konsol = $("konsol");
  konsol.append(satir);
  konsol.scrollTop = konsol.scrollHeight;
  return satir;
}

// Cevap, kendi komutunun hemen altındaki yer tutucunun yerine yazılır.
// Böylece art arda gönderilen komutlarda cevaplar karışmaz.
function yanitYaz(y, yerTutucu) {
  const ek = [
    y.kurallar.length ? y.kurallar.join(", ") : null,
    y.kanit_notu ? `uydurma yakalandı: ${y.kanit_notu}` : null,
    y.duzeltme_notu ? `Türkçe ek denetimi: ${y.duzeltme_notu}` : null,
    y.yedege_gecildi ? `internet modeli kullanılamadı: ${y.yedek_nedeni || "?"} → yerel model (${y.model})` : null,
    y.hizli_yol ? (y.model === "kural" ? "kural ile anlaşıldı: model beklenmedi" : "acil komut: model beklenmedi") : (y.model_sure_s != null ? `${y.model_sure_s.toFixed(1)} sn` : null),
  ].filter(Boolean).join(" · ");
  const satir = satirOlustur(y.tur, "Asistan:", y.mesaj, ek, y.alternatif);
  seslendir(y.alternatif ? `${y.mesaj} Öneri: ${y.alternatif}` : y.mesaj);
  if (y.oneri_var) {
    // Öneri: pilot "evet" diyebilir ya da bu düğmelere basabilir.
    const kutu = document.createElement("span");
    kutu.className = "oneri-dugmeleri";
    for (const [yazi, cevap] of [["Evet, uygula", "evet"], ["Hayır", "hayır"]]) {
      const d = document.createElement("button");
      d.textContent = yazi;
      d.addEventListener("click", () => { kutu.remove(); metinGonder(cevap); });
      kutu.append(d);
    }
    satir.append(kutu);
  }
  yerTutucu.replaceWith(satir);
}

function hataYaz(h, yerTutucu) {
  yerTutucu.replaceWith(satirOlustur("reddedildi", "Hata:", h.message));
}

async function gonder(adres, govde) {
  const cevap = await fetch(adres, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(govde),
  });
  if (!cevap.ok) throw new Error(`Sunucu hatası (${cevap.status})`);
  return cevap.json();
}

function mesgulYap(evet) {
  durum.mesgul = evet;
  $("komut-metni").disabled = evet;
  document.querySelector('#komut-formu button[type="submit"]').disabled = evet;
  $("ses-dugmesi").disabled = evet || !tanimaSinifi();
}

// ------------------------------------------------------- sesli komut (A7)
// Tarayıcının konuşma tanıması (Web Speech API, Türkçe). Chrome ve Edge'de çalışır.
// Ses, tanıma için tarayıcı şirketinin sunucusuna gider: internet gerekir
// (TASARIM.md karar 3; tezde sınırlılık olarak yazılacak).

const SES_HATALARI = {
  "not-allowed": "Mikrofon izni verilmedi. Adres çubuğundaki simgeden mikrofona izin verin.",
  "service-not-allowed": "Mikrofon izni verilmedi. Adres çubuğundaki simgeden mikrofona izin verin.",
  "network": "Konuşma tanıma için internet bağlantısı gerekiyor.",
  "no-speech": "Ses algılanmadı, lütfen tekrar deneyin.",
  "audio-capture": "Mikrofon bulunamadı.",
  "aborted": "Dinleme durduruldu.",
  "language-not-supported": "Tarayıcı Türkçe konuşma tanımayı desteklemiyor.",
};

const ses = { tanima: null, baslangic: 0, metin: "", guven: null, hata: false, konusmaBitti: null, sonucAni: null };

function tanimaSinifi() {
  return window.SpeechRecognition || window.webkitSpeechRecognition || null;
}

function sesDurumu(dinliyor) {
  const d = $("ses-dugmesi");
  d.classList.toggle("dinliyor", dinliyor);
  d.setAttribute("aria-pressed", String(dinliyor));
  $("komut-metni").placeholder = dinliyor
    ? "Dinleniyor… konuşun (bitirmek için mikrofona tekrar basın)"
    : "Komut yazın ya da mikrofona basıp söyleyin";
}

function sesliKomut() {
  if (ses.tanima) { ses.tanima.stop(); return; }  // ikinci basış: dinlemeyi bitir
  if (durum.mesgul) return;
  const Sinif = tanimaSinifi();
  if (!Sinif) {
    konsolaYaz("anlasilamadi", "Ses:", "Bu tarayıcı konuşma tanımayı desteklemiyor (Chrome ya da Edge gerekir).");
    return;
  }
  const t = new Sinif();
  t.lang = "tr-TR";
  t.interimResults = true;   // konuşurken metin kutuda görünsün
  t.continuous = false;      // sessizlik olunca kendiliğinden biter
  t.maxAlternatives = 1;
  Object.assign(ses, { tanima: t, baslangic: performance.now(), metin: "", guven: null, hata: false,
                       konusmaBitti: null, sonucAni: null });
  const kutu = $("komut-metni");

  t.onresult = (e) => {
    let metin = "";
    for (let i = 0; i < e.results.length; i++) {
      metin += e.results[i][0].transcript;
      if (e.results[i].isFinal) {
        const g = e.results[i][0].confidence;
        ses.guven = typeof g === "number" && g > 0 ? g : null;
      }
    }
    kutu.value = metin;
    kutuyuBoyutla();
    if (e.results[e.results.length - 1].isFinal) {
      ses.metin = metin.trim();
      if (ses.sonucAni === null) ses.sonucAni = performance.now();
    }
  };
  // Uçtan uca gecikme ölçümü bu andan başlar: pilot konuşmayı bitirdi.
  t.onspeechend = () => { if (ses.konusmaBitti === null) ses.konusmaBitti = performance.now(); };
  t.onerror = (e) => {
    ses.hata = true;
    konsolaYaz("anlasilamadi", "Ses:", SES_HATALARI[e.error] || `Konuşma tanıma hatası (${e.error}).`);
  };
  t.onend = () => {
    const sure = (performance.now() - ses.baslangic) / 1000;
    ses.tanima = null;
    sesDurumu(false);
    if (ses.metin) {
      kutu.value = "";
      const simdi = performance.now();
      const sonuc = ses.sonucAni ?? simdi;
      const olcum = { bitti: Math.min(ses.konusmaBitti ?? sonuc, sonuc), sonuc };
      metinGonder(ses.metin, { kaynak: "ses", ses_guveni: ses.guven, ses_sure_s: Number(sure.toFixed(2)) }, olcum);
    } else if (!ses.hata) {
      konsolaYaz("anlasilamadi", "Ses:", SES_HATALARI["no-speech"]);
    }
  };
  sesDurumu(true);
  // Asistan konuşurken mikrofon açılırsa kendi sesini komut sanmasın: önce sustur.
  if ("speechSynthesis" in window) speechSynthesis.cancel();
  try {
    t.start();
  } catch (h) {
    ses.tanima = null;
    sesDurumu(false);
    konsolaYaz("anlasilamadi", "Ses:", `Dinleme başlatılamadı (${h.message}).`);
  }
}

// ---------------------------------------------------------- sesli yanıt (TTS)
// Tarayıcının kendi konuşma sentezi (Web Speech API). Bilgisayardaki sesler kullanılır,
// internet gerekmez. Pilot gözünü araçtan ayırmadan cevabı ve uyarıyı duyar.

const sesliYanit = { acik: localStorage.getItem("sesliYanit") === "acik", turkceSes: null, uyarildi: false };

function turkceSesBul() {
  const sesler = window.speechSynthesis ? speechSynthesis.getVoices() : [];
  sesliYanit.turkceSes = sesler.find((v) => (v.lang || "").toLowerCase().startsWith("tr")) || null;
}
if ("speechSynthesis" in window) {
  turkceSesBul();
  speechSynthesis.addEventListener("voiceschanged", turkceSesBul);
}

// Koordinatlar evden metre (x doğu, y kuzey): "(100, 100)" -> "doğu 100, kuzey 100",
// "(-135, 116)" -> "batı 135, kuzey 116". "%21" -> "yüzde 21".
function koordinatiOku(x, y) {
  const sx = Math.round(Number(x.replace(",", "."))), sy = Math.round(Number(y.replace(",", ".")));
  const dogu = sx < 0 ? `batı ${-sx}` : `doğu ${sx}`, kuzey = sy < 0 ? `güney ${-sy}` : `kuzey ${sy}`;
  return `${dogu}, ${kuzey}`;
}

function okunurMetin(metin) {
  return metin
    .replace(/\(\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*\)/g, (_, x, y) => koordinatiOku(x, y))
    .replace(/%\s?(\d+)/g, "yüzde $1")
    .replace(/\s+([.,;:])/g, "$1")
    .replace(/\s+/g, " ")
    .trim();
}

function seslendir(metin, acil = false) {
  if (!sesliYanit.acik || !("speechSynthesis" in window) || !metin) return;
  if (ses.tanima) return;   // mikrofon dinlerken okunmaz: tanıma kendi sesini duymasın
  if (!sesliYanit.turkceSes && !sesliYanit.uyarildi) {
    sesliYanit.uyarildi = true;
    konsolaYaz("bilgi", "Ses:", "Bu bilgisayarda Türkçe ses bulunamadı; yanıtlar varsayılan sesle okunacak.");
  }
  if (acil) speechSynthesis.cancel();
  const s = new SpeechSynthesisUtterance(okunurMetin(metin));
  s.lang = "tr-TR";
  if (sesliYanit.turkceSes) s.voice = sesliYanit.turkceSes;
  speechSynthesis.speak(s);
}

$("sesli-yanit").checked = sesliYanit.acik;
$("sesli-yanit").disabled = !("speechSynthesis" in window);
$("sesli-yanit").addEventListener("change", (e) => {
  sesliYanit.acik = e.target.checked;
  localStorage.setItem("sesliYanit", sesliYanit.acik ? "acik" : "kapali");
  if (!sesliYanit.acik) speechSynthesis.cancel();
  else seslendir("Sesli yanıt açık.");
});

// ------------------------------------------- uçtan uca gecikme (sesli komut)
// Konuşmanın bitişinden aracın yeni moda / hedefe geçtiğinin telemetride görülmesine kadar.
// Telemetri 0,2 sn'de bir geldiği için ölçümün çözünürlüğü yaklaşık 0,2 sn'dir.

const GECIKME_BEKLEME_MS = 5000;

function aracAnahtari(t) {
  return t ? `${t.mod}|${JSON.stringify(t.hedef)}|${t.hedef_irtifa_m}` : "";
}

function sn(ms) { return ms == null ? null : Number((ms / 1000).toFixed(2)); }

function gecikmeBitir(hareketAni) {
  const g = durum.gecikme;
  if (!g) return;
  durum.gecikme = null;
  clearTimeout(g.zamanlayici);
  const son = hareketAni ?? g.yanitAni;   // araç hareketi görülmediyse cevaba kadar
  const veri = {
    metin: g.metin,
    tanima_s: sn(g.olcum.sonuc - g.olcum.bitti),
    istek_s: sn(g.yanitAni - g.istekAni),
    arac_s: hareketAni == null ? null : sn(hareketAni - g.yanitAni),
    uctan_uca_s: sn(son - g.olcum.bitti),
  };
  const parcalar = [`tanıma ${veri.tanima_s} sn`, `anlama + güvenlik ${veri.istek_s} sn`,
                    veri.arac_s == null ? "araç hareketi görülmedi" : `araç ${veri.arac_s} sn`];
  konsolaYaz("bilgi", "Ölçüm:", `Uçtan uca ${veri.uctan_uca_s} sn`, parcalar.join(" · "));
  gonder("/api/gecikme", veri).catch(() => {});
}

function gecikmeTelemetri(t) {
  if (durum.gecikme && aracAnahtari(t) !== durum.gecikme.anahtar) gecikmeBitir(performance.now());
}

async function metinGonder(metin, ses = null, olcum = null) {
  // ses: { kaynak: "ses", ses_guveni, ses_sure_s } — sesli komutsa kayda yazılır (D1).
  const guven = ses && ses.ses_guveni != null ? `tanıma güveni %${Math.round(ses.ses_guveni * 100)}` : null;
  konsolaYaz("pilot", ses ? "Pilot (ses):" : "Pilot:", metin, guven);
  const bekleyen = konsolaYaz("bekliyor", "", "Model düşünüyor…");
  mesgulYap(true);
  try {
    const varsayilan = Number($("kalk-irtifa").value);
    const anahtar = aracAnahtari(durum.telemetri);
    const istekAni = performance.now();
    const y = await gonder("/api/komut", {
      metin, ...(ses || {}),
      // "kalk" deyip yükseklik söylenmezse ekrandaki "Kalkış irtifası" kullanılır.
      varsayilan_kalkis_m: varsayilan > 0 ? varsayilan : null,
    });
    const yanitAni = performance.now();
    yanitYaz(y, bekleyen);
    if (olcum && y.tur === "uygulandi") {
      gecikmeBitir(null);   // önceki ölçüm yarım kaldıysa kapat
      durum.gecikme = { metin, olcum, istekAni, yanitAni, anahtar,
                        zamanlayici: setTimeout(() => gecikmeBitir(null), GECIKME_BEKLEME_MS) };
    }
  } catch (h) {
    hataYaz(h, bekleyen);
  } finally {
    mesgulYap(false);
    $("komut-metni").focus();
  }
}

async function dogrudanGonder(komut, aciklama) {
  konsolaYaz("pilot", "Pilot:", aciklama);
  const bekleyen = konsolaYaz("bekliyor", "", "…");
  try {
    yanitYaz(await gonder("/api/dogrudan", komut), bekleyen);
  } catch (h) {
    hataYaz(h, bekleyen);
  }
}

// ------------------------------------------------- uyarılar ve deney paneli

const SEVIYE_ADLARI = { bilgi: "Bilgi", uyari: "Uyarı", kritik: "KRİTİK" };

function uyariGoster(u) {
  konsolaYaz(`uyari-${u.seviye}`, `${SEVIYE_ADLARI[u.seviye] || u.seviye} (${u.kod}):`, u.mesaj);
  if (u.seviye !== "bilgi") durum.sonUyari = u;
  // Liste sunucudan yeniden okunur (izleyicinin ne yaptığı orada eşleştirilir); açıksa görüldü say.
  if (!$("uyari-listesi").hidden) localStorage.setItem("uyariGoruldu", String(Date.now() / 1000 + 1));
  uyarilariYukle();
  // Kritik uyarı o an okunan her şeyi keser ve hemen okunur.
  seslendir(u.seviye === "kritik" ? `Kritik uyarı. ${u.mesaj}` : u.mesaj, u.seviye === "kritik");
}

// ------------------------------------------------------------------ model menüsü
// Uçuş sırasında çevirmen (dil modeli) değiştirilir; bekçiler (ek denetimi, uydurma yakalayıcı,
// güvenlik katmanı) aynı kalır. Anahtarı olmayan model soluk görünür, seçilemez.

let modelSecenekleri = [];

function modelEtiketi(s) {
  return s.kullanilabilir ? `${s.ad} · ${s.model}` : `${s.ad} (kullanılamaz)`;
}

async function modelMenusunuYenile() {
  const menu = $("model-secim");
  const veri = await (await fetch("/api/modeller")).json();
  modelSecenekleri = veri.secenekler;
  if (!modelSecenekleri.length) {   // model menüsü olmayan oturum: yalnız modelin adı
    menu.hidden = true;
    return;
  }
  menu.replaceChildren(...modelSecenekleri.map((s) => {
    const o = document.createElement("option");
    o.value = s.kod;
    o.textContent = modelEtiketi(s);
    o.disabled = !s.kullanilabilir;
    o.title = s.kullanilabilir ? `${s.aciklama} (${s.servis})` : s.neden;
    return o;
  }));
  menu.value = veri.secili;
  menu.dataset.secili = veri.secili;
}

$("model-secim").addEventListener("change", async (e) => {
  const menu = e.target;
  const kod = menu.value;
  menu.disabled = true;
  try {
    const cevap = await fetch("/api/model", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ kod }),
    });
    const veri = await cevap.json();
    if (!cevap.ok) throw new Error(veri.detail || `HTTP ${cevap.status}`);
    menu.dataset.secili = kod;
    const s = modelSecenekleri.find((x) => x.kod === kod);
    konsolaYaz("bilgi", "Sistem:", `Model değişti: ${s ? s.ad : kod} (${veri.model}).`,
      "bir sonraki cümleden itibaren geçerli · güvenlik denetimleri aynı");
  } catch (h) {
    menu.value = menu.dataset.secili;   // değişmedi: eski seçime dön
    konsolaYaz("anlasilamadi", "Sistem:", `Model değiştirilemedi: ${h.message}`);
  } finally {
    menu.disabled = false;
  }
});

async function haritayiYenile() {
  const yeni = await (await fetch("/api/harita")).json();
  durum.harita = yeni;
  window.gercekHarita.bolgeleriCiz(yeni);
  ciz();
}

async function senaryo(adres, govde, yontem = "POST") {
  const cevap = await fetch(adres, {
    method: yontem,
    headers: { "Content-Type": "application/json" },
    body: govde ? JSON.stringify(govde) : undefined,
  });
  const veri = await cevap.json().catch(() => ({}));
  if (!cevap.ok) konsolaYaz("reddedildi", "Deney:", veri.detail || `Hata (${cevap.status})`);
  return veri;
}

function havaGonder(h) {
  konsolaYaz("bilgi", "Deney:", `Hava: rüzgâr ${h.ruzgar_kt} kt, görüş ${h.gorus_m} m, yağış ${h.yagis_mm_saat} mm/sa`);
  senaryo("/api/senaryo/hava", h);
}

$("d-hava").addEventListener("click", () => havaGonder({
  ruzgar_kt: Number($("d-ruzgar").value), ruzgar_yonu_derece: Number($("d-ruzgar-yon").value),
  gorus_m: Number($("d-gorus").value), yagis_mm_saat: Number($("d-yagis").value),
}));
$("d-hava-normal").addEventListener("click", async () => {
  $("d-ruzgar").value = 0; $("d-gorus").value = 10000; $("d-yagis").value = 0;
  if (durum.havaKaynagi && durum.havaKaynagi.canli_var) {
    const v = await senaryo("/api/senaryo/hava/canli");
    if (v.kaynak) konsolaYaz("bilgi", "Deney:", "Elle girilen hava bırakıldı, canlı havaya (Open-Meteo) dönüldü.");
  } else {
    havaGonder({ ruzgar_kt: 0, ruzgar_yonu_derece: 0, gorus_m: 10000, yagis_mm_saat: 0 });
  }
});
$("d-notam").addEventListener("click", async () => {
  if (!durum.secili) return;
  const [x, y] = durum.secili;
  const v = await senaryo("/api/senaryo/notam", { x, y, boyut_m: 150 });
  if (v.ad) konsolaYaz("bilgi", "Deney:", `${v.ad} açıldı (${x}, ${y}), 150 m × 150 m.`);
});
$("d-kalabalik").addEventListener("click", async () => {
  if (!durum.secili) return;
  const [x, y] = durum.secili;
  const v = await senaryo("/api/senaryo/notam", { x, y, boyut_m: 80, tur: "kalabalik" });
  if (v.ad) konsolaYaz("bilgi", "Deney:", `${v.ad} oluştu (${x}, ${y}), 80 m çaplı kalabalık alan.`);
});
$("d-notam-kapat").addEventListener("click", async () => {
  const v = await senaryo("/api/senaryo/notam", null, "DELETE");
  if (v.ad) konsolaYaz("bilgi", "Deney:", `${v.ad} kapatıldı.`);
});
$("d-baglanti-kes").addEventListener("click", () => {
  konsolaYaz("bilgi", "Deney:", "Yer istasyonu bağlantısı kesildi.");
  senaryo("/api/senaryo/baglanti", { var: false });
});
$("d-baglanti-kur").addEventListener("click", () => {
  konsolaYaz("bilgi", "Deney:", "Bağlantı geri getirildi.");
  senaryo("/api/senaryo/baglanti", { var: true });
});
// Hazır kriz senaryoları (Deney sekmesi)
$("s-firtina").addEventListener("click", () => {
  $("d-ruzgar").value = 30;
  havaGonder({ ruzgar_kt: 30, ruzgar_yonu_derece: Number($("d-ruzgar-yon").value), gorus_m: 10000, yagis_mm_saat: 0 });
});
$("s-pil-kritik").addEventListener("click", () => {
  konsolaYaz("bilgi", "Deney:", "Pil %15 yapıldı.");
  senaryo("/api/senaryo/pil", { yuzde: 15 });
});
$("s-baglanti").addEventListener("click", () => $("d-baglanti-kes").click());
$("s-notam-rota").addEventListener("click", async () => {
  const t = durum.telemetri;
  if (!t || !t.hedef || !t.havada) {
    konsolaYaz("reddedildi", "Deney:", "Önce drone'u bir hedefe gönderin; NOTAM gittiği yolun ortasına açılır.");
    return;
  }
  const x = Math.round((t.x_m + t.hedef[0]) / 2), y = Math.round((t.y_m + t.hedef[1]) / 2);
  const v = await senaryo("/api/senaryo/notam", { x, y, boyut_m: 100 });
  if (v.ad) konsolaYaz("bilgi", "Deney:", `${v.ad} rotanın üstüne açıldı (${x}, ${y}), 100 m × 100 m.`);
});
$("s-normal").addEventListener("click", async () => {
  $("d-hava-normal").click();
  await senaryo("/api/senaryo/baglanti", { var: true });
  const c = await fetch("/api/senaryo/notam", { method: "DELETE" });   // açık NOTAM yoksa 404: sessiz geç
  const v = c.ok ? await c.json() : {};
  konsolaYaz("bilgi", "Deney:", `Normale dönüldü: hava, bağlantı${v.ad ? `, ${v.ad} kapatıldı` : ""}.`);
});
$("d-pil-ayarla").addEventListener("click", () => {
  const yuzde = Number($("d-pil").value);
  konsolaYaz("bilgi", "Deney:", `Pil %${yuzde} yapıldı.`);
  senaryo("/api/senaryo/pil", { yuzde });
});

// --------------------------------------------------------------- olaylar

// Mesaj kutusu yazı uzadıkça büyür; CSS'teki max-height'a (~5 satır) gelince kendi içinde kayar.
function kutuyuBoyutla() {
  const kutu = $("komut-metni");
  kutu.style.height = "auto";
  const azami = parseFloat(getComputedStyle(kutu).maxHeight) || 112;
  const yukseklik = Math.min(kutu.scrollHeight + 2, azami);   // +2: üst ve alt kenarlık
  kutu.style.height = `${Math.max(yukseklik, 34)}px`;
  kutu.style.overflowY = kutu.scrollHeight + 2 > azami ? "auto" : "hidden";
}
$("komut-metni").addEventListener("input", kutuyuBoyutla);
// Enter gönderir (tek satırlık kutudaki gibi); Shift+Enter alt satıra geçer.
$("komut-metni").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    $("komut-formu").requestSubmit();
  }
});

$("komut-formu").addEventListener("submit", (e) => {
  e.preventDefault();
  const kutu = $("komut-metni");
  const metin = kutu.value.replace(/\s+/g, " ").trim();   // alt satırlar tek boşluk olur
  if (!metin || durum.mesgul) return;
  kutu.value = "";
  kutuyuBoyutla();
  metinGonder(metin);
});

const DUGME_ADLARI = { dur: "[Dur]", devam: "[Devam]", iptal: "[İptal]", eve_don: "[Eve dön]", in: "[İn]" };
document.querySelectorAll("[data-komut]").forEach((d) => {
  d.addEventListener("click", () => {
    const eylem = d.dataset.komut;
    if (eylem === "kalk") {
      const irtifa = Number($("kalk-irtifa").value);
      dogrudanGonder({ eylem, irtifa_m: irtifa }, `[Kalk ${irtifa} m]`);
    } else {
      dogrudanGonder({ eylem }, DUGME_ADLARI[eylem]);
    }
  });
});

function noktaSec(x, y, enlemBoylam) {
  durum.secili = [x, y];
  const kure = enlemBoylam || window.gercekHarita.kuresele(x, y);
  const ekKonum = kure ? ` (enlem ${kure[0].toFixed(6)}, boylam ${kure[1].toFixed(6)})` : "";
  $("fare-konum").textContent = `Seçili nokta: doğu ${x} m, kuzey ${y} m${ekKonum}`;
  $("secili-git").disabled = false;
  $("d-notam").disabled = false;
  $("d-kalabalik").disabled = false;
  durum.onizlemeZamani = 0;
  onizlemeGuncelle();
  window.gercekHarita.seciliGoster(x, y);
  ciz();
}

tuval.addEventListener("click", (e) => {
  const r = tuval.getBoundingClientRect();
  const [x, y] = dunyaya(e.clientX - r.left, e.clientY - r.top);
  noktaSec(Math.round(x), Math.round(y));
});

// --------------------------------------------------------- gerçek harita / basit harita

function haritaTuruAyarla(gercek) {
  let kurulu = durum.gercekKurulu;
  if (gercek && !kurulu) {
    // Kutu gizliyken boyutu sıfırdır; önce görünür yap (basit haritayı gizleyerek tam boyut alsın), sonra kur.
    tuval.hidden = true;
    $("gercek-harita").hidden = false;
    kurulu = durum.gercekKurulu = window.gercekHarita.kur($("gercek-harita"), durum.harita, noktaSec);
  }
  const gercekGoster = Boolean(gercek && kurulu);
  $("gercek-harita").hidden = !gercekGoster;
  tuval.hidden = gercekGoster;
  $("harita-turu").textContent = gercekGoster ? "Basit harita" : "Gerçek harita";
  localStorage.setItem("haritaTuru", gercekGoster ? "gercek" : "basit");
  // Boyut değişikliği bir sonraki karede yerleşir; harita ona göre sığdırılsın.
  if (gercekGoster) requestAnimationFrame(() => window.gercekHarita.sigdir(durum.harita)); else boyutla();
  if (gercek && !kurulu) {
    konsolaYaz("anlasilamadi", "Harita:", "Gerçek harita yüklenemedi (internet bağlantısı gerekiyor); basit harita kullanılıyor.");
  }
}

$("harita-turu").addEventListener("click", () => haritaTuruAyarla($("gercek-harita").hidden));

// Seçili nokta önizlemesi: düğme basmadan önce nereye, ne kadar sürede, ne kadar pille gidileceğini ve
// güvenlik katmanının ne diyeceğini yazar (QGroundControl'deki "Go to location" onayının amacı; ayrı pencere yok).
function sureMetni(s) {
  return s < 60 ? `${s} sn` : `${Math.floor(s / 60)} dk${s % 60 ? ` ${s % 60} sn` : ""}`;
}
async function onizlemeGuncelle() {
  if (!durum.secili) return;
  const simdi = Date.now();
  if (durum.onizlemeIstekte || simdi - (durum.onizlemeZamani || 0) < 1000) return;
  durum.onizlemeIstekte = true;
  durum.onizlemeZamani = simdi;
  const [x, y] = durum.secili;
  try {
    const cevap = await fetch(`/api/onizleme?x=${x}&y=${y}`);
    if (!cevap.ok) throw new Error(cevap.status);
    const o = await cevap.json();
    if (!durum.secili || durum.secili[0] !== x || durum.secili[1] !== y) return;   // bu arada başka nokta seçildi
    const nereye = o.yon ? `${o.mesafe_m} m ${o.yon}` : `${o.mesafe_m} m`;
    const d = $("secili-git");
    if (o.izin) {
      const ek = [o.sure_s != null ? `≈${sureMetni(o.sure_s)}` : null, o.pil_yuzde != null ? `%${Math.max(1, Math.round(o.pil_yuzde))} pil` : null];
      d.textContent = [`Git: ${nereye}`, ...ek.filter(Boolean)].join(" · ");
      d.title = "Seçili noktaya git. Süre ve pil, o anki seyir hızı ve en kötü karşı rüzgârla hesaplandı (eve dönüş kartıyla aynı).";
      d.classList.remove("uyari");
    } else {
      d.textContent = `Git: ${nereye} · ⚠ ${o.kurallar.join(" ")}`;
      d.title = `Güvenlik katmanı bu hedefi reddeder: ${o.mesaj} Basarsanız nedeni ve varsa öneri sohbette yazar.`;
      d.classList.add("uyari");
    }
  } catch (e) {
    $("secili-git").textContent = "Seçili noktaya git";
  } finally {
    durum.onizlemeIstekte = false;
  }
}

$("secili-git").addEventListener("click", () => {
  if (!durum.secili) return;
  const [x, y] = durum.secili;
  dogrudanGonder({ eylem: "git", hedef: { x, y } }, `[Haritadan git: ${x}, ${y}]`);
});

$("ses-dugmesi").addEventListener("click", sesliKomut);
$("ses-dugmesi").disabled = !tanimaSinifi();
if (!tanimaSinifi()) {
  $("ses-dugmesi").title = "Bu tarayıcı konuşma tanımayı desteklemiyor (Chrome ya da Edge gerekir).";
}

window.addEventListener("resize", boyutla);

// ------------------------------------------------------------------ başlat

(async function baslat() {
  durum.harita = await (await fetch("/api/harita")).json();
  $("model").textContent = `· Araç: ${durum.harita.arac === "sitl" ? "ArduPilot SITL" : "basit simülatör"}`
    + (durum.harita.kayit_dosyasi ? ` · Kayıt: ${durum.harita.kayit_dosyasi}` : "");
  await modelMenusunuYenile();
  $("nokta-listesi").replaceChildren(...Object.keys(durum.harita.noktalar).map((ad) => {
    const o = document.createElement("option"); o.value = ad; return o;
  }));
  gecmisiYukle();
  uyarilariYukle();
  const ev = durum.harita.ev_konumu;
  window.gercekHarita.evAyarla(ev);
  if (ev && !ev.dogrulandi) {
    $("ev-notu").hidden = false;
    $("ev-notu").textContent = `Ev konumu yaklaşık (${ev.enlem}, ${ev.boylam}); doğrulanmadı. `
      + "Gerçek haritada okulun yanındaki açık alana tıklayıp koordinatını ev_konumu.json dosyasına yazın.";
  }
  if (durum.harita.hava_sahasi_notu) {
    $("hava-sahasi-notu").hidden = false;
    $("hava-sahasi-notu").textContent = durum.harita.hava_sahasi_notu;
    $("hava-sahasi-notu").title = durum.harita.hava_sahasi_notu;   // tek satıra sığmazsa tamamı
  }
  boyutla();
  if (!window.gercekHarita.kullanilabilir()) {
    $("harita-turu").disabled = true;
    $("harita-turu").title = "Gerçek harita için internet gerekiyor (Leaflet yüklenemedi).";
  } else if (localStorage.getItem("haritaTuru") !== "basit") {   // varsayılan: gerçek (uydu) harita
    haritaTuruAyarla(true);
  }
  telemetriBaglan();
  // Rapor sayfasının menüsünden gelindiyse (/#deney, /#yardim) o bölümü aç
  const bolumAc = () => {
    const bolum = { "#deney": "menu-deney", "#yardim": "menu-yardim" }[location.hash];
    if (!bolum) return;
    history.replaceState(null, "", location.pathname + location.search);
    setTimeout(() => $(bolum).click(), 300);
  };
  bolumAc();
  window.addEventListener("hashchange", bolumAc);
  konsolaYaz("bilgi", "Asistan:", "Hazırım. Komut yazabilir, düğmeleri kullanabilir ya da haritaya tıklayabilirsiniz.");
})();
