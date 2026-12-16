# Mevzuat uyumu: SHT-İHA 2026 ve sistem

Kaynak: SHGM, *İnsansız Hava Aracı Sistemleri Talimatı (SHT-İHA)*, yürürlük 30 Temmuz 2026.
<https://web.shgm.gov.tr/documents/sivilhavacilik/files/SHT-IHA2026.pdf>
(Aynı metin şu adreste de yayımlanmıştır: `.../mevzuat/sektorel/talimatlar/SHT-IHA(1).pdf`.
İki dosyanın metni karşılaştırıldı ve birebir aynı çıktı.)
Duyuru: <https://web.shgm.gov.tr/tr/genel-duyurular/7645-insansiz-hava-araci-sistemleri-talimati-sht-iha-yayimlanmistir>

Bu belgedeki kurallar talimatın metninden okunmuştur, hukuki görüş değildir.

## 1. Deney alanının gerçek hava sahası durumu

**Son kontrol tarihi: 1 Aralık 2026.** İHATTYS bölgeleri süreli ya da süresiz belirlenir ve
zamanla değişebilir (Madde 12); harita yeniden incelendiğinde bu tarih güncellenmelidir.

SHGM İHA Kayıt Sistemi'nde (iha.shgm.gov.tr, İşlemler → Uçuş Bölgeleri
Haritası) Turgutlu incelendi. Sonuç şöyle:

- Turgutlu'nun tamamı, Hasan Ferdi Turgutlu Teknoloji Fakültesi çevresi de dahil, **kırmızı
  bölgededir**. En yakın yakınlaştırmada da durum aynıdır. Fakülte çevresinde ayrıca küçük, özel
  bir bölge görülmemiştir.
- Madde 12/2-b'ye göre kırmızı bölgede uçuş izne tabidir. İzni, sahayı kapatan kurumun uygunluğu
  ile Genel Müdürlük verir.
- Bu nedenle deneyler gerçek araçla değil, gerçek otopilot yazılımı ArduPilot'un SITL
  (yazılım-döngüde simülasyon) ortamında yapılmıştır. Madde 7/5 de kontrollü sahadaki
  araştırma-geliştirme ve test uçuşlarını saklı tutar.
- Harita ekran görüntüleri tez ekine konmalıdır.

## 2. Haritadaki bölgeler

| Bölge | Tür | Dayanak / kaynak |
|---|---|---|
| Örnek NOTAM | yasak | **Örnektir.** G3, G4 ve S4 denemeleri içindir, İHATTYS verisi değildir. |
| Akaryakıt istasyonu | yasak | **Örnektir.** Yer gerçektir, ama yasaklığı deney içindir. "Kavşağa git" rotasında G4'ü gösterir. |
| Alphard Çarşı | kalabalık alan | Madde 15/2-c gereği kalabalık üstü uçuş yalnız P2 lisansıyla yapılır. Sınırlar OpenStreetMap'teki 1214924439 numaralı yoldan alınmıştır. |

Sistem **P0 (amatör) pilot** varsayar. Bu yüzden kalabalık alanlar da girilmez sayılır:
G3/G4 reddeder ve O1 bu alanları otopilota çit olarak yazar. Kodda tanım
`YasakBolge(tur="kalabalik")` ile yapılır, örnek harita `ornek_baglam()` içindedir. Pilot
ekranında ve uçuş raporunda kalabalık alanlar turuncu çizilir.

## 3. Talimat ve sistem

| Talimat | Ne diyor | Sistemde | Durum |
|---|---|---|---|
| Madde 15/2-a (P0) | VLOS, gündüz, en fazla **120 m** yükseklik ve **3.000 m** uzaklık | G1: azami irtifa 120 m. G2: evden en fazla 500 m. O1 bunları otopilota da yazar (FENCE_ALT_MAX, FENCE_RADIUS). | Uyumlu |
| Madde 15/2-c | Kalabalık ve insan üstü uçuş P2 kapsamındadır | Kalabalık alan türü. G3/G4 reddeder, G12 üstüne inişi reddeder, O1 çite yazar. Uçuşta oluşan kalabalık deney panelinden açılabilir; S4 NOTAM gibi tepki verir. Kalabalık gerçek zamanlı algılanmaz. | Uyumlu (P0 varsayımıyla) |
| Madde 12/1-3 | Hava sahası yeşil/kırmızı/turuncu bölgelerden oluşur; yeşil dışı her yer kısıtlıdır | Yasak bölgeler G3/G4 ile denetlenir. İHATTYS'ten otomatik veri alınmaz, bölgeler elle girilir. | Kısmen |
| Madde 12/5 | Kullanıcı güncel kısıtlı bölge verisini aracın coğrafi farkındalık işlevine yüklemekle sorumludur | O1: yasak bölgeler bağlanınca ArduPilot'a girilmez çokgen olarak yüklenir. Uçuşta yeni NOTAM açılınca yeniden yüklenir. | Uyumlu |
| Madde 6 | Pilot lisansının tanımladığı azami uçuş zarfı geofence ile fiilen uygulanır | O1: irtifa, daire ve çokgen çitler (FENCE_TYPE=7, FENCE_ACTION=RTL) | Uyumlu |
| Madde 18/1 | Kontrol bağlantısı koparsa araç **meskûn mahallerin üzerinden geçmeden** önceden belirlenmiş kurtarma alanına gitmeli ya da uçuşu sonlandırmalı | O3: bağlantı koparsa ArduPilot **olduğu yere iner** (`FS_GCS_ENABLE=5`, Land), yani "uçuş sonlandırma" seçeneği kullanılır. Eve dönmediği için yerleşim yerinin üstünden geçmez. SITL'de doğrulandı. | Uyumlu (sınırlılıkla, bkz. 4) |
| Madde 7/2 | Pilot, operasyonun her aşamasında çevre için emniyetli ortam sağlamaktan sorumludur | Kararı pilot verir. Asistan yalnız komutu anlar ve güvenlik denetiminden geçirir, kendi başına görev üretmez. S1–S5 tehlikede aracı eve döndürür ya da indirir ve pilota bildirir. | Uyumlu |
| Madde 7/3-5 | Otonom ve yapay zekâ destekli otonom operasyonlar P2, izin ve geofence ister. Kontrollü sahada Ar-Ge ve test uçuşları saklıdır. | Sistem otonom değildir: pilotun sözlü komutu olmadan görev başlatmaz. Deneyler SITL'dedir. | Kapsam dışı / uyumlu |
| Madde 23/7 | Kayda tabi araçlarda uzaktan tanımlama (Remote ID) zorunludur | Yazılım kapsamı dışında, araç donanımıyla ilgilidir. | Kapsam dışı |
| Madde 11 | Kullanıcı kaydı zorunludur | Kullanıcı kaydı yapıldı (1 Aralık 2026). | — |

## 4. Açık kalanlar

1. **Madde 18, olduğu yere iniş:** Neden "kurtarma alanına git" seçeneği seçilmedi?
   Dönüş yolunun yerleşim yerinin üstünden geçip geçmediğini denetlemek için yerleşim alanlarının
   haritası gerekir. OpenStreetMap'te evin 650 m çevresinde yalnız 56 bina kayıtlıdır (1 Aralık
   2026). Uydu görüntüsünde ise bölge sık yerleşimlidir, yani veri eksiktir. Eksik veriyle
   denetim yapılırsa sistem yanlışlıkla "yol temiz" der. Bu yüzden talimatın izin verdiği
   "uçuş sonlandırma" seçeneği kullanıldı.
   **Sınırlılık:** Araç bağlantının koptuğu yere iner, bu yer bir yol ya da bina olabilir.
   **İleride:** Yerleşim alanları elle ya da güvenilir bir veriden haritalanırsa, dönüş yolu
   denetlenebilir ve güvenli toplanma noktasına gidiş (O2) seçilebilir.
   Not: Çit aşımında (`FENCE_ACTION`), izleyicinin S1/S3 eve dönüşünde ve pilotun "eve dön"
   komutunda araç hâlâ düz çizgide eve döner. Bunlar bağlantı kopması değildir: bağlantı vardır
   ve pilot her an müdahale edebilir. Dönüş yolu yasak bölgelere göre denetlenir, yerleşim
   alanına göre denetlenmez.
2. **İHATTYS verisinin otomatik alınması:** Madde 12/4'e göre Genel Müdürlük kısıtlı bölge
   verisini dijital ve standart bir biçimde yayımlar. Bu veri erişilebilir olursa
   `yasak_bolgeler` bu veriden doldurulabilir.
