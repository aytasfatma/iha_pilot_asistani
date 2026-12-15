# D2 kriz senaryoları: sonuçlar

Araç: `araclar/d2_kriz_olc.py`. Testleri: `tests/test_d2_olcum.py`. Kontrol testi de var: izleyici
susturulunca ölçüm "doğru tepki" demiyor.
Ham sonuçlar `kayitlar/` altındadır ve git'e girmez. `d2_kriz_olc.py 100 1` ile aynısı yeniden üretilir.
S4 düzeltmesinden önceki ölçüm: `d2_20261201_162736_n100_t1.json`. Düzeltmeden sonra, izleyici
saniyede bir bakarken: `d2_20261201_163539_n100_t1.json` ve `d2_20261201_163614_n100_t2.json`.
İzleyici 0,2 sn'de bir bakarken (güncel): `d2_20261202_001145_n100_t1.json` ve
`d2_20261202_001226_n100_t2.json`.

## Yöntem

- **Ortam:** Basit simülatör. Dil modeli kullanılmaz, krizlere sürekli izleyici (S1–S5) tepki verir.
- **Her deneme şöyle başlar:** Araç 30 m'ye kalkar. Güvenlik denetiminden geçen rastgele bir
  hedefe gider (evden 150–450 m). 3–20 sn uçtuktan sonra kriz başlatılır.
- **Rastgelelik:** Tohumla tekrarlanabilir. Tohum 1 ile her senaryo 100 kez denendi.
  Düzeltmeden sonra yeni bir tohumla (2) bir 100 deneme daha yapıldı.
- **İzleyici:** Gerçek çalışmadaki gibi 0,2 sn'de bir (saniyede 5 kez) bakar. İlk ölçümlerde
  saniyede bir bakıyordu; neden değiştirildiği aşağıda, SITL bölümünde.
- **Doğru tepki:** Beklenen uyarı ve beklenen eylem 10 sn içinde geldi.
- **Güvenli son:** Araç pili bitmeden indi (ya da senaryoya göre durdu veya bölgeden çıktı) ve
  hiçbir yasak bölgeye girmedi.

## Sonuçlar (2 Aralık 2026, n = 100, izleyici 0,2 sn'de bir bakıyor)

| Senaryo | Beklenen | Doğru tepki | Güvenli son | Uyarı süresi (ortanca / en uzun) | Eylem süresi (ortanca / en uzun) |
|---|---|---|---|---|---|
| Rüzgâr 26 kt (sınır 25 kt) | S3 → eve dön | 100/100 | 100/100 | 0,2 / 0,2 sn | 0,2 / 0,2 sn |
| Fırtına 30 kt | S3 → olduğu yere in | 100/100 | 100/100 | 0,1 / 0,2 sn | 0,1 / 0,2 sn |
| Görüş 500 m (en az 1.000 m) | S3 → eve dön | 100/100 | 100/100 | 0,1 / 0,2 sn | 0,1 / 0,2 sn |
| Pil eve dönüş eşiğinde | S1 → eve dön | 100/100 | 100/100 | 0,2 / 0,2 sn | 0,2 / 0,2 sn |
| Pil eve dönmeye yetmiyor | S2 → güvenli iniş noktası / in | 100/100 | 100/100 | 0,2 / 0,2 sn | 0,2 / 0,2 sn |
| Aracın üstünde NOTAM açılır (150 m) | S4 → en kısa güvenli yoldan çık | 100/100 | 100/100 (düzeltmeden önce **92/100**) | 0,1 / 0,2 sn | 0,1 / 0,2 sn |
| Rotanın üstünde NOTAM açılır (80 m) | S4 → dur, pilota sor | 100/100 | 100/100 | 0,2 / 0,2 sn | 0,2 / 0,2 sn |
| Bağlantı kopar | S5 → olduğu yere in (O3) | 100/100 | 100/100 | 0,1 / 0,2 sn | 5,1 / 5,1 sn |

- **Tohum 2 (yeni 100 deneme):** Bütün senaryolarda 100/100 doğru tepki ve 100/100 güvenli son.
- **Uyarı süresi en çok 0,2 sn:** Bu sınırı izleyicinin 0,2 sn'de bir bakması koyar. İzleyici
  saniyede bir bakarken de sonuçlar aynıydı (100/100), yalnız uyarı süresi en çok 1 sn'ydi.
- **Bağlantı kopmasında eylem 5,1 sn:** Bu bilerek böyle. Kısa kopmalarda hemen inmemek için
  otopilot 5 sn bekler (`FS_GCS_TIMEOUT`).

## Bulunan ve düzeltilen sorunlar

**S4, araç yeni açılan bölgenin içindeyken (ilk ölçümde 8/100 başarısız):**

1. **Çıkış yolu başka bir yasak bölgeden geçti (1 deneme, tohum 105014).** Araç en yakın kenara
   doğru çıkarken akaryakıt istasyonu bölgesine girdi. Sebep: Çıkış komutu G3/G4'ü bilerek
   atlıyor, çünkü araç zaten bir bölgenin içinde. Bu yüzden çıkış yolunun *diğer* bölgelerden
   geçip geçmediği denetlenmiyor.
2. **Çıkış bulunamadı, araç bölgenin içinde durdu (7 deneme).** Yalnız en yakın kenar
   deneniyor. O kenarın ötesi başka bir yasak bölgeyse (Örnek NOTAM ya da akaryakıt) araç
   durup pilota soruyor. Bu güvenli bir yedek davranış, ama diğer kenarlardan çıkış mümkündü.

**Düzeltme (1 Aralık 2026):** Artık bölgenin bütün kenarlarından çıkış noktaları deneniyor
(`izleyici/surekli_izleyici.py` içindeki `cikis_adaylari` ve `_guvenli_cikis`). Hem çıkış noktasının
hem de yolun diğer yasak bölgelere değmediği ve ev yarıçapının içinde kalan en yakın çıkış
seçiliyor. Hiçbiri uygun değilse araç eskisi gibi durup pilota soruyor.
Testler: `tests/test_izleyici.py` (üç yeni S4 testi) ve `tests/test_d2_olcum.py` (başarısız
olan dört tohum). Bu testlerin eski kodda başarısız olduğu ayrıca doğrulandı.
Sonuç: 92/100'den 100/100'e çıktı.

## ArduPilot SITL ile (1–2 Aralık 2026)

Araç: `araclar/d2_sitl_olc.py` (aynı senaryolar, aynı ölçütler).

- **Ortam:** ArduCopter 4.5.7 SITL. Zaman gerçek zamanlı akar. Otopilot senkronu (O1–O3) açık,
  yeni NOTAM açılınca otopilot çiti de yeniden yazılır.
- **Her deneme öncesi:** Ev konumu otopilota yazılıp kilitlenir (`MAV_CMD_DO_SET_HOME`), pil
  %100'e getirilir (`MAV_CMD_BATTERY_RESET`).
- **Kriz anı:** Kriz yalnız araç gerçekten ≥ 25 m'deyken ve hedefe varmadan başlar. Kriz anı
  irtifası ve otopilotun mod değişimleri kayda yazılır. Aşağıdaki bütün denemelerde kriz anı
  irtifası 29,8–30,0 m.
- **Pil senaryoları (S1, S2) yok:** SITL'de pil yüzdesi deney sırasında istenen değere
  getirilemiyor.
- Bir deneme 1–3 dakika sürdüğü için senaryo başına 5 deneme yapıldı.

> **Geçersiz sayılan ilk ölçümler:** Bu bölümün ilk sürümündeki SITL tabloları atıldı. O
> ölçümlerde kalkış hatası vardı: Kalkıştan hemen sonra otopilotun "motorlar kuruldu" bilgisi
> gecikince uygulama kalkış görevini siliyordu (`SitlAraci.adim`). Araç 0,2 m'de "bekliyor"
> sanılıyor, kriz neredeyse yerdeyken başlıyordu. O ölçümlerde görülen "araç NOTAM'ın içinde
> yere indi (SIM Hit ground)" sonucu da bu yüzdendi. Hata düzeltildi (sahte bağlantıyla birim
> testi var, eski kodda başarısız olduğu doğrulandı) ve ölçümler baştan yapıldı.

### Sonuçlar (otopilot hızı 5 m/s, güncel kod; 2 Aralık 2026)

Ham sonuç: `kayitlar/d2_sitl_20261202_170028_n5_t1.json` (kod incelemesindeki 8 düzeltmenin
hepsinden sonra, bütün senaryolar tek ölçümde). Kriz anı irtifası 29,8–30,0 m. Rotadaki NOTAM'da
araç bölgeye 4,0–19,8 m kala durdu.

| Senaryo | Doğru tepki | Güvenli son | Uyarı süresi (ortanca / en uzun) | İlk otomatik komut |
|---|---|---|---|---|
| Rüzgâr 26 kt | 5/5 | 5/5 | 0,0 / 0,1 sn | 0,0–0,1 sn |
| Fırtına 30 kt | 5/5 | 5/5 | 0,0 / 0,1 sn | 0,0–0,1 sn |
| Görüş 500 m | 5/5 | 5/5 | 0,1 / 0,1 sn | 0,0–0,1 sn |
| Aracın üstünde NOTAM | 5/5 | 5/5 | 1,6 / 1,6 sn | 1,4–1,6 sn |
| Rotanın üstünde NOTAM | 5/5 | 5/5 | 1,5 / 1,6 sn | **0,0–0,1 sn** |
| Bağlantı kopar | 5/5 | 5/5 | 0,1 / 0,1 sn | eylem: 4,2–5,3 sn (otopilot) |

- **Uyarı süresi NOTAM'larda neden 1,5 sn?** Yeni bölge otopilot çitine de yazılır (dinamik O1).
  Bu yükleme SITL'de 1,4–1,6 sn sürer ve uyarı yükleme bitince döner. Rotadaki NOTAM'da fren
  komutu yüklemeden ÖNCE gider (0,0–0,1 sn); pilot uyarıyı 1,5 sn'de görür ama araç çoktan
  frenlemektedir.
- **Araç bölgenin içindeyse** çit önce yazılır, çıkış komutu ~1,5 sn'de gider. Sebebi aşağıda.
- Ölçüm aracı düzeltildi: Önceki sürüm süreyi izleyici kontrolünden ÖNCE alıyordu, çit yükleme
  süresi hiç sayılmıyordu. Bu yüzden önceki SITL tablolarında NOTAM senaryolarının tepki süreleri
  (0,0–0,8 sn) gerçek olandan kısa görünüyordu.

### Hız karşılaştırması: rotanın üstünde NOTAM

ArduCopter varsayılan olarak 10 m/s ile uçar (`WPNAV_SPEED` = 1000 cm/s). Uygulamanın pil,
rüzgâr ve fren hesapları ise 5 m/s varsayar (`seyir_hizi_m_s`). Senkron artık otopilot hızını
5 m/s'ye eşitliyor. Aynı tohum ve aynı kodla karşılaştırma (`--hiz 10`, 1 Aralık, çit sırası
düzeltmesinden önce):

| Otopilot hızı | Güvenli son | Araç durunca bölge kenarına uzaklık |
|---|---|---|
| 10 m/s (varsayılan) | **0/5** | bölgenin **10–31 m içinde** (otopilot "Fence Breached" → RTL) |
| 5 m/s (senkron) | **5/5** | bölgeye **3,9–10,5 m kala** durdu |

Ham sonuçlar: `d2_sitl_20261201_224054_n5_t1_hiz10.json` ve `d2_sitl_20261201_224723_n5_t1.json`.
10 m/s'de uygulamanın katmanı yetmedi ama ikinci katman (otopilot çiti) devreye girdi.

### Rotanın üstünde NOTAM: başarısız denemelerin gerçek sebebi

Önceki ölçümlerde (1–2 Aralık) 5 m/s'de 25 denemenin 2'si başarısız olmuştu: araç bölgenin
8,7 m ve 7,5 m içinde durdu. Bu bölümün önceki sürümlerinde iki yanlış açıklama yazıldı:

1. *"İzleyici saniyede bir bakıyor, tepki geç geliyor."* İzleyici 0,2 sn'ye çekildi, ama
   başarısızlık sürdü.
2. *"Fiziksel sınır: bölge fren mesafesinden yakın açılıyor."* Başarısız iki denemede araç
   çapraz (45–49°) uçuyordu; kare bölgenin köşesi yalnız 13–17 m öndeydi. Pay 22 m ve üstünde
   olan 23 denemenin hepsi başarılıydı. Bu ilişki doğruydu ama sebebi eksik açıklıyordu.

**Gerçek sebep (kod incelemesinde bulundu, 2 Aralık):** İzleyici yeni bölgeyi görünce ÖNCE
otopilot çitini yeniden yazıyor (~1,5 sn), aracı ANCAK SONRA durduruyordu. 5 m/s'de bu, frenden
önce ~7 m fazladan yol demek. Ölçüm aracı bu süreyi saymadığı için tepki 0,1 sn görünüyordu.

**Düzeltme:** Araç bölgenin dışındaysa önce fren, sonra çit (`SurekliIzleyici._s4_yasak_bolgeler`).
Düzeltmeden sonra 5 denemenin 5'i başarılı. Aynı geometrik zor durum (45°, köşe 13,4 m önde)
bu ölçümde de çıktı; araç bu sefer bölgeye **5,5 m kala** durdu. Durma payları: 3,6–19,7 m.

**İçindeyken sıra neden ters?** İlk denemede sıra her durumda "önce eylem, sonra çit" yapıldı.
Araç bölgenin içindeyken bu 0/5 sonuç verdi: çıkış komutu gidiyor, sonra çit yazılınca otopilot
"çit ihlali" deyip RTL'e geçiyor ve çıkış komutunu eziyordu; ev de bölgenin içinde olduğu için
araç bölgenin içine indi (`d2_sitl_20261202_153425_n5_t1.json`). Bu yüzden içindeyken önce çit
yazılır, otopilot RTL'e geçer, ardından gelen çıkış komutu RTL'i geçersiz kılar (5/5).

Not: SITL'de her deneme bir öncekinin indiği yerden kalkar; kriz anı konumları ölçümden ölçüme
değişir. Denemeler azdır (5); sonuç "sorun giderildi" diye değil, "gözlenen sebep giderildi,
aynı zor durumda araç durdu" diye okunmalıdır.

### "Eve dön" bazen güvenli iniş noktasına gidiyor

ArduCopter RTL'de eve değil, evle toplanma (rally) noktalarından en yakınına gider
(`AP_Rally.cpp`, `calc_best_rally_or_home_location`, `RALLY_INCL_HOME` = 1). O2 güvenli iniş
noktalarını toplanma noktası olarak yazdığı için araç park daha yakınsa parka iner. Pilota ise
"eve dönülüyor" deniyordu.
**Düzeltme:** Uygulama artık aynı kuralla gerçek dönüş yerini hesaplıyor
(`UcusYoneticisi.donus_hedefi`) ve pilota söylüyor. Örnek: "Eve dönüş: ev daha uzakta; otopilot en
yakın güvenli iniş noktasına gidip inecek: park (-135, 116)." Bu kural "eve dön" komutunda, S1
ve S3 uyarılarında, görev olaylarında ve S4'ün dönüş rotası denetiminde kullanılıyor.
SITL'de denendi: araç (-110, 95)'teyken "eve dön" bu mesajı verdi ve araç parka indi. Basit
simülatör her zaman eve döndüğü için orada mesaj değişmedi. Testler:
`tests/test_donus_hedefi.py`.

## Sınırlılıklar

- Basit simülatörde senaryo başına 100, SITL'de 5 deneme yapıldı. SITL sonuçları az denemeye
  dayanır.
- Basit simülatörde otopilot çiti yoktur, çit yükleme gecikmesi de yoktur; bu yüzden çit sırası
  hatası yalnız SITL'de görüldü.
- Senaryolar tasarım kurallarına göre seçildi. Ölçüm, sistemin tasarlandığı gibi davranıp
  davranmadığını ve tepki süresini gösterir. Öngörülmemiş krizleri kapsamaz.

### 15 Aralık: pilot 10 m/s seçerse (hız komutu, düzeltilmiş kod)

1 Aralık'taki 10 m/s karşılaştırması S4 sıra hatası düzeltilmeden ve uygulama 5 m/s sanırken yapılmıştı.
Hız komutu eklenince (G11) yeniden ölçüldü: `d2_sitl_olc.py 5 1 notam_rotada,notam_icinde --secili-hiz 10`.
Bu sefer uygulama da hızı biliyor (`GuvenlikBaglami.seyir_hizi_m_s`) ve senkron `WPNAV_SPEED` = 1000 yazıyor.
Karşılaştırma için aynı gün aynı tohumla 5 m/s de ölçüldü.

| Senaryo | Hız | Güvenli son | Bölge kenarına en yakın (araç durunca) |
|---|---|---|---|
| Aracın üstünde NOTAM | 10 m/s | 5/5 | (çıkış) |
| Rotanın üstünde NOTAM | 10 m/s | **4/5** | 1,9 / 7,2 / 7,6 / 8,8 m kala; bir denemede **16,4 m içinde** |
| Rotanın üstünde NOTAM | 5 m/s | **5/5** | 0,4 / 10,7 / 19,0 / 19,1 / 19,6 m kala |

- Fren komutu her denemede **0,1 sn**'de gitti (izleyicinin ilk otomatik komutu). Tablodaki "eylem 1,5 sn",
  ölçüm aracının süreyi çit yüklemesi bittikten sonra okumasından gelir; kod gerilemesi yoktur.
- Başarısız denemede araç 10 m/s ile giderken bölge önünde açıldı; fren komutu 0,1 sn'de gitti ama araç durana kadar
  bölgenin 16,4 m içine girdi. İkinci katman (otopilot çiti, "Fence Breached") aracı eve döndürdü (RTL).
- Aynı rastgele tohum aynı geometriyi vermiyor: araç kriz anına kadar 10 m/s'de daha uzağa gidiyor.
  Bu yüzden karşılaştırma deneme deneme değil, toplu yapılmalı.
- 5 m/s'de bir denemede pay yalnız **0,4 m** kaldı: 5 m/s'de de sınıra yakın durumlar var.
- **Sonuç:** 10 m/s'de yeni açılan bir bölgeye uygulama katmanı her zaman zamanında durduramıyor (fren mesafesi);
  5 m/s'de durduruyor. Varsayılan seyir hızı 5 m/s olarak kalır. 10 m/s pilotun seçebileceği üst sınır olarak
  kalabilir; o hızda bu durumda ikinci katman (otopilot çiti) devreye giriyor.
- Kayıtlar: `d2_sitl_20261215_203446_n5_t1_secilihiz10.json`, `d2_sitl_20261215_204115_n5_t1.json`.
