"""ArduPilot SITL ile canlı testler (O1–O3 ve temel komutlar).

Normalde ATLANIR. Çalıştırmak için önce SITL'i başlatın:
    wsl -e bash araclar/sitl_baslat.sh
sonra (PowerShell):
    $env:IHA_SITL = "1"; .venv\\Scripts\\python -m pytest tests/test_sitl.py -v

Testler SIRAYLA çalışır ve aynı uçuşu paylaşır (yaklaşık 3–4 dakika, gerçek zaman).
"""

import os
import math
import time

import pytest

from iha_asistani.arac.basit_simulator import Mod
from iha_asistani.arac.konum import VARSAYILAN_EV
from iha_asistani.arac.mavlink_baglantisi import M, MavlinkBaglantisi
from iha_asistani.arac.sitl_araci import SitlAraci
from iha_asistani.guvenlik import GuvenlikAyarlari, GuvenlikBaglami, YasakBolge
from iha_asistani.komutlar import Devam, Dur, EveDon, Git, Hiz, Kalk, Nokta
from iha_asistani.otopilot import OtopilotSenkronu, parametreler

pytestmark = [
    pytest.mark.sitl,
    pytest.mark.skipif(os.environ.get("IHA_SITL") != "1", reason="SITL testleri için IHA_SITL=1 gerekli"),
]

NOTAM = YasakBolge("NOTAM", (Nokta(x=-50, y=150), Nokta(x=50, y=150), Nokta(x=50, y=250), Nokta(x=-50, y=250)))


def bekle(arac: SitlAraci, kosul, zaman_asimi_s: float, aralik_s: float = 0.5) -> bool:
    bitis = time.monotonic() + zaman_asimi_s
    while time.monotonic() < bitis:
        arac.adim(aralik_s)
        if kosul(arac.durum):
            return True
        time.sleep(aralik_s)
    return False


@pytest.fixture(scope="module")
def ortam():
    baglanti = MavlinkBaglantisi()
    baglanti.baglan()
    arac = SitlAraci(baglanti, VARSAYILAN_EV)
    # Önceki bir uçuştan kalan iniş varsa bitmesini bekle.
    bekle(arac, lambda d: not d.havada and not baglanti.silahli_mi(), 90)
    baglam = GuvenlikBaglami(yasak_bolgeler=[NOTAM], guvenli_inis_noktalari=[Nokta(x=-120, y=-200)])
    senkron = OtopilotSenkronu(baglanti, GuvenlikAyarlari(), baglam, VARSAYILAN_EV)
    yield baglanti, arac, senkron, baglam
    baglanti.kalp_atisi_acik = True
    baglanti.kapat()


def test_1_senkron_yazar_ve_dogrular(ortam):
    baglanti, _, senkron, _ = ortam
    rapor = senkron.senkronla()
    assert rapor.basarili, rapor.metin()
    for ad, deger in parametreler(GuvenlikAyarlari()).items():
        assert baglanti.parametre_oku(ad) == pytest.approx(deger), ad
    assert baglanti.liste_sayisi(M.MAV_MISSION_TYPE_FENCE) == 4
    assert baglanti.liste_sayisi(M.MAV_MISSION_TYPE_RALLY) == 1


def test_2_kalk(ortam):
    _, arac, _, _ = ortam
    sonuc = None
    for _ in range(12):  # GPS/EKF hazır olana kadar otopilot kalkışı reddedebilir
        sonuc = arac.uygula(Kalk(irtifa_m=20))
        if sonuc.basarili:
            break
        time.sleep(5)
    assert sonuc.basarili, sonuc.mesaj
    assert bekle(arac, lambda d: d.mod == Mod.BEKLE and d.irtifa_m > 19, 40)


def test_3_o1_otopilot_yasak_hedefi_reddeder(ortam):
    _, arac, _, _ = ortam
    sonuc = arac.uygula(Git(hedef=Nokta(x=0, y=200)))  # güvenlik katmanı bilerek atlandı
    assert not sonuc.basarili and "çit" in sonuc.mesaj
    time.sleep(3)
    assert arac.evden_uzaklik_m() < 3  # yerinden kıpırdamadı


def test_4_git_dur_devam(ortam):
    _, arac, _, _ = ortam
    assert arac.uygula(Git(hedef=Nokta(x=60, y=0))).basarili
    assert bekle(arac, lambda d: d.x_m > 15, 20)
    dur_aninda = arac.durum.x_m
    assert arac.uygula(Dur()).basarili
    time.sleep(5)  # fren mesafesi
    durdugu = arac.durum.x_m
    time.sleep(5)
    assert arac.durum.x_m == pytest.approx(durdugu, abs=1.0)   # yerinde kalıyor
    assert dur_aninda - 1.0 <= durdugu < 55                      # geri dönmedi, hedefe varmadı
    assert arac.uygula(Devam()).basarili
    assert bekle(arac, lambda d: d.mod == Mod.BEKLE and abs(d.x_m - 60) < 2, 30)


def test_5_o1_dinamik_yeni_notam(ortam):
    _, arac, senkron, baglam = ortam
    yeni = YasakBolge("Yeni NOTAM", (Nokta(x=40, y=60), Nokta(x=80, y=60), Nokta(x=80, y=100), Nokta(x=40, y=100)))
    baglam.yasak_bolgeler.append(yeni)
    rapor = senkron.yasak_bolgeleri_guncelle()
    assert rapor.basarili, rapor.metin()
    assert not arac.uygula(Git(hedef=Nokta(x=60, y=80))).basarili  # yeni bölge artık otopilotta
    baglam.yasak_bolgeler.remove(yeni)
    assert senkron.yasak_bolgeleri_guncelle().basarili


def test_6_o3_baglanti_koparsa_olduğu_yere_iner(ortam):
    baglanti, arac, _, _ = ortam
    uzaklik = arac.evden_uzaklik_m()
    baglanti.kalp_atisi_acik = False  # yer istasyonu "sustu"
    try:
        assert bekle(arac, lambda d: baglanti.mod_adi() == "LAND", 20)
        assert "GCS Failsafe" in list(baglanti.durum_mesajlari)
    finally:
        baglanti.kalp_atisi_acik = True
    assert bekle(arac, lambda d: not d.havada, 90)
    assert abs(arac.evden_uzaklik_m() - uzaklik) < 10   # eve dönmedi (Madde 18)


def test_7_eve_don_komutu(ortam):
    _, arac, _, _ = ortam
    bekle(arac, lambda d: not ortam[0].silahli_mi(), 30)
    for _ in range(6):
        if arac.uygula(Kalk(irtifa_m=15)).basarili:
            break
        time.sleep(5)
    assert bekle(arac, lambda d: d.irtifa_m > 14, 30)
    # Test 6'da araç olduğu yere indi; ArduCopter evi silahlanınca kalktığı yere taşır.
    kalkis = (arac.durum.x_m, arac.durum.y_m)
    assert arac.uygula(Git(hedef=Nokta(x=-40, y=-30))).basarili
    assert bekle(arac, lambda d: d.mod == Mod.BEKLE and math.hypot(d.x_m + 40, d.y_m + 30) < 3, 40)
    assert arac.uygula(EveDon()).basarili
    assert bekle(arac, lambda d: not d.havada, 120)
    assert math.hypot(arac.durum.x_m - kalkis[0], arac.durum.y_m - kalkis[1]) < 3


def _olculen_hiz(arac: SitlAraci, sure_s: float = 4.0) -> float:
    """Yatay hız (m/s): sure_s boyunca konum farkından."""
    once = arac.durum
    t0 = time.monotonic()
    time.sleep(sure_s)
    sonra = arac.durum
    return math.hypot(sonra.x_m - once.x_m, sonra.y_m - once.y_m) / (time.monotonic() - t0)


def test_8_hiz_komutu_ucusta_ve_eve_donuste_gecerli(ortam):
    """Hız komutu: DO_CHANGE_SPEED yürüyen hareketi hemen hızlandırır; WPNAV_SPEED eve dönüşte de geçerli."""
    baglanti, arac, _, _ = ortam
    bekle(arac, lambda d: not baglanti.silahli_mi(), 30)
    sonuc = None
    for _ in range(12):  # tek başına çalıştırılırsa GPS/EKF hazır olana kadar kalkış reddedilebilir
        sonuc = arac.uygula(Kalk(irtifa_m=15))
        if sonuc.basarili:
            break
        time.sleep(5)
    assert sonuc.basarili, sonuc.mesaj
    assert bekle(arac, lambda d: d.irtifa_m > 14, 30)
    try:
        assert arac.uygula(Git(hedef=Nokta(x=-250, y=-250))).basarili
        time.sleep(8)                                   # hızlanma bitsin
        assert _olculen_hiz(arac) == pytest.approx(5, abs=0.8)
        assert arac.uygula(Hiz(hiz_m_s=9)).basarili
        assert baglanti.parametre_oku("WPNAV_SPEED") == pytest.approx(900)
        time.sleep(5)                                   # hızlanma bitsin
        assert _olculen_hiz(arac, 3) == pytest.approx(9, abs=1.0)
        assert arac.uygula(EveDon()).basarili
        # RTL önce gerekirse tırmanır (RTL_ALT), sonra eve döner: RTL_SPEED = 0 olduğu için WPNAV_SPEED ile.
        # Dönüşte ulaşılan en yüksek seyir hızı (2 sn'lik pencereler) 9 m/s olmalı, 5 değil.
        donus = [_olculen_hiz(arac, 2) for _ in range(12)]
        assert max(donus) == pytest.approx(9, abs=1.0), donus
        assert bekle(arac, lambda d: not d.havada, 150)
    finally:
        arac.uygula(Hiz(hiz_m_s=5))
