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

## Sınırlılıklar

- Bu ölçüm basit simülatörle yapıldı. ArduPilot SITL ile aynı senaryolar ayrıca koşulmalıdır.
  Gerçek zamanlı çalıştığı için yavaştır, daha az deneme yapılabilir.
- Senaryolar tasarım kurallarına göre seçildi. Ölçüm, sistemin tasarlandığı gibi davranıp
  davranmadığını ve tepki süresini gösterir. Öngörülmemiş krizleri kapsamaz.
