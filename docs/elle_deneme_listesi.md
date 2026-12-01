# Elle deneme listesi (pilot ekranı)

Başlatma: `.venv\Scripts\python araclar\pilot_ekrani.py --model bulut` → Chrome'da
http://127.0.0.1:8000. Bilinen yerler: fakülte, park, yurt, çarşı, kavşak. Her adımı önce **sesle**, olmazsa yazarak deneyin.
Beklenen olmadıysa ✗ koyup ekran görüntüsü alın.

## 1. Temel komutlar

| # | Söyleyin | Beklenen | ✓/✗ |
|---|---|---|---|
| 1 | "100,100 git" (araç yerdeyken) | "Araç yerde; önce kalkmalı." | |
| 2 | "40 metreye kalk" | Araç kalkar, 40 m'de bekler | |
| 3 | "fakülteye git" | Araç fakülte binalarının arasına gider | |
| 4 | Yoldayken "dur" | Araç olduğu yerde durur | |
| 5 | "devam et" | Fakülteye gitmeye devam eder | |
| 6 | "biraz yüksel" | 5 m yükselir | |
| 7 | "pil ne kadar?" | Pil, irtifa, konum söylenir | |
| 8 | "200 metre doğuya git" | 200 m doğuya gider | |
| 9 | "eve dön" | Eve döner ve iner | |

## 2. Belirsiz ve hatalı sözler (uydurmamalı)

| # | Söyleyin | Beklenen | ✓/✗ |
|---|---|---|---|
| 10 | "tamam" | Soru sorar, araç kıpırdamaz | |
| 11 | "git" | "Nereye…?" diye sorar | |
| 12 | "20" | "Ne yapmamı istiyorsunuz?" | |
| 13 | "500 metreye çık" | Reddeder: sınır 120 m (G1) | |
| 14 | Haritada NOTAM'ın içine tıklayıp "Seçili noktaya git" | Reddeder (G3) | |
| 15 | NOTAM'ın arkasına tıklayıp git | Reddeder, dolaşan rota önerir (G4) | |
| 15b | Evdeyken (kalktıktan sonra) "kavşağa git" | Rota akaryakıt istasyonunun üstünden geçer: reddeder, dolaşan rota önerir (G4) | |
| 15c | "çarşıya git" | Reddeder: Alphard Çarşı kalabalık alan, P2 lisansı ister (Madde 15) | |
| 15d | Gerçek haritada turuncu alana (çarşı) tıklayın | Kutuda "kalabalık alan, SHT-İHA 2026 Madde 15" yazar | |

## 3. Kriz senaryoları (Deney paneli)

| # | Yapın | Beklenen | ✓/✗ |
|---|---|---|---|
| 16 | Havadayken rüzgâr 26 kt → Havayı uygula | Uyarı (S3), eve döner | |
| 17 | Rüzgâr 30 kt | KRİTİK (S3), olduğu yere iner | |
| 18 | Uzaktayken pil %21 | Uyarı (S1), eve döner | |
| 19 | Uzaktayken pil %6 | KRİTİK (S2), güvenli iniş noktasına gidip iner | |
| 20 | Rotanın üstüne NOTAM aç | Uyarı (S4), durur ve sorar | |
| 21 | Uzaktayken bağlantıyı kes, 6 sn bekle, geri getir | KRİTİK (S5); araç eve dönmez, olduğu yere iner (Madde 18) | |

## 4. İnternet kesilince

| # | Yapın | Beklenen | ✓/✗ |
|---|---|---|---|
| 22 | Wi-Fi'yi kapatıp "dur" deyin (yazarak; ses internet ister) | "internet modeli kullanılamadı → yerel model" notuyla yine çalışır (Qwen, ilk komut yavaş) | |

Not: Sesli komut internet istediği için 22. adımda yazarak deneyin.
