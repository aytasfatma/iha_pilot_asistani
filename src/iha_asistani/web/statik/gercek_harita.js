// Gerçek harita: Leaflet + uydu görüntüsü (Esri World Imagery) ya da sokak haritası (OpenStreetMap).
// Sağ üstteki katman düğmesiyle geçilir; seçim hatırlanır. İnternet yoksa (Leaflet yüklenemezse) basit
// harita kalır. Esri kullanım koşulları: atıf zorunlu (bkz. docs/elle_deneme_listesi.md ve kontrol notu).
// Uygulama içinde konumlar evden metre (x doğu, y kuzey); haritaya çizerken enlem/boylama çevrilir
// (Python'daki EvKonumu ile aynı formül).
"use strict";

(function () {
  const DUNYA_YARICAPI_M = 6378137.0;
  const rad = (d) => (d * Math.PI) / 180, der = (r) => (r * 180) / Math.PI;
  let ev = null, harita = null, katman = null, arac = null, iz = null, hedefCizgisi = null, secili = null;
  let noktaSecildi = () => {};

  function evAyarla(e) {
    ev = e || null;
  }

  function kuresele(x, y) {
    if (!ev) return null;
    return [ev.enlem + der(y / DUNYA_YARICAPI_M),
      ev.boylam + der(x / (DUNYA_YARICAPI_M * Math.cos(rad(ev.enlem))))];
  }
  function yerele(enlem, boylam) {
    return [rad(boylam - ev.boylam) * DUNYA_YARICAPI_M * Math.cos(rad(ev.enlem)),
      rad(enlem - ev.enlem) * DUNYA_YARICAPI_M];
  }

  function kullanilabilir() {
    return typeof window.L !== "undefined";
  }

  function kur(kap, H, secimFonksiyonu) {
    if (!kullanilabilir() || !H.ev_konumu) return false;
    ev = H.ev_konumu;
    noktaSecildi = secimFonksiyonu;
    try {
      return kurIc(kap, H);
    } catch (hata) {
      // Yarım kalan haritayı temizle; yoksa sonraki deneme "zaten kurulu" diye çakılır.
      console.error("Gerçek harita kurulamadı:", hata);
      if (harita) harita.remove();
      harita = null;
      return false;
    }
  }

  function kurIc(kap, H) {
    harita = L.map(kap, { zoomControl: true, attributionControl: true, zoomSnap: 0.25 });
    // Leaflet kuralı: üzerine çizim yapmadan önce haritanın bir görünümü olmalı.
    harita.setView(kuresele(0, 0), 16);
    const sokak = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> katkıda bulunanlar',
    });
    const uydu = L.tileLayer(
      "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", {
        maxZoom: 19,
        attribution: "Tiles &copy; Esri &mdash; Source: Esri, i-cubed, USDA, USGS, AEX, GeoEye, Getmapping, Aerogrid, IGN, IGP, UPR-EGP, and the GIS User Community",
      });
    const katmanlar = { "Uydu (Esri)": uydu, "Sokak (OpenStreetMap)": sokak };
    const secilen = localStorage.getItem("haritaKatmani");
    (katmanlar[secilen] || uydu).addTo(harita);
    L.control.layers(katmanlar, null, { position: "bottomright" }).addTo(harita);
    harita.on("baselayerchange", (e) => localStorage.setItem("haritaKatmani", e.name));
    katman = L.layerGroup().addTo(harita);
    iz = L.polyline([], { color: "#38bdf8", weight: 3, opacity: 0.9 }).addTo(harita);
    hedefCizgisi = L.polyline([], { color: "#38bdf8", weight: 1.5, dashArray: "5 5" }).addTo(harita);
    // Araç: parlayan halka içinde drone simgesi (yerdeyken gri).
    arac = L.marker(kuresele(0, 0), { icon: droneSimgesi(false), interactive: false, keyboard: false })
      .addTo(harita).bindTooltip("", { permanent: true, direction: "right", offset: [18, 0], className: "harita-etiket" });
    harita.on("click", (e) => {
      const [x, y] = yerele(e.latlng.lat, e.latlng.lng);
      noktaSecildi(Math.round(x), Math.round(y), [e.latlng.lat, e.latlng.lng]);
    });
    bolgeleriCiz(H);
    // "⌂" düğmesi: yakınlaştırıp kaybolunca uçuş alanına geri döner.
    const Ortala = L.Control.extend({
      options: { position: "topleft" },
      onAdd() {
        const d = L.DomUtil.create("a", "leaflet-bar harita-ortala");
        d.href = "#"; d.title = "Uçuş alanını ortala"; d.textContent = "⌂";
        d.setAttribute("role", "button");
        L.DomEvent.on(d, "click", (e) => { L.DomEvent.preventDefault(e); L.DomEvent.stopPropagation(e); sigdir(H); });
        return d;
      },
    });
    new Ortala().addTo(harita);
    sigdir(H);
    return true;
  }

  function sigdir(H) {
    if (!harita) return;
    const r = (H.ev_yaricapi_m || 500) + 30;
    harita.invalidateSize();
    harita.fitBounds([kuresele(-r, -r), kuresele(r, r)]);
  }

  function bolgeleriCiz(H) {
    if (!katman) return;
    katman.clearLayers();
    L.circle(kuresele(0, 0), {
      radius: H.ev_yaricapi_m || 500, color: "#22d3ee", weight: 2, dashArray: "8 6", fill: false, interactive: false,
    }).addTo(katman);
    for (const b of H.yasak_bolgeler) {
      const kalabalik = b.tur === "kalabalik", renk = kalabalik ? "#fb923c" : "#f87171";
      const p = L.polygon(b.koseler.map(([x, y]) => kuresele(x, y)), {
        color: renk, weight: 2.5, fillColor: renk, fillOpacity: 0.45,
      }).addTo(katman).bindTooltip(`${kalabalik ? "👥" : "⚠"} ${b.ad}`, { permanent: true, direction: "center",
        className: "harita-etiket " + (kalabalik ? "kalabalik" : "yasak") });
      // Tıklayınca bölgenin kaynağı görünür (örnek mi, gerçek mi). Tıklama haritaya da geçer
      // (Leaflet'te çizimlerin tıklaması haritaya kabarır), yani nokta seçimi yine çalışır.
      if (b.kaynak) p.bindPopup(`<b>${b.ad}</b><br>${b.kaynak}`);
    }
    for (const [x, y] of H.guvenli_inis_noktalari || []) {
      L.circleMarker(kuresele(x, y), { radius: 9, color: "#3fb950", weight: 2, fill: false, interactive: false }).addTo(katman);
    }
    for (const [ad, [x, y]] of Object.entries(H.noktalar)) {
      L.circleMarker(kuresele(x, y), { radius: 5, color: "#b392f0", fillColor: "#b392f0", fillOpacity: 1, weight: 1 })
        .addTo(katman).bindTooltip(`<span class="igne">⬤</span>${ad}`, { permanent: true, direction: "right", className: "harita-etiket yer" });
    }
    L.marker(kuresele(0, 0), {
      icon: L.divIcon({ className: "harita-ev", html: "H", iconSize: [16, 16] }),
      title: H.ev_konumu && !H.ev_konumu.dogrulandi ? "Ev (yaklaşık konum, doğrulanmadı)" : "Ev",
    }).addTo(katman);
    if (secili) secili.addTo(katman);
  }

  function telemetri(t, izNoktalari) {
    if (!harita) return;
    arac.setLatLng(kuresele(t.x_m, t.y_m));
    if (arac.havada !== t.havada) { arac.havada = t.havada; arac.setIcon(droneSimgesi(t.havada)); }
    arac.setTooltipContent(`${t.irtifa_m.toFixed(0)} m`);
    iz.setLatLngs(izNoktalari.map(([x, y]) => kuresele(x, y)));
    hedefCizgisi.setLatLngs(t.hedef ? [kuresele(t.x_m, t.y_m), kuresele(t.hedef[0], t.hedef[1])] : []);
  }

  function droneSimgesi(havada) {
    return L.divIcon({
      className: `harita-drone${havada ? "" : " yerde"}`, iconSize: [40, 40], iconAnchor: [20, 20],
      html: '<span class="halka"></span><svg viewBox="0 0 24 24" aria-hidden="true">'
        + '<circle cx="5" cy="5" r="3"/><circle cx="19" cy="5" r="3"/><circle cx="5" cy="19" r="3"/><circle cx="19" cy="19" r="3"/>'
        + '<path d="M7 7l3 3M17 7l-3 3M7 17l3-3M17 17l-3-3"/><rect x="9.5" y="9.5" width="5" height="5" rx="1.5"/></svg>',
    });
  }

  function seciliGoster(x, y) {
    if (!harita) return;
    if (secili) katman.removeLayer(secili);
    secili = L.circleMarker(kuresele(x, y), { radius: 7, color: "#d29922", weight: 2, fill: false, interactive: false });
    secili.addTo(katman);
  }

  function boyutYenile() {
    if (harita) harita.invalidateSize();
  }

  window.gercekHarita = { kullanilabilir, evAyarla, kur, sigdir, bolgeleriCiz, telemetri, seciliGoster, boyutYenile, kuresele };
})();
