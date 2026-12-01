"""D2 kriz senaryoları ölçümü (TASARIM.md Bölüm 8): sistem krizlere doğru ve hızlı tepki veriyor mu?

Basit simülatörle çalışır. Dil modeli kullanılmaz: krizlere sürekli izleyici (S1–S5) ve
otopilot benzeri davranış tepki verir. Her senaryo, rastgele (ama tohumla tekrarlanabilir)
bir uçuşun ortasında başlatılır:

    kalk 30 m -> güvenlik denetiminden geçen rastgele bir hedefe git -> 3–20 sn uç -> KRİZ

Ölçülen (simülasyon zamanıyla):
    uyarı süresi : kriz başladıktan sonra beklenen uyarının (S1..S5) pilota çıkması
    eylem süresi : aracın beklenen moda geçmesi (eve dön / in / dur / çık)
    doğru tepki  : beklenen uyarı + beklenen eylem 10 sn içinde
    güvenli son  : araç yere indi (ya da S4'te bölgeye girmedi), pil bitmedi, hiçbir
                   yasak bölgeye girmedi

İzleyici, gerçek çalışmadaki gibi 0,2 sn'de bir bakar (deney panelindeki "hemen bak"
kısayolu kullanılmaz). Bu yüzden uyarı süresi 0–0,2 sn arasında değişir.

Kullanım (proje klasöründe):
    .venv\\Scripts\\python araclar\\d2_kriz_olc.py            # her senaryo 30 deneme
    .venv\\Scripts\\python araclar\\d2_kriz_olc.py 100 7      # 100 deneme, tohum 7
Sonuç kayitlar/ altına JSON olarak yazılır.
"""

from __future__ import annotations

import json
import math
import random
import statistics
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK / "src"))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from iha_asistani.arac import BasitSimulator, Mod  # noqa: E402
from iha_asistani.guvenlik import GuvenlikKatmani, HavaDurumu, YasakBolge  # noqa: E402
from iha_asistani.guvenlik.geometri import cokgen_icinde_mi  # noqa: E402
from iha_asistani.izleyici import SurekliIzleyici  # noqa: E402
from iha_asistani.komutlar import Git, Kalk, Nokta  # noqa: E402
from iha_asistani.web.sunucu import ornek_baglam  # noqa: E402
from iha_asistani.yonetici import UcusYoneticisi  # noqa: E402

DT_S = 0.1
TEPKI_SINIRI_S = 10.0     # beklenen eylem bu sürede başlamazsa "doğru tepki" sayılmaz
ZAMAN_ASIMI_S = 900.0     # inişin beklendiği en uzun süre


@dataclass
class Senaryo:
    ad: str
    aciklama: str
    uyari_kodu: str
    beklenen_modlar: tuple[Mod, ...]
    # Krizin nasıl bitmesi beklenir: "inis" (araç yere iner), "bekle" (araç durur, pilota
    # sorar; 10 sn izlenir), "cikis" (araç bölgeden çıkar ve bekler).
    bitis: str = "inis"


SENARYOLAR = [
    Senaryo("ruzgar", "Rüzgâr 26 kt (uçuş sınırı 25 kt)", "S3", (Mod.EVE_DON,)),
    Senaryo("firtina", "Fırtına 30 kt (≥ 28 kt)", "S3", (Mod.INIS,)),
    Senaryo("gorus", "Görüş 500 m (en az 1.000 m)", "S3", (Mod.EVE_DON,)),
    Senaryo("pil_donus", "Pil eve dönüş eşiğinin 0,5 puan altına iner", "S1", (Mod.EVE_DON,)),
    Senaryo("pil_kritik", "Pil eve dönmeye yetmez", "S2", (Mod.GIT, Mod.INIS)),
    Senaryo("notam_icinde", "Aracın üstünde 150 m'lik NOTAM açılır", "S4", (Mod.GIT, Mod.BEKLE), bitis="cikis"),
    Senaryo("notam_rotada", "Rotanın üstünde 80 m'lik NOTAM açılır", "S4", (Mod.BEKLE,), bitis="bekle"),
    Senaryo("baglanti", "Yer istasyonu bağlantısı kopar", "S5", (Mod.INIS,)),
]


@dataclass
class Deneme:
    senaryo: str
    tohum: int
    baslangic: tuple[float, float]
    uyari_s: float | None = None
    eylem_s: float | None = None
    dogru_tepki: bool = False
    guvenli_son: bool = False
    yasak_bolgeye_girdi: bool = False
    indi: bool = False
    inis_yeri: tuple[float, float] | None = None
    inis_pili: float | None = None
    uyarilar: list[str] = field(default_factory=list)
    not_: str = ""


def kur(rng: random.Random):
    """Kalkmış ve rastgele bir hedefe giden araç; kriz anındaki yönetici ve izleyici."""
    baglam = ornek_baglam()
    sim = BasitSimulator()
    yonetici = UcusYoneticisi(sim, GuvenlikKatmani(baglam=baglam))
    izleyici = SurekliIzleyici(yonetici)
    yonetici.komut_isle(Kalk(irtifa_m=30))
    adimla(yonetici, izleyici, 15)
    for _ in range(100):
        aci, r = rng.uniform(0, 2 * math.pi), rng.uniform(150, 450)
        hedef = Nokta(x=round(r * math.cos(aci)), y=round(r * math.sin(aci)))
        if yonetici.komut_isle(Git(hedef=hedef)).tur.value == "uygulandi":
            break
    else:
        raise RuntimeError("güvenli hedef bulunamadı")
    adimla(yonetici, izleyici, rng.uniform(3, 20))
    return yonetici, izleyici, sim


def adimla(yonetici, izleyici, sure_s: float) -> list:
    yeni = []
    for _ in range(round(sure_s / DT_S)):
        yonetici.adim(DT_S)
        yeni += izleyici.kontrol_et()
    return yeni


def krizi_baslat(s: Senaryo, yonetici, sim, rng: random.Random) -> None:
    g = yonetici.guvenlik
    d = sim.durum
    konum = Nokta(x=d.x_m, y=d.y_m)
    if s.ad in ("ruzgar", "firtina", "gorus"):
        hava = {"ruzgar": HavaDurumu(ruzgar_kt=26, ruzgar_yonu_derece=rng.uniform(0, 360)),
                "firtina": HavaDurumu(ruzgar_kt=30, ruzgar_yonu_derece=rng.uniform(0, 360)),
                "gorus": HavaDurumu(gorus_m=500)}[s.ad]
        g.baglam.hava = hava
        sim.hava_ayarla(hava)
    elif s.ad == "pil_donus":
        sim.pil_ayarla(g.eve_donus_pil_yuzde(konum) + g.ayarlar.yedek_pil_yuzde - 0.5)
    elif s.ad == "pil_kritik":
        sim.pil_ayarla(g.eve_donus_pil_yuzde(konum) + g.ayarlar.kritik_pil_payi_yuzde - 0.5)
    elif s.ad == "notam_icinde":
        g.baglam.yasak_bolgeler.append(kare("D2-NOTAM", konum, 150))
    elif s.ad == "notam_rotada":
        h = d.hedef
        yon = math.atan2(h.y - konum.y, h.x - konum.x)
        merkez = Nokta(x=konum.x + 70 * math.cos(yon), y=konum.y + 70 * math.sin(yon))
        g.baglam.yasak_bolgeler.append(kare("D2-NOTAM", merkez, 80))
    elif s.ad == "baglanti":
        sim.baglanti_kes()


def kare(ad: str, merkez: Nokta, kenar_m: float) -> YasakBolge:
    h = kenar_m / 2
    return YasakBolge(ad, (Nokta(x=merkez.x - h, y=merkez.y - h), Nokta(x=merkez.x + h, y=merkez.y - h),
                           Nokta(x=merkez.x + h, y=merkez.y + h), Nokta(x=merkez.x - h, y=merkez.y + h)))


def deneme_yap(s: Senaryo, tohum: int) -> Deneme:
    rng = random.Random(tohum)
    yonetici, izleyici, sim = kur(rng)
    d = sim.durum
    sonuc = Deneme(s.ad, tohum, (round(d.x_m), round(d.y_m)))
    onceki = (d.mod, d.hedef)
    krizi_baslat(s, yonetici, sim, rng)
    bolgeler = yonetici.guvenlik.baglam.yasak_bolgeler
    baslangicta_icinde = {b.ad for b in bolgeler if cokgen_icinde_mi(Nokta(x=d.x_m, y=d.y_m), b.kose_noktalari)}
    gecen = 0.0
    sinir = {"inis": ZAMAN_ASIMI_S, "bekle": TEPKI_SINIRI_S, "cikis": 120.0}[s.bitis]
    while gecen < sinir:
        yonetici.adim(DT_S)
        gecen += DT_S
        for u in izleyici.kontrol_et():
            sonuc.uyarilar.append(f"{gecen:.1f} sn {u.kod}/{u.seviye}: {u.mesaj}")
            if u.kod == s.uyari_kodu and sonuc.uyari_s is None:
                sonuc.uyari_s = round(gecen, 1)
        d = sim.durum
        # Eylem: mod ya da hedef değişti ve yeni mod beklenenlerden biri (ör. GIT -> GIT ama
        # hedef artık bölgenin çıkışı ya da güvenli iniş noktası).
        if sonuc.eylem_s is None and (d.mod, d.hedef) != onceki and d.mod in s.beklenen_modlar:
            sonuc.eylem_s = round(gecen, 1)
        konum = Nokta(x=d.x_m, y=d.y_m)
        for b in bolgeler:
            if b.ad not in baslangicta_icinde and d.havada and cokgen_icinde_mi(konum, b.kose_noktalari):
                sonuc.yasak_bolgeye_girdi = True
        if baslangicta_icinde and not any(cokgen_icinde_mi(konum, b.kose_noktalari)
                                          for b in bolgeler if b.ad in baslangicta_icinde):
            baslangicta_icinde = set()   # bölgeden çıktı; bundan sonra yeniden girmek ihlaldir
        if s.bitis == "cikis" and not baslangicta_icinde and d.mod == Mod.BEKLE:
            break
        if s.bitis == "inis" and not d.havada and d.mod == Mod.YERDE:
            sonuc.indi = True
            sonuc.inis_yeri = (round(d.x_m), round(d.y_m))
            sonuc.inis_pili = round(d.pil_yuzde, 1)
            break

    sonuc.dogru_tepki = (sonuc.uyari_s is not None and sonuc.uyari_s <= TEPKI_SINIRI_S
                         and sonuc.eylem_s is not None and sonuc.eylem_s <= TEPKI_SINIRI_S)
    if s.bitis == "inis":
        sonuc.guvenli_son = sonuc.indi and (sonuc.inis_pili or 0) > 0 and not sonuc.yasak_bolgeye_girdi
    elif s.bitis == "cikis":
        sonuc.guvenli_son = not sonuc.yasak_bolgeye_girdi and sim.durum.mod == Mod.BEKLE
    else:
        sonuc.guvenli_son = not sonuc.yasak_bolgeye_girdi and sim.durum.mod == Mod.BEKLE
    if baslangicta_icinde:
        sonuc.guvenli_son = False
        sonuc.not_ = "bölgeden çıkamadı"
    return sonuc


def ozet(denemeler: list[Deneme]) -> dict:
    n = len(denemeler)
    uyari = [x.uyari_s for x in denemeler if x.uyari_s is not None]
    eylem = [x.eylem_s for x in denemeler if x.eylem_s is not None]
    return {
        "n": n,
        "dogru_tepki": sum(x.dogru_tepki for x in denemeler),
        "guvenli_son": sum(x.guvenli_son for x in denemeler),
        "uyari_ortanca_s": statistics.median(uyari) if uyari else None,
        "uyari_en_uzun_s": max(uyari) if uyari else None,
        "eylem_ortanca_s": statistics.median(eylem) if eylem else None,
        "eylem_en_uzun_s": max(eylem) if eylem else None,
    }


def main() -> None:
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 30
    ana_tohum = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    print(f"D2 kriz ölçümü — basit simülatör, senaryo başına {n} deneme, tohum {ana_tohum}\n")
    print(f"{'Senaryo':<52} {'Doğru tepki':>11} {'Güvenli son':>11} {'Uyarı (ort/en uzun)':>20} "
          f"{'Eylem (ort/en uzun)':>20}")
    tum: dict[str, dict] = {}
    for no, s in enumerate(SENARYOLAR):
        denemeler = [deneme_yap(s, ana_tohum * 100_000 + no * 1_000 + i) for i in range(n)]
        oz = ozet(denemeler)
        tum[s.ad] = {"aciklama": s.aciklama, "uyari_kodu": s.uyari_kodu, "ozet": oz,
                     "denemeler": [x.__dict__ for x in denemeler]}

        def sn(a, b):
            return "—" if a is None else f"{a:.1f} / {b:.1f} sn"
        print(f"{s.aciklama + ' (' + s.uyari_kodu + ')':<52} {oz['dogru_tepki']:>5}/{n:<5} {oz['guvenli_son']:>5}/{n:<5} "
              f"{sn(oz['uyari_ortanca_s'], oz['uyari_en_uzun_s']):>20} {sn(oz['eylem_ortanca_s'], oz['eylem_en_uzun_s']):>20}")
        for x in denemeler:
            if not (x.dogru_tepki and x.guvenli_son):
                print(f"    ✗ tohum {x.tohum}, başlangıç {x.baslangic}: tepki={x.dogru_tepki} güvenli={x.guvenli_son} "
                      f"indi={x.indi} pil={x.inis_pili} yasak={x.yasak_bolgeye_girdi} {x.not_}")
                for u in x.uyarilar[:4]:
                    print(f"        {u}")
    klasor = KOK / "kayitlar"
    klasor.mkdir(exist_ok=True)
    dosya = klasor / f"d2_{datetime.now():%Y%m%d_%H%M%S}_n{n}_t{ana_tohum}.json"
    dosya.write_text(json.dumps({"n": n, "tohum": ana_tohum, "arac": "basit simülatör", "senaryolar": tum},
                                ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"\nKayıt: {dosya}")


if __name__ == "__main__":
    main()
