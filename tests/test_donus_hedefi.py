"""'Eve dön' gerçekte nereye gidiyor? ArduPilot RTL evle güvenli iniş noktalarının en yakınına
gider (O2 toplanma noktaları, RALLY_INCL_HOME=1). Pilota bunun söylenmesi (D2 SITL bulgusu)."""

import math

from iha_asistani.arac import BasitSimulator, Mod
from iha_asistani.arac.basit_simulator import UygulamaSonucu
from iha_asistani.guvenlik import GuvenlikKatmani, HavaDurumu
from iha_asistani.izleyici import SurekliIzleyici
from iha_asistani.komutlar import EveDon, Git, Kalk, Nokta
from iha_asistani.web.sunucu import ornek_baglam
from iha_asistani.yonetici import UcusYoneticisi

PARK = Nokta(x=-135, y=116)


class RallyliSimulator(BasitSimulator):
    """ArduPilot gibi: eve dönüşte evle toplanma noktalarının en yakınına gider."""

    toplanma_noktalarina_doner = True
    toplanma_noktalari = (PARK,)

    def _eve_don(self) -> UygulamaSonucu:
        sonuc = super()._eve_don()
        d = self._durum
        if sonuc.basarili:
            d.hedef = min((Nokta(x=0.0, y=0.0), *self.toplanma_noktalari),
                          key=lambda n: math.hypot(n.x - d.x_m, n.y - d.y_m))
        return sonuc


def kur(sim, hedef):
    y = UcusYoneticisi(sim, GuvenlikKatmani(baglam=ornek_baglam()))
    y.komut_isle(Kalk(irtifa_m=30))
    y.calistir(15)
    assert y.komut_isle(Git(hedef=hedef)).basarili
    y.calistir(math.hypot(hedef.x, hedef.y) / 5 + 3)
    y.gorev_olaylarini_al()
    return y


def test_basit_simulatorde_her_zaman_ev():
    y = kur(BasitSimulator(), Nokta(x=-120, y=100))
    assert y.donus_hedefi() == (Nokta(x=0, y=0), None)
    assert y.komut_isle(EveDon()).mesaj == "Eve dönülüyor; varınca inilecek."


def test_park_daha_yakinsa_pilota_park_soylenir():
    y = kur(RallyliSimulator(), Nokta(x=-120, y=100))
    hedef, ad = y.donus_hedefi()
    assert hedef == PARK and ad == "park (-135, 116)"
    mesaj = y.komut_isle(EveDon()).mesaj
    assert "park (-135, 116)" in mesaj and "ev daha uzakta" in mesaj


def test_parka_varis_ve_inis_olaylari():
    y = kur(RallyliSimulator(), Nokta(x=-120, y=100))
    y.komut_isle(EveDon())
    y.calistir(60)
    olaylar = y.gorev_olaylarini_al()
    assert [o["olay"] for o in olaylar] == ["inis_noktasina_varildi", "inis_tamam"]
    assert "park (-135, 116)" in olaylar[0]["mesaj"]
    assert olaylar[1]["mesaj"] == "Güvenli iniş noktasına dönüş ve iniş tamamlandı: park (-135, 116). Araç yerde."


def test_ev_daha_yakinsa_eve_donulur_der():
    y = kur(RallyliSimulator(), Nokta(x=60, y=-40))
    assert y.donus_hedefi()[1] is None
    assert y.komut_isle(EveDon()).mesaj == "Eve dönülüyor; varınca inilecek."
    y.calistir(60)
    assert [o["olay"] for o in y.gorev_olaylarini_al()] == ["eve_varildi", "inis_tamam"]


def test_s3_uyarisi_gercek_donus_yerini_soyler():
    sim = RallyliSimulator()
    y = kur(sim, Nokta(x=-120, y=100))
    izl = SurekliIzleyici(y)
    y.guvenlik.baglam.hava = HavaDurumu(ruzgar_kt=26)
    (u,) = izl.kontrol_et(zorla=True)
    assert u.kod == "S3" and "park (-135, 116)" in u.mesaj
    assert sim.durum.mod == Mod.EVE_DON and sim.durum.hedef == PARK
