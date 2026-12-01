"""Acil komutlar için hızlı yol: "dur", "in", "eve dön", "iptal" modele sorulmadan uygulanır."""

import pytest
from fastapi.testclient import TestClient

from iha_asistani.anlama import KomutAnlayici
from iha_asistani.anlama.komut_anlayici import acil_komut
from iha_asistani.arac import AracDurumu, BasitSimulator, Mod
from iha_asistani.guvenlik import GuvenlikKatmani
from iha_asistani.kayit.rapor import rapor_olustur
from iha_asistani.komutlar import Dur, EveDon, Git, In, Iptal, Kalk, Nokta
from iha_asistani.web.sunucu import ornek_baglam, uygulama_olustur
from iha_asistani.yonetici import UcusYoneticisi
from tests.test_web import sunucu_kur


class ModelCagrilmamali:
    """Hızlı yolda model hiç çağrılmamalı; çağrılırsa test düşer."""

    def __init__(self):
        self.cagri = 0

    def sohbet(self, *a, **k):
        self.cagri += 1
        raise AssertionError("model çağrıldı")


HAVADA = AracDurumu(irtifa_m=30, havada=True, mod=Mod.GIT, hedef_irtifa_m=30)


@pytest.mark.parametrize("cumle, sinif", [
    ("dur", Dur), ("Dur!", Dur), ("DUR DUR DUR", Dur), ("hemen dur", Dur), ("dur, dur.", Dur),
    ("olduğun yerde dur", Dur), ("Durdur", Dur), ("stop", Dur),
    ("in", In), ("hemen in!", In), ("olduğun yere in", In), ("iniş yap", In),
    ("eve dön", EveDon), ("Eve dön!", EveDon), ("acil eve dön", EveDon), ("eve geri dön", EveDon),
    ("iptal", Iptal), ("iptal et", Iptal), ("vazgeç", Iptal), ("görevi iptal et", Iptal),
])
def test_acil_sozler_taninir(cumle, sinif):
    assert isinstance(acil_komut(cumle), sinif)


@pytest.mark.parametrize("cumle", [
    "dur sonra parka git", "10 metre in", "20 metreye in", "eve dön ve 50 metreye çık",
    "durum ne", "durum", "pil ne kadar", "dur bakalım ne oluyor", "parka in", "inişe geç",
    "evet", "", "   ", "dön", "eve",
])
def test_baska_bir_sey_iceren_cumle_modele_gider(cumle):
    assert acil_komut(cumle) is None


def test_hizli_yolda_model_cagrilmaz_ve_cok_hizli():
    istemci = ModelCagrilmamali()
    s = KomutAnlayici(istemci).anla("hemen dur!", HAVADA)
    assert istemci.cagri == 0
    assert isinstance(s.komut, Dur) and s.hizli_yol and s.model == "hızlı yol"
    assert s.sure_s < 0.05


def test_hizli_yol_internet_yokken_de_calisir():
    # Model servisine hiç gidilmediği için bağlantı hatası da olmaz.
    s = KomutAnlayici(ModelCagrilmamali()).anla("eve dön", HAVADA)
    assert isinstance(s.komut, EveDon) and not s.baglanti_hatasi and not s.yedege_gecildi


def test_hizli_yol_guvenlik_denetimini_atlamaz():
    y = UcusYoneticisi(BasitSimulator(), GuvenlikKatmani(baglam=ornek_baglam()), KomutAnlayici(ModelCagrilmamali()))
    yanit = y.metin_isle("in")          # araç yerde
    assert yanit.tur.value == "reddedildi"
    assert y.olaylar[-1]["hizli_yol"] is True


def test_ucarken_dur_hemen_uygulanir_ve_kayda_gecer():
    y = UcusYoneticisi(BasitSimulator(), GuvenlikKatmani(baglam=ornek_baglam()), KomutAnlayici(ModelCagrilmamali()))
    y.komut_isle(Kalk(irtifa_m=30))
    y.calistir(20)
    y.komut_isle(Git(hedef=Nokta(x=0, y=-200)))
    y.calistir(5)
    yanit = y.metin_isle("dur dur!")
    assert yanit.tur.value == "uygulandi" and y.arac.durum.mod == Mod.BEKLE
    olay = y.olaylar[-1]
    assert olay["hizli_yol"] is True and olay["model"] == "hızlı yol"


def test_pilot_ekrani_hizli_yolu_bildirir():
    sunucu = sunucu_kur()        # sahte modele hiç yanıt verilmedi: çağrılırsa hata olur
    with TestClient(uygulama_olustur(sunucu)) as istemci:
        cevap = istemci.post("/api/komut", json={"metin": "iptal"}).json()
    assert cevap["hizli_yol"] is True and cevap["model"] == "hızlı yol"


def test_raporda_hizli_yol_sayilir_model_suresine_katilmaz():
    satirlar = [
        {"tur": "oturum"},
        {"tur": "komut", "kaynak": "pilot", "metin": "dur", "model_sure_s": 0.0, "hizli_yol": True, "sonuc": "uygulandi"},
        {"tur": "komut", "kaynak": "pilot", "metin": "parka git", "model_sure_s": 2.0, "sonuc": "uygulandi"},
    ]
    r = rapor_olustur(satirlar)
    assert r["komutlar"]["hizli_yol"] == 1
    assert r["komutlar"]["model_sure_ortanca_s"] == 2.0
