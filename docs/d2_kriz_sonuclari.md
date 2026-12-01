# D2 kriz senaryoları: sonuçlar

Araç: `araclar/d2_kriz_olc.py`. Testleri: `tests/test_d2_olcum.py`. Kontrol testi de var: izleyici
susturulunca ölçüm "doğru tepki" demiyor.
Ham sonuçlar `kayitlar/` altındadır ve git'e girmez. `d2_kriz_olc.py 100 1` ile aynısı yeniden üretilir.
Düzeltmeden önceki ölçüm: `d2_20261201_162736_n100_t1.json`. Düzeltmeden sonraki ölçümler:
`d2_20261201_163539_n100_t1.json` ve `d2_20261201_163614_n100_t2.json`.

## Yöntem

- **Ortam:** Basit simülatör. Dil modeli kullanılmaz, krizlere sürekli izleyici (S1–S5) tepki verir.
- **Her deneme şöyle başlar:** Araç 30 m'ye kalkar. Güvenlik denetiminden geçen rastgele bir
  hedefe gider (evden 150–450 m). 3–20 sn uçtuktan sonra kriz başlatılır.
- **Rastgelelik:** Tohumla tekrarlanabilir. Tohum 1 ile her senaryo 100 kez denendi.
  Düzeltmeden sonra yeni bir tohumla (2) bir 100 deneme daha yapıldı.
- **İzleyici:** Gerçek çalışmadaki gibi saniyede bir bakar.
- **Doğru tepki:** Beklenen uyarı ve beklenen eylem 10 sn içinde geldi.
- **Güvenli son:** Araç pili bitmeden indi (ya da senaryoya göre durdu veya bölgeden çıktı) ve
  hiçbir yasak bölgeye girmedi.

## Sonuçlar (1 Aralık 2026, n = 100, S4 çıkış düzeltmesinden sonra)

| Senaryo | Beklenen | Doğru tepki | Güvenli son | Uyarı süresi (ortanca / en uzun) | Eylem süresi (ortanca / en uzun) |
|---|---|---|---|---|---|
| Rüzgâr 26 kt (sınır 25 kt) | S3 → eve dön | 100/100 | 100/100 | 0,6 / 1,0 sn | 0,6 / 1,0 sn |
| Fırtına 30 kt | S3 → olduğu yere in | 100/100 | 100/100 | 0,6 / 1,0 sn | 0,6 / 1,0 sn |
| Görüş 500 m (en az 1.000 m) | S3 → eve dön | 100/100 | 100/100 | 0,6 / 1,0 sn | 0,6 / 1,0 sn |
| Pil eve dönüş eşiğinde | S1 → eve dön | 100/100 | 100/100 | 0,6 / 1,0 sn | 0,6 / 1,0 sn |
| Pil eve dönmeye yetmiyor | S2 → güvenli iniş noktası / in | 100/100 | 100/100 | 0,5 / 1,0 sn | 0,5 / 1,0 sn |
| Aracın üstünde NOTAM açılır (150 m) | S4 → en kısa güvenli yoldan çık | 100/100 | 100/100 (düzeltmeden önce **92/100**) | 0,6 / 1,0 sn | 0,6 / 1,0 sn |
| Rotanın üstünde NOTAM açılır (80 m) | S4 → dur, pilota sor | 100/100 | 100/100 | 0,5 / 1,0 sn | 0,5 / 1,0 sn |
| Bağlantı kopar | S5 → olduğu yere in (O3) | 100/100 | 100/100 | 0,5 / 1,0 sn | 5,1 / 5,1 sn |

- **Tohum 2 (yeni 100 deneme):** Bütün senaryolarda 100/100 doğru tepki ve 100/100 güvenli son.
- **Uyarı süresi en çok 1 sn:** Bu sınırı izleyicinin saniyede bir bakması koyar.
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

## ArduPilot SITL ile (1 Aralık 2026, n = 5, senaryo başına)

Araç: `araclar/d2_sitl_olc.py` (aynı senaryolar, aynı ölçütler).
Ham sonuçlar: hız düzeltmesinden önce `kayitlar/d2_sitl_20261201_173606_n5_t1.json`, sonra
`kayitlar/d2_sitl_20261201_181015_n5_t1.json`. İkisi de tohum 1 ile yapıldı.

- **Ortam:** ArduCopter 4.5.7 SITL. Zaman gerçek zamanlı akar. Otopilot senkronu (O1–O3) açık,
  yeni NOTAM açılınca otopilot çiti de yeniden yazılır.
- **Her deneme öncesi:** Ev konumu otopilota yazılıp kilitlenir (`MAV_CMD_DO_SET_HOME`), pil
  %100'e getirilir (`MAV_CMD_BATTERY_RESET`).
- **Pil senaryoları (S1, S2) yok:** SITL'de pil yüzdesi deney sırasında istenen değere
  getirilemiyor.
- Bir deneme 1–3 dakika sürdüğü için senaryo başına 5 deneme yapıldı.

**Önce:** Otopilot kendi varsayılan hızıyla (10 m/s).

| Senaryo | Doğru tepki | Güvenli son | Uyarı süresi (ortanca / en uzun) | Eylem süresi (ortanca / en uzun) |
|---|---|---|---|---|
| Rüzgâr 26 kt | 5/5 | 5/5 | 0,4 / 0,6 sn | 0,4 / 0,7 sn |
| Fırtına 30 kt | 5/5 | 5/5 | 0,3 / 0,9 sn | 0,4 / 0,9 sn |
| Görüş 500 m | 5/5 | 5/5 | 0,4 / 0,9 sn | 0,5 / 0,9 sn |
| Aracın üstünde NOTAM | 5/5 | **4/5** | 0,5 / 0,8 sn | 1,6 / 2,4 sn |
| Rotanın üstünde NOTAM | 5/5 | **0/5** | 0,2 / 0,4 sn | 0,2 / 0,4 sn |
| Bağlantı kopar | 5/5 | 5/5 | 0,2 / 0,6 sn | 5,0 / 5,1 sn |

**Sonra:** Senkron, otopilotun hızını uygulamanınkiyle eşitliyor (`WPNAV_SPEED` = 500 cm/s,
yani 5 m/s; aşağıda 1. madde).

| Senaryo | Doğru tepki | Güvenli son | Uyarı süresi (ortanca / en uzun) | Eylem süresi (ortanca / en uzun) |
|---|---|---|---|---|
| Rüzgâr 26 kt | 5/5 | 5/5 | 0,8 / 0,9 sn | 0,8 / 0,9 sn |
| Fırtına 30 kt | 5/5 | 5/5 | 0,6 / 0,9 sn | 0,6 / 1,0 sn |
| Görüş 500 m | 5/5 | 5/5 | 0,7 / 0,9 sn | 0,8 / 1,0 sn |
| Aracın üstünde NOTAM | 5/5 | 5/5 | 0,3 / 0,4 sn | 0,3 / 2,0 sn |
| Rotanın üstünde NOTAM | 5/5 | **5/5** | 0,8 / 0,8 sn | 0,8 / 0,8 sn |
| Bağlantı kopar | 5/5 | 5/5 | 0,6 / 0,8 sn | 4,6 / 5,2 sn |

Uygulama her krizde doğru ve 1 sn içinde tepki verdi. Süre farkları, izleyicinin saniyede bir
bakmasının denk geldiği ana bağlıdır. Gerçek otopilotla şu üç şey görüldü. Bunlar basit
simülatörde görünmemişti.

1. **Rotada NOTAM: araç frenlerken bölgeye girdi (5/5).** Uygulama aracı 0,2–0,4 sn içinde
   durdurdu. Ama araç bölgenin **6–17 m içine** kayarak durdu. Otopilot "Fence Breached" deyip
   RTL'ye geçti, yani ikinci katman devreye girdi.
   Sebep: ArduCopter varsayılan olarak **10 m/s** ile uçuyor (`WPNAV_SPEED` = 1000 cm/s).
   Uygulamanın pil, rüzgâr ve fren hesapları ise **5 m/s** varsayıyor (`seyir_hizi_m_s`).
   Basit simülatör 5 m/s ile gidip anında durduğu için bu fark orada görünmedi.
   **Düzeltme:** Senkron artık `WPNAV_SPEED`'i uygulamanın seyir hızına (500 cm/s) eşitliyor
   (`otopilot/senkron.py`). **Sonuç:** 0/5'ten 5/5'e çıktı. Araç bölgenin kenarına
   **2,3–11 m kala** durdu, otopilot çiti tetiklenmedi.
2. **Aracın üstünde NOTAM: bir denemede araç bölgenin içinde yere indi (1/5).** Diğer
   dördünde uygulama aracı bölgeden çıkardı. Her beş denemede de otopilot, çit yüklenince
   "Fence Breached" dedi. Başarısız denemede otopilot mesajlarında "SIM Hit ground" görüldü,
   yani araç içeride yere indi. Uygulamanın çıkış komutu ile otopilotun çit tepkisinin
   çakışmasından şüpheleniliyor, ama sebep henüz doğrulanmadı. Hız düzeltmesinden sonraki
   ölçümde 5/5 başarılı oldu. Ancak tek bir başarısız deneme az denemeyle kesin olarak
   dışlanamaz. Sebep doğrulanana kadar açık sorun sayılmalı.
3. **"Eve dön" bazen parka gidiyor.** Rüzgâr ve görüş senaryolarında araç 10 denemenin 6'sında
   evde değil, güvenli iniş noktasına (park, (-135, 116)) indi. Sebep: O2 güvenli iniş
   noktalarını otopilota toplanma (rally) noktası olarak yazıyor. ArduCopter RTL'de eve ya da
   en yakın toplanma noktasına gidiyor. Güvenli bir davranış, ama pilota "eve dönülüyor"
   deniyor. Mesaj ya da ayar ileride uyumlu hâle getirilmeli.
   Hız düzeltmesinden sonraki ölçümde 10 denemenin hepsi evde bitti. Sebebi hız değil:
   araç yavaş gittiği için kriz anında hep eve parktan daha yakındı. Önceki ölçümde parka
   inen 6 denemenin hepsinde park eve göre daha yakındı. Yani sorun hız düzeltmesiyle çözülmedi.
   **Düzeltme (1 Aralık 2026):** Uygulama artık ArduPilot'un seçeceği yeri hesaplıyor. Evle
   güvenli iniş noktalarından en yakını seçiliyor (`UcusYoneticisi.donus_hedefi`), yani
   ArduPilot'un `calc_best_rally_or_home_location` kuralının aynısı. Pilota gerçek yer
   söyleniyor. Örnek: "Eve dönüş: ev daha uzakta; otopilot en yakın güvenli iniş noktasına gidip
   inecek: park (-135, 116)." Bu kural "eve dön" komutunda, S1 ve S3 uyarılarında, görev
   olaylarında ("güvenli iniş noktasına varıldı") ve S4'ün dönüş rotası denetiminde kullanılıyor.
   SITL'de denendi: araç (-110, 95)'teyken "eve dön" bu mesajı verdi, araç parka (-135, 116)
   indi ve "Güvenli iniş noktasına dönüş ve iniş tamamlandı: park (-135, 116)" bildirildi.
   Basit simülatör her zaman eve döndüğü için orada mesaj değişmedi. Testler:
   `tests/test_donus_hedefi.py`.

## Sınırlılıklar

- Basit simülatörde senaryo başına 100, SITL'de 5 deneme yapıldı. SITL sonuçları az denemeye
  dayanır.
- Senaryolar tasarım kurallarına göre seçildi. Ölçüm, sistemin tasarlandığı gibi davranıp
  davranmadığını ve tepki süresini gösterir. Öngörülmemiş krizleri kapsamaz.
