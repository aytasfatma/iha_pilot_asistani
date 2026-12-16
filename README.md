# İHA Pilot Asistanı

Uçuş sırasında pilotla Türkçe konuşan, her komutu denetleyen bir yardımcı pilot.
Bitirme tezi projesi — Fatma Aytaş, Manisa Celal Bayar Üniversitesi.
Tasarımın tamamı: [TASARIM.md](TASARIM.md).

![Pilot ekranı: "çarşıya git" komutu güvenlik katmanında reddedildi](docs/gorseller/pilot_ekrani_guvenlik_reddi.jpg)

*Pilot "çarşıya git" diyor. Güvenlik katmanı reddediyor: hedef kalabalık alanın içinde (G3) ve rota yasak bölgeden geçiyor (G4).*

<table>
<tr>
<td width="50%"><img src="docs/gorseller/pilot_ekrani_hava_sorusu.jpg" alt="Hava sorusuna canlı veriyle cevap"></td>
<td width="50%"><img src="docs/gorseller/pilot_ekrani_acik_tema.jpg" alt="Açık tema"></td>
</tr>
<tr>
<td><i>"Hava nasıl?" sorusu: model sorunun türünü seçer, cevabı kod Open-Meteo'nun canlı verisinden kurar.</i></td>
<td><i>Açık tema. Harita, güvenlik durumu (G1–G12, S1–S5), telemetri ve hava paneli.</i></td>
</tr>
</table>

### Mimari ve komut akışı

![Mimari](docs/tez/sekil1_mimari.png)

![Bir komutun akışı](docs/tez/sekil2_komut_akisi.png)

Tamamlanan aşamalar: **A1** (iskelet, komut şeması, basit simülatör) **A2** (güvenlik katmanı G1–G10, sonradan G11 hız ve G12 iniş yeri kuralları), **A3** (Ollama ile komut anlama + uçuş yöneticisi) **A4** (web arayüzü: 2D harita, konsol, telemetri) **A5** (ArduPilot SITL bağlantısı + otopilot güvenlik senkronu O1–O3) **A6** (sürekli izleyici S1–S5, rüzgâr ve pil modeli, deney paneli) ve **A7** (sesli komut).

## Klasörler

```text
src/iha_asistani/
    komutlar.py              Komut şeması (kalk, yuksel, git, dur, eve_don, ...)
    arac/basit_simulator.py  Basit simülatör (tek çok rotorlu araç)
    guvenlik/kurallar.py     Güvenlik katmanı: G1–G12 kuralları
    guvenlik/geometri.py     Yasak bölge / rota hesapları
    anlama/                  Türkçe cümle -> komut (Ollama: qwen2.5:7b, llama3.1:8b)
    yonetici/                Uçuş yöneticisi: anlama -> güvenlik -> araç; dur/devam/iptal
    arac/sitl_araci.py       ArduPilot SITL aracı (aynı komutlar, MAVLink ile)
    arac/mavlink_baglantisi.py  ArduPilot ile MAVLink bağlantısı
    otopilot/senkron.py      O1–O3: yasak bölge, güvenli iniş, bağlantı kopması -> otopilota
    izleyici/                Sürekli izleyici S1–S5: pil, hava, yeni NOTAM, bağlantı
    hava.py                  Hava ve rüzgâr modeli (pil hesabındaki rüzgâr etkisi)
    web/                     Pilot ekranı (FastAPI + WebSocket, statik/ içinde sayfa)
araclar/sitl_baslat.sh       ArduPilot SITL'i WSL'de başlatır
docs/otopilot_ayarlari.md    Otopilot ayarları, kaynakları ve SITL gözlemleri
docs/mevzuat_uyumu.md        SHT-İHA 2026 ile sistemin karşılaştırması, İHATTYS bulgusu
docs/d3_katman_sonuclari.md   D3: yalnız uygulama / yalnız otopilot / ikisi birlikte karşılaştırması
araclar/d3_katman_olc.py     D3 ölçüm aracı (ArduPilot SITL)
araclar/pilot_ekrani.py      Pilot ekranını başlatır
araclar/canli_deneme.py      Gerçek Ollama ile küçük deneme
tests/                       Birim testleri (gerçek Ollama'ya bağlanmaz)
```

## Kurulum (Windows, PowerShell)

Proje klasöründe:

```powershell
python -m venv .venv
```

```powershell
.venv\Scripts\python -m pip install -r requirements.txt
```

## Testleri çalıştırma

```powershell
.venv\Scripts\python -m pytest
```

Ayrıntılı çıktı için sonuna `-v` eklenebilir.

## Pilot ekranı (web arayüzü)

```powershell
.venv\Scripts\python araclar\pilot_ekrani.py
```

Sonra tarayıcıda http://127.0.0.1:8000 adresini açın. Llama için sonuna `--model llama`
yazılır. Ekranda:

- **Harita:** ev, uçuş sınırı (500 m), örnek yasak bölgeler, bilinen yerler, araç ve izi.
  Haritaya tıklayıp "Seçili noktaya git" ile araç yönlendirilir.
- **Düğmeler:** Kalk, Dur, Devam, İptal, Eve dön, İn (dil modelini atlar, güvenlikten geçer).
- **Konsol:** Yazılı komut (dil modelinden geçer), asistanın cevabı, ret nedeni ve öneri.
- **Görev mesajları:** Araç bir görevi bitirince konsolda "Araç:" diye yazar: kalkış
  tamamlandı, hedefe varıldı (yer adıyla), istenen irtifaya ulaşıldı, eve varıldı, iniş
  tamamlandı; araç kendi başına eve dönüşe ya da inişe geçerse (ör. bağlantı koptu) o da
  bildirilir. "Dur" ile durmak varış sayılmaz. Bu mesajlar uçuş kaydına da yazılır.
- **Sesli komut:** Komut kutusunun solundaki mikrofona basıp konuşun; sessizlik olunca
  kendiliğinden biter (erken bitirmek için tekrar basın). Tarayıcının Türkçe konuşma
  tanıması kullanılır: **Chrome ya da Edge** gerekir, ses tanıma için **internet** gerekir
  ve ilk kullanımda tarayıcı mikrofon izni ister. Sesli komutlar kayda "ses" olarak,
  tanıma güveni ve konuşma süresiyle yazılır (D1'de yazılı/sesli ayrı ölçülür).

- **Sesli yanıt:** Düğmelerin altındaki "Sesli yanıt" kutusu işaretlenince asistanın cevapları,
  izleyici uyarıları ve görev mesajları sesli okunur (bilgisayardaki Türkçe ses, ör. Microsoft
  Tolga; internet gerekmez). Kritik uyarı o an okunanı keser. Mikrofon dinlerken okunmaz, mikrofona
  basınca okuma susar (tanıma asistanın sesini komut sanmasın). Koordinatlar okunmaz, "%21" "yüzde
  21" diye okunur. Seçim tarayıcıda hatırlanır (varsayılan: kapalı).

- **Deney paneli** (sağda, açılır): rüzgâr / görüş / yağış, haritada seçili noktada NOTAM
  açma, bağlantıyı kesme, pili ayarlama. Sürekli izleyicinin uyarıları (S1–S5) konsolda
  renkli görünür. D2 kriz senaryoları bu panelle çalıştırılabilir.

- **Gerçek harita:** Açılışta uydu görüntüsü (Esri World Imagery) gösterilir; haritanın sağ üstündeki
  katman düğmesiyle sokak haritasına (OpenStreetMap) geçilir, seçim hatırlanır (internet gerekir; yoksa
  basit harita kalır). Altındaki **Basit harita** düğmesi internetsiz çizime döner. "⌂" uçuş alanını
  ortalar. Haritaya tıklayınca seçilen noktanın enlem/boylamı da yazılır. Esri'nin kullanım koşulları
  bu proje için ayrıca doğrulanmadı; atıf yazısı haritada gösterilir.
- **Ekran düzeni:** Üstte uçuş durumu, irtifa, yer hızı (konum değişiminden hesaplanır), pil ve rüzgâr
  kartları; ortada harita; sağda uçuş parametreleri, kontroller ve asistanla sohbet; altta sistem durumu
  şeridi (sunucu ve araç bağlantısı, son uyarı, sistemin kullandığı hava, oturum süresi). Ekranda yalnız
  sistemin gerçekten ürettiği bilgiler gösterilir.
- **Üst kartlar:** İrtifa; hız (ibre 0–10 m/s, seyir 5 m/s = tam yukarı); **eve dönüşe kalan** süre (son
  90 sn'deki gerçek pil tüketimiyle eve dönüş sınırına kaç dakika kaldığı; altında pilin bitmesine kalan
  süre; sınıra gelince "Eve dön!"); pil simgesi doluluğa göre dolar (%40 altı sarı, %25 altı kırmızı);
  eve dönüş süresi ve pili; güvenlik katmanının son kararı.
- **Pusula:** Harita hep kuzeye bakar; ibre aracın gidiş yönünü gösterir (konum değişiminden hesaplanır,
  ör. "KD 57°").
- **Konum ara:** Bilinen yerin adının bir parçası yazılıp Enter'a basılır ("fak" → fakülte); harita oraya
  gider, nokta seçilir.
- **Uyarı zili:** Sürekli izleyicinin bu oturumdaki uyarıları (S1–S5) ve kendi başına yaptıkları.
- **Açık / koyu tema:** Sağ üstteki güneş / ay düğmesi; seçim hatırlanır. Adresle de seçilebilir:
  `http://127.0.0.1:8000/?tema=acik` ya da `?tema=koyu` (tez ekran görüntüleri için).

### Ev konumu

Ev konumu proje kökündeki `ev_konumu.json` dosyasındadır; pilot ekranı, otopilot senkronu ve
`araclar/sitl_baslat.sh` hepsi buradan okur. Şu anki değer **yaklaşıktır** (Turgutlu şehir
merkezine düşüyor). Doğrusunu seçmek için: gerçek haritada okulun yanındaki açık alana
tıklayın, altta yazan enlem ve boylamı dosyaya yazın ve `"dogrulandi": true` yapın:

```json
{"enlem": 38.xxxxxx, "boylam": 27.xxxxxx, "rakim_m": 100, "aciklama": "…", "dogrulandi": true}
```

Haritadaki yer adları ve yasak bölgeler ÖRNEKTİR; gerçek Manisa koordinatı doğrulanınca
gerçek harita eklenecek.

## ArduPilot SITL ile çalıştırma (A5)

ArduPilot WSL Ubuntu'da `/opt/ardupilot` altında derli olmalı. İki ayrı PowerShell
penceresinde:

```powershell
wsl -e bash araclar/sitl_baslat.sh
```

```powershell
.venv\Scripts\python araclar\pilot_ekrani.py --arac sitl
```

Pilot ekranı açılırken güvenlik kuralları otopilota da yazılır ve sonucu konsolda
görünür. SITL ile canlı testler (yaklaşık 4 dakika):

```powershell
$env:IHA_SITL = "1"; .venv\Scripts\python -m pytest tests/test_sitl.py -v
```

## İnternetteki büyük model ("büyük beyin")

Bilgisayardaki küçük model (Qwen 7B) yerine internetteki büyük bir model kullanılabilir.
OpenAI (ChatGPT), Groq ve NVIDIA aynı bağlantı biçimini kullandığı için hepsi çalışır.
İnternet kesilirse sistem kendiliğinden bilgisayardaki Qwen'e geçer.

1. Seçtiğiniz servisin sitesinden bir **API anahtarı** alın (anahtarı kimseyle paylaşmayın,
   koda ya da git'e yazmayın).
2. Pilot ekranını başlatacağınız PowerShell penceresinde üç ayarı girin (`servis`:
   `openai`, `groq` ya da `nvidia`; model adı servisin model listesinden):

```powershell
$env:IHA_BULUT_SERVIS = "openai"; $env:IHA_BULUT_MODEL = "MODEL_ADI"; $env:IHA_BULUT_ANAHTARI = "ANAHTARINIZ"
```

```powershell
.venv\Scripts\python araclar\pilot_ekrani.py --model bulut
```

Not: Bu modda komut cümleleri seçilen servise gönderilir (tezde gizlilik sınırlılığı).

Ayarlar her seferinde yazılmak istenmezse Windows'ta **kullanıcı ortam değişkeni** olarak da
kaydedilebilir (aynı adlarla); program bunları kendisi okur. Groq'un ücretsiz katmanında **günlük
kullanım sınırı** vardır: sınır dolunca sistem yine kendiliğinden yerel modele geçer ve ekranda
"Yerel modele geçildi" yazar. Servisin hata mesajındaki hesap kimliği ekrana ve kayda yazılmaz.

**Google Gemini** ayrı ayarlarla çalışır, Groq ayarları olduğu gibi kalır. Google AI Studio'dan
alınan anahtar `IHA_GEMINI_ANAHTARI` adıyla kullanıcı ortam değişkenine kaydedilir; model adı
istenirse `IHA_GEMINI_MODEL` ile değiştirilir (varsayılan `gemini-3.5-flash-lite`):

```powershell
.venv\Scripts\python araclar\pilot_ekrani.py --model gemini
```

**Uçuş sırasında model değiştirme:** Pilot ekranının üstündeki **Model** menüsünden dört farklı şirketin
modeli arasında geçilir: Qwen (Alibaba) ve Llama (Meta) bilgisayarda, gpt-oss-120b (OpenAI, Groq) ve Gemini
Lite (Google) internette. Amaç bir model yarışı değil; sistemin tek bir modele bağlı olmadığını göstermek.
(Gemini Hydrogen kodda durur, menüde gösterilmez: `model_secimi.GIZLI`.) Sunucu kapanmaz, uçuş sürer; yeni model bir
sonraki cümleden itibaren kullanılır ve değişiklik uçuş kaydına `model_degisti` olarak yazılır. Güvenlik
denetimleri hangi model seçilirse seçilsin aynıdır; internet modellerinin yedeği her zaman bilgisayardaki
modeldir. Anahtarı olmayan model menüde "kullanılamaz" görünür.

## Kural yolları (dil modeli çağrılmadan)

Bir cümle modele gitmeden önce şu sırayla dört kuraldan geçer (tez Şekil 2:
`docs/tez/sekil2_komut_akisi.png`). Hangi yoldan gelirse gelsin her komut güvenlik katmanından geçer.

1. **Öneriye cevap:** Güvenlik bir komutu reddedip öneri yaptıysa "evet", "uygula", "yapar mısın",
   "önerdiğin rotaya gider misin" onay; "hayır", "uygulama", "önerdiğin rotaya gitme" ret. Öneri
   yokken bu cümlelere "Şu an onay bekleyen bir öneri yok" denir.
2. **Acil komut:** "dur", "in", "eve dön", "iptal" (dolgu sözlerle birlikte) beklemeden uygulanır.
3. **Şarj:** Sistemde şarj eylemi yoktur; "şarj et" denince bu söylenir ("şarjın ne durumda" ise pil
   sorusudur, modele gider).
4. **Hızlı yol** (`src/iha_asistani/anlama/hizli_yol.py`): Cümlenin tamamı basit bir kalıba uyuyorsa
   ("parka git", "50 metreye kalk", "100,200 komutuna git", "doğu 150 kuzey 100 noktasına git",
   "40 metreye çık", "neredesin", "devam et") komut kuralla, ~30 ms'de üretilir. Fazla söz, yazıyla
   sayı, olumsuz fiil ("kalkma") ya da belirsizlik ("141 - 33") varsa cümle modele gider.

## Uydurma yakalayıcı (kanıt denetimi)

Küçük modeller eksik cümlelerde değer uydurabiliyor (ör. "tamam" → "30 metreye kalk").
Bu yüzden drone'a gidecek komuttaki her sayı, yer ve yön pilotun cümlesinde gerçekten
geçiyor mu, kod denetler (sayılar rakamla ya da yazıyla olabilir). Geçmiyorsa komut
uygulanmaz, pilota sorulur ("Kaç metreye kalkayım?"). Kayıtta `kanit_notu` alanında görünür.
Sayılar **işaretiyle** denetlenir: "141, -33" ya da "44 virgül eksi 33" cümlesinde geçen -33'tür;
model +33 yazarsa yakalanır. Araç yerdeyken yükseklik söylenmeyen kalkışta ("kalk", "kaldır",
"uçur") ekrandaki varsayılan yükseklik (30 m) kullanılır.

## Uçuş kaydı (deneyler için)

Pilot ekranı her açılışta `kayitlar/ucuslar/` klasörüne yeni bir kayıt dosyası açar
(ör. `20261130_193000.jsonl`; adı pilot ekranının üst satırında da görünür). Her satır
bir olaydır:

| tur | İçerik |
|---|---|
| `oturum` | model, servis, yedek model, talimat sürümü, model ayarları (sıcaklık, tohum), güvenlik ayarları, kodun git sürümü |
| `komut` | söylenen cümle, yazılı/sesli (sesliyse tanıma güveni), modelin çıktısı ve süresi, sonuç, kararı veren kurallar, uydurma notu, yerel modele geçiş, kaynak (pilot / izleyici) |
| `uyari` | sürekli izleyicinin uyarıları (S1–S5) |
| `senaryo` | deney panelindeki değişiklikler (hava, NOTAM, bağlantı, pil) |
| `gorev` | görev olayları (kalkış tamamlandı, hedefe varıldı, iniş tamamlandı ...) |
| `telemetri` | araç havadayken saniyede bir: konum, irtifa, pil, mod |
| `oturum_sonu` | pilot ekranı düzgün kapatılınca (Ctrl + C) |

Her satır yazıldığı anda diske gider; program çökse bile o ana kadarki kayıt kalır.
`kayitlar/` klasörü git'e eklenmez (kişisel uçuş verisi). Kaydı kapatmak için
`--kayit-yok` eklenir. Python'dan okumak için: `iha_asistani.kayit.kayit_oku(dosya)`.

## Uçuş raporu

Pilot ekranının sol menüsündeki **Raporlar** (ya da
http://127.0.0.1:8000/rapor) kayıtlı uçuşları gösterir. Bir kayıt seçince:

- **Oturum bilgisi:** model ve servis, talimat sürümü, uydurma yakalayıcı, araç, kod sürümü
- **Özet:** havada geçen süre, uçulan yol, en yüksek irtifa, pil, komut sayıları (sesli,
  yazılı, düğme), uygulanan / reddedilen / soru, yakalanan uydurma, model süresi
- **Rota haritası:** yasak bölgeler, deneyde açılan NOTAM'lar ve uyarıların olduğu yerler
- **İrtifa ve pil grafikleri:** uyarı anları kesikli çizgiyle; fareyle değer görünür
- **Olay tablosu:** her komut, uyarı ve deney paneli olayı; kural sayımları; telemetri tablosu
- **CSV indir** (Excel'de Türkçe karakterlerle açılır, ondalıklar virgüllü) ve **Yazdır / PDF**
  (beyaz zeminli çıktı)

Rapor sayfası pilot ekranıyla aynı görünümdedir (sol menü, açık / koyu tema). Üstteki çubukta:

- **Tarih süzgeci:** İki tarih arası seçilince kayıt listesi o günlere iner.
- **Bu tarihleri PDF yap:** Seçilen günlerin uçuşları (uçuşsuz oturumlar atlanır) kapak sayfasıyla tek
  sayfada dizilir, her uçuş yeni sayfadan başlar; yazdırma penceresinde "PDF olarak kaydet" seçilir.
- **Ham veri (ZIP):** Yedek için seçilen günlerin kayıt dosyaları (`.jsonl`); "CSV" işaretliyse her uçuşun
  olaylar ve telemetri tabloları da eklenir.

## D1: komut anlama ölçümü

- Geliştirme ve gerçek kullanım setleri: `.venv\Scripts\python araclar\anlama_olc.py qwen|bulut
  [--set deneyler\kullanim_seti.json] [--hizli-yolsuz] [--kanitsiz]`.
- D1 test cümleleri arkadaşlarca `deneyler/d1_cumleler.csv`'ye yazılır (`deneyler/d1_yazim_rehberi.md`).
  Sonra `araclar\d1_hazirla.py` (cümleleri kurallarla ölçüm setine çevirir, kontrol tablosu yazar) ve
  `araclar\d1_olc.py` (iki model × "yalnız model" / "sistem"; sonuç `deneyler/d1_sonuclar.md`).

## Gerçek Ollama ile deneme

Ollama açık olmalı (http://localhost:11434). İlk komut, model ekran kartına
yüklendiği için yaklaşık 1 dakika sürebilir.

```powershell
.venv\Scripts\python araclar\canli_deneme.py
```

Llama ile denemek için sonuna `llama` yazılır.

## Küçük örnek

Python'un `src` klasörünü görmesi için önce (aynı PowerShell penceresinde):

```powershell
$env:PYTHONPATH = "src"
```

```python
from iha_asistani.arac import BasitSimulator
from iha_asistani.komutlar import komutu_coz

sim = BasitSimulator()
sim.uygula(komutu_coz({"eylem": "kalk", "irtifa_m": 30}))
sim.calistir(sure_s=20)          # zamanı 20 saniye ilerlet
print(sim.durum_metni())
```

## Not

Bu sistem sıfırdan, açık kaynak araçlarla yazılmaktadır. Geliştirmede yapay zekâ
destekli araçlardan (Claude) yararlanılmıştır; bu durum tezde okulun kuralına göre
belirtilecektir.

## Lisans

Kod [MIT lisansı](LICENSE) ile açık kaynaktır.

Bu bir araştırma ve tez projesidir; gerçek bir araçta uçuş için kullanılmamalıdır.
Deneyler yalnız simülasyonda (basit simülatör ve ArduPilot SITL) yapılmıştır.
Gerçek uçuş SHGM izni ve ilgili talimata (SHT-İHA) uyum gerektirir.

API anahtarları koda yazılmaz; ortam değişkenlerinden okunur
(`IHA_BULUT_ANAHTARI`, `IHA_GEMINI_ANAHTARI`).
