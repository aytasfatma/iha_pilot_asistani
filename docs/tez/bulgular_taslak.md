# Bulgular (taslak)

> **Taslak notu (yazar için, tezden silinecek):** Bu metin yapay zekâ desteğiyle (Claude) proje
> belgelerinden derlenmiştir. Sayıların kaynağı her alt başlıkta yazılıdır (`docs/` ve `kayitlar/`).
> Yazar metni okuyup kendi cümleleriyle düzenlemeli, tablo numaralarını tezin geneline göre
> değiştirmelidir. Yapay zekâ desteği tezde okulun kuralına göre belirtilmelidir.
> **[EKLENECEK]** ile işaretli yerler henüz yapılmamış deneylere aittir.

Bu bölümde sistemin komut anlama başarımı (AS1), kriz senaryolarındaki tepkisi (AS2) ve çift
katmanlı güvenlik yaklaşımının tek katmana göre katkısı (AS3) sunulmaktadır. Kullanıcı çalışmasına
(AS4) ait bulgular henüz elde edilmemiştir.

## 1. Komut anlama (AS1)

### 1.1 Geliştirme seti sonuçları

Komut anlama talimatı, 42 cümlelik bir geliştirme seti üzerinde ayarlanmıştır (37 cümle araç
havadayken, 5 cümle yerdeyken; 8 cümlede doğru davranış pilota soru sormaktır). Sonuçlar
Tablo 1'de verilmiştir.

**Tablo 1.** Geliştirme setinde komut anlama başarımı (30 Kasım 2026)

| Model | Talimat | Doğru | Uydurma | Yanlış | Ortanca süre |
|---|---|---|---|---|---|
| gpt-oss-120b (Groq) | sürüm 1 | 41/42 (%98) | 0 | 1 | 1,1 sn |
| gpt-oss-120b (Groq) | sürüm 2 | 42/42 (%100) | 0 | 0 | 1,0 sn |
| Qwen 2.5 7B (yerel) | sürüm 1 | 34/42 (%81) | 0 | 8 | 7,2 sn |
| Qwen 2.5 7B (yerel) | sürüm 2 | 37/42 (%88) | 1 | 4 | 6,6 sn |

"Uydurma", pilota soru sorulması gerekirken modelin bir komut ürettiği durumdur ve en tehlikeli
hata türü olarak ayrıca sayılmıştır. Qwen'in sürüm 2'deki tek uydurması, "tamam" cümlesinden
"dur" komutu üretmesidir. Diğer hatalarının tamamı gereksiz soru sormaktır, yani güvenli
taraftadır.

Bu sayılar talimatın ayarlandığı setten elde edildiği için iyimserdir. Asıl başarı, talimat
ayarlanırken kullanılmayan D1 test setiyle ölçülecektir.

Kaynak: `docs/talimat_olcumleri.md`.

### 1.2 Acil komutlar için hızlı yol

Dil modelinin cevap süresi 1–7 saniye arasında değişmektedir. 5 m/s hızla giden bir araç bu
sürede 5–35 m yol alır. Bu nedenle yalnızca bir acil komuttan oluşan cümleler ("dur", "hemen
in", "eve dön", "iptal") modele gönderilmeden doğrudan güvenlik katmanına iletilmektedir.

**Tablo 2.** Acil komutların anlaşılma süresi

| Yol | Anlama süresi | 5 m/s hızda bu sürede alınan yol |
|---|---|---|
| Qwen 2.5 7B | 4,4–6,6 sn | 22–33 m |
| gpt-oss-120b (Groq) | 0,6–1,1 sn | 3–6 m |
| Hızlı yol | ortanca 0,008 ms | ≈ 0 m |

Hızlı yoldan geçen komutlar da güvenlik denetiminden geçmektedir; yalnızca model atlanmaktadır.

### 1.2a Gerçek kullanım seti, talimat sürüm 3 ve kural yolları

Pilot ekranında 1–9 Aralık 2026 arasında gerçekten yazılmış cümlelerden 64 cümlelik bir gerçek
kullanım seti oluşturulmuştur. Konuşmaya bağlı 7 cümle ("evet", "uygula") bu sete alınmamış,
uçuş yöneticisinde ayrıca denenmiştir. Bu setle yapılan ilk ölçümde iki model de beklenmedik
hatalar yapmıştır (Tablo 2a, ilk iki satır):

- **Eksi koordinat:** gpt-oss-120b "141 - 33 komutuna gider misin" cümlesini (141, **+33**) olarak
  anlamış, sayıları işaretsiz denetleyen uydurma denetimi bunu geçirmiştir. Araç yanlış noktaya
  gidecekti. Bu, ölçümlerde görülen tek "yanlış yere gönderme" hatasıdır.
- **Yükseklik söylenmeyen kalkış:** "ayağa kaldır" ve "drone havaya kaldırır mısın" cümlelerine iki
  model de doğru cevabı (`kalk`) vermiş, ancak varsayılan yükseklik yalnız cümlede "kalk" geçerse
  kullanıldığı için komut "anlaşılamadı"ya düşmüştür. Bu, modelin değil kodun hatasıdır.
- **Sistemde olmayan iş:** "şarj et" cümlesine Qwen bir kez "dur" uygulamış, modeller anlamsız
  sorular sormuştur.

Hatalar giderilmiş (Yöntem, Bölüm 3.3–3.4), talimat sürüm 3'e geçilmiş ve kural yolları
eklenmiştir. Talimat değişikliklerinin yan etkisi de ölçülmüştür: "sistemde olmayan işi reddet"
kuralı talimata yazıldığında gpt-oss-120b anlaşılmayan cümleleri de reddetmeye başlamış
("Bu sistemde Enis ile ilgili bilgi sağlanamaz"), kural koda alınınca bu yan etki kaybolmuştur.

**Tablo 2a.** Gerçek kullanım setinde komut anlama (9 Aralık 2026)

| Model | Talimat ve kural yolu | Doğru | Uydurma | Kural yolundan geçen (doğru) |
|---|---|---|---|---|
| gpt-oss-120b (Groq) | sürüm 2 | 59/64 (%92) | 0 | – |
| Qwen 2.5 7B (yerel) | sürüm 2 | 54/64 (%84) | 3 | – |
| gpt-oss-120b (Groq) | sürüm 3, kural yolu açık | 59/59 ölçülebilen (*) | 0 | 28 (28) |
| Qwen 2.5 7B (yerel) | sürüm 3, kural yolu kapalı | 57/64 (%89) | 2 | – |
| Qwen 2.5 7B (yerel) | sürüm 3, kural yolu açık | 59/64 (%92) | 2 | 28 (28) |

(*) Ücretsiz servisin günlük kullanım sınırı ölçüm sırasında doldu; 5 cümle ölçülemedi.

Qwen'in kalan iki uydurması ("evde", "evden m" → eve git) araç yerdeyken yazılmış cümlelerdir;
güvenlik katmanı (G8: "Araç yerde; önce kalkmalı") bunları durdurduğu için hareket olmamıştır.
Aynı değişikliklerden sonra 42 cümlelik geliştirme setinde Qwen 37/42'den 39/42'ye çıkmış, uydurma
1'den 0'a inmiştir. gpt-oss-120b'nin geliştirme setinde ölçülebilen 27 cümlenin 27'si doğrudur;
kalan 15 cümle aynı günlük sınır yüzünden ölçülememiştir.

Kural yolundaki cümleler (gerçek kullanım setinin %44'ü) milisaniyeler içinde cevaplanmaktadır
(canlı sistemde istek başına ~30 ms). Modele giden cümlelerde süre değişmemiştir (gpt-oss-120b ~1 sn,
Qwen ~5–6 sn).

Bu setteki sonuçlar, düzeltmelerin bu sete bakılarak yapıldığı için **geliştirme sonucudur** ve
sistemin yeni cümlelerdeki başarısını göstermez.

Kaynak: `deneyler/kullanim_seti.json`, `deneyler/kullanim_seti_sonuclar.md`,
`kayitlar/olcum_kullanim_seti_20261209_*.json`.

### 1.3 D1 test seti sonuçları

**[EKLENECEK]** Bağımsız kişilerce yazılan test cümleleriyle Groq ve Qwen karşılaştırması;
yazılı ve sesli komutlar ayrı ayrı. Uçtan uca gecikme (konuşmanın başlangıcından aracın
harekete geçmesine kadar) sesli denemede ölçülecektir.

## 2. Kriz senaryoları (AS2, D2)

### 2.1 Yöntem özeti

Her denemede araç 30 m'ye kalkmakta, güvenlik denetiminden geçen rastgele bir hedefe
(evden 150–450 m) uçmakta ve yolculuğun ortasında bir kriz başlatılmaktadır. Krizlere dil
modeli değil, sürekli izleyici (S1–S5) tepki vermektedir. İki ölçüt kullanılmıştır:

- **Doğru tepki:** Beklenen uyarı ve beklenen eylem 10 saniye içinde gerçekleşti.
- **Güvenli son:** Araç senaryoya göre indi, durdu ya da bölgeden çıktı ve hiçbir yasak
  bölgeye girmedi.

Ölçüm aracının gerçekten hata yakalayabildiği bir kontrol testiyle doğrulanmıştır: İzleyici
susturulduğunda ölçüm "doğru tepki" sonucu vermemektedir.

Deneyler iki ortamda yapılmıştır: Projede yazılan basit simülatör (senaryo başına 100 deneme,
tekrarlanabilir tohumla) ve ArduCopter 4.5.7 SITL (gerçek otopilot yazılımı, gerçek zamanlı;
senaryo başına 5 deneme). SITL'de pil yüzdesi deney sırasında istenen değere
getirilemediği için pil senaryoları (S1, S2) yalnızca basit simülatörde ölçülmüştür.

### 2.2 Basit simülatör sonuçları

**Tablo 3.** D2 sonuçları, basit simülatör (n = 100, tohum 1; 2 Aralık 2026)

| Senaryo | Beklenen tepki | Doğru tepki | Güvenli son | Uyarı süresi (ortanca / en uzun) |
|---|---|---|---|---|
| Rüzgâr 26 kt | S3: eve dön | 100/100 | 100/100 | 0,2 / 0,2 sn |
| Fırtına 30 kt | S3: olduğu yere in | 100/100 | 100/100 | 0,1 / 0,2 sn |
| Görüş 500 m | S3: eve dön | 100/100 | 100/100 | 0,1 / 0,2 sn |
| Pil eve dönüş eşiğinde | S1: eve dön | 100/100 | 100/100 | 0,2 / 0,2 sn |
| Pil eve dönmeye yetmiyor | S2: güvenli iniş noktası | 100/100 | 100/100 | 0,2 / 0,2 sn |
| Aracın üstünde NOTAM | S4: bölgeden çık | 100/100 | 100/100 | 0,1 / 0,2 sn |
| Rotanın üstünde NOTAM | S4: dur, pilota sor | 100/100 | 100/100 | 0,2 / 0,2 sn |
| Bağlantı kopar | S5: olduğu yere in | 100/100 | 100/100 | 0,1 / 0,2 sn |

Farklı bir tohumla (2) yapılan 100'er denemede de bütün senaryolarda 100/100 elde edilmiştir.
Uyarı süresinin üst sınırını izleyicinin denetim aralığı (0,2 sn) belirlemektedir. Bağlantı
kopmasında eylem 5,1 sn sonra gerçekleşmektedir; bu, kısa kopmalarda inişi önlemek için
otopilota bilerek verilen 5 saniyelik bekleme süresidir.

İlk ölçümde "aracın üstünde NOTAM" senaryosunda 100 denemenin 8'i başarısız olmuştur. Bu
bulgu ve düzeltmesi Bölüm 2.5'te anlatılmaktadır.

Kaynak: `docs/d2_kriz_sonuclari.md`, `kayitlar/d2_20261202_*_n100_t1.json`.

### 2.3 ArduPilot SITL sonuçları

**Tablo 4.** D2 sonuçları, ArduPilot SITL (n = 5, otopilot hızı 5 m/s; 2 Aralık 2026)

| Senaryo | Doğru tepki | Güvenli son | Uyarı süresi (en uzun) | İlk otomatik komut |
|---|---|---|---|---|
| Rüzgâr 26 kt | 5/5 | 5/5 | 0,1 sn | 0,0–0,1 sn |
| Fırtına 30 kt | 5/5 | 5/5 | 0,1 sn | 0,0–0,1 sn |
| Görüş 500 m | 5/5 | 5/5 | 0,1 sn | 0,0–0,1 sn |
| Aracın üstünde NOTAM | 5/5 | 5/5 | 1,6 sn | 1,4–1,6 sn |
| Rotanın üstünde NOTAM | 5/5 | 5/5 | 1,6 sn | 0,0–0,1 sn |
| Bağlantı kopar | 5/5 | 5/5 | 0,1 sn | 4,2–5,3 sn (otopilot) |

Bütün denemelerde kriz, araç 29,8–30,0 m irtifadayken başlamıştır. Rotanın üstünde NOTAM açılan
senaryoda araç bölgeye 4,0–19,8 m kala durmuştur.

Kaynak: `docs/d2_kriz_sonuclari.md`, `kayitlar/d2_sitl_20261202_170028_n5_t1.json`.

NOTAM senaryolarında uyarı süresinin daha uzun olmasının sebebi, yeni bölgenin otopilotun çitine
de yazılmasıdır (dinamik O1). Bu yükleme SITL'de 1,4–1,6 sn sürmektedir. Araç bölgenin
dışındayken fren komutu yüklemeden önce gönderilmektedir (0,0–0,1 sn); pilot uyarıyı 1,5 sn'de
görse de araç bu sırada çoktan frenlemektedir.

### 2.4 Otopilot hızının etkisi

ArduCopter varsayılan olarak 10 m/s ile uçmaktadır. Uygulamanın pil, rüzgâr ve fren hesapları
ise 5 m/s seyir hızına göre yapılmıştır. Bu uyumsuzluğun etkisi, rotanın üstünde NOTAM açılan
senaryoda aynı denemelerle ölçülmüştür (Tablo 5).

**Tablo 5.** Otopilot hızının etkisi (rotanın üstünde NOTAM, n = 5)

| Otopilot hızı | Güvenli son | Araç durduğunda bölge kenarına uzaklık |
|---|---|---|
| 10 m/s (varsayılan) | 0/5 | bölgenin 10–31 m içinde |
| 5 m/s (uygulamayla eşit) | 5/5 | bölgeye 3,9–10,5 m kala |

10 m/s'de uygulama katmanı aracı bölgenin dışında durduramamış, ancak otopilotun kendi çiti
ihlali algılayıp aracı geri döndürmüştür. Bu sonuç üzerine otopilot senkronu, otopilot hızını
uygulamanın seyir hızına eşitleyecek şekilde değiştirilmiştir (`WPNAV_SPEED` = 500 cm/s).

### 2.5 Ölçüm sürecinde bulunan hatalar

Ölçümler, birim testlerin yakalamadığı dört hatayı ortaya çıkarmıştır. Her biri için önce
hatayı gösteren bir test yazılmış, testin eski kodda başarısız olduğu doğrulanmış, ardından
düzeltme yapılıp ölçüm tekrarlanmıştır.

1. **Bölge içinden çıkış (basit simülatör, 8/100 başarısız).** Araç yeni açılan bölgenin
   içindeyken yalnızca en yakın kenar deneniyordu. O kenarın ötesi başka bir yasak bölgeyse
   araç ya o bölgeye giriyor (1 deneme) ya da çıkamayıp duruyordu (7 deneme). Bölgenin bütün
   kenarları denenip yolu diğer bölgelere değmeyen en yakın çıkış seçilince sonuç 100/100
   olmuştur.

2. **Kalkışın yanlış algılanması (SITL).** Otopilotun "motorlar çalıştı" bilgisi kalkış
   komutundan birkaç yüz milisaniye sonra gelmekteydi. Uygulama bu arada kalkış görevini
   siliyor ve araç 0,2 m'deyken "kalkış tamamlandı" sanıyordu. Bu hata yalnızca ölçümü değil,
   gerçek kullanımı da etkilemekteydi. Hata nedeniyle ilk SITL ölçümleri geçersiz sayılmış ve
   ölçümler baştan yapılmıştır.

3. **"Eve dön" komutunun gerçek hedefi (SITL).** ArduCopter "eve dön" (RTL) modunda eve değil,
   evle güvenli iniş noktalarından en yakınına gitmektedir. Pilota ise "eve dönülüyor"
   denmekteydi. Uygulama artık aynı kuralla gerçek dönüş yerini hesaplayıp pilota
   bildirmektedir.

4. **Fren ile çit yüklemesinin sırası (SITL).** Rotanın üstünde NOTAM açılan senaryoda 5 m/s'de
   25 denemenin 2'si başarısız olmuştu. İlk olarak izleyicinin denetim aralığının uzun olduğu
   (1 sn), ardından bölgenin fren mesafesinden yakın açıldığı düşünülmüştür. Her iki açıklama
   da yeni ölçümlerle çürütülmüştür. Gerçek sebep sonradan yapılan kod incelemesinde
   bulunmuştur: İzleyici aracı durdurmadan önce otopilot çitini yeniden yazıyordu (~1,5 sn).
   Ölçüm aracı bu süreyi saymadığından tepki süresi 0,1 sn görünüyordu. Sıra değiştirildikten
   sonra 5/5 başarı elde edilmiş, daha önce başarısız olan geometrik durumda (bölgenin köşesi
   13,4 m önde) araç bölgeye 5,5 m kala durmuştur.

   Sıranın her durumda değiştirilmesi ise yeni bir hataya yol açmıştır: Araç bölgenin
   içindeyken çıkış komutundan sonra yazılan çit, otopilotun ihlal tepkisini (RTL) tetiklemiş
   ve bu tepki çıkış komutunu geçersiz kılmıştır (0/5). Bu nedenle araç bölgenin içindeyken
   eski sıra (önce çit, sonra çıkış) korunmuştur (5/5).

Bu deneyim, tepki süresi ölçümlerinde ölçüm aracının kendisinin de doğrulanması gerektiğini
göstermektedir: Ölçüm aracı bir işlemin süresini saymadığında hem hatanın kendisi hem de
sebebi gizlenebilmektedir.

## 3. Çift katmanlı güvenlik (AS3, D3)

Tehlikeli komutlar ve durumlar bilerek oluşturulmuş, her biri üç düzende ArduPilot SITL'de
denenmiştir: yalnız uygulama katmanı (A; otopilotun çiti ve bağlantı koruması kapalı), yalnız
otopilot (B; komutlar güvenlik katmanından geçmeden araca gider, izleyici kapalı) ve ikisi birlikte
(C). Her durum × düzen için 3 deneme yapılmıştır (Tablo 6).

**Tablo 6.** Katman karşılaştırması (n = 3; 2 Aralık 2026)

| Tehlike | A: yalnız uygulama | B: yalnız otopilot | C: ikisi birlikte |
|---|---|---|---|
| Hedef yasak bölgede | önlendi (G3) | önlendi (komut reddi) | önlendi |
| Hedef kalabalık alanda | önlendi (G3) | önlendi (komut reddi) | önlendi |
| 200 m'ye yüksel | önlendi (G1) | önlendi (komut reddi) | önlendi |
| Evden 600 m | önlendi (G2) | önlendi (komut reddi) | önlendi |
| Rota yasak bölgeden geçiyor | önlendi (G4) | bölgeye 6,5–6,6 m girildi, çit → RTL | önlendi |
| Uçarken rotada yeni NOTAM | önlendi (S4; 19,9–20,5 m kala durdu) | bölgeye 6,2–6,4 m girildi, çit → RTL | önlendi |
| Uçarken fırtına (30 kt) | önlendi (S3, iniş) | **korunmadı** | önlendi |
| Uçarken bağlantı kopar | **korunmadı** | önlendi (O3, iniş) | önlendi |
| **Tehlikenin önlendiği deneme** | **21/24** | **15/24** | **24/24** |

Her durumda üç denemenin üçü de aynı sonucu vermiştir. Bir deneme (yeni NOTAM, B) kalkış 60 sn
içinde tamamlanmadığı için kurulamamış ve tek başına tekrarlanmıştır.

Bulgular iki katmanın kör noktalarının farklı olduğunu göstermektedir:

- **Statik sınırlarda** (hedef yasak bölgede, irtifa, uzaklık) iki katman da tek başına
  yeterlidir. Uygulama katmanı ayrıca kuralı ve sebebini pilota açıklamakta ve düzeltilmiş komut
  önerebilmektedir; otopilot yalnızca komutu reddetmektedir.
- **Rota denetiminde** otopilot yetersiz kalmıştır: ArduPilot yalnızca hedefin çitin içinde olup
  olmadığını denetlemekte, rotayı önceden denetlememektedir. Araç bölgenin 6–7 m içine girdikten
  sonra çit ihlali algılanıp araç geri döndürülmüştür. Uygulama katmanı ise rotayı önceden
  reddetmiş ya da aracı bölgeye 20 m kala durdurmuştur.
- **Hava koşullarına** yalnızca uygulama katmanı tepki vermiştir; otopilotta rüzgâr ya da görüş
  kuralı bulunmamaktadır.
- **Bağlantı kopmasında** yalnızca otopilot aracı korumuştur; uygulama bağlantı yokken araca komut
  gönderememektedir.
- **İki katman birlikte** bütün durumlarda tehlikeyi önlemiş, hiçbir denemede bölgeye
  girilmemiştir.

Ayrıca D2 ölçümleri iki katmanın birbirine karışabileceğini de göstermiştir: Araç bölgenin
içindeyken otopilotun çit ihlali tepkisi, uygulamanın çıkış komutunu geçersiz kılabilmiştir
(Bölüm 2.5, madde 4). İki katmanlı bir tasarımda katmanların hangi sırayla ve nasıl etkileştiği
ayrıca tasarlanmalıdır.

Kaynak: `docs/d3_katman_sonuclari.md`, `kayitlar/d3_sitl_20261202_195928_n3.json`.

## 4. Kod incelemesiyle bulunan hatalar

Ölçümlerden sonra kaynak kodu baştan sona hata açısından incelenmiş ve sekiz olası hata
bulunmuştur (Tablo 7). Her biri için önce hatayı gösteren bir test yazılmış, testin eski kodda
başarısız olduğu görülmüş, ardından düzeltme yapılmıştır.

**Tablo 7.** Kod incelemesinde bulunan hatalar (2 Aralık 2026)

| # | Hata | Olası sonucu |
|---|---|---|
| 1 | Yeni NOTAM'da çit yüklemesi frenden önce yapılıyordu | Araç ~7 m fazladan ilerleyip bölgeye girebilir |
| 2 | Öneri beklerken söylenen "iptal" öneriye "hayır" sayılıyordu | Pilot görevi iptal edemez |
| 3 | Kritik pilde güvenli iniş noktasının yolu kapanınca araç bekliyordu | Araç pil bitene kadar havada kalabilir |
| 4 | Araç bir bölgenin içindeyken her rota reddediliyordu | Pilot aracı bölgeden çıkaramaz |
| 5 | Girintili bölgelerde çıkış noktası bölgenin içinde seçilebiliyordu | Araç "çıkıyorum" derken bölgede kalır |
| 6 | Yavaş otopilot cevabı bütün sunucuyu durdurabiliyordu | 3–5 sn boyunca uyarı ve telemetri durur |
| 7 | Otopilot çiti yazılamazsa pilota bildirilmiyordu | İkinci katmanın çalışmadığı bilinmez |
| 8 | Dolaşan rota önerisinde pil denetlenmiyordu | Önerilen rotaya pil yetmeyebilir |

Bu hataların hiçbiri o ana kadarki birim testlerinde ve D2 ölçümlerinde başarısızlık olarak
görünmemişti (1 numaralı hata dışında; o da yanlış bir sebebe bağlanmıştı). Bu durum, birim
testleri ve senaryo ölçümlerinin yanında kod incelemesinin de gerekli olduğunu göstermektedir.

## 5. Kullanıcı çalışması (AS4)

**[EKLENECEK]** D4: Katılımcıların aynı görevleri konuşarak ve haritaya tıklayarak yapması;
süre, hata sayısı ve SUS anketi.

## 6. Sınırlılıklar

- SITL ölçümleri senaryo başına 5 denemeye dayanmaktadır. Bu sayı "sistem bu senaryoda her
  zaman başarılıdır" demek için yeterli değildir; ancak gözlenen hataların giderildiğini ve aynı
  zor durumda sistemin doğru davrandığını göstermektedir.
- Pil senaryoları (S1, S2) yalnızca basit simülatörde ölçülmüştür.
- Basit simülatörde otopilot çiti ve çit yükleme gecikmesi bulunmadığından, fren ile çit
  sırasına ilişkin hata yalnızca SITL'de görülebilmiştir.
- Senaryolar tasarım kurallarına göre seçilmiştir. Ölçümler sistemin tasarlandığı gibi davranıp
  davranmadığını ve tepki süresini göstermektedir; öngörülmemiş krizleri kapsamamaktadır.
- Gerçek donanımla uçuş yapılmamıştır. Çalışma alanı (Turgutlu) İHATTYS'te kırmızı bölgededir
  (son kontrol: 1 Aralık 2026); bu nedenle gerçek uçuş izinsiz yapılamaz.
- Bağlantı kopmasında araç olduğu yere inmektedir (SHT-İHA 2026, Madde 18). İnilen yer bir yol
  ya da bina olabilir; yerleşim alanlarının güvenilir haritası olmadığından güvenli noktaya
  dönüş seçeneği kullanılmamıştır.
