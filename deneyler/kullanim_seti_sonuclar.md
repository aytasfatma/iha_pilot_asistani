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
