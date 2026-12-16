# Elle ve sesli deneme listesi (pilot ekranı)

**Hazırlık:**
- Başlatma: `.venv\Scripts\python araclar\pilot_ekrani.py --model bulut`, sonra **Chrome ya da Edge**'de
  http://127.0.0.1:8000. (Bulut modeli için API anahtarı PowerShell'de ayarlı olmalı; bkz. README.)
- İnternet açık olmalı (ses tanıma internet ister). İlk sesli komutta tarayıcı mikrofon izni sorar: **İzin ver**.
- Sessiz bir oda; mikrofona normal sesle, normal hızda konuşun.
- Bilinen yerler: fakülte, park, yurt, çarşı, kavşak.
- Her adımı önce **sesle** deneyin (mikrofon düğmesi, komut kutusunun solunda). Olmazsa yazarak deneyin ve
  "yazarak" diye not edin. Beklenen olmadıysa ✗ koyup ekran görüntüsü alın.
- **Gecikme:** Her sesli komuttan sonra konsolda "Ölçüm: Uçtan uca … sn" satırı çıkar. Sayıyı
  "Gecikme" sütununa yazın. (Ayrıca kayda otomatik yazılır; uçuş raporunda ortancası görünür.)

## 1. Temel komutlar

| # | Söyleyin | Beklenen | ✓/✗ | Gecikme |
|---|---|---|---|---|
| 1 | "yüz yüz git" (araç yerdeyken) | "Araç yerde; önce kalkmalı." | | |
| 2 | "40 metreye kalk" | Araç kalkar, 40 m'de bekler | | |
| 3 | "fakülteye git" | Araç fakülte binalarının arasına gider | | |
| 4 | Yoldayken "dur" | Araç hemen durur; konsolda "acil komut: model beklenmedi" | | |
| 5 | "devam et" | Fakülteye gitmeye devam eder | | |
| 6 | "biraz yüksel" | 5 m yükselir | | |
| 7 | "pil ne kadar?" | Pil, irtifa, konum söylenir (araç hareket etmez, gecikme satırı çıkmaz) | | — |
| 8 | "200 metre doğuya git" | 200 m doğuya gider | | |
| 9 | "eve dön" | Eve döner ve iner (ArduPilot ile: park daha yakınsa parka iner ve mesaj bunu söyler) | | |

| 9b | "Sesli yanıt" kutusunu işaretleyin, sonra "pil ne kadar?" | Cevap Türkçe sesle okunur | |
| 9c | Sesli yanıt açıkken deney panelinden rüzgâr 30 kt | "Kritik uyarı…" hemen okunur (o an okunanı keser) | |
| 9d | Asistan konuşurken mikrofona basın | Okuma susar, mikrofon asistanın sesini komut sanmaz | |

## 2. Belirsiz ve hatalı sözler (uydurmamalı)

| # | Söyleyin | Beklenen | ✓/✗ |
|---|---|---|---|
| 10 | "tamam" | Soru sorar, araç kıpırdamaz | |
| 11 | "git" | "Nereye…?" diye sorar | |
| 12 | "yirmi" | "Ne yapmamı istiyorsunuz?" | |
| 13 | "500 metreye çık" | Reddeder: sınır 120 m (G1); 120 m önerisi ve "Evet, uygula / Hayır" düğmeleri çıkar | |
| 13b | Araç bir yere giderken "500 metreye çık", öneri gelince **"iptal"** | Görev iptal edilir, araç durur ("öneri uygulanmadı" DEMEMELİ) | |
| 14 | Haritada NOTAM'ın içine tıklayıp "Seçili noktaya git" | Reddeder (G3) | |
| 15 | NOTAM'ın arkasına tıklayıp git | Reddeder, dolaşan rota önerir (G4) | |
| 15b | Evdeyken (kalktıktan sonra) "kavşağa git" | Rota akaryakıt istasyonunun üstünden geçer: reddeder, dolaşan rota önerir (G4) | |
| 15c | "çarşıya git" | Reddeder: Alphard Çarşı kalabalık alan, P2 lisansı ister (Madde 15) | |
| 15d | Gerçek haritada turuncu alana (çarşı) tıklayın | Kutuda "kalabalık alan, SHT-İHA 2026 Madde 15" yazar | |

## 3. Kriz senaryoları (Deney paneli, sağda açılır)

| # | Yapın | Beklenen | ✓/✗ |
|---|---|---|---|
| 16 | Havadayken rüzgâr 26 kt → Havayı uygula | Uyarı (S3), eve döner | |
| 17 | Rüzgâr 30 kt | KRİTİK (S3), olduğu yere iner | |
| 18 | Uzaktayken pil %21 | Uyarı (S1), eve döner | |
| 19 | Uzaktayken pil %6 | KRİTİK (S2), güvenli iniş noktasına gidip iner | |
| 20 | Rotanın üstüne NOTAM aç | Uyarı (S4), durur ve sorar | |
| 20b | Rotanın üstünde "Seçili noktada kalabalık" (80 m) | Uyarı (S4): "Yeni kalabalık alan … rotanın üstünde", durur, dolaşan rota önerir | |
| 20c | Aracın altında NOTAM açıkken "in" | Reddeder (G12), en yakın güvenli iniş noktasına gidip inmeyi önerir | |
| 21 | Uzaktayken bağlantıyı kes, 6 sn bekle, geri getir | KRİTİK (S5); araç eve dönmez, olduğu yere iner (Madde 18) | |

## 4. İnternet kesilince

| # | Yapın | Beklenen | ✓/✗ |
|---|---|---|---|
| 22 | Wi-Fi'yi kapatıp **yazarak** "parka git" | "internet modeli kullanılamadı → yerel model" notuyla yine çalışır (Qwen; ilk komut yavaş) | |
| 23 | Wi-Fi kapalıyken **yazarak** "dur" | Hemen uygulanır: acil komut modeli beklemez, internet gerekmez | |
| 24 | Wi-Fi kapalıyken mikrofona basın | "Konuşma tanıma için internet bağlantısı gerekiyor." | |

## 5. Gecikme ölçümü (uçtan uca, sesli)

Amaç: Pilot konuşmayı bitirdikten sonra aracın harekete geçmesi kaç saniye sürüyor?

- Ölçüm kendiliğinden yapılır: konuşmanın bitişi → konuşma tanımanın sonucu → sunucunun cevabı (dil modeli,
  güvenlik, araca uygulama) → aracın yeni moda / hedefe geçtiğinin telemetride görülmesi.
- Telemetri 0,2 sn'de bir geldiği için ölçüm yaklaşık 0,2 sn hassastır.
- Araç hareket etmeyen komutlarda (soru, ret, durum) ölçüm yapılmaz.

En az şu sesli komutları **üçer kez** söyleyin (her seferinde araç uygun durumdayken):

| Komut | Neden | 1 | 2 | 3 |
|---|---|---|---|---|
| "dur" (araç yoldayken) | Acil komut, model beklenmez | | | |
| "eve dön" (araç havadayken) | Acil komut | | | |
| "parka git" | Model çağrılır | | | |
| "30 metreye yüksel" | Model çağrılır, sayı içerir | | | |

Bittiğinde: "Uçuş raporları" → bu oturum → "Sesli komut, uçtan uca (ortanca)" kartı.
