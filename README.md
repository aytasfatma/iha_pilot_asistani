# İHA Pilot Asistanı

Uçuş sırasında pilotla Türkçe konuşan, her komutu denetleyen bir yardımcı pilot.
Bitirme tezi projesi — Fatma Aytaş, Manisa Celal Bayar Üniversitesi.
Tasarımın tamamı: [TASARIM.md](TASARIM.md).

Tamamlanan aşamalar: **A1** (iskelet, komut şeması, basit simülatör) **A2** (güvenlik katmanı G1–G10) ve **A3** (Ollama ile komut anlama + uçuş yöneticisi).

## Klasörler

```text
src/iha_asistani/
    komutlar.py              Komut şeması (kalk, yuksel, git, dur, eve_don, ...)
    arac/basit_simulator.py  Basit simülatör (tek çok rotorlu araç)
    guvenlik/kurallar.py     Güvenlik katmanı: G1–G10 kuralları
    guvenlik/geometri.py     Yasak bölge / rota hesapları
    anlama/                  Türkçe cümle -> komut (Ollama: qwen2.5:7b, llama3.1:8b)
    yonetici/                Uçuş yöneticisi: anlama -> güvenlik -> araç; dur/devam/iptal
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
