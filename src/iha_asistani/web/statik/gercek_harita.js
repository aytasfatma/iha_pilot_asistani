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
  // Seçili noktaya önizleme: araçtan seçilen noktaya sarı kesik çizgi (düğmeye basmadan nereye gideceği).
  let seciliCizgi = null, seciliXY = null, sonArac = null;
  // G4: reddedilen düz rota (kırmızı, ✕) ve önerilen / izlenen dolaşan rota (yeşil).
  let sonOneri = null, sonRota = null;  // yeni öneri gelince haritayı rotaya yakınlaştırmak için
  let reddedilenCizgi = null, reddedilenIsaret = null, oneriCizgisi = null, oneriEtiketi = null, rotaCizgisi = null;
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
    // Drone ve ev her zaman en üstte: Leaflet yazı etiketlerini (650) simgelerin (600) üstüne çiziyor; harita
    // uzaklaşınca "Akaryakıt istasyonu" gibi etiketler ortadaki drone'u ve evi kapatıyordu (12 Aralık).
    harita.createPane("ustSimgeler").style.zIndex = 660;
    const sokak = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> katkıda bulunanlar',
    });
    const uydu = L.tileLayer(
      "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", {
        // Esri'de bu bölgenin 19. seviye fotoğrafı yok ("Map data not yet available" gri kareleri, 12 Aralık):
        // 18'in fotoğrafı istenir, 19'da büyütülerek gösterilir.
        maxZoom: 19, maxNativeZoom: 18,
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
    seciliCizgi = L.polyline([], { color: "#fbbf24", weight: 2, dashArray: "4 6", opacity: 0.9, interactive: false }).addTo(harita);
    reddedilenCizgi = L.polyline([], { color: "#f87171", weight: 3, dashArray: "8 7", opacity: 0.95, interactive: false })
      .addTo(harita);
    reddedilenIsaret = L.marker(kuresele(0, 0), {
      interactive: false, keyboard: false,
      icon: L.divIcon({ className: "rota-carpi", html: "✕", iconSize: [26, 26], iconAnchor: [13, 13] }),
    }).bindTooltip("İstenen rota", { permanent: true, direction: "top", offset: [0, -12],
      className: "harita-etiket rota-etiket kirmizi" });
    oneriCizgisi = L.polyline([], { color: "#34d399", weight: 3.5, dashArray: "10 7", opacity: 0.95, interactive: false })
      .addTo(harita);
    oneriEtiketi = L.marker(kuresele(0, 0), {
      interactive: false, keyboard: false,
      icon: L.divIcon({ className: "rota-nokta", html: "", iconSize: [10, 10], iconAnchor: [5, 5] }),
    }).bindTooltip("Güvenli rota", { permanent: true, direction: "right", offset: [8, 0],
      className: "harita-etiket rota-etiket yesil" });
    rotaCizgisi = L.polyline([], { color: "#34d399", weight: 2.5, dashArray: "6 6", opacity: 0.85, interactive: false })
      .addTo(harita);
    // Araç: parlayan halka içinde drone simgesi (yerdeyken gri).
    arac = L.marker(kuresele(0, 0), { icon: droneSimgesi(false), interactive: false, keyboard: false,
                                      pane: "ustSimgeler", zIndexOffset: 1000 })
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
    // Uçuş alanı: sınırın dışı hafif karartılır, içi aydınlık kalır; sınırda ince açık çizgi.
    // (Rotaların kırmızı / yeşil / mavisiyle karışmaz; "uçulabilecek yer" bir bakışta anlaşılır.)
    const yaricap = H.ev_yaricapi_m || 500;
    const delik = [];
    for (let i = 0; i < 144; i++) {
      const a = (i / 144) * 2 * Math.PI;
      delik.push(kuresele(yaricap * Math.cos(a), yaricap * Math.sin(a)));
    }
    const dunya = [[-89, -179.9], [-89, 179.9], [89, 179.9], [89, -179.9]];
    L.polygon([dunya, delik], { stroke: false, fillColor: "#020812", fillOpacity: 0.45, interactive: false })
      .addTo(katman);
    L.circle(kuresele(0, 0), { radius: yaricap, color: "#e2e8f0", opacity: 0.7, weight: 1.2, fill: false, interactive: false })
      .addTo(katman);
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
      icon: L.divIcon({ className: "harita-ev", html: "H", iconSize: [16, 16] }), pane: "ustSimgeler",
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
    sonArac = [t.x_m, t.y_m];
    seciliCiz();
    rotalariCiz(t);
  }

  function rotalariCiz(t) {
    const burasi = kuresele(t.x_m, t.y_m);
    const o = t.bekleyen_oneri;
    const red = o && o.reddedilen_hedef;
    if (red) {
      reddedilenCizgi.setLatLngs([burasi, kuresele(red[0], red[1])]);
      // ✕: düz rotanın yasak bölgenin üstündeki noktası (sunucu hesaplar).
      const ort = o.carpi || [(t.x_m + red[0]) / 2, (t.y_m + red[1]) / 2];
      reddedilenIsaret.setLatLng(kuresele(ort[0], ort[1]));
      if (!harita.hasLayer(reddedilenIsaret)) reddedilenIsaret.addTo(harita);
      oneriCizgisi.setLatLngs([burasi, ...o.rota.map(([x, y]) => kuresele(x, y))]);
      // Etiket ilk ara noktada (dolaşmanın köşesi).
      oneriEtiketi.setLatLng(kuresele(o.rota[0][0], o.rota[0][1]));
      if (!harita.hasLayer(oneriEtiketi)) oneriEtiketi.addTo(harita);
      const anahtar = JSON.stringify([red, o.rota]);
      if (anahtar !== sonOneri) {
        sonOneri = anahtar;
        const sinir = L.latLngBounds([burasi, kuresele(red[0], red[1]), ...o.rota.map(([x, y]) => kuresele(x, y))]);
        harita.flyToBounds(sinir, { padding: [70, 70], maxZoom: 17, duration: 0.8 });
      }
    } else {
      reddedilenCizgi.setLatLngs([]);
      if (harita.hasLayer(reddedilenIsaret)) reddedilenIsaret.remove();
      oneriCizgisi.setLatLngs([]);
      if (harita.hasLayer(oneriEtiketi)) oneriEtiketi.remove();
    }
    // Kabul edilen dolaşan rota: şu anki ayağın hedefinden sonraki noktalar.
    const kalan = t.rota_kalan || [];
    rotaCizgisi.setLatLngs(kalan.length && t.hedef
      ? [kuresele(t.hedef[0], t.hedef[1]), ...kalan.map(([x, y]) => kuresele(x, y))] : []);
    // Kabul edilen rota başlayınca (ya da sayfa rota sürerken açılınca) haritayı rotaya yaklaştır.
    const rotaAnahtari = kalan.length ? JSON.stringify(kalan[kalan.length - 1]) : null;
    if (rotaAnahtari && rotaAnahtari !== sonRota && t.hedef) {
      harita.flyToBounds(L.latLngBounds([burasi, kuresele(t.hedef[0], t.hedef[1]), ...kalan.map(([x, y]) => kuresele(x, y))]),
        { padding: [70, 70], maxZoom: 17, duration: 0.8 });
    }
    sonRota = rotaAnahtari;
  }

  function droneSimgesi(havada) {
    return L.divIcon({
      className: `harita-drone${havada ? "" : " yerde"}`, iconSize: [40, 40], iconAnchor: [20, 20],
      html: '<span class="halka"></span><img src="/statik/drone_beyaz.svg?v=1" alt="">',
    });
  }

  function seciliCiz() {
    if (!seciliCizgi) return;
    seciliCizgi.setLatLngs(seciliXY && sonArac ? [kuresele(sonArac[0], sonArac[1]), kuresele(seciliXY[0], seciliXY[1])] : []);
  }

  function seciliGoster(x, y) {
    if (!harita) return;
    seciliXY = [x, y];
    seciliCiz();
    if (secili) katman.removeLayer(secili);
    secili = L.circleMarker(kuresele(x, y), { radius: 9, color: "#fbbf24", weight: 3, fillColor: "#fbbf24", fillOpacity: 0.25, interactive: false });
    secili.addTo(katman);
  }

  // Konum aramasında bulunan yere haritayı götürür
  function odakla(x, y) {
    if (!harita) return;
    harita.flyTo(kuresele(x, y), Math.max(harita.getZoom(), 17), { duration: 0.8 });
  }

  function boyutYenile() {
    if (harita) harita.invalidateSize();
  }

  window.gercekHarita = { kullanilabilir, evAyarla, kur, sigdir, bolgeleriCiz, telemetri, seciliGoster, boyutYenile, kuresele, odakla };
})();
