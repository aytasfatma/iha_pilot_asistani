# İHA Pilot Asistanı — Sistem Tasarımı (Taslak v0.1)

Yazar: Fatma Aytaş · Manisa Celal Bayar Üniversitesi · Yazılım Mühendisliği
Durum: Taslak v0.2. Açık kararlar verildi (Bölüm 10); sıradaki adım A1.

> Bu sistem sıfırdan, açık kaynak araçlarla yazılacaktır. Başka bir projenin kodu
> kullanılmayacaktır. Konu fikri, İHA alanında çalışan bir meslektaşla yapılan
> görüşmelerden esinlenmiştir. Geliştirmede yapay zekâ destekli araçlardan (Claude)
> yararlanılmaktadır; bu durum tezde okulun kuralına göre belirtilecektir.

---

## 1. Ana fikir

**Uçuş sırasında pilotla Türkçe konuşan, her komutu hem kendi güvenlik katmanında
hem de otopilotun içinde denetleyen bir yardımcı pilot.**

Bu sistem uçuştan önce görev planı hazırlamaz. Drone havadayken pilotun anlık
komutlarını ("dur", "biraz yüksel", "şu binanın yanına git", "eve dön") alır.
Değişen koşulları (rüzgâr, pil, yeni açılan yasak bölge, bağlantı kopması) sürekli
izler ve gerektiğinde pilotu uyarır ya da kendisi güvenli bir eyleme geçer.

## 2. Araştırma soruları

- **AS1:** Türkçe yazılı ve sesli komutlar, uçuş sırasında ne kadar doğru anlaşılıyor?
- **AS2:** Sistem, uçuş sırasında değişen koşullarda (fırtına, düşük pil, yeni yasak
  bölge, bağlantı kopması) ne kadar doğru ve ne kadar hızlı tepki veriyor?
- **AS3:** Güvenlik kurallarını hem uygulamada hem otopilotun içinde tutmak
  ("çift katmanlı dinamik güvenlik"), tek katmana göre hangi hataları ek olarak yakalıyor?
- **AS4:** Doğal dille drone yönetmek, haritaya tıklayarak yönetmeye göre kullanıcılar
  için daha hızlı ve daha kolay mı?

## 3. Kapsam

| Kapsamda | Kapsam dışı |
|---|---|
| Tek çok rotorlu İHA (ArduCopter) | Gerçek donanım ve gerçek uçuş |
| ArduPilot SITL + basit kendi simülatörümüz | Sabit kanatlı araçlar |
| Türkçe yazılı ve sesli komut | Modeli eğitmek (ince ayar) |
| Uçuş sırasında anlık komutlar | Uçuştan önce çok adımlı görev planı üretmek |
| Hava, pil, yasak bölge / NOTAM farkındalığı | Kamera ve nesne tespiti |
| Otopilota canlı güvenlik ayarı yazma | Birden fazla drone (zaman kalırsa) |
| 3D harita ve bina yüksekliği kontrolü | |
| Kullanıcı çalışması | |

## 4. Sistemin parçaları

```text
 Pilot (yazı / ses)
        │
        ▼
 [1] Ses → yazı (konuşma tanıma)
        │
        ▼
 [2] Komut anlama (yerel dil modeli, Ollama)
        │   çıktı: tek bir "Komut" nesnesi (şemaya uygun)
        ▼
 [3] Güvenlik katmanı (uygulama içi kurallar, G1–Gn)
        │   izin / ret + Türkçe gerekçe + mümkün olan alternatif
        ▼
 [4] Uçuş yöneticisi (uçuş sırasındaki durumu tutar: bekle, devam, iptal)
        │
        ▼
 [5] Araç katmanı ──► Basit simülatör  veya  ArduPilot SITL (MAVLink)
        │
        ├──► [6] Otopilot güvenlik senkronu
        │        (yasak bölgeler, güvenli iniş noktaları, bağlantı failsafe)
        │
        ▼
 [7] Sürekli izleyici (saniyede 5 kez: pil, rüzgâr, bağlantı, yeni NOTAM)
        │   gerekirse otomatik eylem: eve dön / güvenli noktaya in / bekle
        ▼
 [8] Arayüz: 2D/3D harita, telemetri, konsol, uyarılar
 [9] Kayıt: her komut, karar ve otomatik olay (deneyler için)
```

| # | Parça | Görevi | Teknoloji (öneri, karar bekliyor) |
|---|---|---|---|
| 1 | Ses → yazı | Pilotun sesini yazıya çevirir | Tarayıcı konuşma tanıma |
| 2 | Komut anlama | Cümleyi yapılandırılmış komuta çevirir | Ollama (Qwen 2.5 7B, Llama 3.1 8B) |
| 3 | Güvenlik katmanı | Komutu kurallara göre denetler | Saf Python, birim testli |
| 4 | Uçuş yöneticisi | Anlık durum ve bekleyen işler | Saf Python |
| 5 | Araç katmanı | Komutu araca uygular | Kendi simülatörü + pymavlink |
| 6 | Otopilot senkronu | Kuralları otopilota da yazar | pymavlink (fence / rally / parametre) |
| 7 | Sürekli izleyici | Koşulları izler, gerekirse müdahale eder | Saf Python, arka plan döngüsü |
| 8 | Arayüz | Pilot ekranı | FastAPI + WebSocket + harita kütüphanesi |
| 9 | Kayıt | Deney verisi | JSONL dosyaları |

## 5. Komut şeması (ilk taslak)

Dil modeli her cümleden **tek bir komut** çıkarır. Model uçuşu doğrudan yönetmez;
sadece bu kalıbı doldurur.

| Eylem | Parametreler | Örnek cümle |
|---|---|---|
| `kalk` | irtifa_m | "40 metreye kalk" |
| `yuksel` / `alcal` | miktar_m veya hedef_irtifa_m | "biraz yüksel", "20 metre alçal" |
| `git` | hedef (x,y veya haritadaki nokta), irtifa_m? | "200 metre kuzeye git" |
| `dur` | — | "dur", "bekle" |
| `devam` | — | "devam et" |
| `iptal` | — | "vazgeç" |
| `eve_don` | — | "eve dön" |
| `in` | — | "olduğun yere in" |
| `durum` | — | "pil ne kadar?" |
| `netlestir` | soru | belirsiz cümlede modelin pilota sorusu |
| `reddet` | gerekçe | modelin kendisinin güvensiz bulduğu istek |

## 6. Güvenlik kuralları (ilk taslak)

Her kural numaralı, her biri için birim testi yazılacak. Mesajlar Türkçe ve somut.

### 6.1 Komut gelince (uygulama içi)
| Kod | Kural | Örnek ret mesajı |
|---|---|---|
| G1 | İrtifa 120 m'yi aşamaz, en az güvenli irtifa altına inilemez | "500 m istendi, sınır 120 m." |
| G2 | Hedef evden belirlenen yarıçapın dışında olamaz | "Hedef evden 640 m uzakta, sınır 500 m." |
| G3 | Hedef yasak bölgenin içinde olamaz | "Hedef havaalanı yasak bölgesinin içinde." |
| G4 | Rota yasak bölgeden geçemez (gerekirse dolaşan rota önerilir) | "Rota askeri bölgeden geçiyor; doğusundan dolaşan rota öneriyorum." |
| G5 | Pil, hedefe gidip eve dönmeye yetmeli (mesafe + rüzgâr hesabı) | "Pil yetmiyor: Bu hedefe gidip eve dönmek için %22 pil gerekiyor (bunun %20'si güvenlik payı), şu an %18 var." |
| G6 | Kalkış için en az pil ve uygun hava | "Rüzgâr 30 kt, kalkış sınırı 25 kt." |
| G7 | Görüş mesafesi ve yağış sınırları | "Görüş 600 m, en az 1000 m gerekli." |
| G8 | Uçuş durumu tutarlı olmalı (havadayken kalk, yerdeyken in olmaz) | "Araç zaten havada." |
| G9 | Bina yüksekliği: rota üstündeki binanın üstünden güvenli payla geçilmeli | "Rotada 62 m bina var, 40 m'de çarpma riski." |
| G10 | Parametreler mantıklı olmalı (negatif irtifa, boş hedef vb.) | "İrtifa anlaşılamadı." |
| G11 | Seyir hızı 2–10 m/s olmalı; havadayken yeni hızla görev + eve dönüş pili yetmeli (15 Aralık) | "12 m/s istendi, sınır 10 m/s." |
| G12 | Pilotun "in" komutunda aracın altı yasak bölge ya da kalabalık alan olmamalı; öneri: en yakın güvenli iniş noktasına gidip in (yoksa eve dön). Başka yere gidecek pil/rüzgâr yoksa "in" engellenmez; acil otomatik inişler (S2, S3, S5) bu kuralı uygulamaz (16 Aralık) | "Araç NOTAM-1 yasak bölgesinin üstünde; buraya inilmez." |

### 6.2 Uçuş sırasında (sürekli izleyici)
| Kod | Durum | Otomatik eylem |
|---|---|---|
| S1 | Pil, eve dönüş eşiğine indi (mesafeye göre hesaplanır) | Pilota bildir, eve dön |
| S2 | Pil, eve dönmeye bile yetmiyor | En yakın güvenli iniş noktasına in |
| S3 | Rüzgâr / yağış sınırı aşıldı | Eve dön veya in |
| S4 | Yeni NOTAM açıldı ve araç içinde / rotası üstünde | Dur, pilota sor, gerekirse çık |
| S5 | Bağlantı koptu | Otopilot kendi başına olduğu yere iner (bkz. 7, O3) |

## 7. Otopilot güvenlik senkronu (ikinci savunma hattı)

Uygulama bir hatayı kaçırsa bile otopilotun kendisi aracı korusun diye, kurallar
ArduPilot'a da yazılır. Bu bölüm **dinamiktir**: koşullar değiştikçe otopilot
güncellenir.

| # | Ne yazılır | Ne zaman |
|---|---|---|
| O1 | Yasak bölgeler ve NOTAM'lar → otopilotta "girilmez alan" | Bağlanınca + NOTAM açılıp kapanınca (uçuş sırasında) |
| O2 | Güvenli iniş noktaları → otopilotun acil durum noktaları | Bağlanınca |
| O3 | Yer istasyonu bağlantısı koparsa olduğu yere in (SHT-İHA 2026 Madde 18: dönüş yolu yerleşim yerinin üstünden geçebilir; ilk sürümde eve dönüştü) | Bağlanınca |
| O4 | (Zaman kalırsa) Otopilotun rüzgâr tahminini G/S kurallarına bağlamak | Uçuş sırasında |

> Not: Her ayarın adı ve davranışı ArduPilot'un resmi dokümanından doğrulanacak ve
> SITL'de denenerek gösterilecek.

## 8. Deneyler

| Deney | Ne ölçülür | Araştırma sorusu |
|---|---|---|
| D1 Komut anlama | Uçuş sırasındaki Türkçe komutların doğru anlaşılma oranı; yazılı ve sesli; Qwen 2.5 7B / Llama 3.1 8B | AS1 |
| D2 Kriz senaryoları | Fırtına, düşük pil, yeni NOTAM, bağlantı kopması: doğru tepki oranı ve tepki süresi; simülatör + SITL | AS2 |
| D3 Katman karşılaştırması | Hatalı komutlar bilerek gönderilir; yalnız uygulama katmanı / yalnız otopilot / ikisi birlikte: hangisi ne yakalıyor | AS3 |
| D4 Kullanıcı çalışması | 8–10 kişi aynı görevleri konuşarak ve tıklayarak yapar; süre, hata, SUS anketi | AS4 |

Tekrarlanabilirlik: sıcaklık 0, sabit tohum; Ollama sürümü ve model özetleri kaydedilir.
Test komutları, komut istemi ayarlanırken **kullanılmaz** (ayrı küçük geliştirme seti).

## 9. Yol haritası (tahmini)

| Aşama | İş | Tahmini süre |
|---|---|---|
| A0 | Bu tasarımın gözden geçirilmesi, açık kararlar | 1 gün |
| A1 | Proje iskeleti, basit simülatör, komut şeması, testler | 2–3 gün |
| A2 | Güvenlik katmanı (G1–G10; G11 hız kuralı 15 Aralık, G12 iniş yeri 16 Aralık) + birim testleri | 2–3 gün |
| A3 | Komut anlama (Ollama) + uçuş yöneticisi | 2–3 gün |
| A4 | Web arayüzü (2D harita, konsol, telemetri) | 2–3 gün |
| A5 | ArduPilot SITL bağlantısı + otopilot senkronu (O1–O3) | 3–4 gün |
| A6 | Sürekli izleyici (S1–S5), hava ve pil modeli | 2–3 gün |
| A7 | Sesli komut | 1–2 gün |
| A8 | 3D harita + bina kuralı (G9) — önce performans denemesi | 2–3 gün |
| A9 | Deneyler D1–D3 | 3–4 gün |
| A10 | Kullanıcı çalışması D4 | 2–3 gün + katılımcı zamanı |
| A11 | Literatür tablosu, tez yazımı, demo videosu | — |

## 10. Verilen kararlar (30 Kasım 2026)

| # | Konu | Karar |
|---|---|---|
| 1 | Arayüz | Web sitesi, FastAPI (canlı veri için WebSocket) |
| 2 | Simülasyon | İkisi birden: hızlı testler için kendi basit simülatörümüz, gerçekçilik ve deneyler için ArduPilot SITL |
| 3 | Ses | Tarayıcının konuşma tanıması (internet gerektirir; tezde sınırlılık olarak yazılacak) |
| 4 | Modeller | Bilgisayarda kurulu olanlar: Qwen 2.5 7B ve Llama 3.1 8B (Ollama) |
| 5 | Harita | Manisa, okulun (Hasan Ferdi Turgutlu Teknoloji Fakültesi) çevresinde açık bir alan. Kesin koordinat haritadan seçilip doğrulanacak |
| 6 | Kod dili | Türkçe adlar (dosya, fonksiyon, değişken); ekran mesajları ve tez de Türkçe |

Not: 4 GB ekran kartında bu modeller yavaş çalışabilir (ilk komut uzun sürer).
Gerekirse ileride küçük bir model eklenebilir; bu ayrı bir karar olur.

### Sonradan verilen kararlar

| # | Tarih | Konu | Karar |
|---|---|---|---|
| 7 | 30 Kasım 2026 | Büyük model | Yerel modellere ek olarak internetteki büyük bir model de kullanılabilir (OpenAI uyumlu servis: ChatGPT, Groq, NVIDIA). Şimdilik **Groq** seçildi (ücretsiz, kart istemiyor, hızlı, büyük açık modeller; eski projenin servisinden farklı). Model: **openai/gpt-oss-120b** (açık kaynak; Groq'ta ücretsiz). Geliştirme cümlelerinde cevapladığı 11/11 doğru, ortalama 1,4 sn. Ücretli kapalı modeller (ChatGPT vb.) şimdilik kullanılmayacak; D1'de ciddi eksik çıkarsa karşılaştırma için eklenebilir. İnternet yoksa yerel Qwen'e otomatik geçilir. Sebep: sesli denemede Qwen 7B'nin belirsiz cümlelerde değer uydurduğu görüldü. |
| 8 | 30 Kasım 2026 | Kanıt denetimi | Modelin ürettiği komuttaki her sayı, yer ve yön pilotun cümlesinde geçmiyorsa komut uygulanmaz, pilota sorulur. D1'de denetimli / denetimsiz karşılaştırılabilir. |
| 9 | 30 Kasım 2026 | Varsayılan kalkış yüksekliği | Pilot "kalk" deyip yükseklik söylemezse pilot ekranındaki "Kalkış irtifası" kutusundaki değer (30 m) kullanılır ve cevapta belirtilir. Yalnızca cümlede açıkça kalkış ("kalk", "havalan") geçiyorsa; model "tamam" gibi bir sözü kalkış diye uydurursa kalkış olmaz. |
| 10 | 1 Aralık 2026 | Acil komutlar için hızlı yol | Cümle yalnız "dur", "in", "eve dön", "iptal" gibi bir acil komutsa model çağrılmadan uygulanır (yine güvenlik denetiminden geçer). Sebep: model 1–7 sn sürebiliyor, 5 m/s hızda 5–35 m yol demek. Ölçümler: `docs/talimat_olcumleri.md`. |
| 11 | 16 Aralık 2026 | Kalabalık senaryosu ve onay anında denetim | Deney panelinden seçilen noktada 80 m çaplı kalabalık alan açılabilir; S4 buna NOTAM gibi tepki verir. S4'ün dolaşan rota önerisi "evet" / "olur" / düğmeyle onaylanır. Onaylanan öneri yeniden reddedilirse (durum değişmiş) yeni öneri saklanır, önceki önerinin devamı (ör. varınca iniş) korunur. İkisi de elle denemede bulundu. |
