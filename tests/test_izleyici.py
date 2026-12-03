"""Sürekli izleyici (S1–S5), hava ve pil modeli testleri (basit simülatörle)."""

import math

import pytest

from iha_asistani.arac import BasitSimulator, Mod
from iha_asistani.guvenlik import GuvenlikBaglami, GuvenlikKatmani, HavaDurumu, YasakBolge
from iha_asistani.hava import KT_M_S, karsi_ruzgar_carpani, yere_gore_hiz
from iha_asistani.izleyici import SurekliIzleyici, en_yakin_cikis_noktasi
from iha_asistani.komutlar import Dur, Git, Kalk, Nokta
from iha_asistani.yonetici import UcusYoneticisi


def kare(ad, x1, y1, x2, y2):
    return YasakBolge(ad, (Nokta(x=x1, y=y1), Nokta(x=x2, y=y1), Nokta(x=x2, y=y2), Nokta(x=x1, y=y2)))


def kur(konum=(0, 0), **baglam):
    """Verilen noktada 30 m'de bekleyen araç + izleyici."""
    sim = BasitSimulator()
    yon = UcusYoneticisi(sim, GuvenlikKatmani(baglam=GuvenlikBaglami(**baglam)))
    izl = SurekliIzleyici(yon)
    yon.komut_isle(Kalk(irtifa_m=30))
    yon.calistir(16)
    if konum != (0, 0):
        assert yon.komut_isle(Git(hedef=Nokta(x=konum[0], y=konum[1]))).basarili
        yon.calistir(math.hypot(*konum) / 5 + 1)
    sim.pil_ayarla(100)
    return sim, yon, izl


def calistir(yon, izl, sure_s):
    """Yönetici ve izleyiciyi birlikte ilerletir; çıkan uyarıları döner."""
    uyarilar = []
    for _ in range(int(sure_s * 10)):
        yon.adim(0.1)
        uyarilar += izl.kontrol_et()
    return uyarilar


def kodlar(uyarilar):
    return [u.kod for u in uyarilar]


# ------------------------------------------------------------------ hava.py

def test_ruzgar_vektoru_kuzeyden_esen_guneye_akar():
    rx, ry = HavaDurumu(ruzgar_kt=10, ruzgar_yonu_derece=0).ruzgar_vektoru()
    assert rx == pytest.approx(0, abs=1e-9) and ry == pytest.approx(-10 * KT_M_S)


def test_yere_gore_hiz():
    assert yere_gore_hiz(5, 15, karsi_m_s=0) == 5
    assert yere_gore_hiz(5, 15, karsi_m_s=8) == 5           # hava hızını artırıp korur
    assert yere_gore_hiz(5, 15, karsi_m_s=12) == pytest.approx(3)
    assert yere_gore_hiz(5, 15, karsi_m_s=16) == 0
    assert yere_gore_hiz(5, 15, karsi_m_s=-10) == 5          # arka rüzgâr: seyir hızı


def test_karsi_ruzgar_carpani():
    assert karsi_ruzgar_carpani(5, 15, 0) == 1
    assert karsi_ruzgar_carpani(5, 15, 15) == 1              # 7.7 m/s: hâlâ telafi edilir
    assert karsi_ruzgar_carpani(5, 15, 25) == pytest.approx(5 / (15 - 25 * KT_M_S))
    assert math.isinf(karsi_ruzgar_carpani(5, 15, 30))       # 15.4 m/s > azami hava hızı


def test_simulatorde_karsi_ruzgar_yavaslatir_arka_ruzgar_yavaslatmaz():
    sonuclar = {}
    for yon_derece in (0, 180):  # 0: kuzeyden (karşıdan), 180: güneyden (arkadan)
        sim, yon, _ = kur()
        sim.hava_ayarla(HavaDurumu(ruzgar_kt=25, ruzgar_yonu_derece=yon_derece))
        yon.komut_isle(Git(hedef=Nokta(x=0, y=100)))
        yon.calistir(10)
        sonuclar[yon_derece] = sim.durum.y_m
    assert sonuclar[180] == pytest.approx(50)                          # 5 m/s
    assert sonuclar[0] == pytest.approx(10 * (15 - 25 * KT_M_S), rel=0.01)  # ~2.1 m/s


def test_g5_ruzgari_hesaba_katar():
    katman = GuvenlikKatmani(baglam=GuvenlikBaglami(hava=HavaDurumu(ruzgar_kt=25)))
    sim, _, _ = kur()
    sim.pil_ayarla(22)  # rüzgârsız %22 yeterdi
    karar = katman.denetle(Git(hedef=Nokta(x=0, y=100)), sim.durum)
    assert karar.kodlar == ("G5",) and "rüzgâr hesaba katıldı" in karar.mesaj


def test_g5_cok_guclu_ruzgarda_ilerlenemez():
    katman = GuvenlikKatmani(baglam=GuvenlikBaglami(hava=HavaDurumu(ruzgar_kt=31)))
    sim, _, _ = kur()
    karar = katman.denetle(Git(hedef=Nokta(x=0, y=50)), sim.durum)
    assert "G5" in karar.kodlar and "ilerleyemeyebilir" in karar.mesaj


# ----------------------------------------------------------------------- S1

def test_s1_pil_esige_inince_eve_doner():
    sim, yon, izl = kur(konum=(0, 300))  # eve dönüş %3 + yedek %20 = %23
    sim.pil_ayarla(24)
    assert izl.kontrol_et(zorla=True) == []
    sim.pil_ayarla(22.5)
    (u,) = izl.kontrol_et(zorla=True)
    assert u.kod == "S1" and u.eylem == "eve_don" and "%23" in u.mesaj
    assert sim.durum.mod == Mod.EVE_DON
    assert yon.olaylar[-1]["kaynak"] == "izleyici"


def test_s1_pilot_durdurursa_zorlamaz_hatirlatir():
    sim, yon, izl = kur(konum=(0, 300))
    sim.pil_ayarla(22.5)
    izl.kontrol_et(zorla=True)
    yon.komut_isle(Dur())  # pilot eve dönüşü durdurdu
    uyarilar = calistir(yon, izl, 10)
    assert sim.durum.mod == Mod.BEKLE and uyarilar == []
    uyarilar = calistir(yon, izl, 25)
    assert kodlar(uyarilar) == ["S1"] and uyarilar[0].eylem is None
    assert sim.durum.mod == Mod.BEKLE


def test_s1_ruzgarda_daha_erken_tetiklenir():
    sim, _, izl = kur(konum=(0, 300), hava=HavaDurumu(ruzgar_kt=24))
    sim.pil_ayarla(24)  # rüzgârsız tetiklenmezdi
    assert kodlar(izl.kontrol_et(zorla=True)) == ["S1"]


# ----------------------------------------------------------------------- S2

def test_s2_en_yakin_guvenli_noktaya_gidip_iner():
    sim, yon, izl = kur(konum=(0, 300), guvenli_inis_noktalari=[Nokta(x=0, y=270), Nokta(x=-200, y=0)])
    sim.pil_ayarla(7)  # eve dönüş %3 + kritik pay %5 = %8 > %7
    (u,) = izl.kontrol_et(zorla=True)
    assert u.kod == "S2" and u.eylem == "git" and "(0, 270)" in u.mesaj
    calistir(yon, izl, 50)
    d = sim.durum
    assert not d.havada and (d.x_m, d.y_m) == pytest.approx((0, 270), abs=0.1)


def test_s2_ulasilabilir_nokta_yoksa_oldugu_yere_iner():
    sim, yon, izl = kur(konum=(0, 300), guvenli_inis_noktalari=[Nokta(x=-300, y=-300)])
    sim.pil_ayarla(7)
    (u,) = izl.kontrol_et(zorla=True)
    assert u.kod == "S2" and u.eylem == "in"
    calistir(yon, izl, 35)
    assert not sim.durum.havada and sim.durum.y_m == pytest.approx(300)


def test_s2_yasak_bolgeden_gecen_noktayi_secmez():
    sim, yon, izl = kur(konum=(0, 300), guvenli_inis_noktalari=[Nokta(x=0, y=250)])
    yon.guvenlik.baglam.yasak_bolgeler.append(kare("NOTAM", -50, 260, 50, 280))
    izl.kontrol_et(zorla=True)  # S4: yeni bölge (araç ve rotası etkilenmiyor)
    sim.pil_ayarla(7)
    (u,) = izl.kontrol_et(zorla=True)
    assert u.eylem == "in"


# ----------------------------------------------------------------------- S3

def test_s3_ruzgar_siniri_eve_dondurur():
    sim, yon, izl = kur(konum=(0, 100))
    yon.guvenlik.baglam.hava = HavaDurumu(ruzgar_kt=26)
    (u,) = izl.kontrol_et(zorla=True)
    assert u.kod == "S3" and u.eylem == "eve_don" and sim.durum.mod == Mod.EVE_DON
    assert izl.kontrol_et(zorla=True) == []  # aynı seviyede tekrar etmez


def test_s3_firtinada_oldugu_yere_iner():
    sim, yon, izl = kur(konum=(0, 100))
    yon.guvenlik.baglam.hava = HavaDurumu(ruzgar_kt=35)
    (u,) = izl.kontrol_et(zorla=True)
    assert u.seviye == "kritik" and u.eylem == "in" and sim.durum.mod == Mod.INIS


def test_s3_yagis_ve_gorus():
    for hava in (HavaDurumu(yagis_mm_saat=5), HavaDurumu(gorus_m=400)):
        sim, yon, izl = kur(konum=(0, 100))
        yon.guvenlik.baglam.hava = hava
        assert kodlar(izl.kontrol_et(zorla=True)) == ["S3"]


def test_s3_hava_duzelince_bildirir():
    sim, yon, izl = kur(konum=(0, 100))
    yon.guvenlik.baglam.hava = HavaDurumu(ruzgar_kt=26)
    izl.kontrol_et(zorla=True)
    yon.guvenlik.baglam.hava = HavaDurumu()
    (u,) = izl.kontrol_et(zorla=True)
    assert u.seviye == "bilgi" and "sınırların içinde" in u.mesaj


def test_s3_sinirda_yanlis_alarm_vermez():
    sim, yon, izl = kur(konum=(0, 100))
    yon.guvenlik.baglam.hava = HavaDurumu(ruzgar_kt=25, yagis_mm_saat=2, gorus_m=1000)
    assert izl.kontrol_et(zorla=True) == []


# ----------------------------------------------------------------------- S4

def test_s4_icinde_kalinca_en_kisa_yoldan_cikar():
    sim, yon, izl = kur(konum=(0, 100))
    yeni = kare("NOTAM-9", -100, 90, 100, 200)  # araç güney kenara 10 m uzakta
    yon.guvenlik.baglam.yasak_bolgeler.append(yeni)
    (u,) = izl.kontrol_et(zorla=True)
    assert u.kod == "S4" and u.seviye == "kritik" and u.eylem == "git"
    calistir(yon, izl, 10)
    assert sim.durum.y_m == pytest.approx(70, abs=0.5)  # kenar 90 - 20 m pay


def _icinde(sim, b):
    from iha_asistani.guvenlik.geometri import cokgen_icinde_mi
    return cokgen_icinde_mi(Nokta(x=sim.durum.x_m, y=sim.durum.y_m), b.kose_noktalari)


def test_s4_en_yakin_cikis_baska_bolgedeyse_baska_kenardan_cikar():
    # D2'de bulundu: en yakın kenarın ötesi başka bir yasak bölgeydi, araç içeride durup kalıyordu.
    sim, yon, izl = kur(konum=(0, 100))
    engel = kare("ENGEL", -150, 30, 150, 85)          # güney kenarın hemen ötesi
    yeni = kare("NOTAM-9", -100, 90, 100, 200)
    yon.guvenlik.baglam.yasak_bolgeler += [engel, yeni]
    uyarilar = izl.kontrol_et(zorla=True)
    assert uyarilar[-1].eylem == "git", uyarilar[-1].mesaj
    for _ in range(400):
        yon.adim(0.1)
        izl.kontrol_et()
        assert not _icinde(sim, engel)
    assert not _icinde(sim, yeni) and sim.durum.mod == Mod.BEKLE


def test_s4_cikis_yolu_baska_bolgeden_gecmez():
    # D2'de bulundu (tohum 105014): çıkış yolu akaryakıt bölgesinin içinden geçiyordu.
    sim, yon, izl = kur(konum=(0, 100))
    arada = kare("ARADA", -10, 75, 10, 85)            # en kısa çıkış yolunun tam üstünde
    yeni = kare("NOTAM-9", -100, 90, 100, 200)
    yon.guvenlik.baglam.yasak_bolgeler += [arada, yeni]
    izl.kontrol_et(zorla=True)
    for _ in range(400):
        yon.adim(0.1)
        izl.kontrol_et()
        assert not _icinde(sim, arada)
    assert not _icinde(sim, yeni) and sim.durum.mod == Mod.BEKLE


def test_s4_hicbir_cikis_guvenli_degilse_durur_ve_sorar():
    sim, yon, izl = kur(konum=(0, 100))
    yeni = kare("NOTAM-9", -100, 90, 100, 200)
    halka = [kare("G", -200, 30, 200, 85), kare("K", -200, 205, 200, 260),
             kare("B", -200, 30, -105, 260), kare("D", 105, 30, 200, 260)]
    yon.guvenlik.baglam.yasak_bolgeler += [*halka, yeni]
    u = izl.kontrol_et(zorla=True)[-1]
    assert u.kod == "S4" and u.eylem == "dur" and "güvenli çıkış bulunamadı" in u.mesaj


def test_s4_rota_ustundeyse_durdurup_sorar():
    sim, yon, izl = kur()
    yon.komut_isle(Git(hedef=Nokta(x=0, y=300)))
    yon.calistir(4)
    yon.guvenlik.baglam.yasak_bolgeler.append(kare("NOTAM-3", -40, 150, 40, 200))
    (u,) = izl.kontrol_et(zorla=True)
    assert u.eylem == "dur" and "rotanın üstünde" in u.mesaj and "dolaşan rota" in u.mesaj
    assert sim.durum.mod == Mod.BEKLE and yon.bekleyen_gorev is not None


def test_s4_eve_donus_rotasi_ustundeyse_durdurur():
    sim, yon, izl = kur(konum=(0, 300))
    yon.komut_isle(Git(hedef=Nokta(x=0, y=0)))  # eve gider gibi
    from iha_asistani.komutlar import EveDon
    yon.komut_isle(EveDon())
    yon.guvenlik.baglam.yasak_bolgeler.append(kare("NOTAM-4", -40, 100, 40, 150))
    (u,) = izl.kontrol_et(zorla=True)
    assert u.eylem == "dur"


def test_s4_uzaktaki_bolge_yalnizca_bilgi_ve_kanca_cagrilir():
    sim, yon, izl = kur()
    cagrildi = []
    izl.bolge_degisince.append(lambda: cagrildi.append(True))
    yeni = kare("NOTAM-5", 300, 300, 350, 350)
    yon.guvenlik.baglam.yasak_bolgeler.append(yeni)
    (u,) = izl.kontrol_et(zorla=True)
    assert u.seviye == "bilgi" and cagrildi == [True]
    yon.guvenlik.baglam.yasak_bolgeler.remove(yeni)
    (u,) = izl.kontrol_et(zorla=True)
    assert "kaldırıldı" in u.mesaj and cagrildi == [True, True]


def test_en_yakin_cikis_noktasi():
    b = kare("K", 0, 0, 100, 100)
    assert en_yakin_cikis_noktasi(Nokta(x=10, y=50), b, pay_m=5) == Nokta(x=-5, y=50)
    assert en_yakin_cikis_noktasi(Nokta(x=50, y=97), b, pay_m=5) == Nokta(x=50, y=105)


# ----------------------------------------------------------------------- S5

def test_s5_baglanti_kopunca_bildirir_arac_olduğu_yere_iner():
    sim, yon, izl = kur(konum=(0, 100))
    sim.baglanti_kes()
    (u,) = izl.kontrol_et(zorla=True)
    assert u.kod == "S5" and u.seviye == "kritik" and "olduğu yere inecek" in u.mesaj
    assert not yon.komut_isle(Dur()).basarili  # komut iletilemez
    calistir(yon, izl, 6)
    assert sim.durum.mod == Mod.INIS          # otopilotun kendi kararı (O3, Madde 18)
    sim.baglanti_kur()
    (u,) = izl.kontrol_et(zorla=True)
    assert u.seviye == "bilgi" and "iniş sürüyor" in u.mesaj
    calistir(yon, izl, 60)
    assert not sim.durum.havada and sim.evden_uzaklik_m() == pytest.approx(100, abs=0.5)


def test_inince_bayraklar_sifirlanir():
    sim, yon, izl = kur(konum=(0, 300))
    sim.pil_ayarla(22.5)
    izl.kontrol_et(zorla=True)
    calistir(yon, izl, 120)
    assert not sim.durum.havada
    sim.pil_ayarla(100)
    yon.komut_isle(Kalk(irtifa_m=20))
    calistir(yon, izl, 12)
    yon.komut_isle(Git(hedef=Nokta(x=0, y=300)))
    calistir(yon, izl, 62)
    sim.pil_ayarla(22.5)
    assert kodlar(izl.kontrol_et(zorla=True)) == ["S1"]  # yeni uçuşta yeniden çalışır


# ------------------------------------------------- S4 ile kesilen otomatik dönüşler

def test_s4_cit_kancasi_frenden_sonra_calisir():
    """Otopilot çitini yazmak (SITL'de saniyeler sürebilir) aracı durdurmayı geciktirmemeli."""
    sim, yon, izl = kur()
    yon.komut_isle(Git(hedef=Nokta(x=0, y=300)))
    yon.calistir(4)
    kancada_mod = []
    izl.bolge_degisince.append(lambda: kancada_mod.append(sim.durum.mod))
    yon.guvenlik.baglam.yasak_bolgeler.append(kare("NOTAM-6", -40, 150, 40, 200))
    (u,) = izl.kontrol_et(zorla=True)
    assert u.eylem == "dur" and kancada_mod == [Mod.BEKLE]


def test_s2_inis_noktasi_yolu_kapaninca_baska_noktaya_gider():
    sim, yon, izl = kur(konum=(0, 300), guvenli_inis_noktalari=[Nokta(x=0, y=200), Nokta(x=150, y=300)])
    sim.pil_ayarla(7)
    (u,) = izl.kontrol_et(zorla=True)
    assert u.kod == "S2" and "(0, 200)" in u.mesaj
    calistir(yon, izl, 1)
    yon.guvenlik.baglam.yasak_bolgeler.append(kare("NOTAM-7", -40, 220, 40, 260))
    (u,) = izl.kontrol_et(zorla=True)
    assert u.kod == "S4" and u.seviye == "kritik" and u.eylem == "git" and "(150, 300)" in u.mesaj
    calistir(yon, izl, 80)
    d = sim.durum
    assert not d.havada and (d.x_m, d.y_m) == pytest.approx((150, 300), abs=0.5)


def test_s2_inis_noktasi_yolu_kapaninca_baska_nokta_yoksa_iner():
    sim, yon, izl = kur(konum=(0, 300), guvenli_inis_noktalari=[Nokta(x=0, y=200)])
    sim.pil_ayarla(7)
    izl.kontrol_et(zorla=True)
    calistir(yon, izl, 1)
    yon.guvenlik.baglam.yasak_bolgeler.append(kare("NOTAM-8", -40, 220, 40, 260))
    (u,) = izl.kontrol_et(zorla=True)
    assert u.kod == "S4" and u.eylem == "in" and sim.durum.mod == Mod.INIS


def test_s3_eve_donus_yolu_kapaninca_oldugu_yere_iner():
    sim, yon, izl = kur(konum=(0, 300))
    yon.guvenlik.baglam.hava = HavaDurumu(ruzgar_kt=26)
    (u,) = izl.kontrol_et(zorla=True)
    assert u.kod == "S3" and sim.durum.mod == Mod.EVE_DON
    yon.guvenlik.baglam.yasak_bolgeler.append(kare("NOTAM-9", -40, 100, 40, 150))
    (u,) = izl.kontrol_et(zorla=True)
    assert u.kod == "S4" and u.eylem == "in" and sim.durum.mod == Mod.INIS


def test_s4_icindeyken_cit_kancasi_cikistan_once_calisir():
    """İçindeyken çit önce yazılmalı: otopilotun ihlal tepkisi (RTL) sonra gelen çıkış komutunu ezmesin."""
    sim, yon, izl = kur(konum=(0, 100))
    kancada_mod = []
    izl.bolge_degisince.append(lambda: kancada_mod.append(sim.durum.mod))
    yon.guvenlik.baglam.yasak_bolgeler.append(kare("NOTAM-10", -40, 80, 40, 120))
    (u,) = izl.kontrol_et(zorla=True)
    assert u.eylem == "git" and kancada_mod == [Mod.BEKLE] and sim.durum.mod == Mod.GIT


def test_s4_girintili_bolgede_cikis_noktasi_bolgenin_disindadir():
    """U biçimli bölge: iç kenarın 'dışarı' yönü köşe ortalamasıyla yanlış bulunur."""
    from iha_asistani.guvenlik.geometri import cokgen_icinde_mi
    sim, yon, izl = kur()
    u = YasakBolge("U", tuple(Nokta(x=x, y=y) for x, y in
                              [(0, 0), (100, 0), (100, 100), (70, 100), (70, 30), (30, 30), (30, 100), (0, 100)]))
    cikis = izl._guvenli_cikis(Nokta(x=75, y=65), u)
    assert cikis is not None and not cokgen_icinde_mi(cikis, u.kose_noktalari)


def test_s4_cit_yazilamazsa_pilot_uyarilir():
    sim, yon, izl = kur()

    def bozuk():
        raise TimeoutError("çit yüklenemedi")

    izl.bolge_degisince.append(bozuk)
    yon.guvenlik.baglam.yasak_bolgeler.append(kare("NOTAM-11", 300, 300, 350, 350))
    uyarilar = izl.kontrol_et(zorla=True)
    assert any(u.kod == "S4" and "çit" in u.mesaj and u.seviye == "uyari" for u in uyarilar)


def test_s4_cit_raporu_basarisizsa_pilot_uyarilir():
    from types import SimpleNamespace
    sim, yon, izl = kur()
    izl.bolge_degisince.append(lambda: SimpleNamespace(basarili=False))
    yon.guvenlik.baglam.yasak_bolgeler.append(kare("NOTAM-12", 300, 300, 350, 350))
    assert any("çit" in u.mesaj for u in izl.kontrol_et(zorla=True))
