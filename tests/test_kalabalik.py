"""Kalabalık alan kuralı (SHT-İHA 2026, Madde 15: kalabalık üstü uçuş yalnız P2 lisansıyla)."""

from iha_asistani.arac import BasitSimulator
from iha_asistani.arac.basit_simulator import Mod
from iha_asistani.arac.konum import EvKonumu
from iha_asistani.guvenlik import KALABALIK, GuvenlikBaglami, GuvenlikKatmani, YasakBolge
from iha_asistani.komutlar import Git, Kalk, Nokta
from iha_asistani.otopilot.senkron import cit_ogeleri
from iha_asistani.web.sunucu import ornek_baglam
from iha_asistani.yonetici import UcusYoneticisi

MEYDAN = YasakBolge(
    "Meydan", (Nokta(x=-40, y=100), Nokta(x=40, y=100), Nokta(x=40, y=160), Nokta(x=-40, y=160)),
    tur=KALABALIK,
)


def havada_yonetici(baglam):
    y = UcusYoneticisi(BasitSimulator(), GuvenlikKatmani(baglam=baglam))
    y.komut_isle(Kalk(irtifa_m=30))
    y.calistir(20)
    return y


def test_kalabalik_alanin_icine_gidilmez_ve_madde_15_soylenir():
    y = havada_yonetici(GuvenlikBaglami(yasak_bolgeler=[MEYDAN]))
    karar = y.guvenlik.denetle(Git(hedef=Nokta(x=0, y=130)), y.arac.durum)
    assert karar.kodlar == ("G3",)
    assert karar.mesaj == ("Hedef Meydan kalabalık alanının içinde. "
                           "Kalabalık üstü uçuş P2 lisansı ister (SHT-İHA 2026, Madde 15).")


def test_kalabalik_alanin_ustunden_gecen_rota_dolastirilir():
    y = havada_yonetici(GuvenlikBaglami(yasak_bolgeler=[MEYDAN]))
    karar = y.guvenlik.denetle(Git(hedef=Nokta(x=0, y=250)), y.arac.durum)
    assert karar.kodlar == ("G4",)
    assert karar.mesaj.startswith("Rota Meydan kalabalık alanından geçiyor.") and "Madde 15" in karar.mesaj
    assert "dolaşan rota öneriyorum" in karar.alternatif


def test_ornek_haritada_carsiya_gitmek_reddedilir():
    y = havada_yonetici(ornek_baglam())
    yanit = y.komut_isle(Git(nokta_adi="çarşı"))
    assert yanit.tur.value == "reddedildi" and "Alphard Çarşı kalabalık alanının içinde" in yanit.mesaj
    assert y.arac.durum.mod != Mod.GIT


def test_diger_bilinen_yerlere_kalabalik_alan_engel_olmaz():
    y = havada_yonetici(ornek_baglam())
    for yer in ("park", "yurt", "fakülte"):
        karar = y.guvenlik.denetle(Git(nokta_adi=yer), y.arac.durum)
        assert not any("kalabalık" in i.mesaj for i in karar.ihlaller), yer


def test_kalabalik_alan_otopilot_citine_de_yazilir():
    baglam = ornek_baglam()
    ogeler = cit_ogeleri(baglam, EvKonumu(enlem=38.491284, boylam=27.705181))
    assert len(ogeler) == sum(len(b.kose_noktalari) for b in baglam.yasak_bolgeler)
    carsi = next(b for b in baglam.yasak_bolgeler if b.tur == KALABALIK)
    assert carsi.ad == "Alphard Çarşı" and "Madde 15" in carsi.kaynak


def test_ornek_bolgelerin_kaynagi_ornek_diye_yazili():
    for b in ornek_baglam().yasak_bolgeler:
        if b.tur != KALABALIK:
            assert b.kaynak.startswith("örnek")
