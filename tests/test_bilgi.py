"""Bilgi cevapları (C yolu, 12 Aralık): model yalnız konuyu seçer, cevabı uçuş yöneticisi gerçek veriden kurar."""

import json

import pytest

from iha_asistani.anlama import KomutAnlayici
from iha_asistani.arac import AracDurumu, BasitSimulator, Mod
from iha_asistani.guvenlik import GuvenlikBaglami, GuvenlikKatmani, HavaDurumu, YasakBolge
from iha_asistani.komutlar import BILGI_KONULARI, Bilgi, Git, In, Nokta
from iha_asistani.yonetici import UcusYoneticisi, YanitTuru


class Sahte:
    def __init__(self, yanit):
        self.yanit = json.dumps(yanit)

    def sohbet(self, model, mesajlar, bicim, secenekler):
        return self.yanit


def kur(konum=(0.0, 0.0), havada=True, hava=None, noktalar=(), bolgeler=(), pil=100.0, model=None):
    d = AracDurumu(x_m=konum[0], y_m=konum[1], irtifa_m=30 if havada else 0, havada=havada,
                   mod=Mod.BEKLE, hedef_irtifa_m=30 if havada else 0, pil_yuzde=pil)
    baglam = GuvenlikBaglami(hava=hava or HavaDurumu(), guvenli_inis_noktalari=list(noktalar),
                             yasak_bolgeler=list(bolgeler))
    anlayici = KomutAnlayici(Sahte(model), nokta_adlari=[], hizli_yol=False) if model else None
    return UcusYoneticisi(BasitSimulator(baslangic=d), GuvenlikKatmani(baglam=baglam), anlayici)


def test_model_konuyu_secer_cevabi_kod_kurar():
    y = kur(hava=HavaDurumu(ruzgar_kt=12, ruzgar_yonu_derece=225, gorus_m=8000), model={"eylem": "bilgi", "konu": "hava"})
    y.hava_canli = True
    cevap = y.metin_isle("rüzgâr uçuş için uygun mu")
    assert cevap.tur == YanitTuru.BILGI and isinstance(cevap.komut, Bilgi)
    assert "canlı ölçüm" in cevap.mesaj and "12 kt" in cevap.mesaj and "güneybatıdan" in cevap.mesaj
    assert "8000 m" in cevap.mesaj and "Uçuşa uygun:" in cevap.mesaj and "tahmini yok" in cevap.mesaj
    assert y.arac.durum.irtifa_m == 30          # araç hareket etmedi


@pytest.mark.parametrize("hava, beklenen", [
    (HavaDurumu(ruzgar_kt=30), "rüzgâr sınırı 25 kt"),
    (HavaDurumu(gorus_m=600), "görüş en az 1000 m"),
    (HavaDurumu(yagis_mm_saat=5), "yağış sınırı saatte 2 mm"),
])
def test_hava_siniri_asilinca_uygun_degil(hava, beklenen):
    cevap = kur(hava=hava).komut_isle(Bilgi(konu="hava"))
    assert "Uçuşa uygun değil" in cevap.mesaj and beklenen in cevap.mesaj and "elle girilen" in cevap.mesaj


@pytest.mark.parametrize("konu, parca", [
    ("hiz", "Seyir hızı şu an 5 m/s"), ("goreli_yon", "Pusula yönü"), ("engel", "elektrik hattı"),
    ("kalabalik", "zaten her zaman"), ("hava_kosulu", "zaten kendiliğinden"),
])
def test_yapamadigi_ve_zaten_yaptigi_istekler(konu, parca):
    y = kur()
    cevap = y.komut_isle(Bilgi(konu=konu))
    assert cevap.tur == YanitTuru.BILGI and parca in cevap.mesaj
    assert y.bekleyen_oneri() is None and y.arac.durum.mod == Mod.BEKLE


def test_kalabalik_cevabinda_bilinen_bolgeler():
    bolge = YasakBolge.daire("Çarşı", Nokta(x=100, y=0), 30, tur="kalabalik")
    assert "Çarşı kalabalık alanı" in kur(bolgeler=[bolge]).komut_isle(Bilgi(konu="kalabalik")).mesaj


def test_hava_kosulu_sayilari_ayarlardan():
    m = kur().komut_isle(Bilgi(konu="hava_kosulu")).mesaj
    assert "25 kt" in m and "28 kt" in m and "1000 m" in m


def test_guvenli_inis_noktasi_onerilir_evet_ile_gidilir_varinca_inilir():
    y = kur(konum=(0, 200), noktalar=[Nokta(x=0, y=250), Nokta(x=-300, y=0)],
            model={"eylem": "bilgi", "konu": "inis_noktasi"})
    cevap = y.metin_isle("güvenli alternatif bir iniş noktası öner")
    assert "(0, 250), 50 m uzakta" in cevap.mesaj and "ineyim mi" in cevap.mesaj
    assert y.bekleyen_oneri() == Git(hedef=Nokta(x=0, y=250))
    evet = y.metin_isle("evet")
    assert evet.tur == YanitTuru.UYGULANDI and "varınca inilecek" in evet.mesaj
    assert y.rota_kalan == [In()]


def test_inis_noktasi_rotasi_yasak_bolgeden_gecerse_obur_nokta():
    engel = YasakBolge("NOTAM", (Nokta(x=-20, y=210), Nokta(x=20, y=210), Nokta(x=20, y=240), Nokta(x=-20, y=240)))
    y = kur(konum=(0, 200), noktalar=[Nokta(x=0, y=250), Nokta(x=-100, y=200)], bolgeler=[engel])
    assert "(-100, 200)" in y.komut_isle(Bilgi(konu="inis_noktasi")).mesaj


def test_inis_noktasi_hayir_denince_gidilmez():
    y = kur(konum=(0, 200), noktalar=[Nokta(x=0, y=250)], model={"eylem": "bilgi", "konu": "inis_noktasi"})
    y.metin_isle("acil inebileceğimiz yer var mı")
    assert y.metin_isle("hayır").mesaj == "Tamam, öneri uygulanmadı."
    assert y.arac.durum.mod == Mod.BEKLE


@pytest.mark.parametrize("kurulum, parca", [
    (dict(), "Tanımlı bir güvenli iniş noktası yok"),
    (dict(havada=False, noktalar=[Nokta(x=0, y=250)]), "Araç yerde"),
    (dict(noktalar=[Nokta(x=0, y=490)], pil=6), "ulaşabileceğim güvenli iniş noktası yok"),
    (dict(konum=(0, 250), noktalar=[Nokta(x=0, y=250)]), "Zaten güvenli iniş noktasının üstündeyim"),
])
def test_inis_noktasi_onerilemeyen_durumlar(kurulum, parca):
    y = kur(**kurulum)
    assert parca in y.komut_isle(Bilgi(konu="inis_noktasi")).mesaj and y.bekleyen_oneri() is None


def test_butun_konularin_cevabi_var():
    y = kur()
    for konu in BILGI_KONULARI:
        assert y.komut_isle(Bilgi(konu=konu)).mesaj
