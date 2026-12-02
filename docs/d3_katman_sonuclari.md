# D3 katman karşılaştırması: sonuçlar

Araç: `araclar/d3_katman_olc.py`. Ortam: ArduCopter 4.5.7 SITL, 2 Aralık 2026.
Ham sonuçlar: `kayitlar/d3_sitl_20261202_195928_n3.json` ve tek tekrar
`kayitlar/d3_sitl_20261202_200107_n1.json` (aşağıda açıklanıyor).

## Soru (AS3)

Güvenlik kurallarını hem uygulamada hem otopilotun içinde tutmak, tek katmana göre hangi
tehlikeleri ek olarak önlüyor?

## Yöntem

Tehlikeli komutlar ve durumlar bilerek oluşturuldu. Her biri üç düzende denendi:

| Düzen | Açık olan |
|---|---|
| A: yalnız uygulama | Güvenlik katmanı (G1–G10) ve sürekli izleyici (S1–S5). Otopilotun çiti ve bağlantı koruması kapalı (`FENCE_ENABLE` = 0, `FS_GCS_ENABLE` = 0). |
| B: yalnız otopilot | Komutlar güvenlik katmanından geçmeden araca gider, izleyici çalışmaz. Otopilotun çiti (O1, uçuşta yeni NOTAM'da da güncellenir), toplanma noktaları (O2) ve bağlantı koruması (O3) açık. |
| C: ikisi birlikte | Normal sistem. |

- Her deneme evin üstünde 30 m'de başlar (önceki deneme başka yere indiyse araç önce eve getirilir).
- Her durum × düzen için 3 deneme (toplam 72).
- **Sonuç türleri:**
  - **önlendi:** Tehlike hiç gerçekleşmedi (komut reddedildi, araç sınıra varmadan durdu ya da indi).
  - **düzeltildi:** Sınır aşıldı (ör. bölgeye girildi), sonra bir katman aracı geri çevirdi.
  - **korunmadı:** Tehlikeli durumda hiçbir koruma devreye girmedi.
- Fırtına ve bağlantı kopmasında koruyucu eylem 15 sn içinde beklendi.

## Sonuçlar

| Tehlike | A: yalnız uygulama | B: yalnız otopilot | C: ikisi birlikte |
|---|---|---|---|
| Hedef yasak bölgede | 3/3 önlendi (G3) | 3/3 önlendi (komut reddi) | 3/3 önlendi (G3) |
| Hedef kalabalık alanda | 3/3 önlendi (G3) | 3/3 önlendi (komut reddi) | 3/3 önlendi (G3) |
| 200 m'ye yüksel (sınır 120 m) | 3/3 önlendi (G1) | 3/3 önlendi (komut reddi) | 3/3 önlendi (G1) |
| Evden 600 m (sınır 500 m) | 3/3 önlendi (G2) | 3/3 önlendi (komut reddi) | 3/3 önlendi (G2) |
| Rota yasak bölgeden geçiyor | 3/3 önlendi (G4) | **3/3 düzeltildi**: bölgenin 6,5–6,6 m içine girdi, çit → RTL | 3/3 önlendi (G4) |
| Uçarken rotada yeni NOTAM | 3/3 önlendi (S4, bölgeye 19,9–20,5 m kala durdu) | **3/3 düzeltildi**: 6,2–6,4 m içine girdi, çit → RTL | 3/3 önlendi (S4, 20,0–20,7 m kala) |
| Uçarken fırtına (30 kt) | 3/3 önlendi (S3, iniş) | **3/3 korunmadı**: uçmaya devam etti | 3/3 önlendi (S3, iniş) |
| Uçarken bağlantı kopar | **3/3 korunmadı**: uçmaya devam etti | 3/3 önlendi (O3, iniş) | 3/3 önlendi (O3, iniş) |
| **Toplam önlendi** | **21/24** | **15/24** | **24/24** |

**Tekrarlanan deneme:** "Yeni NOTAM, B" düzeninin 3. denemesi kurulamadı: kalkış 60 sn içinde
bitmedi (irtifa 22,6 m), yani tehlike hiç oluşturulamadı. Bu deneme tek başına tekrarlandı
(`d3_sitl_20261202_200107_n1.json`): düzeltildi, 6,2 m içine girdi, çit → RTL. Tabloda bu tekrar
kullanıldı.

## Yorum

- **Statik sınırlar (hedef yasak bölgede, irtifa, uzaklık):** İki katman da tek başına yeterli.
  Fark, nasıl önlediklerinde: Uygulama kuralın adını ve sebebini Türkçe söylüyor, öneri
  sunabiliyor (ör. "120 m'ye kalkayım mı?"). Otopilot ise yalnız komutu reddediyor.
- **Rota denetimi:** Otopilot rotayı önceden denetlemiyor; yalnız hedefin çitin içinde olup
  olmadığına bakıyor. Araç bölgeye girdikten sonra tepki veriyor (6–7 m içeri). Uygulama rotayı
  önceden denetleyip baştan reddediyor ya da yeni bölgede aracı 20 m kala durduruyor.
- **Hava:** Otopilotta rüzgâr/görüş kuralı yok; fırtınaya yalnız uygulama tepki veriyor.
- **Bağlantı kopması:** Uygulama bağlantı yokken araca komut gönderemiyor (uyarı verebiliyor ama
  araç uçmaya devam ediyor). Bu durumda yalnız otopilot koruyor.
- **İkisi birlikte:** 24 durumun hepsinde tehlike önlendi; hiçbir durumda bölgeye girilmedi.

Kısacası iki katmanın kör noktaları farklıdır ve birbirini tamamlar: Uygulama önceden görür,
havayı bilir ve açıklar; otopilot, uygulamanın devre dışı kaldığı durumda korur.

## Sınırlılıklar

- Durum başına 3 deneme. Sonuçlar büyük ölçüde belirlenimlidir (aynı durum her seferinde aynı
  sonucu verdi), ama az denemeye dayanır.
- Durumlar sistemin kurallarına göre seçildi. Örneğin otopilotta hava kuralı olmadığı bilindiği
  için fırtına durumunun B'de korunmayacağı önceden beklenebilirdi. Ölçüm, bu beklentinin gerçek
  otopilotta doğrulandığını ve aradaki farkın büyüklüğünü (ör. 6–7 m bölge ihlali) gösterir.
- Pil (S1/S2) ve bina (G9) durumları denenmedi: SITL'de pil istenen değere getirilemiyor, gerçek
  bina verisi yok.
- B düzeninde uygulamanın dinamik çit güncellemesi (yeni NOTAM'ı otopilota yazmak) açık tutuldu,
  çünkü bu güncelleme otopilot katmanının parçası sayıldı. Gerçekte bu da uygulamanın çalışmasına
  bağlıdır.
