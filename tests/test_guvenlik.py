"""Güvenlik katmanı testleri (G1–G10).

Her kural için en az bir "yakalar" ve bir "yanlış alarm vermez" testi var.
"""

import math

import pytest

from iha_asistani.arac import AracDurumu, BasitSimulator, Mod
from iha_asistani.guvenlik import (
    Bina,
    GuvenlikBaglami,
    GuvenlikKatmani,
    HavaDurumu,
    YasakBolge,
)
from iha_asistani.guvenlik.geometri import rota_cokgenden_gecer_mi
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
    Reddet,
    Yuksel,
)

# ------------------------------------------------------------------ yardımcılar

YERDE = AracDurumu()
HAVADA = AracDurumu(irtifa_m=30, havada=True, mod=Mod.BEKLE, hedef_irtifa_m=30)


def havada(**degisen) -> AracDurumu:
    alanlar = dict(irtifa_m=30, havada=True, mod=Mod.BEKLE, hedef_irtifa_m=30)
    alanlar.update(degisen)
    return AracDurumu(**alanlar)


def kare(ad: str, x1: float, y1: float, x2: float, y2: float) -> YasakBolge:
    return YasakBolge(ad, (Nokta(x=x1, y=y1), Nokta(x=x2, y=y1), Nokta(x=x2, y=y2), Nokta(x=x1, y=y2)))


# Evin 150–250 m kuzeyinde, x = -50..50 arasında bir askeri bölge.
ASKERI = kare("Askeri", -50, 150, 50, 250)


@pytest.fixture
def katman():
    return GuvenlikKatmani()


def katman_ile(**baglam) -> GuvenlikKatmani:
    return GuvenlikKatmani(baglam=GuvenlikBaglami(**baglam))


class SabitBinaKaynagi:
    """Test için: her rotada aynı bina varmış gibi davranır."""

    def __init__(self, bina: Bina | None):
        self.bina = bina

    def rotadaki_en_yuksek_bina(self, baslangic, bitis):
        return self.bina


# ------------------------------------------------------------------ G1 irtifa

def test_g1_azami_irtifayi_yakalar(katman):
    karar = katman.denetle(Kalk(irtifa_m=500), YERDE)
    assert not karar.izin and karar.kodlar == ("G1",)
    assert karar.mesaj == "500 m istendi, sınır 120 m."
    assert "120" in karar.alternatif


def test_g1_asgari_irtifayi_yakalar(katman):
    karar = katman.denetle(Kalk(irtifa_m=5), YERDE)
    assert karar.kodlar == ("G1",)
    assert "en az güvenli irtifa 10 m" in karar.mesaj


def test_g1_yukselince_siniri_asmayi_yakalar(katman):
    karar = katman.denetle(Yuksel(miktar_m=100), HAVADA)  # 30 + 100 = 130
    assert karar.kodlar == ("G1",) and "130 m istendi" in karar.mesaj


def test_g1_alcalinca_guvenli_irtifa_altini_yakalar(katman):
    karar = katman.denetle(Alcal(miktar_m=25), HAVADA)  # 30 - 25 = 5
    assert karar.kodlar == ("G1",) and "'in'" in karar.alternatif


def test_g1_git_irtifasini_da_denetler(katman):
    assert katman.denetle(Git(hedef=Nokta(x=0, y=50), irtifa_m=200), HAVADA).kodlar == ("G1",)


@pytest.mark.parametrize("irtifa", [10, 40, 120])
def test_g1_sinirlar_icinde_yanlis_alarm_vermez(katman, irtifa):
    assert katman.denetle(Kalk(irtifa_m=irtifa), YERDE).izin


def test_g1_yuksel_alcal_sinir_icinde_gecer(katman):
    assert katman.denetle(Yuksel(miktar_m=90), HAVADA).izin    # tam 120
    assert katman.denetle(Alcal(hedef_irtifa_m=10), HAVADA).izin


# ------------------------------------------------------------- G2 ev yarıçapı

def test_g2_uzak_hedefi_yakalar(katman):
    karar = katman.denetle(Git(hedef=Nokta(x=0, y=640)), HAVADA)
    assert karar.kodlar == ("G2",)
    assert karar.mesaj == "Hedef evden 640 m uzakta, sınır 500 m."
    assert "(0, 500)" in karar.alternatif


@pytest.mark.parametrize("hedef", [Nokta(x=0, y=100), Nokta(x=300, y=400)])  # ikincisi tam 500 m
def test_g2_yaricap_icinde_yanlis_alarm_vermez(katman, hedef):
    assert katman.denetle(Git(hedef=hedef), havada(pil_yuzde=100)).izin


# ------------------------------------------------------------- G3 hedef yasak

def test_g3_yasak_bolgedeki_hedefi_yakalar():
    katman = katman_ile(yasak_bolgeler=[YasakBolge.daire("havaalanı", Nokta(x=300, y=0), 100)])
    karar = katman.denetle(Git(hedef=Nokta(x=320, y=10)), HAVADA)
    assert "G3" in karar.kodlar
    assert "Hedef havaalanı yasak bölgesinin içinde." in karar.mesaj
    assert "G4" not in karar.kodlar  # aynı bölge için ikinci kez şikâyet etmez


def test_g3_yasak_bolgede_kalkisi_yakalar():
    katman = katman_ile(yasak_bolgeler=[kare("NOTAM-1", -10, -10, 10, 10)])
    karar = katman.denetle(Kalk(irtifa_m=30), YERDE)
    assert karar.kodlar == ("G3",) and "Kalkış noktası" in karar.mesaj


def test_g3_bolgenin_hemen_disindaki_hedefe_yanlis_alarm_vermez():
    katman = katman_ile(yasak_bolgeler=[YasakBolge.daire("havaalanı", Nokta(x=300, y=0), 100)])
    assert katman.denetle(Git(hedef=Nokta(x=180, y=0)), HAVADA).izin


# ------------------------------------------------------------ G4 rota yasak

def test_g4_yasak_bolgeden_gecen_rotayi_yakalar_ve_dolasma_onerir():
    katman = katman_ile(yasak_bolgeler=[ASKERI])
    karar = katman.denetle(Git(hedef=Nokta(x=0, y=350)), HAVADA)
    assert karar.kodlar == ("G4",)
    assert karar.mesaj == "Rota Askeri yasak bölgesinden geçiyor."
    assert karar.alternatif.startswith("Batısından dolaşan rota öneriyorum")


def test_g4_onerilen_ara_nokta_gercekten_temiz():
    katman = katman_ile(yasak_bolgeler=[ASKERI])
    baslangic, hedef = Nokta(x=0, y=0), Nokta(x=0, y=350)
    rota = katman.dolasan_rota(baslangic, hedef, ASKERI)
    assert rota is not None and 1 <= len(rota) <= 2
    duraklar = (baslangic, *rota, hedef)
    for a, b in zip(duraklar, duraklar[1:]):
        assert not rota_cokgenden_gecer_mi(a, b, ASKERI.kose_noktalari)


def test_g4_dolasma_yoksa_bunu_soyler():
    # Bölge ev yarıçapının sınırına kadar uzanıyor: köşelerden dolaşılamaz.
    duvar = kare("Sınır duvarı", -600, 150, 600, 250)
    katman = katman_ile(yasak_bolgeler=[duvar])
    karar = katman.denetle(Git(hedef=Nokta(x=0, y=350)), HAVADA)
    assert karar.kodlar == ("G4",)
    assert "bulunamadı" in karar.mesaj and karar.alternatif is None


def test_g4_bolgenin_yanindan_gecen_rotaya_yanlis_alarm_vermez():
    katman = katman_ile(yasak_bolgeler=[ASKERI])
    assert katman.denetle(Git(hedef=Nokta(x=100, y=350)), havada(x_m=100)).izin


# ------------------------------------------------------------------ G5 pil

def test_g5_yetmeyen_pili_yakalar(katman):
    # 100 m git + 100 m dön = 200 m -> %2, yedek %20 -> %22 gerekli.
    karar = katman.denetle(Git(hedef=Nokta(x=0, y=100)), havada(pil_yuzde=18))
    assert karar.kodlar == ("G5",)
    assert karar.mesaj == ("Pil yetmiyor: Bu hedefe gidip eve dönmek için %22 pil gerekiyor "
                           "(bunun %20'si güvenlik payı), şu an %18 var.")
    assert karar.alternatif == "Daha yakın bir hedef seçin ya da eve dönün."


def test_g5_su_anki_konumdan_hesaplar(katman):
    # Araç 400 m doğuda; 400 m batıya (x=-0) değil, x=-400'e gidecek: 800 + 400 = 1200 m -> %12 + %20.
    karar = katman.denetle(Git(hedef=Nokta(x=-400, y=0)), havada(x_m=400, pil_yuzde=30))
    assert karar.kodlar == ("G5",) and "%32 pil gerekiyor" in karar.mesaj


def test_g5_yeten_pile_yanlis_alarm_vermez(katman):
    assert katman.denetle(Git(hedef=Nokta(x=0, y=100)), havada(pil_yuzde=22)).izin


# ------------------------------------------------------------ G6 kalkış koşulu

def test_g6_dusuk_pille_kalkisi_yakalar(katman):
    karar = katman.denetle(Kalk(irtifa_m=30), AracDurumu(pil_yuzde=20))
    assert karar.kodlar == ("G6",) and "Pil %20" in karar.mesaj


def test_g6_kuvvetli_ruzgarda_kalkisi_yakalar():
    katman = katman_ile(hava=HavaDurumu(ruzgar_kt=30))
    karar = katman.denetle(Kalk(irtifa_m=30), YERDE)
    assert karar.kodlar == ("G6",)
    assert karar.mesaj == "Rüzgâr 30 kt, kalkış sınırı 25 kt."


def test_g6_sinirda_yanlis_alarm_vermez():
    katman = katman_ile(hava=HavaDurumu(ruzgar_kt=25))
    assert katman.denetle(Kalk(irtifa_m=30), AracDurumu(pil_yuzde=30)).izin


def test_g6_yalnizca_kalkista_uygulanir():
    katman = katman_ile(hava=HavaDurumu(ruzgar_kt=27))
    assert katman.denetle(Git(hedef=Nokta(x=0, y=50)), HAVADA).izin


# ------------------------------------------------------------ G7 görüş / yağış

def test_g7_dusuk_gorusu_yakalar():
    katman = katman_ile(hava=HavaDurumu(gorus_m=600))
    karar = katman.denetle(Kalk(irtifa_m=30), YERDE)
    assert karar.kodlar == ("G7",)
    assert karar.mesaj == "Görüş 600 m, en az 1000 m gerekli."
    assert katman.denetle(Git(hedef=Nokta(x=0, y=50)), HAVADA).kodlar == ("G7",)


def test_g7_yagisi_yakalar():
    katman = katman_ile(hava=HavaDurumu(yagis_mm_saat=5))
    karar = katman.denetle(Kalk(irtifa_m=30), YERDE)
    assert karar.kodlar == ("G7",) and "Yağış saatte 5 mm" in karar.mesaj


def test_g7_sinirda_yanlis_alarm_vermez():
    katman = katman_ile(hava=HavaDurumu(gorus_m=1000, yagis_mm_saat=2))
    assert katman.denetle(Kalk(irtifa_m=30), YERDE).izin


# ------------------------------------------------------------ G8 durum tutarlılığı

def test_g8_havadayken_kalki_yakalar(katman):
    karar = katman.denetle(Kalk(irtifa_m=40), HAVADA)
    assert karar.kodlar == ("G8",) and karar.mesaj == "Araç zaten havada."


@pytest.mark.parametrize("komut", [In(), EveDon()])
def test_g8_yerdeyken_ini_yakalar(katman, komut):
    karar = katman.denetle(komut, YERDE)
    assert karar.kodlar == ("G8",) and karar.mesaj == "Araç zaten yerde."


@pytest.mark.parametrize(
    "komut", [Git(hedef=Nokta(x=0, y=10)), Yuksel(miktar_m=5), Alcal(miktar_m=5), Dur(), Devam(), Iptal()]
)
def test_g8_yerdeyken_hareketi_yakalar(katman, komut):
    assert katman.denetle(komut, YERDE).kodlar == ("G8",)


@pytest.mark.parametrize("komut", [In(), EveDon(), Dur(), Git(hedef=Nokta(x=0, y=10))])
def test_g8_havadayken_yanlis_alarm_vermez(katman, komut):
    assert katman.denetle(komut, HAVADA).izin


def test_g8_yerdeyken_kalka_yanlis_alarm_vermez(katman):
    assert katman.denetle(Kalk(irtifa_m=30), YERDE).izin


# ------------------------------------------------------------------ G9 bina

def test_g9_rotadaki_yuksek_binayi_yakalar():
    katman = katman_ile(bina_kaynagi=SabitBinaKaynagi(Bina("Rektörlük", 62)))
    karar = katman.denetle(Git(hedef=Nokta(x=0, y=100), irtifa_m=40), havada(irtifa_m=40, hedef_irtifa_m=40))
    assert karar.kodlar == ("G9",)
    assert karar.mesaj == "Rotada 62 m bina var (Rektörlük), 40 m'de çarpma riski."
    assert karar.alternatif == "En az 72 m irtifa öneriyorum."


def test_g9_bina_yanina_alcalmayi_yakalar():
    katman = katman_ile(bina_kaynagi=SabitBinaKaynagi(Bina("Kule", 25)))
    assert katman.denetle(Alcal(hedef_irtifa_m=20), HAVADA).kodlar == ("G9",)


def test_g9_cok_yuksek_binada_baska_rota_onerir():
    katman = katman_ile(bina_kaynagi=SabitBinaKaynagi(Bina("Anten", 150)))
    karar = katman.denetle(Git(hedef=Nokta(x=0, y=100)), HAVADA)
    assert "başka bir rota" in karar.alternatif


def test_g9_binanin_ustunden_payla_gecince_yanlis_alarm_vermez():
    katman = katman_ile(bina_kaynagi=SabitBinaKaynagi(Bina("Rektörlük", 62)))
    assert katman.denetle(Git(hedef=Nokta(x=0, y=100)), havada(irtifa_m=72, hedef_irtifa_m=72)).izin


def test_g9_bina_verisi_yokken_yanlis_alarm_vermez(katman):
    # Varsayılan kaynak boş (gerçek veri A8'de gelecek).
    assert katman.denetle(Git(hedef=Nokta(x=0, y=100)), HAVADA).izin


# ------------------------------------------------------------- G10 parametreler

@pytest.mark.parametrize("irtifa", [math.nan, math.inf])
def test_g10_anlasilmayan_irtifayi_yakalar(katman, irtifa):
    karar = katman.denetle(Kalk(irtifa_m=irtifa), YERDE)
    assert karar.kodlar == ("G10",) and karar.mesaj == "İrtifa anlaşılamadı."


def test_g10_negatif_irtifayi_yakalar_ve_g1_ile_tekrarlamaz(katman):
    karar = katman.denetle(Kalk(irtifa_m=-5), YERDE)
    assert karar.kodlar == ("G10",) and "-5 m olamaz" in karar.mesaj


def test_g10_sifir_miktari_yakalar(katman):
    assert katman.denetle(Yuksel(miktar_m=0), HAVADA).kodlar == ("G10",)


def test_g10_bilinmeyen_noktayi_yakalar(katman):
    karar = katman.denetle(Git(nokta_adi="kule"), HAVADA)
    assert karar.kodlar == ("G10",) and karar.mesaj == "'kule' adlı nokta haritada yok."


def test_g10_bos_hedefi_yakalar(katman):
    assert katman.denetle(Git(nokta_adi="   "), HAVADA).kodlar == ("G10",)


def test_g10_anlasilmayan_koordinati_yakalar(katman):
    assert katman.denetle(Git(hedef=Nokta(x=math.nan, y=0)), HAVADA).kodlar == ("G10",)


def test_g10_gecerli_parametrelere_yanlis_alarm_vermez():
    katman = katman_ile(noktalar={"kule": Nokta(x=50, y=50)})
    assert katman.denetle(Git(nokta_adi="kule", irtifa_m=40), HAVADA).izin
    assert katman.denetle(Yuksel(miktar_m=5), HAVADA).izin


# ------------------------------------------------------------ genel davranışlar

def test_birden_fazla_ihlal_birlikte_bildirilir():
    katman = katman_ile(hava=HavaDurumu(ruzgar_kt=30, gorus_m=600))
    karar = katman.denetle(Kalk(irtifa_m=500), YERDE)
    assert karar.kodlar == ("G1", "G6", "G7")


def test_acil_komutlar_kotu_kosulda_da_engellenmez():
    katman = katman_ile(
        hava=HavaDurumu(ruzgar_kt=60, gorus_m=100, yagis_mm_saat=50),
        yasak_bolgeler=[kare("NOTAM", -1000, -1000, 1000, 1000)],
        bina_kaynagi=SabitBinaKaynagi(Bina("Kule", 100)),
    )
    arac = havada(pil_yuzde=3)
    for komut in [EveDon(), In(), Dur(), Iptal()]:
        assert katman.denetle(komut, arac).izin, komut


@pytest.mark.parametrize("komut", [Durum(), Netlestir(soru="Hangisi?"), Reddet(gerekce="Güvensiz.")])
@pytest.mark.parametrize("arac", [YERDE, HAVADA])
def test_bilgi_komutlari_her_zaman_gecer(katman, komut, arac):
    assert katman.denetle(komut, arac).izin


def test_izinli_kararin_mesaji(katman):
    karar = katman.denetle(Kalk(irtifa_m=30), YERDE)
    assert karar.izin and karar.mesaj == "Uygun." and karar.alternatif is None


def test_simulatorle_birlikte_kullanim():
    """Güvenlik katmanı reddettiği komutu araca ulaştırmaz; izin verdiğini ulaştırır."""
    sim = BasitSimulator()
    katman = GuvenlikKatmani()
    for komut in [Kalk(irtifa_m=500), Kalk(irtifa_m=30)]:
        if katman.denetle(komut, sim.durum).izin:
            sim.uygula(komut)
    sim.calistir(20)
    assert sim.durum.irtifa_m == pytest.approx(30)


# --------------------------------------------------- bölgenin içinde kalan araç (hata taraması)

def test_g4_arac_bolgenin_icindeyse_disari_giden_rota_engellenmez():
    """S4 çıkış bulamayıp durduysa pilot aracı dışarı yönlendirebilmeli."""
    katman = katman_ile(yasak_bolgeler=[kare("NOTAM", -50, 50, 50, 150)])
    karar = katman.denetle(Git(hedef=Nokta(x=0, y=300)), havada(x_m=0, y_m=100))
    assert "G4" not in karar.kodlar


def test_g4_icindeyken_de_baska_bolgeden_gecen_rota_engellenir():
    katman = katman_ile(yasak_bolgeler=[kare("NOTAM", -50, 50, 50, 150), ASKERI])
    karar = katman.denetle(Git(hedef=Nokta(x=0, y=300)), havada(x_m=0, y_m=100))
    assert "G4" in karar.kodlar


def test_g4_dolasan_rota_pile_bakar():
    """Önerilen dolaşan rota daha uzundur; pil yetmiyorsa önerilmemeli."""
    bolge = kare("NOTAM", -40, 100, 40, 200)
    katman = katman_ile(yasak_bolgeler=[bolge])
    hedef = Nokta(x=0, y=300)
    assert katman.dolasan_rota(Nokta(x=0, y=0), hedef, bolge, pil_yuzde=100) is not None
    # Düz yol (gidiş + dönüş 600 m) %26 ister; iki köşeli dolaşma ~%26,4.
    assert katman.dolasan_rota(Nokta(x=0, y=0), hedef, bolge, pil_yuzde=26.1) is None
    karar = katman.denetle(Git(hedef=hedef), havada(pil_yuzde=26.1))
    assert "G4" in karar.kodlar and "bulunamadı" in karar.mesaj


@pytest.mark.parametrize("sayi, ek", [(20, "si"), (30, "u"), (25, "i"), (10, "u"), (15, "i"), (40, "ı"), (100, "ü")])
def test_yuzde_iyelik_eki(sayi, ek):
    from iha_asistani.guvenlik.kurallar import _iyelik_eki
    assert _iyelik_eki(sayi) == ek
