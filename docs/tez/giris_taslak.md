# Giriş (taslak)

> **Taslak notu (yazar için, tezden silinecek):**
> - Bu metin yapay zekâ desteğiyle (Claude) proje belgelerinden ve `literatur_taslak.md`'deki
>   kaynaklardan derlenmiştir. Kendi cümlelerinle yeniden yaz.
> - Bilerek **sayısal pazar / kaza istatistiği** konmadı: doğrulanmış bir kaynağımız yok. Eklemek
>   istersen resmî bir kaynaktan (ör. SHGM, ICAO) al ve kaynakçaya ekle **[KAYNAK EKLE]**.
> - "Bu alanda ilk" gibi iddialar yoktur; katkılar bu çalışmanın yaptıklarıyla sınırlı yazılmıştır.
> - **[KARAR]**: D4 (kullanıcı çalışması) yapılmazsa AS4 ve ilgili cümleler çıkarılmalı ya da
>   "gelecek çalışma" olarak yazılmalıdır.

## 1.1 Arka plan ve problem

İnsansız hava araçları (İHA) haritalama, tarım, arama-kurtarma ve denetim gibi pek çok alanda
kullanılmaktadır. Uçuş sırasında pilot yalnızca aracı yönetmez; aynı anda pilin yetip
yetmeyeceğini, rüzgârı, görüş koşullarını, yasak ve kısıtlı bölgeleri ve uçuş mevzuatını da
gözetmek zorundadır. Türkiye'de bu kurallar Sivil Havacılık Genel Müdürlüğü'nün *İnsansız Hava
Aracı Sistemleri Talimatı* (SHT-İHA 2026) ile belirlenmiştir: azami uçuş yüksekliği, kalabalık
üstü uçuş yasağı, kısıtlı bölgelerin aracın coğrafi sınırlama işlevine yüklenmesi ve bağlantı
koptuğunda aracın nasıl davranacağı bunlar arasındadır (SHGM, 2026).

Büyük dil modelleri (LLM), insanların makinelerle doğal dilde konuşmasını kolaylaştırmıştır. Son
yıllarda dil modelleriyle robot ve drone yönetimi üzerine çok sayıda çalışma yapılmıştır (Ahn vd.,
2022; Liang vd., 2022; Vemprala vd., 2023; Chen vd., 2023; Javaid vd., 2024). Pilotun "parka git",
"biraz yüksel" ya da "eve dön" gibi komutlarını doğal dille vermesi, özellikle uçuş sırasında
ekrana ve menülere bakma ihtiyacını azaltabilir.

Ancak dil modellerinin güvenlik açısından önemli sorunları vardır:

- **Halüsinasyon (uydurma):** Model, girdide olmayan bir değeri kendiliğinden üretebilir (Huang
  vd., 2025). Örneğin bu çalışmanın ilk denemelerinde yerel bir model, yalnızca "tamam" denen bir
  cümleden "30 metreye kalk" komutu üretmiştir.
- **Kandırılabilirlik:** Dil modeliyle yönetilen robotların güvenlik filtrelerinin aşılarak zararlı
  fiziksel eylemlere yönlendirilebildiği gösterilmiştir (Robey vd., 2024).
- **Gecikme:** Dil modelinin cevap süresi saniyeler mertebesindedir. Bu çalışmada ölçülen anlama
  süreleri 1–7 saniye arasındadır; 5 m/s hızla giden bir araç bu sürede 5–35 m yol alır.
- **Değişen koşullar:** Uçuş sırasında hava bozulabilir, pil beklenenden hızlı azalabilir, yeni bir
  geçici yasak bölge (NOTAM) açılabilir ya da yer istasyonuyla bağlantı kopabilir. Komutun verildiği
  an güvenli olan bir görev birkaç saniye sonra güvensiz hâle gelebilir.

Bu nedenle dil modelinin çıktısına doğrudan güvenmek yerine, onu doğrulanabilir bir güvenlik
yapısının içine yerleştirmek gerekir. Karmaşık ve tam doğrulanamayan bir bileşeni basit ve
denetlenebilir bir güvenlik katmanıyla birlikte çalıştırma fikri, kontrol sistemlerinde Simplex
mimarisi (Sha, 2001) ve havacılıkta çalışma zamanı güvencesi standardı (ASTM International, 2021)
olarak bilinmektedir. Dil modeli tabanlı robotlar için de benzer koruma katmanları önerilmiştir
(Ravichandran vd., 2025; Uysal vd., 2026).

## 1.2 Amaç

Bu çalışmanın amacı, uçuş sırasında pilotla Türkçe konuşan, ancak dil modeline körü körüne
güvenmeyen bir **İHA yardımcı pilot yazılımı** geliştirmek ve güvenliğini ölçmektir. Sistemin
temel ilkeleri şunlardır:

1. **Dil modeli aracı doğrudan yönetmez.** Model yalnızca pilotun cümlesini önceden tanımlanmış
   kalıplı bir komuta çevirir; uydurduğu değerler kodla yakalanır.
2. **Her komut iki katmanda denetlenir.** Uygulama içindeki kural tabanlı güvenlik katmanı komutu
   araca gitmeden önce denetler; aynı kurallar otopilotun (ArduPilot) içine de yazılır.
3. **Koşullar uçuş boyunca izlenir.** Sürekli bir izleyici pil, hava, yeni yasak bölge ve bağlantı
   durumunu denetler; gerektiğinde pilotu uyarır ya da kendisi güvenli bir eyleme geçer.
4. **Pilot karar vericidir.** Sistem kendi başına görev başlatmaz; yalnızca pilotun komutlarını
   anlar, denetler ve tehlike anında aracı korur.

## 1.3 Araştırma soruları

- **AS1:** Türkçe yazılı ve sesli komutlar, uçuş sırasında ne kadar doğru anlaşılmaktadır?
- **AS2:** Sistem, uçuş sırasında değişen koşullarda (fırtına, düşük pil, yeni yasak bölge,
  bağlantı kopması) ne kadar doğru ve ne kadar hızlı tepki vermektedir?
- **AS3:** Güvenlik kurallarını hem uygulamada hem otopilotun içinde tutmak, tek katmana göre hangi
  tehlikeleri ek olarak önlemektedir?
- **AS4:** Doğal dille drone yönetmek, haritaya tıklayarak yönetmeye göre kullanıcılar için daha
  hızlı ve daha kolay mıdır? **[KARAR: D4'e bağlı]**

## 1.4 Kapsam ve varsayımlar

- Tek bir çok rotorlu İHA ele alınmıştır (ArduCopter).
- Deneyler gerçek araçla değil, gerçek otopilot yazılımının bilgisayarda çalışan hâli olan
  ArduPilot SITL'de ve projede yazılan basit bir simülatörde yapılmıştır. Çalışma alanı (Turgutlu)
  İHATTYS haritasında kırmızı bölgede olduğundan gerçek uçuş izne tabidir.
- Sistem P0 (amatör) pilot lisansı varsayar (SHT-İHA 2026, Madde 15).
- Uçuştan önce çok adımlı görev planı üretmek, kamera ve nesne tespiti, birden fazla araç ve dil
  modelinin eğitilmesi kapsam dışıdır.

## 1.5 Katkılar

Bu çalışmanın katkıları şunlardır:

1. Uçuş sırasında verilen Türkçe yazılı ve sesli komutları anlayan, dil modelini yalnızca kalıplı
   komut seçen ve uydurma denetimiyle sınırlanan bir parça olarak kullanan bir yardımcı pilot
   tasarımı ve açık kaynak araçlarla gerçekleştirimi.
2. Güvenlik kurallarının hem uygulamada (G1–G11, S1–S5) hem otopilotun içinde (çit, toplanma
   noktaları, bağlantı kopması davranışı) tutulduğu ve uçuş sırasında açılan yeni yasak bölgelerin
   otopilota da yazıldığı çift katmanlı bir güvenlik yapısı.
3. Bu yapının gerçek otopilot yazılımında ölçülmesi: kriz senaryolarında doğru tepki oranı ve
   tepki süresi (D2) ile iki katmanın tek başına ve birlikte hangi tehlikeleri önlediğinin
   karşılaştırılması (D3).
4. Kuralların Türkiye'nin İHA mevzuatıyla (SHT-İHA 2026) madde madde karşılaştırılması ve
   uyarlanması (ör. kalabalık alanlar, bağlantı kopmasında olduğu yere iniş).
5. Ölçüm sürecinde bulunan hataların ve yanlış ilk açıklamaların açıkça raporlanması; ölçüm
   aracının kendisinin de doğrulanması gerektiğine ilişkin bir örnek.

## 1.6 Tezin düzeni

**[Bölüm numaralarını tezin son hâline göre düzelt.]**

- **Bölüm 2** ilgili çalışmaları özetlemektedir: dil modelleriyle robot ve drone yönetimi, sesli
  komutla İHA yönetimi, dil modeli kullanan robotlarda güvenlik ve çift katmanlı güvenlik yaklaşımı.
- **Bölüm 3** sistemin tasarımını ve yöntemi anlatmaktadır: mimari, komut anlama, güvenlik
  kuralları, sürekli izleyici, otopilot senkronu, mevzuat uyumu ve deney tasarımı.
- **Bölüm 4** bulguları sunmaktadır: komut anlama (D1), kriz senaryoları (D2), katman karşılaştırması
  (D3) ve kod incelemesiyle bulunan hatalar.
- **Bölüm 5** sonuçları, sınırlılıkları ve gelecek çalışmaları tartışmaktadır.

## Kaynaklar

Bu bölümde atıf yapılan kaynakların künyeleri `docs/tez/literatur_taslak.md` dosyasının
"Kaynaklar" kısmındadır: Ahn vd. (2022), ASTM International (2021), Chen vd. (2023), Huang vd.
(2025), Javaid vd. (2024), Liang vd. (2022), Ravichandran vd. (2025), Robey vd. (2024), Sha (2001),
SHGM (2026), Uysal vd. (2026), Vemprala vd. (2023).
