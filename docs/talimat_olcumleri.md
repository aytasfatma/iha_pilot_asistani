# Komut anlama talimatı (istem) ölçümleri

Geliştirme seti: `deneyler/gelistirme_seti.json` (42 cümle; 37'si havada, 5'i yerde;
8'inde doğru davranış soru sormak). Ölçüm aracı: `araclar/anlama_olc.py`.
Kanıt denetimi (uydurma yakalayıcı) açık, varsayılan kalkış yüksekliği 30 m.

Bu set talimatı **ayarlamak** içindir. D1'in test cümleleri bu setten ayrı yazılacak ve
talimat ayarlanırken kullanılmayacak (TASARIM.md Bölüm 8). Bu yüzden aşağıdaki sayılar
iyimser olabilir; asıl başarı D1'de ölçülecek.

## Sonuçlar (30 Kasım 2026)

| Model | Talimat | Doğru | Uydurma | Yanlış | Ortanca süre | Jeton / komut |
|---|---|---|---|---|---|---|
| openai/gpt-oss-120b (Groq) | sürüm 1 | 41/42 (%98) | 0 | 1 | 1,1 sn | ~1.030 |
| openai/gpt-oss-120b (Groq) | **sürüm 2** | **42/42 (%100)** | 0 | 0 | 1,0 sn | ~1.030 |
| qwen2.5:7b (Ollama) | sürüm 1 | 34/42 (%81) | 0 | 8 | 7,2 sn | — |
| qwen2.5:7b (Ollama) | **sürüm 2** | **37/42 (%88)** | 1 | 4 | 6,6 sn | — |

"Uydurma" = soru sorulması gerekirken bir komut uygulanacaktı (en tehlikeli hata).

## Sürüm 2'de değişenler

- Talimat kısaltıldı, 9 örnek eklendi (örnekler geliştirme setindeki cümlelerden farklı).
- "kalk" yalnız araç yerdeyken; havadayken gelen "kalk/çık X metre" kod tarafında
  "X metreye yüksel"e çevrilir (iki model de sürüm 1'de "40 metreye çık"ı kalk sandı).

## Kalan hatalar (Qwen, sürüm 2)

| Cümle | Çıktı | Not |
|---|---|---|
| "bahçeye doğru ilerle" | soru | gereksiz soru (güvenli) |
| "kuleye 50 metre irtifada git" | soru | gereksiz soru (güvenli) |
| "hemen in" | "Kaç metre alçalayım?" | gereksiz soru (güvenli) |
| "otuz beş metreye havalan" | soru | yazıyla sayıda zorlanıyor (güvenli) |
| "tamam" | **dur** | uydurma; sayısız komut olduğu için kanıt denetimi yakalayamaz. "dur" güvenli bir eylem ama hata sayıldı |

## Gözlem

Örnek eklemek jeton sayısını azaltmadı (Groq'un ücretsiz sınırı dakikada 8.000 jeton, yani
dakikada yaklaşık 7 komut). Sınır dolarsa sistem yerel Qwen'e geçer.

## Acil komutlar için hızlı yol (1 Aralık 2026)

Cümle yalnız bir acil komuttan oluşuyorsa model çağrılmaz, komut doğrudan güvenlik
katmanına gider. Örnekler: "dur", "hemen in!", "eve dön", "iptal et", "dur dur dur".
Başka bir şey içeren her cümle ("dur sonra parka git", "10 metre in", "durum ne") yine
modele gider. Kod: `acil_komut()` (`anlama/komut_anlayici.py`), testler: `tests/test_hizli_yol.py`.

| | Anlama süresi | 5 m/s hızda bu sürede alınan yol |
|---|---|---|
| Qwen 2.5 7B (geliştirme setindeki acil cümleler, 30 Kasım) | 4,4–6,6 sn | 22–33 m |
| Groq gpt-oss-120b (aynı cümleler) | 0,6–1,1 sn | 3–6 m |
| Hızlı yol (1.000 deneme, bu bilgisayar) | ortanca 0,008 ms, en uzun 0,3 ms | ≈ 0 m |

Not: Süreler yalnız anlama süresidir. Sesin yazıya çevrilmesi ve ağ gecikmesi dahil
değildir. Hızlı yolun söz listesi geliştirme seti görülerek yazıldı. Bu yüzden ne kadar
acil cümle yakaladığı D1 test setiyle ayrıca ölçülmelidir. Raporda hızlı yoldan geçen
komutlar sayılır ve model süresi istatistiğine katılmaz.


## Model hem soru hem başka eylem yazarsa (4 Aralık 2026)

Elle denemede "şarj et" cümlesine Qwen `{"eylem": "dur", "soru": "Şarj etmek için nereye dönmeliyim?"}`
üretti. Model aslında soru sormak istemişti, ama eylem "dur" olduğu için araç **pilot "dur" demeden
durduruldu** (araç yerdeyken de anlamsız "Araç yerde; önce kalkmalı." cevabı geldi). Uydurma denetimi
sayı, yer ve yönü denetliyor, eylemin kendisini denetlemiyordu.

**Kural:** Model çıktısında dolu bir `soru` alanı varsa ve eylem `netlestir` değilse, pilota o soru
sorulur, başka eylem uygulanmaz (`komut_anlayici.py`, kayıtta `kanit_notu` ile görünür). Soru sormak
her zaman güvenli taraftır. Testler: `tests/test_anlama.py`.

**Önceki ölçümlere etkisi:** 30 Kasım ölçümlerinin ham çıktılarında bu durum Groq'ta hiç yok, Qwen
sürüm 2'de yalnız 1 kez var ("kuleye 50 metre irtifada git" → `git` + soru) ve o cümle zaten yanlış
sayılmıştı. Bu yüzden tablodaki sonuçlar değişmez.
