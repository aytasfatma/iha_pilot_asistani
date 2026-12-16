# Yöntem (taslak)

> **Taslak notu (yazar için, tezden silinecek):** Bu metin yapay zekâ desteğiyle (Claude) proje
> belgelerinden derlenmiştir: `TASARIM.md`, `docs/otopilot_ayarlari.md`, `docs/mevzuat_uyumu.md`,
> `docs/talimat_olcumleri.md`, `docs/d2_kriz_sonuclari.md`, `deneyler/d1_yazim_rehberi.md`.
> Yazar metni okuyup kendi cümleleriyle düzenlemeli, şekil ve tablo numaralarını tezin geneline
> göre değiştirmelidir. **[ŞEKİL]** ile işaretli yerlere çizim konmalıdır. **[KARAR]** ile
> işaretli yerler henüz kesinleşmemiştir.

## 1. Genel yaklaşım

Bu çalışmada, uçuş sırasında pilotla Türkçe konuşan ve pilotun her komutunu iki ayrı katmanda
denetleyen bir yardımcı pilot yazılımı geliştirilmiştir. Sistem uçuştan önce görev planı
üretmez. Araç havadayken pilotun anlık komutlarını ("dur", "biraz yüksel", "parka git", "eve
dön") alır, değişen koşulları (rüzgâr, pil, yeni açılan yasak bölge, bağlantı kopması) sürekli
izler ve gerektiğinde pilotu uyarır ya da kendisi güvenli bir eyleme geçer.

Temel tasarım ilkesi şudur: **Dil modeli aracı doğrudan yönetmez.** Model yalnızca pilotun
cümlesini önceden tanımlanmış bir komut kalıbına çevirir. Her komut, araca gitmeden önce kural
tabanlı bir güvenlik katmanından geçer. Aynı kurallar otopilotun içine de yazılır. Böylece dil
modeli hata yapsa da, uygulama katmanı bir durumu kaçırsa da araç korunmaya çalışılır.

Çalışma dört araştırma sorusuna cevap aramaktadır:

- **AS1:** Türkçe yazılı ve sesli komutlar, uçuş sırasında ne kadar doğru anlaşılıyor?
- **AS2:** Sistem, uçuş sırasında değişen koşullarda (fırtına, düşük pil, yeni yasak bölge,
  bağlantı kopması) ne kadar doğru ve ne kadar hızlı tepki veriyor?
- **AS3:** Güvenlik kurallarını hem uygulamada hem otopilotun içinde tutmak, tek katmana göre
  hangi hataları ek olarak yakalıyor?
- **AS4:** Doğal dille drone yönetmek, haritaya tıklayarak yönetmeye göre kullanıcılar için daha
  hızlı ve daha kolay mı?

**Kapsam dışı:** gerçek donanımla uçuş, sabit kanatlı araçlar, dil modelinin eğitilmesi (ince
ayar), uçuştan önce çok adımlı görev planı, kamera ve nesne tespiti.

## 2. Sistem mimarisi

Sistem dokuz parçadan oluşmaktadır (Şekil 1).

**Şekil 1.** Sistem mimarisi (`docs/tez/sekil1_mimari.svg`, baskı için `sekil1_mimari.png`). Mavi kutular
uygulama içindeki güvenlik katmanını, turuncu kutular otopilot içindeki güvenlik katmanını gösterir.

**Tablo 1.** Sistemin parçaları

| # | Parça | Görevi |
|---|---|---|
| 1 | Ses → yazı | Pilotun sesini yazıya çevirir (tarayıcının Türkçe konuşma tanıması) |
| 2 | Komut anlama | Cümleyi yapılandırılmış bir komuta çevirir (dil modeli) |
| 3 | Güvenlik katmanı | Komutu G1–G12 kurallarına göre denetler |
| 4 | Uçuş yöneticisi | Aktif ve bekleyen görevi tutar; dur / devam / iptal |
| 5 | Araç katmanı | Komutu araca uygular (basit simülatör ya da MAVLink ile ArduPilot) |
| 6 | Otopilot senkronu | Güvenlik kurallarını otopilota da yazar (O1–O3) |
| 7 | Sürekli izleyici | Koşulları saniyede beş kez denetler, gerekirse müdahale eder (S1–S5) |
| 8 | Arayüz | Web tabanlı pilot ekranı: harita, telemetri, konsol, uyarılar, deney paneli |
| 9 | Kayıt | Her komut, karar ve otomatik olay dosyaya yazılır (deneyler için) |

Komut anlama, güvenlik katmanı ve araç katmanı birbirinden ayrıdır. Araç katmanı iki ayrı
uygulamayla aynı arayüzü sağlar: projede yazılan basit simülatör ve ArduPilot. Böylece uçuş
yöneticisi, güvenlik katmanı ve arayüz değiştirilmeden iki ortamda da çalışmaktadır.

**Pilot ekranında hesaplanan değerler.** Ekranda yalnız sistemin gerçek verisi gösterilir; ama
basit simülatör bazı değerleri göndermez ve bunlar ekranda hesaplanır:

- **Yer hızı:** Ardışık iki telemetri konumunun farkının zamana bölümüdür (yumuşatılmış).
  Hız göstergesinin ölçeği 0–10 m/s'dir, seyir hızı 5 m/s'dir.
- **Gidiş yönü (pusula ibresi):** Aracın baktığı yön (heading) gelmez. İbre, iki konum arasındaki
  farktan hesaplanan gidiş yönünü gösterir. Harita her zaman kuzeye bakar.
- **Eve dönüşe kalan süre:** Pilin son 90 saniyedeki gerçek azalma hızıyla, eve dönüş sınırına
  (eve dönüş pili + %20 yedek) kaç dakika kaldığıdır. Altında aynı hızla pilin bitmesine kalan
  süre gösterilir. Bu bir tahmindir; harcama hızı değişirse (hız, rüzgâr) süre de değişir.
- **Kalabalık alan:** Haritadaki kalabalık alan (Alphard Çarşı, OpenStreetMap sınırıyla) sabittir.
  Sistem gerçek insanları algılamaz; kamera ile insan algılama bu çalışmanın kapsamı dışındadır.
  Uçuş sırasında oluşan bir kalabalığı denemek için deney panelinden haritada seçilen noktada
  80 m çaplı geçici bir kalabalık alan açılabilir. Sürekli izleyici buna yeni açılan bir NOTAM gibi
  tepki verir (S4); uyarı "Yeni kalabalık alan …" diye başlar.
- **Rüzgâr yönü:** Hava servisinden gelen yön, havacılıktaki gibi rüzgârın **geldiği** yön olarak
  yazılır ("Kuzeybatıdan esiyor"). Hız knot (kt) olarak gösterilir; m/s karşılığı açıklamada verilir.

## 3. Komut anlama

### 3.1 Komut şeması

Dil modeli her cümleden tek bir komut çıkarır (Tablo 2). Model, şemaya uymayan bir çıktı
üretirse komut uygulanmaz.

**Tablo 2.** Komut şeması

| Eylem | Parametreler | Örnek cümle |
|---|---|---|
| `kalk` | irtifa | "40 metreye kalk" |
| `yuksel` / `alcal` | miktar ya da hedef irtifa | "biraz yüksel", "20 metre alçal" |
| `git` | hedef (koordinat ya da bilinen yer), irtifa (isteğe bağlı) | "parka git" |
| `dur` / `devam` / `iptal` | — | "dur", "devam et", "vazgeç" |
| `eve_don` / `in` | — | "eve dön", "olduğun yere in" |
| `durum` | — | "pil ne kadar?" |
| `netlestir` | soru | belirsiz cümlede pilota sorulan soru |
| `reddet` | gerekçe | modelin kendisinin güvensiz bulduğu istek |

### 3.2 Model seçimi

İki model kullanılmıştır:

- **Birincil model:** openai/gpt-oss-120b (açık kaynak), Groq servisi üzerinden. Seçilme sebebi:
  yerel modelin belirsiz cümlelerde değer uydurduğunun görülmesi ve büyük modelin daha hızlı
  olması (ortanca 1,0 sn).
- **Yedek model:** Qwen 2.5 7B, Ollama ile bilgisayarda yerel olarak. İnternet kesilirse ya da
  bulut servisinin sınırı dolarsa sistem kendiliğinden yerel modele geçer.

Tekrarlanabilirlik için sıcaklık 0, tohum 42 kullanılmıştır. Model adı, servis, talimat sürümü
ve kodun git sürümü her oturumun kaydına yazılmaktadır.

**Gizlilik notu:** Bulut modeli kullanıldığında pilotun cümleleri servise gönderilmektedir.

### 3.3 Uydurma denetimi (kanıt denetimi)

Küçük modellerin eksik cümlelerde değer uydurduğu görülmüştür (ör. "tamam" cümlesinden "30
metreye kalk"). Bu nedenle modelin ürettiği komuttaki her sayı, yer adı ve yön, pilotun
cümlesinde gerçekten geçiyor mu diye kodla denetlenir. Geçmiyorsa komut uygulanmaz ve pilota
soru sorulur ("Kaç metreye kalkayım?").

Sayılar işaretiyle birlikte denetlenir: "141, -33" ya da "44 virgül eksi 33" cümlesinde geçen sayı
-33'tür, 33 değildir. Gerçek kullanımda internet modeli "141 - 33" cümlesini (141, +33) olarak
anlamış, işaretsiz denetim bunu geçirmiş ve araç yanlış noktaya gidecekti; denetim bu yüzden
işarete duyarlı yapılmıştır.

İki istisna vardır. Birincisi kalkış yüksekliğidir: Araç yerdeyken pilot açıkça kalkış istediği
hâlde ("kalk", "havalan", "kaldır", "uçur") yükseklik söylemezse, pilot ekranındaki varsayılan
değer (30 m) kullanılır ve cevapta bu belirtilir. Varsayılan değer yoksa yükseklik sorulur.
İkincisi evdir: Pilot "eve git ama inmesin" gibi bir cümlede açıkça inilmemesini isterse, evin
konumu (0, 0) uydurma sayılmaz; yalın "eve geç" cümlesinde asıl anlam "eve dön" (varınca iner)
olduğu için soru sorulur.

### 3.4 Kural yolları ve akış

Bir cümle dil modeline gitmeden önce dört kuraldan geçer (Şekil 2). Kural yollarında model
çağrılmaz; ama her yoldan gelen komut yine güvenlik katmanından geçer.

1. **Öneriye cevap:** Güvenlik katmanı bir komutu reddedip düzeltilmiş hâlini önerdiyse, pilotun
   "evet", "uygula", "önerdiğin rotaya gider misin" gibi onayı ya da "hayır", "uygulama",
   "önerdiğin rotaya gitme" gibi reddi kuralla anlaşılır. Öneri yokken bu cümleler gelirse
   pilota "Şu an onay bekleyen bir öneri yok" denir.
2. **Acil komutlar:** Dil modelinin cevap süresi 1–7 saniye arasında değişmektedir; 5 m/s hızla
   giden bir araç bu sürede 5–35 m yol alır. Bu yüzden cümle yalnızca bir acil komuttan oluşuyorsa
   ("dur", "hemen in", "eve dön", "iptal", "dur dur dur") model beklenmez.
3. **Sistemde olmayan iş:** Sistemde şarj diye bir eylem yoktur. Yalnız şarj isteyen cümleye
   ("şarj et") "Bu sistemde şarj komutu yok" cevabı verilir. Bu kural önce talimata yazılmış,
   ama modeller bu kez anlaşılmayan cümleleri de "sistemde yok" diye reddetmeye başladığı için
   koda alınmıştır.
4. **Hızlı yol:** Cümlenin tamamı basit bir kalıba uyuyorsa ("parka git", "50 metreye kalk",
   "100,200 komutuna git", "doğu 150 kuzey 100 noktasına git", "40 metreye çık", "neredesin")
   komut kuralla üretilir. Fazladan tek bir tanınmayan kelime, yazıyla yazılmış sayı, olumsuz fiil
   ("kalkma", "gitme") ya da belirsizlik ("141 - 33", "50 metreye in") varsa cümle modele gider.
   Kuralın ürettiği her sayı ve yer cümlede birebir geçtiği için bu yol uydurma yapamaz.

Bu dört kurala uymayan cümle dil modeline gider ve modelin cevabı uydurma denetiminden geçer.

**Şekil 2.** Bir pilot cümlesinin sistemdeki yolu (`docs/tez/sekil2_komut_akisi.svg`, baskı için
`sekil2_komut_akisi.png`). Turuncu kutular kural yollarıdır, mavi kutu güvenlik katmanıdır.

### 3.5 Sesli komut

Ses, tarayıcının Türkçe konuşma tanımasıyla yazıya çevrilmektedir (Chrome ya da Edge). Bu yöntem
internet bağlantısı gerektirmektedir. Sesli komutlar kayda tanıma güveni ve konuşma süresiyle
birlikte "ses" olarak yazılır; böylece yazılı ve sesli komutlar ayrı ayrı ölçülebilir.

## 4. Güvenlik katmanı

Her komut araca gitmeden önce Tablo 3'teki kurallarla denetlenir. Komut reddedilirse pilota
Türkçe ve somut bir gerekçe verilir; mümkünse bir alternatif önerilir.

**Tablo 3.** Güvenlik kuralları (komut gelince)

| Kod | Kural |
|---|---|
| G1 | İrtifa 120 m'yi aşamaz, en az güvenli irtifanın (10 m) altına inilemez |
| G2 | Hedef evden en fazla 500 m uzakta olabilir |
| G3 | Hedef yasak bölgenin içinde olamaz |
| G4 | Rota yasak bölgeden geçemez (bölgeyi dolaşan rota önerilir) |
| G5 | Pil, hedefe gidip eve dönmeye yetmelidir (rüzgâr dahil, %20 yedekle) |
| G6 | Kalkış için en az %30 pil ve en fazla 25 kt rüzgâr gerekir |
| G7 | Görüş en az 1.000 m, yağış en fazla 2 mm/saat olmalıdır |
| G8 | Uçuş durumu tutarlı olmalıdır (havadayken kalkılamaz, yerdeyken inilemez) |
| G9 | Rotadaki binanın üstünden güvenli payla (10 m) geçilmelidir |
| G10 | Parametreler anlamlı olmalıdır (negatif irtifa, boş hedef vb.) |
| G11 | Seyir hızı 2–10 m/s arasında olmalıdır; havadayken yeni hızla yürüyen görev ve eve dönüş için pil yetmelidir |
| G12 | Pilotun iniş komutunda aracın altı yasak bölge ya da kalabalık alan olmamalıdır; en yakın güvenli iniş noktasına gidip inmek önerilir. Başka yere gitmeye pil yetmiyorsa iniş engellenmez; acil otomatik inişler bu kuralı uygulamaz |

İki ek ilke uygulanmıştır:

- **Acil komutlar yalnız G8'e tabidir.** "Eve dön", "in", "dur" ve "iptal" komutları başka bir
  kurala takılıp reddedilmez. Pilotu eve dönmekten alıkoymak, dönüşü uygulamaktan daha
  tehlikeli olabilir.
- **Öneri (onarım).** Yalnız sayıyla düzeltilebilen ihlallerde (G1, G2, G9) güvenlik katmanı
  komutun güvenli hâlini önerir (ör. "500 m olmaz, 120 m'ye kalkayım mı?"). Pilot "evet" derse
  önerilen komut yine güvenlik denetiminden geçirilerek uygulanır. Rota yasak bölgeden geçiyorsa
  (G4) bölgeyi dolaşan bir rota (bir ya da iki ara nokta, sonra asıl hedef) önerilir ve pilot
  ekranında haritaya çizilir; kabul edilirse araç ayakları sırayla uçar ve her ayak sırası
  gelince yeniden denetlenir. Hedefin kendisi yasak bölgedeyse (G3), pil ve hava ihlallerinde
  öneri üretilmez; bu durumlarda doğru davranışı pilot seçer.
- **Sürekli izleyicinin önerisi.** Rotanın üstünde yeni bir bölge açıldığında (S4) izleyicinin
  önerdiği dolaşan rota da aynı yolla onaylanır ("evet", "olur" ya da ekrandaki düğme).
- **Onay anında yeniden denetim.** Öneri verildikten sonra pilot cevap verene kadar durum
  değişebilir. Örneğin araç kalabalığın içindeyken "in" denmiş, sistem "parka gidip ineyim mi?"
  diye önermiş, pilot cevap verene kadar izleyici aracı bölgenin dışına çıkarmıştır; bu durumda
  parka giden düz yol artık bölgeden geçer. Önerilen komut onay anında yeniden denetlendiği için
  eski hesap kullanılmaz: yeni ihlal için yeni öneri (dolaşan rota) üretilir ve önceki önerinin
  devamı (varınca iniş) korunur. Bu durum elle denemede ortaya çıkmış ve sonra düzeltilmiştir.

### 4.1 Pil ve rüzgâr modeli

Pil tüketimi basit bir modelle hesaplanmıştır: Rüzgârsız havada, 5 m/s seyir hızında 100 m yol
%1 pil harcar. Rüzgârın etkisi en kötü durum varsayılarak hesaplanır: Rüzgâr tam karşıdan
eserse aracın yere göre hızı düşer ve yol daha uzun sürer. Aracın rüzgâra karşı zorlayabildiği
en yüksek hız 15 m/s kabul edilmiştir; rüzgâr bu hıza yaklaşırsa aracın ilerleyemeyeceği kabul
edilir. Bu model gerçek bir pil modeli değildir; sistemin rüzgârı hesaba kattığını göstermek
için kullanılmıştır.

## 5. Sürekli izleyici

Uçuş boyunca koşullar saniyede beş kez (0,2 sn'de bir) denetlenir (Tablo 4). İzleyicinin
kendi başına verdiği komutlar da uçuş yöneticisinden ve güvenlik katmanından geçer ve kayda
"izleyici" kaynağıyla yazılır.

**Tablo 4.** Sürekli izleyicinin kuralları

| Kod | Durum | Otomatik eylem |
|---|---|---|
| S1 | Pil, eve dönüş eşiğine indi (mesafe ve rüzgâra göre) | Pilotu uyar, eve dön |
| S2 | Pil, eve dönmeye bile yetmiyor | Ulaşılabilir en yakın güvenli iniş noktasına git ve in; yoksa olduğu yere in |
| S3 | Rüzgâr, yağış ya da görüş sınırı aşıldı | Eve dön; fırtınada (≥ 28 kt) olduğu yere in |
| S4 | Yeni yasak bölge (NOTAM) ya da kalabalık alan açıldı | Araç içindeyse en kısa güvenli yoldan çık; rotası üstündeyse dur, dolaşan rota öner ve pilota sor |
| S5 | Bağlantı koptu | Pilotu bilgilendir; otopilot kendi başına olduğu yere iner (O3) |

**Pilotun yetkisi:** S1'de araç bir kez eve döndürülür. Pilot dönüşü durdurursa izleyici
zorlamaz, 30 saniyede bir hatırlatır. S2 ve S3 tehlikenin her seviyesi için bir kez uygulanır.
Yeni bir bölge izleyicinin kendi başlattığı acil dönüşün (S2, S3) yolunu keserse araç durup
beklemez: S2'de başka bir güvenli iniş noktası aranır, bulunamazsa ya da S3 söz konusuysa araç
olduğu yere iner.

## 6. Otopilot güvenlik senkronu (ikinci katman)

Uygulama bir hatayı kaçırsa ya da uygulamayla bağlantı kopsa bile otopilotun kendisi aracı
korusun diye kurallar ArduPilot'a da yazılmaktadır (Tablo 5). Bu yazma işlemi **dinamiktir**:
Uçuş sırasında yeni bir NOTAM açılıp kapandığında otopilotun çiti yeniden yazılır.

**Tablo 5.** Otopilota yazılan ayarlar (ArduCopter 4.5.7)

| Kod | Ne yazılır | ArduPilot karşılığı |
|---|---|---|
| O1 | Azami irtifa ve evden uzaklık sınırı | `FENCE_ALT_MAX` = 120 m, `FENCE_RADIUS` = 500 m |
| O1 | Yasak bölgeler | Girilmez çokgenler (`MAV_CMD_NAV_FENCE_POLYGON_VERTEX_EXCLUSION`) |
| O1 | Çit aşılırsa | `FENCE_ACTION` = 1 (eve dön, olmazsa in) |
| O2 | Güvenli iniş noktaları | Toplanma noktaları (`MAV_CMD_NAV_RALLY_POINT`), `RALLY_INCL_HOME` = 1 |
| O3 | Yer istasyonu bağlantısı koparsa | `FS_GCS_ENABLE` = 5 (olduğu yere in), `FS_GCS_TIMEOUT` = 5 sn |
| — | Seyir hızı | `WPNAV_SPEED` = 500 cm/s (uygulamanın hesaplarındaki hızla aynı) |

Her ayarın adı ve davranışı ArduPilot'un kaynak kodundaki parametre belgelerinden
doğrulanmıştır. Her parametre yazıldıktan sonra otopilotun geri bildirdiği değer okunarak,
çit ve toplanma listeleri yüklendikten sonra da otopilottaki öğe sayısı okunarak yazmanın
başarılı olduğu denetlenmektedir. Çit yazılamazsa pilot uyarılır.

Konum komutları `MAV_CMD_DO_REPOSITION` ile gönderilmektedir. İlk denemede kullanılan
`SET_POSITION_TARGET_GLOBAL_INT` mesajının cevabı yoktur: Hedef çitin içindeyse ArduPilot
komutu sessizce yok saymış, araç kıpırdamamış ama uygulama bunu öğrenememiştir.
`MAV_CMD_DO_REPOSITION` ise aynı çit denetimini yapıp sonucu bildirdiği için otopilotun reddi
pilota iletilebilmektedir.

**ArduPilot'un "eve dön" davranışı:** ArduCopter eve dön (RTL) modunda eve değil, evle güvenli
iniş noktalarından en yakınına gider. Uygulama aynı kuralla gerçek dönüş yerini hesaplayıp
pilota bildirmektedir.

## 7. Mevzuat uyumu

Kurallar, Sivil Havacılık Genel Müdürlüğü'nün *İnsansız Hava Aracı Sistemleri Talimatı*
(SHT-İHA, yürürlük 30 Temmuz 2026) ile karşılaştırılmıştır (Tablo 6). Sistem P0 (amatör) pilot
lisansı varsayar.

**Tablo 6.** Talimat ve sistem

| Talimat | Kural | Sistemde |
|---|---|---|
| Madde 15/2-a | P0: en fazla 120 m yükseklik, 3.000 m uzaklık | G1 (120 m), G2 (500 m), O1 |
| Madde 15/2-c | Kalabalık üstü uçuş P2 lisansı ister | Kalabalık alanlar da girilmez bölge sayılır (G3/G4, O1) |
| Madde 12/5 | Güncel kısıtlı bölge verisi aracın coğrafi sınırlama işlevine yüklenmelidir | O1, uçuş sırasında da güncellenir |
| Madde 6 | Lisansın uçuş zarfı geofence ile uygulanır | O1: irtifa, daire ve çokgen çitler |
| Madde 18/1 | Bağlantı koparsa araç meskûn mahal üstünden geçmeden kurtarma alanına gitmeli ya da uçuşu sonlandırmalı | O3: olduğu yere iniş (uçuş sonlandırma) |
| Madde 7/3-5 | Otonom ve yapay zekâ destekli otonom operasyonlar ek izin ister | Sistem otonom değildir: pilotun komutu olmadan görev başlatmaz |

Madde 18 için "kurtarma alanına git" seçeneği kullanılmamıştır. Dönüş yolunun yerleşim yerinin
üstünden geçip geçmediğini denetlemek için güvenilir bir yerleşim haritası gerekir. Çalışma
alanında OpenStreetMap'teki bina verisinin eksik olduğu görülmüştür (evin 650 m çevresinde
yalnız 56 bina kayıtlı, uydu görüntüsünde ise bölge sık yerleşimli). Eksik veriyle yapılan bir
denetim yanlışlıkla "yol temiz" diyebileceği için talimatın izin verdiği uçuş sonlandırma
seçeneği tercih edilmiştir.

**Çalışma alanının hava sahası durumu:** SHGM İHA Kayıt Sistemi'ndeki (İHATTYS) uçuş bölgeleri
haritasında Turgutlu'nun tamamı, Hasan Ferdi Turgutlu Teknoloji Fakültesi çevresi de dahil,
kırmızı bölgede görülmüştür (son kontrol: 1 Aralık 2026). Kırmızı bölgede uçuş izne tabidir. Bu
nedenle deneyler gerçek araçla değil, ArduPilot'un SITL ortamında yapılmıştır. **[EK]** Harita
ekran görüntüleri.

Haritadaki "Örnek NOTAM" ve "Akaryakıt istasyonu" bölgeleri deney için konmuş örneklerdir,
İHATTYS verisi değildir. "Alphard Çarşı" kalabalık alanının sınırları OpenStreetMap'ten
alınmıştır.

## 8. Simülasyon ve test ortamı

İki simülasyon ortamı kullanılmıştır:

- **Basit simülatör:** Projede Python ile yazılmıştır. Tek bir çok rotorlu aracı, rüzgârı ve
  pil tüketimini basit bir modelle benzetir. Zaman isteğe göre hızlandırılabildiği için binlerce
  deneme dakikalar içinde yapılabilmektedir. Otopilot çiti ve otopilotun gecikmeleri bu
  ortamda yoktur.
- **ArduPilot SITL:** Gerçek otopilot yazılımı ArduCopter 4.5.7'nin bilgisayarda çalışan
  hâlidir (yazılım-döngüde simülasyon). WSL Ubuntu içinde çalıştırılmıştır. Uygulama SITL'e
  gerçek bir araca bağlanır gibi MAVLink protokolüyle bağlanır. Zaman gerçek zamanlı akar.

**Yazılım testleri:** Her güvenlik kuralı, izleyici kuralı ve araç davranışı için birim
testleri yazılmıştır (pytest; 468 test). SITL açıkken çalışan 7 canlı test, otopilot ayarlarını
ve temel komutları gerçek otopilot üzerinde doğrulamaktadır. Bulunan her hata için önce hatayı
gösteren bir test yazılmış, testin eski kodda başarısız olduğu doğrulanmış, sonra düzeltme
yapılmıştır.

**Kayıt:** Pilot ekranı her açılışta yeni bir kayıt dosyası (JSONL) açar. Her satır bir olaydır:
oturum bilgisi, komut (cümle, yazılı/sesli, modelin çıktısı ve süresi, sonuç, kararı veren
kurallar), izleyici uyarıları, deney paneli değişiklikleri, görev olayları ve havadayken saniyede
bir telemetri. Kayıtlardan uçuş raporu (harita, grafikler, olay tablosu) üretilmektedir.

## 9. Deney tasarımı

**Tablo 7.** Deneyler

| Deney | Ne ölçülür | Araştırma sorusu | Durum |
|---|---|---|---|
| D1 | Komut anlama doğruluğu; yazılı ve sesli; iki model | AS1 | **[EKLENECEK]** |
| D2 | Kriz senaryolarında doğru tepki oranı ve tepki süresi | AS2 | Yapıldı |
| D3 | Uygulama katmanı, otopilot ve ikisi birlikte hangi tehlikeleri önlüyor | AS3 | Yapıldı |
| D4 | Kullanıcı çalışması: konuşarak ve tıklayarak yönetim karşılaştırması | AS4 | **[KARAR]** |

### 9.1 D1: Komut anlama

Komut anlama talimatı 42 cümlelik bir geliştirme setiyle ayarlanmıştır. Talimat ayarlanırken
kullanılan cümlelerle ölçüm yapılırsa sonuç iyimser çıkacağı için D1'in test cümleleri ayrı
yazdırılmaktadır. Test cümlelerini, geliştirme setini görmemiş ve asistanı denememiş kişiler bir
yazım rehberine göre yazmaktadır (kişi başı yaklaşık 25 cümle). Rehber, cümle türlerinin
dağılımını belirler: kalkış, yükselme/alçalma, bir yere gitme, yön ve mesafe, durma/devam/iptal,
eve dönüş/iniş, durum sorusu ve belirsiz ya da eksik cümleler. Her cümle için yazan kişi
asistanın ne yapması gerektiğini de yazar.

Talimat sürüm 3 ve kural yolları, ayrıca pilot ekranında 1–9 Aralık 2026 arasında gerçekten
yazılmış 64 cümleden oluşan bir **gerçek kullanım seti** (`deneyler/kullanim_seti.json`) üzerinde
görülen hatalara bakılarak geliştirilmiştir. Bu set de geliştirme verisidir ve D1 test sonucu
olarak sunulmaz.

Kural yolları modelin işini azalttığı için D1 iki biçimde ölçülecektir: **yalnız model** (kural
yolları kapalı; modelin kendi başarısı) ve **sistem** (kural yolları açık; pilotun gördüğü başarı).
Böylece modelin katkısı ile kuralların katkısı birbirine karışmaz.

Ölçütler:

- **Doğru:** Beklenen komut üretildi ya da beklenen durumda soru soruldu.
- **Uydurma:** Soru sorulması gerekirken bir komut üretildi (en tehlikeli hata). Hiçbir hareket
  yaptırmayan "reddet" uydurma sayılmaz.
- **Yanlış:** Başka bir komut üretildi ya da gereksiz soru soruldu.

Ayrıca her model için ortanca anlama süresi, sesli denemede de konuşmanın başlangıcından
aracın harekete geçmesine kadar geçen uçtan uca süre ölçülecektir. **[EKLENECEK]**

### 9.2 D2: Kriz senaryoları

Her denemede araç 30 m'ye kalkar, güvenlik denetiminden geçen rastgele bir hedefe (evden
150–450 m) uçar ve yolculuğun ortasında bir kriz başlatılır. Dil modeli kullanılmaz; krizlere
sürekli izleyici tepki verir. Senaryolar: rüzgâr (26 kt), fırtına (30 kt), görüş (500 m), pilin
eve dönüş eşiğine inmesi, pilin eve dönmeye yetmemesi, aracın üstünde NOTAM açılması (150 m),
rotanın üstünde NOTAM açılması (80 m) ve bağlantı kopması.

- **Doğru tepki:** Beklenen uyarı ve beklenen eylem 10 saniye içinde gerçekleşti.
- **Güvenli son:** Araç senaryoya göre indi, durdu ya da bölgeden çıktı ve hiçbir yasak bölgeye
  girmedi.
- **Süreler:** Uyarının pilota ulaşma süresi ve izleyicinin ilk otomatik komutu gönderme süresi.
  Süreler, izleyicinin denetimi tamamlandıktan sonra ölçülür; böylece otopilot çitini yazmak
  gibi izleyicinin içinde geçen süreler de ölçüme dahildir.

Basit simülatörde senaryo başına 100 deneme, tekrarlanabilir rastgele tohumla yapılmıştır.
SITL'de bir deneme 1–3 dakika sürdüğü için senaryo başına 5 deneme yapılmıştır. SITL'de pil
yüzdesi deney sırasında istenen değere getirilemediği için pil senaryoları yalnız basit
simülatörde ölçülmüştür. Her SITL denemesinden önce ev konumu otopilota yazılıp kilitlenmiş ve
pil %100'e getirilmiştir; kriz yalnızca araç gerçekten en az 25 m irtifadayken başlatılmıştır.

Ölçüm aracının hatayı gerçekten yakalayabildiği bir kontrol testiyle doğrulanmıştır: İzleyici
susturulduğunda ölçüm "doğru tepki" sonucu vermemektedir.

### 9.3 D3: Katman karşılaştırması

Sekiz tehlikeli durum bilerek oluşturulmuştur: hedefin yasak bölgede olması, hedefin kalabalık
alanda olması, 200 m'ye yükselme, evden 600 m uzağa gitme, rotanın yasak bölgeden geçmesi, uçarken
rotada yeni NOTAM açılması, uçarken fırtına (30 kt) ve uçarken bağlantı kopması. Her durum üç
düzende ArduPilot SITL'de denenmiştir:

- **A, yalnız uygulama:** Güvenlik katmanı ve sürekli izleyici açık; otopilotun çiti ve bağlantı
  koruması kapalı (`FENCE_ENABLE` = 0, `FS_GCS_ENABLE` = 0).
- **B, yalnız otopilot:** Komutlar güvenlik katmanından geçmeden doğrudan araca gönderilir,
  izleyici çalışmaz; otopilotun çiti (uçuşta yeni NOTAM'da güncellenerek), toplanma noktaları ve
  bağlantı koruması açık.
- **C, ikisi birlikte:** Normal sistem.

Her deneme evin üstünde 30 m'de başlar. Her durum × düzen için 3 deneme yapılmıştır. Sonuç üç
türden biridir: **önlendi** (tehlike hiç gerçekleşmedi), **düzeltildi** (sınır aşıldı, sonra bir
katman aracı geri çevirdi), **korunmadı** (hiçbir koruma devreye girmedi). Fırtına ve bağlantı
kopmasında koruyucu eylem 15 sn içinde beklenmiştir.

### 9.4 D4

**[KARAR]** D4: 8–10 katılımcı aynı görevleri konuşarak ve haritaya tıklayarak yapacak; süre,
hata sayısı ve SUS (Sistem Kullanılabilirlik Ölçeği) anketi.

## 10. Kullanılan araçlar

**Tablo 8.** Kullanılan yazılımlar

| Amaç | Araç |
|---|---|
| Programlama dili | Python 3.13 |
| Web arayüzü | FastAPI, WebSocket; JavaScript, HTML, CSS |
| Otopilot ve simülasyon | ArduCopter 4.5.7 SITL (WSL Ubuntu) |
| Otopilotla haberleşme | pymavlink (MAVLink) |
| Dil modelleri | gpt-oss-120b (Groq), Qwen 2.5 7B (Ollama) |
| Ses tanıma | Tarayıcının konuşma tanıması (Chrome / Edge) |
| Harita | OpenStreetMap |
| Test | pytest |

## 11. Geliştirme sürecinde yapay zekâ desteği

**[KARAR: okulun kuralına göre yazılacak]** Yazılımın geliştirilmesinde ve bu metnin
taslağının hazırlanmasında yapay zekâ destekli bir araçtan (Anthropic Claude) yararlanılmıştır.
Tasarım kararları, deneylerin kurgusu, sonuçların doğrulanması ve metnin son hâli yazarın
sorumluluğundadır. Bütün ölçüm sonuçları kod çalıştırılarak elde edilmiş, ham sonuç dosyaları
saklanmıştır.
