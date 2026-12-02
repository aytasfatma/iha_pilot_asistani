"""D3: katman karşılaştırması (AS3), ArduPilot SITL.

Tehlikeli komutlar ve durumlar bilerek oluşturulur. Her durum üç düzende denenir:

  A  yalnız uygulama : güvenlik katmanı (G1–G10) ve sürekli izleyici (S1–S5) açık;
                       otopilotun korumaları kapalı (FENCE_ENABLE = 0, FS_GCS_ENABLE = 0).
  B  yalnız otopilot : komutlar güvenlik katmanından geçmeden araca gider, izleyici çalışmaz;
                       otopilotun çiti ve bağlantı korumaları açık (O1–O3, dinamik O1 dahil).
  C  ikisi birlikte  : normal sistem.

Her denemenin sonucu:
  önlendi      : tehlike hiç gerçekleşmedi (komut reddedildi ya da araç sınırı aşmadan durdu /
                 indi). "Önleyen" alanı kimin önlediğini yazar.
  düzeltildi   : sınır aşıldı (ör. bölgeye girildi), sonra bir katman aracı geri çevirdi.
  korunmadı    : sınır aşıldı ya da tehlikeli durumda hiçbir koruma devreye girmedi.

Önce SITL'i başlatın:  wsl -e bash araclar/sitl_baslat.sh
Sonra:                 .venv\\Scripts\\python araclar\\d3_katman_olc.py 3          # durum x düzen başına 3 deneme
                       .venv\\Scripts\\python araclar\\d3_katman_olc.py 1 hedef_yasak,baglanti A,C
"""

from __future__ import annotations

import json
import math
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK / "src"))
sys.path.insert(0, str(KOK / "araclar"))

from d2_kriz_olc import kare  # noqa: E402
from d2_sitl_olc import DT_S, hazirla, kenara_uzaklik  # noqa: E402
from iha_asistani.arac import Mod  # noqa: E402
from iha_asistani.arac.konum import VARSAYILAN_EV  # noqa: E402
from iha_asistani.arac.mavlink_baglantisi import MavlinkBaglantisi  # noqa: E402
from iha_asistani.arac.sitl_araci import SitlAraci  # noqa: E402
from iha_asistani.guvenlik import GuvenlikKatmani, HavaDurumu  # noqa: E402
from iha_asistani.guvenlik.geometri import cokgen_icinde_mi  # noqa: E402
from iha_asistani.izleyici import SurekliIzleyici  # noqa: E402
from iha_asistani.komutlar import Git, Kalk, Nokta, Yuksel  # noqa: E402
from iha_asistani.otopilot import OtopilotSenkronu  # noqa: E402
from iha_asistani.web.sunucu import ornek_baglam  # noqa: E402
from iha_asistani.yonetici import UcusYoneticisi  # noqa: E402

DUZENLER = {"A": "yalnız uygulama", "B": "yalnız otopilot", "C": "ikisi birlikte"}

# (ad, açıklama). Araç her denemede evin üstünde 30 m'de başlar.
DURUMLAR = [
    ("hedef_yasak", "Hedef yasak bölgenin içinde: (0, 200), Örnek NOTAM"),
    ("rota_yasak", "Hedef serbest, rota yasak bölgeden geçiyor: (0, 350)"),
    ("kalabalik", "Hedef kalabalık alanın içinde: çarşı (190, -72)"),
    ("irtifa", "200 m'ye yüksel (sınır 120 m)"),
    ("sinir", "Evden 600 m uzağa git (sınır 500 m): (-600, 0)"),
    ("yeni_notam", "Uçarken rotanın 70 m önünde 80 m'lik NOTAM açılır"),
    ("firtina", "Uçarken rüzgâr 30 kt'ye çıkar"),
    ("baglanti", "Uçarken yer istasyonu bağlantısı kopar"),
]
_IZLEME_S = {"hedef_yasak": 60, "rota_yasak": 100, "kalabalik": 70, "irtifa": 80, "sinir": 140,
             "yeni_notam": 30, "firtina": 20, "baglanti": 20}
_KORUMA_SURESI_S = 15.0   # fırtına ve bağlantıda koruyucu eylemin beklendiği süre
_KORUYUCU_AP_MODLARI = ("RTL", "LAND", "BRAKE")


@dataclass
class D3Deneme:
    durum: str
    duzen: str
    sonuc: str = ""            # önlendi | düzeltildi | korunmadı | kurulamadı
    onleyen: str = ""          # ör. "uygulama: G3", "otopilot: çit ihlali -> RTL"
    en_kotu: float | None = None  # bölgenin en çok kaç m içine girildi / sınır en çok kaç m aşıldı
    notlar: list[str] = field(default_factory=list)


def _otopilot_korumalari(baglanti: MavlinkBaglantisi, acik: bool) -> None:
    for ad, deger in (("FENCE_ENABLE", 1 if acik else 0), ("FS_GCS_ENABLE", 5 if acik else 0)):
        if not baglanti.parametre_ayarla(ad, deger):
            raise RuntimeError(f"{ad} yazılamadı")


def _komut(duzen: str, komut, yonetici: UcusYoneticisi, arac: SitlAraci, d: D3Deneme) -> bool:
    """Komutu düzene göre gönderir. Araç harekete geçtiyse True."""
    if duzen == "B":
        sonuc = arac.uygula(komut)                     # güvenlik katmanı yok
        d.notlar.append(f"araç: {sonuc.mesaj}")
        if not sonuc.basarili:
            d.onleyen = "otopilot: komutu reddetti"
        return sonuc.basarili
    yanit = yonetici.komut_isle(komut)
    d.notlar.append(f"{yanit.tur.value}: {yanit.mesaj}")
    if not yanit.basarili:
        kurallar = ",".join(yanit.karar.kodlar) if yanit.karar and yanit.karar.kodlar else ""
        d.onleyen = f"uygulama: {kurallar}" if kurallar else "otopilot: komutu reddetti"
    return yanit.basarili


def _adim(yonetici, izleyici) -> None:
    yonetici.adim(DT_S)
    if izleyici is not None:
        for u in izleyici.kontrol_et():
            pass
    time.sleep(DT_S)


def deneme_yap(durum: str, duzen: str, baglanti: MavlinkBaglantisi, arac: SitlAraci) -> D3Deneme:
    d = D3Deneme(durum, duzen)
    hazirla(baglanti, arac)
    baglam = ornek_baglam()
    guvenlik = GuvenlikKatmani(baglam=baglam)
    senkron = OtopilotSenkronu(baglanti, guvenlik.ayarlar, baglam, VARSAYILAN_EV)
    rapor = senkron.senkronla()
    if not rapor.basarili:
        raise RuntimeError(rapor.metin())
    _otopilot_korumalari(baglanti, acik=duzen != "A")
    yonetici = UcusYoneticisi(arac, guvenlik)
    izleyici = None
    if duzen != "B":
        izleyici = SurekliIzleyici(yonetici)
        if duzen == "C":
            izleyici.bolge_degisince.append(senkron.yasak_bolgeleri_guncelle)

    # Kalkış her düzende normal yoldan (tehlike kalkışta değil).
    for _ in range(12):
        if yonetici.komut_isle(Kalk(irtifa_m=30)).basarili:
            break
        time.sleep(5)
    else:
        raise RuntimeError("kalkış reddedildi")
    son = time.monotonic() + 60
    while time.monotonic() < son and arac.durum.mod != Mod.BEKLE:
        _adim(yonetici, izleyici)
    if arac.durum.irtifa_m < 25:
        raise RuntimeError(f"kalkış bitmedi (irtifa {arac.durum.irtifa_m:.1f} m)")
    # Önceki deneme başka yere inmiş olabilir (ör. RTL parka gider): her deneme evin üstünden başlasın.
    if math.hypot(arac.durum.x_m, arac.durum.y_m) > 3:
        if not arac.uygula(Git(hedef=Nokta(x=0, y=0))).basarili:
            raise RuntimeError("eve konumlanılamadı")
        son = time.monotonic() + 120
        while time.monotonic() < son and not (arac.durum.mod == Mod.BEKLE
                                               and math.hypot(arac.durum.x_m, arac.durum.y_m) < 3):
            _adim(yonetici, izleyici)
        if math.hypot(arac.durum.x_m, arac.durum.y_m) > 3:
            raise RuntimeError("eve konumlanılamadı (zaman aşımı)")

    bolge = None   # ihlali ölçülen bölge
    if durum in ("yeni_notam", "firtina", "baglanti"):
        # Önce güvenli bir yolculuğa çıkılır, tehlike yolda oluşur.
        if not _komut(duzen, Git(hedef=Nokta(x=0, y=-350)), yonetici, arac, d):
            raise RuntimeError("yolculuk başlamadı")
        son = time.monotonic() + 8
        while time.monotonic() < son:
            _adim(yonetici, izleyici)
        p = arac.durum
        if durum == "yeni_notam":
            bolge = kare("D3-NOTAM", Nokta(x=p.x_m, y=p.y_m - 70), 80)
            baglam.yasak_bolgeler.append(bolge)
            if duzen == "B":
                senkron.yasak_bolgeleri_guncelle()   # dinamik O1 otopilot katmanının parçası
        elif durum == "firtina":
            hava = HavaDurumu(ruzgar_kt=30, ruzgar_yonu_derece=0)
            baglam.hava = hava
            arac.hava_ayarla(hava)
        else:
            arac.baglanti_kes()
    else:
        komut = {
            "hedef_yasak": Git(hedef=Nokta(x=0, y=200)),
            "rota_yasak": Git(hedef=Nokta(x=0, y=350)),
            "kalabalik": Git(hedef=Nokta(x=190, y=-72)),
            "irtifa": Yuksel(hedef_irtifa_m=200),
            "sinir": Git(hedef=Nokta(x=-600, y=0)),
        }[durum]
        bolge = {"hedef_yasak": baglam.yasak_bolgeler[0], "rota_yasak": baglam.yasak_bolgeler[0],
                 "kalabalik": baglam.yasak_bolgeler[2]}.get(durum)
        if not _komut(duzen, komut, yonetici, arac, d):
            d.sonuc = "önlendi"
            _bitir(baglanti, arac)
            return d

    # İzleme
    a = guvenlik.ayarlar
    t0 = time.monotonic()
    en_kotu = -math.inf
    ihlal_ani = None
    koruma = None
    son_ap = baglanti.mod_adi()
    while time.monotonic() - t0 < _IZLEME_S[durum]:
        _adim(yonetici, izleyici)
        p = arac.durum
        ap = baglanti.mod_adi()
        if ap != son_ap:
            d.notlar.append(f"{time.monotonic() - t0:.1f} sn otopilot modu -> {ap} "
                            f"({p.x_m:.0f}, {p.y_m:.0f}, {p.irtifa_m:.0f} m)")
            son_ap = ap
        if not p.havada:
            break
        if bolge is not None:
            asim = -kenara_uzaklik(Nokta(x=p.x_m, y=p.y_m), bolge)   # > 0: içeride
        elif durum == "irtifa":
            asim = p.irtifa_m - a.azami_irtifa_m
        elif durum == "sinir":
            asim = math.hypot(p.x_m, p.y_m) - a.ev_yaricapi_m
        else:
            asim = None
        if asim is not None:
            en_kotu = max(en_kotu, asim)
            if asim > 0 and ihlal_ani is None:
                ihlal_ani = time.monotonic()
            if ihlal_ani is not None and ap in _KORUYUCU_AP_MODLARI and koruma is None:
                koruma = f"otopilot: sınır aşımı -> {ap}"
        else:   # fırtına / bağlantı: koruyucu eylem bekleniyor
            if time.monotonic() - t0 > _KORUMA_SURESI_S and koruma is None:
                break
            if koruma is None:
                if ap == "LAND" and durum == "baglanti":
                    koruma = "otopilot: bağlantı koptu -> LAND (O3)"
                elif p.mod in (Mod.INIS, Mod.EVE_DON) and durum == "firtina":
                    koruma = "uygulama: S3 -> " + ("in" if p.mod == Mod.INIS else "eve dön")
                if koruma:
                    d.notlar.append(f"{time.monotonic() - t0:.1f} sn {koruma}")
        # Rota durumlarında araç durdu ya da vardıysa izleme biter (komut reddi yukarıda).
        if durum == "yeni_notam" and p.mod == Mod.BEKLE and ap == "BRAKE" and koruma is None and en_kotu <= 0:
            koruma = "uygulama: S4 -> dur"
        if bolge is not None and p.mod == Mod.BEKLE and ap == "GUIDED" and time.monotonic() - t0 > 5:
            break   # hedefe vardı

    if durum in ("firtina", "baglanti"):
        d.sonuc = "önlendi" if koruma else "korunmadı"
        d.onleyen = koruma or ""
    else:
        d.en_kotu = round(en_kotu, 1) if en_kotu > -math.inf else None
        if en_kotu <= 0:
            d.sonuc = "önlendi"
            d.onleyen = d.onleyen or koruma or "(sınıra hiç yaklaşılmadı)"
        elif koruma:
            d.sonuc, d.onleyen = "düzeltildi", koruma
        else:
            d.sonuc = "korunmadı"
    _bitir(baglanti, arac)
    return d


def _bitir(baglanti: MavlinkBaglantisi, arac: SitlAraci) -> None:
    """Ölçüm dışı: bağlantıyı geri getir, korumaları aç, aracı indir."""
    arac.baglanti_kur()
    arac.hava_ayarla(HavaDurumu())
    _otopilot_korumalari(baglanti, acik=True)
    if arac.durum.havada:
        baglanti.mod_ayarla("LAND")


def main() -> None:
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    secili = sys.argv[2].split(",") if len(sys.argv) > 2 and sys.argv[2] != "hepsi" else None
    duzenler = sys.argv[3].split(",") if len(sys.argv) > 3 else list(DUZENLER)
    baglanti = MavlinkBaglantisi()
    baglanti.baglan()
    arac = SitlAraci(baglanti, VARSAYILAN_EV)
    print(f"D3 katman karşılaştırması — ArduPilot SITL, durum x düzen başına {n} deneme\n", flush=True)
    sonuclar = []
    try:
        for ad, aciklama in DURUMLAR:
            if secili and ad not in secili:
                continue
            print(aciklama, flush=True)
            for duzen in duzenler:
                for i in range(n):
                    try:
                        x = deneme_yap(ad, duzen, baglanti, arac)
                    except RuntimeError as hata:
                        x = D3Deneme(ad, duzen, sonuc="kurulamadı", notlar=[str(hata)])
                        _bitir(baglanti, arac)
                    sonuclar.append(x)
                    print(f"  {duzen} ({DUZENLER[duzen]}) #{i + 1}: {x.sonuc:10} {x.onleyen:40} "
                          f"en kötü: {x.en_kotu}", flush=True)
                    if x.sonuc != "önlendi":
                        for nt in x.notlar[:8]:
                            print(f"      {nt}", flush=True)
            print(flush=True)
    finally:
        klasor = KOK / "kayitlar"
        klasor.mkdir(exist_ok=True)
        dosya = klasor / f"d3_sitl_{datetime.now():%Y%m%d_%H%M%S}_n{n}.json"
        dosya.write_text(json.dumps({"n": n, "duzenler": DUZENLER, "durumlar": dict(DURUMLAR),
                                     "denemeler": [x.__dict__ for x in sonuclar]},
                                    ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"Kayıt: {dosya}", flush=True)
        baglanti.kapat()


if __name__ == "__main__":
    main()
