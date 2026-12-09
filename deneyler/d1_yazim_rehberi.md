# D1 test cümleleri: yazım rehberi

Bu cümlelerle asistanın Türkçe komutları ne kadar doğru anladığı ölçülecek (tez, Deney D1).
Cümleleri **sen ve arkadaşların** yazacaksınız. Model bu cümleleri daha önce hiç görmemiş
olmalı. Ölçümün dürüst olması buna bağlı.

## Kurallar

1. **Geliştirme setine (`gelistirme_seti.json`) bakmayın.** Oradaki cümleleri değiştirip
   yazarsanız ölçüm şişer.
2. **Bir drone pilotu gerçekte nasıl konuşursa öyle yazın.** Kısa, günlük, bazen eksik
   cümleler olabilir. "şuraya bi uç bakalım" gibi.
3. Her kişi kendi cümlelerini **ayrı** yazsın, birbirinizinkine bakmayın.
4. Yazım hatası yapmaya çalışmayın, ama düzeltmek için de uğraşmayın.
5. Asistanı **denemeden** yazın. Önce yazın, sonra ölçeriz.

## Durum

Her cümle için aracın o an nerede olduğunu yazın:
- **havada**: Araç evin üstünde, 30 metrede bekliyor.
- **yerde**: Araç evde, yerde duruyor.

Bilinen yerler: **fakülte, park, yurt, çarşı, kavşak**. Yönler: kuzey, güney, doğu, batı.

## Ne kadar, hangi türden?

Kişi başı yaklaşık **25 cümle** yeterli. 3 kişi yazarsa yaklaşık 75 cümle olur.

| Tür | Örnek konu (bunları aynen yazmayın) | Kişi başı |
|---|---|---|
| Kalkış | yerdeyken havalanma, belli bir yüksekliğe | 2–3 |
| Yükselme / alçalma | "şu kadar", "şu yüksekliğe", "biraz" | 4 |
| Bir yere gitme | bilinen yerlere; isterseniz yükseklikle birlikte | 4 |
| Yön ve mesafe | "şu kadar metre şu yöne" | 3 |
| Durma, devam, iptal | yolda durdurma, sürdürme, vazgeçme | 3 |
| Eve dönüş, iniş | | 3 |
| Durum sorusu | pil, yükseklik, nerede | 2 |
| **Belirsiz ya da eksik** | yer söylemeden "git", sadece bir sayı, anlamsız söz, bilinmeyen bir yer | **4** |

En önemlisi son satır. Asistan belirsiz bir cümlede **uydurmamalı, soru sormalı**.

## Nasıl dolduracaksınız?

`d1_cumleler.csv` dosyasını Excel ya da Google E-Tablolar ile açın. Her cümle bir satır olsun.
Dosya noktalı virgülle (`;`) ayrılmıştır, Türkçe Excel bunu doğrudan sütunlara böler.
Kaydederken biçimi **CSV UTF-8** olarak seçin, yoksa Türkçe harfler bozulur.

| Sütun | Ne yazılır |
|---|---|
| `yazan` | Adınızın baş harfleri (ör. FA). Adınızı tam yazmayın. |
| `arac` | `havada` ya da `yerde` |
| `cumle` | Pilotun söylediği cümle |
| `ne_olmali` | Asistan ne yapmalı, kendi sözlerinizle. Ör. "40 metreye yükselmeli", "parka gitmeli", "nereye diye sormalı" |

`ne_olmali` sütununu sonra Fatma ile birlikte ölçüm biçimine çevireceğiz.

## Cümleler gelince (Fatma için)

1. Doldurulan dosyayı `deneyler/d1_cumleler.csv` olarak kaydet.
2. `.venv\Scripts\python araclar\d1_hazirla.py` çalıştır. "Ne olmalı" sütunu kurallarla ölçüm
   biçimine çevrilir (dil modeli kullanılmaz). Çeviri `deneyler/d1_etiket_kontrol.md` dosyasında
   satır satır görünür: yanlış çevrilen ya da **ELLE** yazan satırları `deneyler/d1_test_seti.json`
   içinde düzelt.
3. `.venv\Scripts\python araclar\d1_olc.py` çalıştır. İki model "yalnız model" ve "sistem" olarak
   ölçülür, tablo `deneyler/d1_sonuclar.md` dosyasına yazılır. İnternet modelinin günlük sınırı
   dolarsa ertesi gün `araclar\d1_olc.py bulut` ile yalnız onu tekrarla.
