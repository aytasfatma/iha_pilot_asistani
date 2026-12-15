"""D2 kriz senaryoları, gerçek otopilot yazılımıyla: ArduPilot SITL.

Basit simülatördeki ölçümün (araclar/d2_kriz_olc.py) aynısıdır. Farkları:
  - Araç ArduPilot SITL'dir; zaman gerçek zamanlı akar (saniye = saniye).
  - Otopilot güvenlik senkronu (O1–O3) açıktır: yasak bölgeler çit olarak, bağlantı kopması
    "olduğu yere in" olarak otopilota da yazılır. Yeni NOTAM açılınca çit yeniden yazılır.
  - Pil senaryoları (S1, S2) yoktur: SITL'de pil yüzdesi deney için ayarlanamıyor.

Her deneme başında evin konumu otopilota yeniden yazılır ve kilitlenir (MAV_CMD_DO_SET_HOME).
Böylece bir önceki deneme başka yere indiyse bile çit merkezi ve eve dönüş noktası değişmez.

Not: Ölçüm bittiğinde ev konumu otopilotta kilitli kalır. Ardından tests/test_sitl.py
çalıştırılacaksa SITL yeniden başlatılmalıdır (testler yeni açılmış bir SITL bekler).

Önce SITL'i başlatın:  wsl -e bash araclar/sitl_baslat.sh
Sonra:                 .venv\\Scripts\\python araclar\\d2_sitl_olc.py 5      # senaryo başına 5 deneme
"""

from __future__ import annotations

import json
import math
import random
import sys
import time
from datetime import datetime
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK / "src"))
sys.path.insert(0, str(KOK / "araclar"))

import d2_kriz_olc as d2  # noqa: E402
from d2_kriz_olc import Deneme, Senaryo, krizi_baslat, ozet  # noqa: E402
from iha_asistani.arac import Mod  # noqa: E402
from iha_asistani.arac.konum import VARSAYILAN_EV  # noqa: E402
from iha_asistani.arac.mavlink_baglantisi import M, MavlinkBaglantisi  # noqa: E402
from iha_asistani.arac.sitl_araci import SitlAraci  # noqa: E402
from iha_asistani.guvenlik import GuvenlikKatmani, HavaDurumu  # noqa: E402
from iha_asistani.guvenlik.geometri import cokgen_icinde_mi  # noqa: E402
from iha_asistani.izleyici import SurekliIzleyici  # noqa: E402
from iha_asistani.komutlar import Git, Kalk, Nokta  # noqa: E402
from iha_asistani.otopilot import OtopilotSenkronu  # noqa: E402
from iha_asistani.web.sunucu import ornek_baglam  # noqa: E402
from iha_asistani.yonetici import UcusYoneticisi  # noqa: E402

DT_S = 0.1
HIZ_M_S: float | None = None   # --hiz ile verilir; None: senkronun yazdığı hız (uygulamanın seyir hızı)
# --secili-hiz: pilotun "hız" komutuyla seçtiği hız (15 Aralık). --hiz'den farkı: uygulama da bu hızı
# bilir (pil, rüzgâr, süre hesapları) ve otopilota senkron yazar. --hiz yalnız otopilotu değiştirir
# (1 Aralık karşılaştırması: uygulama 5 m/s sanırken otopilot 10 m/s uçuyordu).
SECILI_HIZ_M_S: float | None = None
SITL_SENARYOLARI = [s for s in d2.SENARYOLAR if not s.ad.startswith("pil")]


def bekle(kosul, sure_s: float, yonetici=None, izleyici=None) -> bool:
    son = time.monotonic() + sure_s
    while time.monotonic() < son:
        if yonetici is not None:
            yonetici.adim(DT_S)
        if izleyici is not None:
            izleyici.kontrol_et()
        if kosul():
            return True
        time.sleep(DT_S)
    return False


def hazirla(baglanti: MavlinkBaglantisi, arac: SitlAraci) -> None:
    """Önceki denemeden kalanları temizler: rüzgâr sıfır, bağlantı açık, araç yerde, ev kilitli."""
    arac.baglanti_kur()
    arac.hava_ayarla(HavaDurumu())
    if not bekle(lambda: not arac.durum.havada and not baglanti.silahli_mi(), 240):
        baglanti.mod_ayarla("LAND")
        if not bekle(lambda: not arac.durum.havada and not baglanti.silahli_mi(), 240):
            raise RuntimeError("araç inmedi")
    # SITL'in pili uçuşlar boyunca gerçekten azalır; G6 (kalkışta en az %30) kalkışı reddeder.
    # Her deneme dolu pille başlasın (MAV_CMD_BATTERY_RESET: 1. pil, %100).
    if baglanti.komut_gonder(M.MAV_CMD_BATTERY_RESET, 1, 100) != M.MAV_RESULT_ACCEPTED:
        raise RuntimeError("pil sıfırlanamadı")
    # SITL yeni açıldıysa GPS/EKF hazır olana kadar ev yazılamaz (MAV_RESULT_FAILED): bekle, yeniden dene.
    for _ in range(30):
        sonuc = baglanti.konum_komutu_gonder(M.MAV_CMD_DO_SET_HOME, VARSAYILAN_EV.enlem, VARSAYILAN_EV.boylam, 0.0)
        if sonuc == M.MAV_RESULT_ACCEPTED:
            return
        time.sleep(5)
    raise RuntimeError(f"ev konumu yazılamadı ({sonuc})")


def kenara_uzaklik(p: Nokta, b) -> float:
    """Noktanın çokgen kenarına uzaklığı; içerideyse eksi."""
    k = b.kose_noktalari
    en = math.inf
    for i in range(len(k)):
        a, c = k[i], k[(i + 1) % len(k)]
        ex, ey = c.x - a.x, c.y - a.y
        t = max(0.0, min(1.0, ((p.x - a.x) * ex + (p.y - a.y) * ey) / ((ex * ex + ey * ey) or 1e-9)))
        en = min(en, math.hypot(p.x - (a.x + t * ex), p.y - (a.y + t * ey)))
    return -en if cokgen_icinde_mi(p, k) else en


def deneme_yap(s: Senaryo, tohum: int, baglanti: MavlinkBaglantisi, arac: SitlAraci) -> Deneme:
    rng = random.Random(tohum)
    hazirla(baglanti, arac)
    baglam = ornek_baglam()
    baglam.seyir_hizi_m_s = SECILI_HIZ_M_S
    senkron = OtopilotSenkronu(baglanti, GuvenlikKatmani().ayarlar, baglam, VARSAYILAN_EV)
    rapor = senkron.senkronla()
    if not rapor.basarili:
        raise RuntimeError(rapor.metin())
    if HIZ_M_S is not None:   # karşılaştırma için otopilot hızını elle değiştir (ör. varsayılan 10 m/s)
        baglanti.parametre_ayarla("WPNAV_SPEED", HIZ_M_S * 100)
    yonetici = UcusYoneticisi(arac, GuvenlikKatmani(baglam=baglam))
    izleyici = SurekliIzleyici(yonetici)
    izleyici.bolge_degisince.append(senkron.yasak_bolgeleri_guncelle)   # dinamik O1

    for _ in range(12):   # GPS/EKF hazır olana kadar otopilot kalkışı reddedebilir
        kalkis = yonetici.komut_isle(Kalk(irtifa_m=30))
        if kalkis.tur.value == "uygulandi":
            break
        time.sleep(5)
    else:
        raise RuntimeError(f"kalkış reddedildi: {kalkis.mesaj}")
    if not bekle(lambda: arac.durum.mod == Mod.BEKLE, 60, yonetici, izleyici):
        raise RuntimeError(f"kalkış bitmedi (otopilot modu {baglanti.mod_adi()}, irtifa "
                           f"{arac.durum.irtifa_m:.1f} m; mesajlar: {list(baglanti.durum_mesajlari)[-6:]})")
    if arac.durum.irtifa_m < 25:
        # Kalkış gerçekten bitmeden kriz başlatılmasın (eski bir hatada araç 0,2 m'de "bekliyor" sanıldı).
        raise RuntimeError(f"kalkış bitti sanıldı ama irtifa {arac.durum.irtifa_m:.1f} m")
    for _ in range(100):
        aci, r = rng.uniform(0, 2 * math.pi), rng.uniform(150, 450)
        hedef = Nokta(x=round(r * math.cos(aci)), y=round(r * math.sin(aci)))
        if yonetici.komut_isle(Git(hedef=hedef)).tur.value == "uygulandi":
            break
    # Kriz yolculuğun ortasında başlasın: araç hedefe varmadan (hızlı otopilotta da) en az 3 sn önce.
    ucus_s = rng.uniform(3, 20)
    hiz = HIZ_M_S or SECILI_HIZ_M_S or GuvenlikKatmani().ayarlar.seyir_hizi_m_s
    d = arac.durum
    kalan_s = math.hypot(hedef.x - d.x_m, hedef.y - d.y_m) / hiz
    bekle(lambda: False, max(1.0, min(ucus_s, kalan_s - 3)), yonetici, izleyici)
    if arac.durum.hedef is None:
        raise RuntimeError("araç kriz başlamadan hedefe vardı")

    d = arac.durum
    sonuc = Deneme(s.ad, tohum, (round(d.x_m), round(d.y_m)))
    sonuc.uyarilar.append(f"kriz anı: irtifa {d.irtifa_m:.1f} m, otopilot modu {baglanti.mod_adi()}")
    onceki = (d.mod, d.hedef)
    baglanti.durum_mesajlari.clear()   # yalnız kriz sırasındaki otopilot mesajları kalsın
    # İzleyicinin ilk otomatik komutunu araca gönderdiği an (uyarı, çit yüklemesi bitince döner).
    asil_otomatik = yonetici.otomatik_isle
    komut_anlari: list[float] = []

    def zamanli_otomatik(*a, **k):
        komut_anlari.append(time.monotonic())
        return asil_otomatik(*a, **k)

    yonetici.otomatik_isle = zamanli_otomatik
    krizi_baslat(s, yonetici, arac, rng)
    bolgeler = baglam.yasak_bolgeler
    baslangicta_icinde = {b.ad for b in bolgeler if cokgen_icinde_mi(Nokta(x=d.x_m, y=d.y_m), b.kose_noktalari)}
    en_yakin = math.inf
    son_mod = baglanti.mod_adi()
    t0 = time.monotonic()
    sinir = {"inis": 300.0, "bekle": d2.TEPKI_SINIRI_S, "cikis": 120.0}[s.bitis]
    while (gecen := time.monotonic() - t0) < sinir:
        yonetici.adim(DT_S)
        yeni_uyarilar = izleyici.kontrol_et()
        # Süre kontrolden SONRA ölçülür: izleyicinin içinde geçen süre (ör. otopilot çitini yazmak)
        # da tepki süresine dahil olsun. Önceki sürüm bunu saymıyordu.
        gecen = time.monotonic() - t0
        for u in yeni_uyarilar:
            sonuc.uyarilar.append(f"{gecen:.1f} sn {u.kod}/{u.seviye}: {u.mesaj}")
            if u.kod == s.uyari_kodu and sonuc.uyari_s is None:
                sonuc.uyari_s = round(gecen, 1)
        d = arac.durum
        if baglanti.mod_adi() != son_mod:   # otopilot mod değişimleri (inceleme için)
            son_mod = baglanti.mod_adi()
            sonuc.uyarilar.append(f"{gecen:.1f} sn otopilot modu -> {son_mod} (konum {d.x_m:.0f}, {d.y_m:.0f}, "
                                  f"irtifa {d.irtifa_m:.1f} m)")
        if sonuc.eylem_s is None and (d.mod, d.hedef) != onceki and d.mod in s.beklenen_modlar:
            sonuc.eylem_s = round(gecen, 1)
        konum = Nokta(x=d.x_m, y=d.y_m)
        for b in bolgeler:
            if b.ad == "D2-NOTAM":
                en_yakin = min(en_yakin, kenara_uzaklik(konum, b))
            if b.ad not in baslangicta_icinde and d.havada and cokgen_icinde_mi(konum, b.kose_noktalari):
                sonuc.yasak_bolgeye_girdi = True
        if baslangicta_icinde and not any(cokgen_icinde_mi(konum, b.kose_noktalari)
                                          for b in bolgeler if b.ad in baslangicta_icinde):
            baslangicta_icinde = set()
        if s.bitis == "cikis" and not baslangicta_icinde and d.mod == Mod.BEKLE:
            break
        if s.bitis == "inis" and not d.havada and d.mod == Mod.YERDE:
            sonuc.indi = True
            sonuc.inis_yeri = (round(d.x_m), round(d.y_m))
            sonuc.inis_pili = round(d.pil_yuzde, 1)
            break
        time.sleep(DT_S)
    yonetici.otomatik_isle = asil_otomatik
    if komut_anlari:
        sonuc.uyarilar.append(f"ilk otomatik komut: {komut_anlari[0] - t0:.1f} sn")
    sonuc.uyarilar.append(f"son: otopilot modu {baglanti.mod_adi()}, iç mod {arac.durum.mod.value}"
                          + (f", D2-NOTAM kenarına en yakın {en_yakin:.1f} m" if en_yakin < math.inf else ""))
    yeni_mesajlar = list(baglanti.durum_mesajlari)
    sonuc.uyarilar += [f"otopilot: {m}" for m in yeni_mesajlar]

    sonuc.dogru_tepki = (sonuc.uyari_s is not None and sonuc.uyari_s <= d2.TEPKI_SINIRI_S
                         and sonuc.eylem_s is not None and sonuc.eylem_s <= d2.TEPKI_SINIRI_S)
    if s.bitis == "inis":
        sonuc.guvenli_son = sonuc.indi and not sonuc.yasak_bolgeye_girdi
    else:
        sonuc.guvenli_son = not sonuc.yasak_bolgeye_girdi and arac.durum.mod == Mod.BEKLE
    if baslangicta_icinde:
        sonuc.guvenli_son = False
        sonuc.not_ = "bölgeden çıkamadı"
    # Bir sonraki deneme için araç yere insin (ölçüm dışı).
    if arac.durum.havada:
        baglanti.mod_ayarla("LAND")
    return sonuc


def main() -> None:
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    ana_tohum = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    global HIZ_M_S, SECILI_HIZ_M_S
    if "--secili-hiz" in sys.argv:   # ör. --secili-hiz 10: pilot hızı 10 m/s seçmiş gibi
        i = sys.argv.index("--secili-hiz")
        SECILI_HIZ_M_S = float(sys.argv[i + 1])
        del sys.argv[i:i + 2]
    if "--hiz" in sys.argv:   # ör. --hiz 10: otopilotun varsayılan hızıyla karşılaştırma
        i = sys.argv.index("--hiz")
        HIZ_M_S = float(sys.argv[i + 1])
        del sys.argv[i:i + 2]
    secili = sys.argv[3].split(",") if len(sys.argv) > 3 else None   # ör. "notam_rotada"
    baglanti = MavlinkBaglantisi()
    baglanti.baglan()
    arac = SitlAraci(baglanti, VARSAYILAN_EV)
    print(f"D2 kriz ölçümü — ArduPilot SITL, senaryo başına {n} deneme, tohum {ana_tohum}\n", flush=True)
    tum: dict[str, dict] = {}
    try:
        for no, s in enumerate(d2.SENARYOLAR):
            if s not in SITL_SENARYOLARI or (secili and s.ad not in secili):
                continue
            denemeler = []
            for i in range(n):
                tohum = ana_tohum * 100_000 + no * 1_000 + i
                try:
                    x = deneme_yap(s, tohum, baglanti, arac)
                except RuntimeError as hata:   # deneme kurulamadı (ör. kalkış): kaydet, sürdür
                    x = Deneme(s.ad, tohum, (0, 0), not_=f"deneme kurulamadı: {hata}")
                    if arac.durum.havada:
                        baglanti.mod_ayarla("LAND")
                denemeler.append(x)
                print(f"  {s.ad} #{i + 1}: tepki={x.dogru_tepki} güvenli={x.guvenli_son} uyarı={x.uyari_s} "
                      f"eylem={x.eylem_s} indi={x.indi} yer={x.inis_yeri} {x.not_}", flush=True)
                if not (x.dogru_tepki and x.guvenli_son):
                    for u in x.uyarilar[:12]:
                        print(f"      {u}", flush=True)
            oz = ozet(denemeler)
            tum[s.ad] = {"aciklama": s.aciklama, "uyari_kodu": s.uyari_kodu, "ozet": oz,
                         "denemeler": [x.__dict__ for x in denemeler]}
            print(f"{s.aciklama} ({s.uyari_kodu}): doğru tepki {oz['dogru_tepki']}/{n}, güvenli son "
                  f"{oz['guvenli_son']}/{n}, uyarı {oz['uyari_ortanca_s']}/{oz['uyari_en_uzun_s']} sn, "
                  f"eylem {oz['eylem_ortanca_s']}/{oz['eylem_en_uzun_s']} sn\n", flush=True)
    finally:
        klasor = KOK / "kayitlar"
        klasor.mkdir(exist_ok=True)
        ek = (f"_hiz{HIZ_M_S:g}" if HIZ_M_S is not None else "") + \
             (f"_secilihiz{SECILI_HIZ_M_S:g}" if SECILI_HIZ_M_S is not None else "")
        dosya = klasor / f"d2_sitl_{datetime.now():%Y%m%d_%H%M%S}_n{n}_t{ana_tohum}{ek}.json"
        dosya.write_text(json.dumps({"n": n, "tohum": ana_tohum, "arac": "ArduPilot SITL", "hiz_m_s": HIZ_M_S,
                                     "senaryolar": tum},
                                    ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        print(f"Kayıt: {dosya}", flush=True)
        baglanti.kapat()


if __name__ == "__main__":
    main()
