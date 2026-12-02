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

### Sonuçlar (otopilot hızı 5 m/s, izleyici 0,2 sn'de bir bakıyor; 2 Aralık 2026)

Ham sonuç: `kayitlar/d2_sitl_20261202_132052_n5_t1.json`.

| Senaryo | Doğru tepki | Güvenli son | Uyarı süresi (ortanca / en uzun) | Eylem süresi (ortanca / en uzun) |
|---|---|---|---|---|
| Rüzgâr 26 kt | 5/5 | 5/5 | 0,0 / 0,1 sn | 0,0 / 0,1 sn |
| Fırtına 30 kt | 5/5 | 5/5 | 0,1 / 0,1 sn | 0,1 / 0,2 sn |
| Görüş 500 m | 5/5 | 5/5 | 0,1 / 0,1 sn | 0,1 / 0,2 sn |
| Aracın üstünde NOTAM | 5/5 | 5/5 | 0,1 / 0,1 sn | 0,1 / 1,7 sn |
| Rotanın üstünde NOTAM | 5/5 | 4/5 | 0,0 / 0,1 sn | 0,0 / 0,1 sn |
| Bağlantı kopar | 5/5 | 5/5 | 0,0 / 0,1 sn | 4,8 / 5,3 sn |

İzleyici saniyede bir bakarken (1 Aralık, `d2_sitl_20261201_222438_n5_t1.json`) sonuçlar aynıydı
(rotada NOTAM yine 4/5, diğerleri 5/5); yalnız uyarılar 0,2–0,8 sn'de geliyordu.

### Hız karşılaştırması: rotanın üstünde NOTAM

ArduCopter varsayılan olarak 10 m/s ile uçar (`WPNAV_SPEED` = 1000 cm/s). Uygulamanın pil,
rüzgâr ve fren hesapları ise 5 m/s varsayar (`seyir_hizi_m_s`). Senkron artık otopilot hızını
5 m/s'ye eşitliyor. Aynı tohum ve aynı kodla karşılaştırma (`--hiz 10`):

| Otopilot hızı | Güvenli son | Araç durunca bölge kenarına uzaklık |
|---|---|---|
| 10 m/s (varsayılan) | **0/5** | bölgenin **10–31 m içinde** (otopilot "Fence Breached" → RTL) |
| 5 m/s (senkron) | **5/5** | bölgeye **3,9–10,5 m kala** durdu |

Ham sonuçlar: `d2_sitl_20261201_224054_n5_t1_hiz10.json` ve `d2_sitl_20261201_224723_n5_t1.json`.
10 m/s'de uygulamanın katmanı yetmedi ama ikinci katman (otopilot çiti) devreye girdi.

### Rotanın üstünde NOTAM: başarısız denemelerin sebebi

5 m/s'de toplam 25 deneme yapıldı (iki tam ölçüm, iki ayrı ölçüm). 2'si başarısız: araç bölgenin
8,7 m ve 7,5 m içinde durdu, otopilot çiti devreye girdi ("Fence Breached" → RTL).

**İlk tahmin (yanlıştı):** İlk başarısız denemede uyarı 0,7 sn'de gelmişti. Sebebin izleyicinin
saniyede bir bakması olduğu düşünüldü ve izleyici 0,2 sn'ye çekildi. Ama 0,2 sn ile yapılan tam
ölçümde, uyarı 0,1 sn'de gelmesine rağmen bir deneme yine başarısız oldu. Yani sebep tepki
süresi değil.

**Asıl sebep: senaryonun geometrisi.** Senaryo, 80 m'lik kare bölgeyi merkezi aracın 70 m önüne
gelecek şekilde açar. Kare kuzey-güney eksenine göre durur. Araç eksen yönünde uçuyorsa bölgenin
kenarı 30 m öndedir. Araç çapraz (45°) uçuyorsa karenin köşesi yalnız 70 − 40·√2 ≈ 13 m öndedir.
Kriz anındaki konum ve uçuş yönünden hesaplanan pay (25 denemenin hepsi):

| Kriz anında bölgeye kalan yol | Deneme | Güvenli son |
|---|---|---|
| 13–17 m (yön eksene göre 45–49°) | 2 | **0/2** |
| 22–30 m | 23 | **23/23** |

Yani 5 m/s'deki araç, tepki ve frenleme dahil 13–17 m'de duramadı, 22 m ve üstünde hep durdu.
Bölge durma mesafesinden yakın açılırsa hiçbir tepki aracı dışarıda tutamaz; o durumda ikinci katman (otopilot
çiti) aracı eve döndürür. Bu, sistemin bir hatası değil, fiziksel bir sınır. Bu sınır pilotun
uçuş öncesi NOTAM'ları denetlemesinin (G3) ve otopilot çitinin neden gerekli olduğunu gösterir.

İzleyicinin 0,2 sn'de bir bakması yine de yerinde kaldı: Uyarılar 1 sn'ye kadar değil, 0,1 sn
içinde geliyor; bu da araca birkaç metre daha pay bırakıyor.
Ayrı 10 deneme (0,2 sn): `d2_sitl_20261202_002409_n10_t1.json`, 10/10 (pay 21,9–30 m).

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
- Basit simülatör aracı neredeyse anında durdurur; gerçek fren mesafesini SITL gösterir. Bu yüzden
  rotada NOTAM basit simülatörde 100/100, SITL'de 23/25.
- Senaryolar tasarım kurallarına göre seçildi. Ölçüm, sistemin tasarlandığı gibi davranıp
  davranmadığını ve tepki süresini gösterir. Öngörülmemiş krizleri kapsamaz.
