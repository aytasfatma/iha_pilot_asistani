# Gerçek kullanım seti: ölçüm sonuçları (9 Aralık 2026)

Set: `deneyler/kullanim_seti.json`. Pilot ekranında 1–9 Aralık arasında yazılan 64 gerçek cümleden oluşuyor.
Ölçüm aracı: `araclar/anlama_olc.py`. Modeller sıcaklık 0 ve sabit tohumla (seed 42) çalıştı.

**Bu set GELİŞTİRME verisidir:** Talimat sürüm 3 bu setteki hatalara bakılarak yazıldı. Bu yüzden buradaki
artış, modelin genel başarısını göstermez. Asıl başarı, talimat ayarlanırken hiç kullanılmamış D1 test
setiyle ölçülecek (TASARIM.md Bölüm 8).

| Model | Talimat | Gerçek kullanım (64) | Uydurma | Geliştirme seti (42) | Uydurma | Ortanca süre |
|---|---|---|---|---|---|---|
| gpt-oss-120b (Groq) | sürüm 2 | 59 (%92) | 0 | 42 (%100) | 0 | 1,0 sn |
| gpt-oss-120b (Groq) | sürüm 3 | 50/50 ölçülebilen (*) | 0 | ölçülemedi (*) | – | 0,4–1,1 sn |
| gpt-oss-120b (Groq) | sürüm 3 + hızlı yol | 59/59 ölçülebilen (*) | 0 | 27/27 ölçülebilen (*) | 0 | ~1 sn (modele gidenler) |
| Qwen 2.5 7B (yerel) | sürüm 2 | 54 (%84) | 3 | 37 (%88) | 1 | 6,2 sn |
| Qwen 2.5 7B (yerel) | sürüm 3 | 57 (%89) | 2 | 38 (%90) | 0 | 5,9 sn |

(*) Groq'un günlük ücretsiz kullanım sınırı ölçüm sırasında doldu. Kalan cümleler sınır yenilenince ölçülecek.

## Sürüm 3'te düzeltilenler

- **"kaldır / ayağa kaldır / uçur" (yükseklik yok):** Model doğru `{"eylem":"kalk"}` yazıyordu, ama varsayılan
  yükseklik yalnız cümlede "kalk" geçerse kullanıldığı için komut "anlaşılamadı"ya düşüyordu. Bu bir kod
  hatasıydı. Varsayılan artık yalnız araç yerdeyken uygulanıyor.
- **Eksi koordinat:** Groq "141 - 33" cümlesini (141, **+33**) anladı ve kanıt denetimi bunu geçirdi; drone
  yanlış yere gidecekti. Sayı okuyucu artık işarete duyarlı: ("141 - 33", "44 virgül eksi 33" → -33).
  Model +33 yazarsa uydurma olarak yakalanıyor ve pilota soruluyor.
- **Şarj:** Sistemde şarj diye bir eylem yok. Qwen bu cümleye bir kez "dur" uyguladı, modeller anlamsız sorular
  sordu. Artık modele hiç gitmiyor, kural ile cevaplanıyor: "Bu sistemde şarj komutu yok...". Talimata
  "olmayan işi reddet" kuralı yazıldığında modeller anlaşılmayan cümleleri de reddetmeye başladı. Bu yüzden
  kural talimattan çıkarıldı.
- **"inmeden eve git":** `eve_don` varınca iner. Pilot açıkça "inmesin / havada kalsın" derse evin üstüne
  (0, 0) gidiş kabul ediliyor. "eve geçsin" gibi cümlelerde ise asıl anlam `eve_don`.
- **Yarım cümle:** Anlaşılmayan, yarım ya da yalnız sayı olan cümlede her zaman soru soruluyor.

## Kalan hatalar (Qwen, sürüm 3)

- "evde", "evden m" (yerde) → eve git. Uydurma sayıldı, ama araç yerdeyken güvenlik katmanı G8 bu komutu
  durduruyor, yani hareket olmuyor.
- "sadece eve dönsün iniş yapmasın" → `eve_don`. İki model de "inmesin" kısmını kaçırıyor.
- "yurda gidiş sağlansın", "yurta gidiş sağla", "141 - 33..." → soru soruyor. Bunlar zararsız hatalar.

## Hızlı yol (kural yolu), 9 Aralık 2026

`src/iha_asistani/anlama/hizli_yol.py` dosyasındaki kurallar, kalıbı tam tutan kısa komutları ("parka git",
"50 metreye kalk", "100,200 komutuna git", "neredesin") dil modeline sormadan çözüyor. Fazladan tek bir
tanınmayan kelime, yazıyla yazılmış sayı, olumsuz fiil ("kalkma", "gitme") ya da belirsizlik ("141 - 33",
"50 metreye in") varsa cümle eskisi gibi modele gidiyor. Kuralların ürettiği her sayı ve yer cümlede
birebir geçtiği için uydurma yapamıyorlar. Komut yine güvenlik katmanından geçiyor.

| Qwen 2.5 7B, talimat sürüm 3 | Hızlı yol kapalı | Hızlı yol açık | Kural yolundan geçen (doğru) |
|---|---|---|---|
| Gerçek kullanım (64) | 57 (%89), uydurma 2 | 59 (%92), uydurma 2 | 28 (28) |
| Geliştirme seti (42) | 38 (%90), uydurma 0 | 39 (%93), uydurma 0 | 17 (17) |

Kural yolundaki cümleler milisaniyeler içinde cevaplanıyor. Modele giden cümlelerde süre değişmiyor
(Qwen ortanca ~5–6 sn). Kurallar gerçek kullanım setine bakılarak yazıldı, bu yüzden bu sonuç da
geliştirme sonucudur. D1'de hem "yalnız model" (`--hizli-yolsuz`) hem "sistem" (kurallar açık) ölçülmeli.

## Dört şirketin modeli, Türkçe ek denetimi ile, 11 Aralık 2026

Sistemin tamamı açık: kural yolu, Türkçe ek denetimi (`eklerle_duzelt`, kayıt fe9a77b), uydurma yakalayıcı.
Gemini kayıtları fa996a0'dan sonra. Ham sonuçlar: `kayitlar/olcum_kullanim_seti_20261211_19*.json`.

| Model | Doğru (64) | Uydurma | Yanlış | Ortanca süre (modele giden) | Uydurma yakalayıcı | Ek denetimi |
|---|---|---|---|---|---|---|
| Qwen 2.5 7B (yerel) | 60 (%94) | 2 | 2 | 6,8 sn | 10 | 1 |
| gpt-oss-120b (Groq) | 64 (%100) | 0 | 0 | 1,1 sn | 1 | 0 |
| gemini-3.5-flash-lite (Google) | 64 (%100) | 0 | 0 | 1,6 sn | 0 | 0 |
| Llama 3.1 8B (Meta, yerel) | 59 (%92) | 2 | 3 | 7,4 sn | 10 | 1 |

- Her modelde 28 cümle kural yolundan, 36 cümle modelden geçti.
- **Qwen:** 59 → 60 doğru. "sadece eve dönsün iniş yapmasın" artık doğru (ek denetimi: eve gidip havada bekler).
  Kalan 2 uydurma 9 Aralık'takiyle aynı: "evde", "evden m" (yerde) → (0, 0)'a git. Araç yerde olduğu için
  güvenlik katmanı (G8) durduruyor; ölçüm aracı bunu yine uydurma sayıyor.
- **Gemini:** İlk ölçümde Google 6 cümlede "yoğun talep" (HTTP 503) dedi. Ölçüm aracı cevap gelmeyen
  cümleleri "komut yok = soru sordu" sanıp beklenen SORU ise doğru sayıyordu (63/64 şişkin çıktı). Araç
  düzeltildi: cevap gelmezse iki kez yeniden dener, yine gelmezse "cevapsız" sayar ve doğruluk hesabına
  katmaz. Yeniden ölçümde (19:40) tüm cümlelere cevap geldi: 64/64. Kayıt `..._193954_gemini.json`.
- **Bekçilere kalan iş modele göre değişiyor:** Qwen'de uydurma yakalayıcı 10 kez, ek denetimi 1 kez devreye
  girdi; Groq'ta yalnız 1 kez, Gemini Lite'ta bu sette hiç. Güçlü modelde bekçilere çok daha az iş kalıyor; sıfıra inip inmediği D1 ile görülecek.
- **Llama 3.1 8B** (22:02 ölçümü, `..._220219_llama.json`): 59/64. 2 uydurma ikisi de araç yerdeyken: "evde" →
  eve dön, "arasın ama iniş yapılmasın" → (0, 0)'a git. İkisini de güvenlik katmanı G8 durduruyor ("Araç zaten
  yerde." / "Araç yerde; önce kalkmalı."), drone hareket etmiyor. Yanlışlar: "eve iniş sağına ve dronu şarja tak"
  → in, "141 - 33 komutuna gider misin" → soru, "pil durmumuz nedir" → soru (zararsız).
- **Amaç model yarışı değil:** Sistem tek bir modele bağlı değil. Dört farklı şirketin modeliyle (Alibaba, Meta,
  OpenAI, Google) denendi; iki küçük yerel modelde bekçiler 11'er kez araya girdi, model yanıldığında komut drone'a
  ulaşmadı.
- **gemini-4-hydrogen ve gemini-3.8-flash** ölçülemedi (Hydrogen 11 Aralık'ta menüden çıkarıldı, yerine Llama): 11 Aralık 18:30–19:40 (TR) arası istekler HTTP 503
  "yoğun talep" ya da 20 sn zaman aşımıyla düştü. Sabah tekrar denenecek.
- Bu küme geliştirme setidir (kurallar buna bakılarak yazıldı). Asıl sonuç D1 ile ölçülecek.

## 12 Aralık: talimat sürüm 4 ("bilgi" eylemi, C yolu)

Model artık soru ve yapamadığı isteklerde yalnız konuyu seçiyor (hava, hiz, goreli_yon, engel, kalabalik,
hava_kosulu, inis_noktasi); cevabı ve sayıları uçuş yöneticisi gerçek veriden kuruyor. Aynı gün kodla 3 düzeltme
de yapıldı (yükseklik sözcüğü şartı, mesafesiz yön sorusu, evin üstünde "eve dön").

| Model | Doğru (64) | Uydurma | Yanlış | Ortanca süre |
|---|---|---|---|---|
| Qwen 2.5 7B (yerel) | 60 (%94) | 3 | 1 | 5,2 sn |
| gemini-3.5-flash-lite (Google) | 64 (%100) | 0 | 0 | 0,7 sn |

- **Qwen:** toplam değişmedi. "pil durmumuz nedir" artık doğru (durum). Yeni hata: anlamsız "geniş sağlamdı diye
  biliyorum" → bilgi/engel (beklenen: soru). Araç hareket etmez, yalnız yersiz bir bilgi cümlesi çıkar.
- **12 Aralık elle deneme cümleleri** (Fatma'nın Gemini denemesi, 15 cümle, geliştirme): Qwen 11/15, Gemini 14/15.
  Kaçanlar soruya döndü; Qwen "ileriye git"e "100 m doğu" uydurdu, uydurma yakalayıcı durdurdu.

## 15 Aralık: talimat sürüm 5 ("hiz" eylemi, G11)

Seyir hızı komutu eklendi ("hızını 8 m/s yap"). Talimata bir satır ve bir örnek eklendi. Asıl amaç, eski
cümlelerde bir şeyin bozulmadığını görmek (bu sette hız cümlesi yok).

| Model | Doğru (64) | Uydurma | Yanlış | Ortanca süre |
|---|---|---|---|---|
| Qwen 2.5 7B (yerel) | 59 (%92) | 3 | 2 | 5,0 sn |
| gemini-3.5-flash-lite (Google) | 64 (%100) | 0 | 0 | 1,7 sn |

- **Gemini:** değişmedi (64/64).
- **Qwen:** 60 → 59. Uydurmalar sürüm 4'tekilerle aynı ("evde", "evden m", "geniş sağlamdı diye biliyorum";
  üçünde de araç yerde, G8 durduruyor ya da araç hareket etmiyor). "pil durmumuz nedir" yine soruya döndü
  (sürüm 3'te de böyleydi, sürüm 4'te düzelmişti): zararsız, araç hareket etmez. "141 - 33" yine soru.
- Kayıtlar: `olcum_kullanim_seti_20261215_192022_qwen.json`, `..._191837_gemini.json`.

**Hız deneme seti** (`deneyler/hiz_deneme_seti.json`, 12 cümle, Claude'un yazdığı geliştirme cümleleri; gerçek
kullanım cümlesi değildir, D1 cümlelerine bakılmadı):

| Model | İlk ölçüm | Düzeltmeden sonra |
|---|---|---|
| Qwen 2.5 7B | 11/12 | 12/12 |
| gemini-3.5-flash-lite | 11/12 | 12/12 |

- Qwen "hızı 3 metre saniyeye düşür" → bilgi/hiz (soru sordu, zararsız). Kural yoluna "metre saniyeye" biçimi
  eklendi.
- Gemini "hızın kaç" → `{"eylem":"hiz"}` (sayısız) → "anlaşılamadı". Kod artık sayısız hız çıktısını bilgi/hiz'e
  çeviriyor: sistem şu anki hızı ve sınırları söyleyip sayı soruyor. Sayı uydurulmuyor.
- İki düzeltme de bu sete bakılarak yapıldı; 12/12 bu yüzden iyimserdir. Hız cümlelerindeki asıl başarı D1 ile
  görülecek.
- ArduPilot SITL'de (tests/test_sitl.py, test 8) uçuş sırasında 5 → 9 m/s geçişi ve eve dönüşün (RTL) 9 m/s ile
  yapıldığı ölçüldü.
