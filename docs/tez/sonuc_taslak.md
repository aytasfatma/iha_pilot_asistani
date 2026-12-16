# Sonuç (taslak)

> **Taslak notu (yazar için, tezden silinecek):** Bu metin yapay zekâ desteğiyle (Claude) Giriş,
> Yöntem ve Bulgular taslaklarından derlenmiştir. Yeni bir sonuç içermez; her sayı Bulgular
> bölümünde ya da `deneyler/` ve `docs/` altındaki ölçüm notlarında yer almaktadır. Yazar metni okuyup
> kendi cümleleriyle düzenlemelidir. **[EKLENECEK]** ile işaretli yerler D1 test seti, sesli deneme ve
> D4 kararına bağlıdır. Yapay zekâ desteği tezde okulun kuralına göre belirtilmelidir.

## 1. Özet

Bu çalışmada uçuş sırasında Türkçe yazılı ve sesli komutlarla yönetilebilen bir İHA yardımcı
pilotu tasarlanmış ve ArduPilot SITL ile projede yazılan basit bir simülatörde denenmiştir. Sistemde
dil modeli yalnızca pilotun cümlesini kalıplı bir komuta çevirmekle görevlidir. Uçuşa izin vermek
ya da vermemek dil modelinin değil, kodla yazılmış güvenlik kurallarının işidir (G1–G12). Uçuş
boyunca koşullar ayrıca sürekli izlenmekte (S1–S5) ve güvenlik kurallarının bir kısmı otopilotun
içine de yazılmaktadır (O1–O3).

## 2. Araştırma sorularına cevaplar

**AS1 (komut anlama):** Geliştirme setinde (42 cümle) internet modeli gpt-oss-120b 42/42, yerel
model Qwen 2.5 7B 37/42 doğru sonuç vermiştir (talimat sürüm 2). Pilot ekranında gerçekten yazılmış
64 cümleden oluşan gerçek kullanım setinde ise hem modelin hem de sistemin zayıf yerleri ortaya
çıkmıştır: eksi koordinatın artı anlaşılması, yükseklik söylenmeyen kalkışın "anlaşılamadı"ya düşmesi,
sistemde olmayan bir iş (şarj) istendiğinde anlamsız sorular. Bu hatalar giderilip kural yolları
eklendikten sonra yerel model gerçek kullanım setinde 54/64'ten 59/64'e çıkmış, internet modeli
ölçülebilen 59 cümlenin 59'unu doğru anlamıştır (5 cümle servisin günlük sınırı yüzünden
ölçülememiştir). Bu
sonuçlar geliştirme verisine dayandığı için iyimserdir. AS1'in asıl cevabı, talimat ayarlanırken hiç
kullanılmamış D1 test setiyle verilecektir **[EKLENECEK: D1, yazılı ve sesli]**.

**AS2 (kriz senaryoları):** Basit simülatörde sekiz kriz senaryosunun her birinde 100 denemenin
100'ünde doğru tepki verilmiş ve uçuş güvenli bitmiştir. Uyarı süresi en çok 0,2 saniyedir; bu sınırı
izleyicinin denetim aralığı belirlemektedir. ArduPilot SITL ölçümleri de aynı tepkileri göstermiş,
ölçüm sırasında bulunan hatalar düzeltilmiştir (Bulgular, Bölüm 2.5).

**AS3 (çift katmanlı güvenlik):** Tehlikenin önlendiği deneme sayısı yalnız uygulama katmanında
21/24, yalnız otopilotta 15/24, iki katman birlikteyken 24/24'tür. İki katmanın kör noktaları
farklıdır: otopilot rotayı önceden denetlemez ve hava koşullarını bilmez; uygulama katmanı ise
bağlantı koptuğunda araca komut gönderemez. İkisi birlikteyken hiçbir denemede yasak bölgeye
girilmemiştir.

**AS4 (kullanıcı çalışması):** **[KARAR: D4 yapılırsa sonucu; yapılmazsa bu soru "gelecek çalışma"
olarak yazılır.]**

## 3. Çalışmadan çıkan dersler

1. **Dil modeline sınırlı bir rol vermek işe yaramaktadır.** Model yalnızca kalıplı bir komut
   seçmekte, ürettiği her sayı, yer ve yön pilotun cümlesinde gerçekten geçiyor mu diye kodla
   denetlenmektedir. Gerçek kullanımda büyük model bile "141 - 33" cümlesini (141, +33) olarak
   anlamış, işaretsiz denetim bunu geçirmiştir. Denetim işarete duyarlı yapılınca hata yakalanmıştır.
   Bu örnek, modelin çıktısının ne kadar dikkatli denetlenmesi gerektiğini göstermektedir.
2. **Bazı kurallar talimata değil koda yazılmalıdır.** "Sistemde olmayan işi reddet" kuralı talimata
   yazıldığında modeller anlaşılmayan cümleleri de "sistemde yok" diye reddetmeye başlamıştır. Kural
   koda alındığında bu yan etki ortadan kalkmıştır. Talimattaki küçük değişiklikler, ölçülmeden
   fark edilmeyen yan etkiler doğurabilmektedir.
3. **Basit komutlar için dil modeline gerek yoktur.** Gerçek cümlelerin yaklaşık %44'ü ("parka git",
   "50 metreye kalk") kalıba tam uyan kısa komutlardır ve kuralla, beklemeden, uydurma yapmadan
   çözülebilmektedir. Dil modeli asıl olarak serbest ve karmaşık cümleler için gereklidir.
4. **Güvenliği iki katmanda tutmak tek katmandan daha fazla tehlikeyi önlemektedir;** ama iki katmanın
   birbirini nasıl etkilediği de tasarlanmalıdır (D2'de otopilotun çit tepkisi uygulamanın çıkış
   komutunu geçersiz kılmıştır).
5. **Ölçüm aracının kendisi de doğrulanmalıdır.** Ölçüm sürecinde hem sistemde hem ölçüm araçlarında
   hatalar bulunmuş ve ilk açıklamaların bir kısmının yanlış olduğu görülmüştür (Bulgular, Bölüm 2.5
   ve 4).
6. **Onaylanan öneri de yeniden denetlenmelidir.** Pilotun "evet" demesi birkaç saniye sürebilir; bu
   sürede araç hareket etmiş, koşullar değişmiş olabilir. Elle denemede, öneri verildiğinde güvenli olan
   bir rotanın onay anında yasak bölgeden geçtiği görülmüştür. Önerinin onay anında yeniden denetlenmesi
   bu hatayı yakalamıştır; önerinin geri kalanını (varınca iniş) korumak ise ayrıca düzeltilmiştir.

## 4. Sınırlılıklar

Bulgular bölümündeki sınırlılıklara ek olarak:

- Talimat sürüm 3 ve kural yolları gerçek kullanım setine bakılarak geliştirilmiştir. Bu setteki
  başarı, sistemin yeni cümlelerdeki başarısını göstermez.
- İnternet modeli ücretsiz bir servisin günlük kullanım sınırına bağlıdır. Sınır dolduğunda ya da
  internet olmadığında sistem yerel modele geçmekte, bu durumda kural yoluna uymayan komutlarda
  cevap süresi 5–6 saniyeye çıkmaktadır.
- İnternet modeli kullanıldığında pilotun cümleleri servise gönderilmektedir.
- Pilot ekranındaki yer hızı ve gidiş yönü, simülatör bu değerleri göndermediği için konumdan
  hesaplanmaktadır. "Eve dönüşe kalan süre" son 90 saniyedeki pil tüketimine dayanan bir tahmindir.
- Kalabalık alan haritada sabit tanımlıdır ya da deney panelinden elle açılır; sistem gerçek
  insanları algılamamaktadır. İniş yeri
  denetimi (G12) de yalnız haritadaki yasak ve kalabalık alanlara bakar; aracın altındaki gerçek zemin
  (su, eğim, engel, insan) görülmez. Başka yere gitmeye pil yetmediğinde ve acil otomatik inişlerde
  araç olduğu yere iner.
- Gerçek donanımla uçuş yapılmamıştır.
- Seyir hızı pilotça 2–10 m/s arasında seçilebilir (G11). Pil hesabında yavaş uçuşun daha uzun sürmesi
  hesaba katılır, hızlı uçuşa ise pay verilmez: yüksek hızda artan güç tüketimi modellenmemiştir.
  Kriz deneyleri (D2) ve katman karşılaştırması (D3) 5 m/s başlangıç hızıyla yapılmıştır; yüksek hızda
  frenleme mesafesi uzadığından yeni açılan bir yasak bölgeye tepki bu deneylerle ölçülmemiştir.

## 5. Gelecek çalışmalar

- **Kullanıcı çalışması:** Doğal dille ve haritaya tıklayarak yönetimin süre, hata ve kullanılabilirlik
  (SUS) açısından karşılaştırılması **[D4 kararına bağlı]**.
- **İzinli bir alanda gerçek uçuş:** Simülasyonda ölçülen tepkilerin gerçek araçla doğrulanması.
- **İnsan algılama:** Kalabalık alanların sabit tanım yerine kamerayla algılanması.
- **Bina verisi:** Rotadaki yüksek binalar kuralının (G9) gerçek ve eksiksiz bina verisiyle çalışması;
  çalışma alanında açık harita verisi eksiktir.
- **Daha büyük ve bağımsız test seti:** Farklı yaş ve deneyimden daha çok kişinin yazdığı ve sesli
  söylediği cümlelerle ölçüm.
- **Yerel modelin hızlandırılması:** İnternet olmadığında da kısa cevap süresi için daha küçük ya da
  bu işe özel ayarlanmış bir yerel model.
