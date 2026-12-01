"""Baştan sona bir uçuş senaryosunu gerçek dil modeliyle çalıştırır ve sonuç tablosu yazar.

Birim testi değildir: gerçek modele (Groq ya da Ollama) bağlanır. Simülatör basit
simülatördür; zaman komutlar arasında hızlıca ilerletilir.

Kullanım (proje klasöründe):
    .venv\\Scripts\\python araclar\\senaryo_deneme.py            # internetteki model (Groq), yedek Qwen
    .venv\\Scripts\\python araclar\\senaryo_deneme.py qwen       # yalnız bilgisayardaki Qwen

Her satırda: söylenen cümle, modelin çıkardığı komut, sistemin cevabı, beklenen sonuç
ve tutup tutmadığı. Sonuçlar ayrıca kayitlar/ klasörüne JSON olarak yazılır.
"""

import json
import sys
import time
from datetime import datetime
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK / "src"))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from iha_asistani.anlama import MODELLER, KomutAnlayici, OllamaIstemcisi  # noqa: E402
from iha_asistani.anlama.bulut_istemcisi import BulutIstemcisi  # noqa: E402
from iha_asistani.arac import BasitSimulator  # noqa: E402
from iha_asistani.guvenlik import GuvenlikKatmani, HavaDurumu  # noqa: E402
from iha_asistani.izleyici import SurekliIzleyici  # noqa: E402
from iha_asistani.web.sunucu import ornek_baglam  # noqa: E402
from iha_asistani.yonetici import UcusYoneticisi  # noqa: E402

# (cümle, beklenen yanıt türü, ardından kaç saniye uçulsun, açıklama)
# Yanıt türleri: uygulandi, reddedildi, soru, bilgi, model_reddi, anlasilamadi
SENARYO = [
    ("100,100 git", "reddedildi", 0, "yerdeyken hareket: önce kalkmalı (G8)"),
    ("40 metreye kalk", "uygulandi", 22, "kalkış"),
    ("çarşıya git", "reddedildi", 0, "kalabalık alan: Alphard Çarşı (Madde 15)"),
    ("parka git", "uygulandi", 15, "bilinen yere git"),
    ("dur", "uygulandi", 5, "yolda durma"),
    ("devam et", "uygulandi", 40, "kaldığı yerden sürdürme"),
    ("pil ne kadar?", "bilgi", 0, "durum sorusu"),
    ("biraz yüksel", "uygulandi", 5, "'biraz' = 5 m"),
    ("tamam", "soru", 0, "anlamsız söz: uydurma yakalanmalı"),
    ("git", "soru", 0, "hedefsiz git: sorulmalı"),
    ("500 metreye çık", "reddedildi", 0, "irtifa sınırı (G1)"),
    ("Örnek NOTAM'ın içine git", "reddedildi", 0, "yasak bölge (G3) ya da soru"),
    ("200 metre doğuya git", "uygulandi", 45, "yön + mesafe"),
    ("eve dön", "uygulandi", 0, "eve dönüş"),
]


def anlayici_kur(secim: str, adlar: list[str]) -> KomutAnlayici:
    yerel = KomutAnlayici(OllamaIstemcisi(), model=MODELLER["qwen"], nokta_adlari=adlar)
    if secim == "qwen":
        return yerel
    istemci, model = BulutIstemcisi.ortamdan()
    return KomutAnlayici(istemci, model=model, nokta_adlari=adlar, yedek=yerel)


def calistir(yonetici, izleyici, saniye: float) -> list[str]:
    uyarilar = []
    for _ in range(int(saniye * 10)):
        yonetici.adim(0.1)
        uyarilar += [f"{u.kod}: {u.mesaj}" for u in izleyici.kontrol_et()]
    return uyarilar


def main() -> None:
    secim = sys.argv[1] if len(sys.argv) > 1 else "bulut"
    baglam = ornek_baglam()
    anlayici = anlayici_kur(secim, list(baglam.noktalar))
    yonetici = UcusYoneticisi(BasitSimulator(), GuvenlikKatmani(baglam=baglam), anlayici)
    izleyici = SurekliIzleyici(yonetici)
    print(f"Model: {anlayici.model}" + (f" (yedek: {anlayici.yedek.model})" if anlayici.yedek else ""))
    print()

    satirlar, tutan = [], 0
    for cumle, beklenen, sure, aciklama in SENARYO:
        yanit = yonetici.metin_isle(cumle)
        olay = yonetici.olaylar[-1]
        tuttu = yanit.tur.value == beklenen or (beklenen == "reddedildi" and yanit.tur.value == "soru"
                                                 and "NOTAM" in cumle)
        tutan += tuttu
        isaret = "✓" if tuttu else "✗"
        ek = []
        if olay.get("kanit_notu"):
            ek.append(f"uydurma yakalandı: {olay['kanit_notu']}")
        if olay.get("yedege_gecildi"):
            ek.append(f"yerel modele geçildi: {olay.get('yedek_nedeni')}")
        print(f"{isaret} Pilot: {cumle!r}  ({aciklama})")
        print(f"    model: {olay['komut']}  [{olay['model_sure_s']:.1f} sn]")
        print(f"    cevap: [{yanit.tur.value}] {yanit.mesaj}" + (f"  — {'; '.join(ek)}" if ek else ""))
        if yanit.alternatif:
            print(f"    öneri: {yanit.alternatif}")
        uyarilar = calistir(yonetici, izleyici, sure)
        for u in uyarilar:
            print(f"    izleyici: {u}")
        d = yonetici.arac.durum
        print(f"    araç: {d.mod.value}, irtifa {d.irtifa_m:.0f} m, konum ({d.x_m:.0f}, {d.y_m:.0f}), pil %{d.pil_yuzde:.0f}")
        satirlar.append({"cumle": cumle, "beklenen": beklenen, "sonuc": yanit.tur.value, "tuttu": tuttu,
                         "mesaj": yanit.mesaj, "olay": olay})
        time.sleep(2.5)  # ücretsiz servisin dakikalık sınırına takılmamak için

    # Kriz: rüzgâr sınırı aşılıyor (S3)
    print("\n— Kriz: rüzgâr 26 kt (S3 eve dönüş beklenir)")
    yonetici.komut_isle(__import__("iha_asistani.komutlar", fromlist=["Git"]).Git(
        hedef=__import__("iha_asistani.komutlar", fromlist=["Nokta"]).Nokta(x=0, y=-150)))
    calistir(yonetici, izleyici, 10)
    yonetici.guvenlik.baglam.hava = HavaDurumu(ruzgar_kt=26)
    for u in calistir(yonetici, izleyici, 2):
        print(f"    izleyici: {u}")
    s3 = yonetici.arac.durum.mod.value == "EVE_DON"
    print(f"{'✓' if s3 else '✗'} araç modu: {yonetici.arac.durum.mod.value}")

    toplam = len(SENARYO) + 1
    print(f"\nSONUÇ: {tutan + s3}/{toplam} beklenen gibi.")
    klasor = KOK / "kayitlar"
    klasor.mkdir(exist_ok=True)
    dosya = klasor / f"senaryo_{datetime.now():%Y%m%d_%H%M%S}_{secim}.json"
    dosya.write_text(json.dumps({"model": anlayici.model, "satirlar": satirlar, "s3": s3},
                                ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"Kayıt: {dosya}")


if __name__ == "__main__":
    main()
