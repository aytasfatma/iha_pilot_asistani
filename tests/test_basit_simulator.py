"""Basit simülatör testleri."""

import pytest

from iha_asistani.arac import BasitSimulator, Mod, SimulatorAyarlari
from iha_asistani.komutlar import (
    Alcal,
    Devam,
    Dur,
    Durum,
    EveDon,
    Git,
    In,
    Iptal,
    Kalk,
    Netlestir,
    Nokta,
    Yuksel,
)


@pytest.fixture
def sim():
    return BasitSimulator()


@pytest.fixture
def havadaki_sim():
    """30 m'de bekleyen araç."""
    s = BasitSimulator()
    s.uygula(Kalk(irtifa_m=30))
    s.calistir(30)
    return s


# ------------------------------------------------------------------ başlangıç

def test_baslangicta_evde_ve_yerde(sim):
    d = sim.durum
    assert (d.x_m, d.y_m, d.irtifa_m) == (0, 0, 0)
    assert d.mod == Mod.YERDE and not d.havada
    assert d.pil_yuzde == 100


def test_yerdeyken_zaman_gecince_bir_sey_olmaz(sim):
    sim.calistir(10)
    assert sim.durum.irtifa_m == 0 and sim.durum.pil_yuzde == 100
    assert sim.durum.zaman_s == pytest.approx(10)


# ---------------------------------------------------------------------- kalk

def test_kalk_havaya_kaldirir(sim):
    sonuc = sim.uygula(Kalk(irtifa_m=30))
    assert sonuc.basarili
    assert sim.durum.havada and sim.durum.mod == Mod.KALKIS
    sim.calistir(5)  # 2 m/s ile 10 m
    assert sim.durum.irtifa_m == pytest.approx(10)
    sim.calistir(20)
    assert sim.durum.irtifa_m == pytest.approx(30)
    assert sim.durum.mod == Mod.BEKLE


def test_havadayken_kalk_yapilamaz(havadaki_sim):
    assert not havadaki_sim.uygula(Kalk(irtifa_m=50)).basarili


def test_yerdeyken_hareket_komutlari_yapilamaz(sim):
    for komut in [Yuksel(miktar_m=5), Git(hedef=Nokta(x=1, y=1)), Dur(), In(), EveDon(), Iptal()]:
        assert not sim.uygula(komut).basarili, komut
    assert sim.durum.mod == Mod.YERDE


# ---------------------------------------------------------- yükselme / alçalma

def test_yuksel_ve_alcal_miktarla(havadaki_sim):
    assert havadaki_sim.uygula(Yuksel(miktar_m=10)).basarili
    havadaki_sim.calistir(10)
    assert havadaki_sim.durum.irtifa_m == pytest.approx(40)
    assert havadaki_sim.uygula(Alcal(miktar_m=25)).basarili
    havadaki_sim.calistir(20)
    assert havadaki_sim.durum.irtifa_m == pytest.approx(15)


def test_hedef_irtifaya_alcal(havadaki_sim):
    havadaki_sim.uygula(Alcal(hedef_irtifa_m=12))
    havadaki_sim.calistir(20)
    assert havadaki_sim.durum.irtifa_m == pytest.approx(12)


def test_yere_kadar_alcalinamaz(havadaki_sim):
    assert not havadaki_sim.uygula(Alcal(miktar_m=30)).basarili
    assert havadaki_sim.durum.havada


# ------------------------------------------------------------------------ git

def test_git_hedefe_varir_ve_bekler(havadaki_sim):
    havadaki_sim.uygula(Git(hedef=Nokta(x=0, y=100)))  # 100 m kuzey, 5 m/s
    havadaki_sim.calistir(10)
    assert havadaki_sim.durum.y_m == pytest.approx(50)
    assert havadaki_sim.durum.mod == Mod.GIT
    havadaki_sim.calistir(15)
    d = havadaki_sim.durum
    assert (d.x_m, d.y_m) == pytest.approx((0, 100))
    assert d.mod == Mod.BEKLE


def test_git_irtifa_da_degistirir(havadaki_sim):
    havadaki_sim.uygula(Git(hedef=Nokta(x=30, y=40), irtifa_m=50))
    havadaki_sim.calistir(30)
    d = havadaki_sim.durum
    assert (d.x_m, d.y_m, d.irtifa_m) == pytest.approx((30, 40, 50))


def test_adli_noktaya_git():
    s = BasitSimulator(SimulatorAyarlari(noktalar={"kule": Nokta(x=-20, y=0)}))
    s.uygula(Kalk(irtifa_m=10))
    s.calistir(10)
    assert s.uygula(Git(nokta_adi="kule")).basarili
    s.calistir(10)
    assert s.durum.x_m == pytest.approx(-20)


def test_bilinmeyen_noktaya_gidilemez(havadaki_sim):
    sonuc = havadaki_sim.uygula(Git(nokta_adi="yok_boyle_yer"))
    assert not sonuc.basarili and "haritada yok" in sonuc.mesaj


# -------------------------------------------------------- dur / devam / iptal

def test_dur_araci_yerinde_bekletir(havadaki_sim):
    havadaki_sim.uygula(Git(hedef=Nokta(x=0, y=100)))
    havadaki_sim.calistir(4)  # 20 m gitti
    assert havadaki_sim.uygula(Dur()).basarili
    durdugu = havadaki_sim.durum
    havadaki_sim.calistir(30)
    d = havadaki_sim.durum
    assert d.mod == Mod.BEKLE
    assert (d.x_m, d.y_m, d.irtifa_m) == pytest.approx((durdugu.x_m, durdugu.y_m, durdugu.irtifa_m))
    assert d.y_m == pytest.approx(20)


def test_devam_yarim_kalan_goreve_doner(havadaki_sim):
    havadaki_sim.uygula(Git(hedef=Nokta(x=0, y=100)))
    havadaki_sim.calistir(4)
    havadaki_sim.uygula(Dur())
    havadaki_sim.calistir(10)
    assert havadaki_sim.uygula(Devam()).basarili
    assert havadaki_sim.durum.mod == Mod.GIT
    havadaki_sim.calistir(20)
    assert havadaki_sim.durum.y_m == pytest.approx(100)


def test_iptal_sonrasi_devam_edilemez(havadaki_sim):
    havadaki_sim.uygula(Git(hedef=Nokta(x=0, y=100)))
    havadaki_sim.calistir(4)
    havadaki_sim.uygula(Dur())
    assert havadaki_sim.uygula(Iptal()).basarili
    assert not havadaki_sim.uygula(Devam()).basarili
    havadaki_sim.calistir(10)
    assert havadaki_sim.durum.y_m == pytest.approx(20)


def test_iptal_suren_gorevi_durdurur(havadaki_sim):
    havadaki_sim.uygula(Git(hedef=Nokta(x=0, y=100)))
    havadaki_sim.calistir(4)
    assert havadaki_sim.uygula(Iptal()).basarili
    havadaki_sim.calistir(10)
    assert havadaki_sim.durum.mod == Mod.BEKLE
    assert havadaki_sim.durum.y_m == pytest.approx(20)


def test_gorev_yokken_devam_ve_iptal_basarisiz(havadaki_sim):
    assert not havadaki_sim.uygula(Devam()).basarili
    assert not havadaki_sim.uygula(Iptal()).basarili


# --------------------------------------------------------------- eve dön / in

def test_eve_don_eve_gelir_ve_iner(havadaki_sim):
    havadaki_sim.uygula(Git(hedef=Nokta(x=60, y=80)))  # evden 100 m
    havadaki_sim.calistir(30)
    assert havadaki_sim.evden_uzaklik_m() == pytest.approx(100)

    assert havadaki_sim.uygula(EveDon()).basarili
    assert havadaki_sim.durum.mod == Mod.EVE_DON
    havadaki_sim.calistir(21)  # 100 m / 5 m/s = 20 s
    assert havadaki_sim.evden_uzaklik_m() == pytest.approx(0, abs=0.01)
    assert havadaki_sim.durum.mod == Mod.INIS

    havadaki_sim.calistir(40)  # 30 m / 1 m/s = 30 s
    d = havadaki_sim.durum
    assert d.mod == Mod.YERDE and not d.havada and d.irtifa_m == 0
    assert (d.x_m, d.y_m) == pytest.approx((0, 0))


def test_in_oldugu_yere_iner(havadaki_sim):
    havadaki_sim.uygula(Git(hedef=Nokta(x=50, y=0)))
    havadaki_sim.calistir(20)
    assert havadaki_sim.uygula(In()).basarili
    havadaki_sim.calistir(40)
    d = havadaki_sim.durum
    assert d.mod == Mod.YERDE and not d.havada and d.irtifa_m == 0
    assert d.x_m == pytest.approx(50)  # eve değil, olduğu yere indi


def test_inerken_dur_inisi_durdurur(havadaki_sim):
    havadaki_sim.uygula(In())
    havadaki_sim.calistir(10)  # 1 m/s ile 20 m'ye indi
    havadaki_sim.uygula(Dur())
    havadaki_sim.calistir(10)
    assert havadaki_sim.durum.irtifa_m == pytest.approx(20)
    assert havadaki_sim.durum.havada


def test_indikten_sonra_tekrar_kalkilabilir(havadaki_sim):
    havadaki_sim.uygula(In())
    havadaki_sim.calistir(40)
    assert havadaki_sim.uygula(Kalk(irtifa_m=10)).basarili


# ---------------------------------------------------------------- durum / pil

def test_durum_komutu_bilgi_verir_ve_bir_sey_degistirmez(havadaki_sim):
    once = havadaki_sim.durum
    sonuc = havadaki_sim.uygula(Durum())
    assert sonuc.basarili and "pil" in sonuc.mesaj and "irtifa" in sonuc.mesaj
    assert havadaki_sim.durum == once


def test_netlestir_araca_uygulanmaz(havadaki_sim):
    assert not havadaki_sim.uygula(Netlestir(soru="Hangi bina?")).basarili


def test_pil_havadayken_azalir(sim):
    sim.uygula(Kalk(irtifa_m=10))
    sim.calistir(100)  # saniyede %0.05
    assert sim.durum.pil_yuzde == pytest.approx(95)


def test_durum_kopyasi_simulatoru_bozmaz(sim):
    kopya = sim.durum
    kopya.irtifa_m = 999
    assert sim.durum.irtifa_m == 0


def test_gecersiz_adim_reddedilir(sim):
    with pytest.raises(ValueError):
        sim.adim(0)
