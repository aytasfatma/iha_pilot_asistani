"""Seyir hızı komutu (15 Aralık): "hızını 8 m/s yap". G10 / G11 güvenlik, hıza bağlı pil, araç ve anlama."""

import json
import math

import pytest

from iha_asistani.anlama import KomutAnlayici
from iha_asistani.anlama.hizli_yol import hizli_komut
from iha_asistani.anlama.komut_anlayici import duz_ciktiyi_komuta_cevir, kanit_denetle
from iha_asistani.arac import AracDurumu, BasitSimulator, Mod
from iha_asistani.guvenlik import GuvenlikBaglami, GuvenlikKatmani, HavaDurumu
from iha_asistani.komutlar import Bilgi, Git, Hiz, Nokta, komutu_coz
from iha_asistani.otopilot.senkron import parametreler
from iha_asistani.yonetici import UcusYoneticisi, YanitTuru


def havada(x=0.0, y=0.0, pil=100.0, hedef=None, mod=Mod.BEKLE):
    return AracDurumu(x_m=x, y_m=y, irtifa_m=30, havada=True, mod=mod, hedef=hedef, hedef_irtifa_m=30,
                      pil_yuzde=pil)


class Sahte:
    def __init__(self, yanit):
        self.yanit = json.dumps(yanit)

    def sohbet(self, model, mesajlar, bicim, secenekler):
        return self.yanit


def yonetici(arac=None, hava=None, model=None):
    baglam = GuvenlikBaglami(hava=hava or HavaDurumu(), noktalar={"park": Nokta(x=-135, y=116)})
    anlayici = KomutAnlayici(Sahte(model), nokta_adlari=["park"], hizli_yol=False) if model else None
    sim = BasitSimulator(baslangic=arac or havada())
    sim.ayarlar.noktalar["park"] = Nokta(x=-135, y=116)
    return UcusYoneticisi(sim, GuvenlikKatmani(baglam=baglam), anlayici)


# ------------------------------------------------------------------ komut ve güvenlik

def test_komut_semasi():
    assert komutu_coz({"eylem": "hiz", "hiz_m_s": 8}) == Hiz(hiz_m_s=8)


def test_sinir_icindeki_hiz_gecer():
    assert GuvenlikKatmani().denetle(Hiz(hiz_m_s=8), havada()).izin


@pytest.mark.parametrize("hiz, oneri, parca", [
    (15, 10, "sınır 10 m/s"),
    (1, 2, "en düşük seyir hızı 2 m/s"),
])
def test_g11_sinir_disi_reddedilir_en_yakin_hiz_onerilir(hiz, oneri, parca):
    karar = GuvenlikKatmani().denetle(Hiz(hiz_m_s=hiz), havada())
    assert karar.kodlar == ("G11",) and parca in karar.mesaj
    assert karar.oneri_komutu == Hiz(hiz_m_s=oneri)


@pytest.mark.parametrize("hiz", [0, -3, math.nan])
def test_g10_gecersiz_hiz(hiz):
    karar = GuvenlikKatmani().denetle(Hiz(hiz_m_s=hiz), havada())
    assert karar.kodlar == ("G10",) and karar.oneri_komutu is None


def test_yerdeyken_hiz_secilebilir_pil_denetlenmez():
    assert GuvenlikKatmani().denetle(Hiz(hiz_m_s=2), AracDurumu(pil_yuzde=21)).izin


def test_yavas_hizda_pil_yetmezse_g11_reddeder_oneri_yok():
    # 400 m uzakta, %25 pil: 5 m/s ile eve dönüş %4 + %20 yedek = %24 (yeter);
    # 2 m/s ile aynı yol 2.5 kat sürer: %10 + %20 = %30 (yetmez).
    g = GuvenlikKatmani()
    arac = havada(x=400, pil=25)
    assert g.denetle(Hiz(hiz_m_s=5), arac).izin
    karar = g.denetle(Hiz(hiz_m_s=2), arac)
    assert karar.kodlar == ("G11",) and "Pil yetmiyor" in karar.mesaj and "%30" in karar.mesaj
    assert karar.oneri_komutu is None


def test_pil_denetimi_yuruyen_gorevin_hedefini_de_sayar():
    g = GuvenlikKatmani()
    arac = havada(x=0, pil=30, hedef=Nokta(x=400, y=0), mod=Mod.GIT)   # gidiş 400 + dönüş 400
    karar = g.denetle(Hiz(hiz_m_s=3), arac)
    assert not karar.izin and "hedefe gidip eve dönmek" in karar.mesaj


# ------------------------------------------------------------------ hıza bağlı pil

def test_baslangic_hizinda_pil_hesabi_eskisiyle_ayni():
    g = GuvenlikKatmani(baglam=GuvenlikBaglami(hava=HavaDurumu(ruzgar_kt=20)))
    assert g.yol_pil_yuzde(100) == pytest.approx(100 * 0.01 * g.ruzgar_carpani())


def test_yavas_hiz_daha_cok_pil_hizli_hiz_daha_az_sayilmaz():
    g = GuvenlikKatmani()
    assert g.yol_pil_yuzde(100) == pytest.approx(1.0)
    assert g.yol_pil_yuzde(100, 2.5) == pytest.approx(2.0)      # yarı hız: iki kat süre, iki kat pil
    assert g.yol_pil_yuzde(100, 10) == pytest.approx(1.0)       # hızlıya pay verilmez


def test_secilen_hiz_g5_ve_eve_donus_hesabina_girer():
    g = GuvenlikKatmani()
    once = g.eve_donus_pil_yuzde(Nokta(x=300, y=0))
    g.baglam.seyir_hizi_m_s = 2.5
    assert g.eve_donus_pil_yuzde(Nokta(x=300, y=0)) == pytest.approx(2 * once)


# ------------------------------------------------------------------ araç ve yönetici

def test_simulator_secilen_hizla_ilerler():
    sim = BasitSimulator(baslangic=havada())
    assert sim.uygula(Hiz(hiz_m_s=10)).basarili
    sim.uygula(Git(hedef=Nokta(x=400, y=0)))
    sim.calistir(sure_s=10)
    assert sim.durum.x_m == pytest.approx(100, abs=0.5)


def test_yonetici_hizi_uygular_hesaplari_gunceller_gorevi_bozmaz():
    y = yonetici()
    y.komut_isle(Git(nokta_adi="park"))
    cevap = y.komut_isle(Hiz(hiz_m_s=8))
    assert cevap.tur == YanitTuru.UYGULANDI and "8 m/s" in cevap.mesaj
    assert y.guvenlik.seyir_hizi() == 8
    assert y.aktif_gorev == Git(nokta_adi="park") and y.arac.durum.mod == Mod.GIT


def test_reddedilen_hiz_uygulanmaz_oneri_evet_ile_uygulanir():
    y = yonetici(model={"eylem": "netlestir", "soru": "?"})
    cevap = y.komut_isle(Hiz(hiz_m_s=12))
    assert cevap.tur == YanitTuru.REDDEDILDI and y.guvenlik.seyir_hizi() == 5
    assert y.bekleyen_oneri() == Hiz(hiz_m_s=10)
    evet = y.metin_isle("evet")
    assert evet.tur == YanitTuru.UYGULANDI and y.guvenlik.seyir_hizi() == 10
    assert evet.mesaj == "Öneri uygulandı: seyir hızı 10 m/s."   # pilot neyi onayladığını görür


def test_bilgi_hiz_su_anki_hizi_ve_sinirlari_soyler():
    y = yonetici()
    y.komut_isle(Hiz(hiz_m_s=7))
    cevap = y.komut_isle(Bilgi(konu="hiz"))
    assert "şu an 7 m/s" in cevap.mesaj and "2 ile 10 m/s" in cevap.mesaj


def test_durum_cevabinda_seyir_hizi_var():
    # "hızın kaç" -> model durum seçti, cevapta hız yoktu (15 Aralık, Fatma'nın denemesi).
    y = yonetici(model={"eylem": "durum"})
    y.komut_isle(Hiz(hiz_m_s=8))
    cevap = y.metin_isle("hızın kaç")
    assert cevap.tur == YanitTuru.BILGI and "pil %100" in cevap.mesaj and cevap.mesaj.endswith("Seyir hızı 8 m/s.")


def test_otopilota_secilen_hiz_yazilir():
    from iha_asistani.guvenlik.kurallar import GuvenlikAyarlari
    assert parametreler(GuvenlikAyarlari())["WPNAV_SPEED"] == 500
    assert parametreler(GuvenlikAyarlari(), 8)["WPNAV_SPEED"] == 800


# ------------------------------------------------------------------ anlama

@pytest.mark.parametrize("cumle, hiz", [
    ("hızını 8 yap", 8), ("Hızını 8 m/s yap", 8), ("hızı 3 m/s olsun", 3),
    ("seyir hızını 6 metre/saniye ayarla", 6), ("hızı 4 m/s'ye düşür", 4), ("hızı 3 metre saniyeye düşür", 3),
])
def test_hizli_yol_hiz_kaliplari(cumle, hiz):
    assert hizli_komut(cumle, havada()) == Hiz(hiz_m_s=hiz)


@pytest.mark.parametrize("cumle", ["hızını 20 km yap", "hızlan", "hızın ne", "8 yap"])
def test_hizli_yol_kalip_disi_hiz_cumleleri_modele_gider(cumle):
    assert hizli_komut(cumle, havada()) is None


def test_sayisiz_hiz_ciktisi_bilgiye_doner():
    # Gemini "hızın kaç" için {"eylem":"hiz"} yazdı (15 Aralık): sayı uydurulmaz, şu anki hız söylenip sorulur.
    assert duz_ciktiyi_komuta_cevir({"eylem": "hiz"}, havada()) == Bilgi(konu="hiz")


def test_model_ciktisi_hiz_komutuna_cevrilir():
    assert duz_ciktiyi_komuta_cevir({"eylem": "hiz", "hiz_m_s": 7, "irtifa_m": 30}, havada()) == Hiz(hiz_m_s=7)


@pytest.mark.parametrize("cumle, neden", [
    ("saniyede 7 metreyle uç", None),
    ("7 m/s ile git", None),
    ("hızını 9 yap", "7 sayısı cümlede geçmiyor"),
    ("saatte 7 km hızla git", "m/s dışında"),
    ("7 yap", "hız sözcüğü yok"),
])
def test_kanit_denetimi_hiz(cumle, neden):
    sonuc = kanit_denetle(cumle, Hiz(hiz_m_s=7))
    assert (sonuc is None) if neden is None else (neden in sonuc)


def test_km_ile_soylenen_hiz_sorulur_arac_hizi_degismez():
    y = yonetici(model={"eylem": "hiz", "hiz_m_s": 20})
    cevap = y.metin_isle("saatte 20 km ile git")
    assert cevap.tur == YanitTuru.SORU and "m/s" in cevap.mesaj and y.guvenlik.seyir_hizi() == 5


# ------------------------------------------------------------------ hız + başka komut aynı cümlede

@pytest.mark.parametrize("cumle, model", [
    # 15 Aralık elle deneme (Qwen): git + hiz_m_s yazdı, hız sessizce düştü.
    ("30 doğuya git hızı 10 m/s olsun", {"eylem": "git", "yon": "dogu", "mesafe_m": 30, "hiz_m_s": 10}),
    # Model hızı hiç yazmasa da cümlede hız sözü var.
    ("hızı 10 m/s ile 20,10 koordinatına git", {"eylem": "git", "hedef_x": 20, "hedef_y": 10}),
    ("parka hızlı git", {"eylem": "git", "nokta_adi": "park"}),
    # Qwen "hızlı" için 10 uydurdu (15 Aralık): soru örneğinde uydurma sayı kullanılmaz.
    ("parka hızlı uç", {"eylem": "git", "nokta_adi": "park", "hiz_m_s": 10}),
])
def test_hiz_ile_hareket_birlikte_istenirse_sorulur_arac_hareket_etmez(cumle, model):
    y = yonetici(model=model)
    once = y.arac.durum
    cevap = y.metin_isle(cumle)
    assert cevap.tur == YanitTuru.SORU and "aynı anda uygulayamıyorum" in cevap.mesaj
    assert y.arac.durum.mod == once.mod and y.guvenlik.seyir_hizi() == 5
    if "10" in cumle and "hiz_m_s" in model:
        assert "hızını 10 m/s yap" in cevap.mesaj
    else:
        assert "10 m/s" not in cevap.mesaj


def test_hizsiz_hareket_ve_yalniz_hiz_etkilenmez():
    assert yonetici(model={"eylem": "git", "nokta_adi": "park"}).metin_isle("parka uç").tur == YanitTuru.UYGULANDI
    y = yonetici(model={"eylem": "hiz", "hiz_m_s": 7})
    assert y.metin_isle("saniyede 7 metreyle uç").tur == YanitTuru.UYGULANDI and y.guvenlik.seyir_hizi() == 7
