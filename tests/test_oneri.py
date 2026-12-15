"""Öneri (onarım): güvenlik reddedince düzeltilmiş komut önerilir; pilot "evet" derse uygulanır."""

import pytest

from iha_asistani.arac import AracDurumu, BasitSimulator, Mod
from iha_asistani.guvenlik import Bina, GuvenlikBaglami, GuvenlikKatmani, YasakBolge
from iha_asistani.komutlar import Alcal, Git, Kalk, Nokta, Yuksel
from iha_asistani.yonetici import UcusYoneticisi, YanitTuru
from iha_asistani.yonetici.ucus_yoneticisi import onay_cevabi

YERDE = AracDurumu()
HAVADA = AracDurumu(irtifa_m=30, havada=True, mod=Mod.BEKLE, hedef_irtifa_m=30)


class SabitBina:
    def __init__(self, bina):
        self.bina = bina

    def rotadaki_en_yuksek_bina(self, a, b):
        return self.bina


@pytest.mark.parametrize("komut, arac, oneri", [
    (Kalk(irtifa_m=500), YERDE, Kalk(irtifa_m=120)),
    (Kalk(irtifa_m=5), YERDE, Kalk(irtifa_m=10)),
    (Yuksel(miktar_m=100), HAVADA, Yuksel(hedef_irtifa_m=120)),
    (Alcal(miktar_m=25), HAVADA, Alcal(hedef_irtifa_m=10)),
    (Git(hedef=Nokta(x=0, y=50), irtifa_m=200), HAVADA, Git(hedef=Nokta(x=0, y=50), irtifa_m=120)),
    (Git(hedef=Nokta(x=0, y=640)), HAVADA, Git(hedef=Nokta(x=0, y=499))),
    (Git(hedef=Nokta(x=0, y=640), irtifa_m=200), HAVADA, Git(hedef=Nokta(x=0, y=499), irtifa_m=120)),
])
def test_duzeltilebilir_ihlallerde_oneri_uretilir(komut, arac, oneri):
    katman = GuvenlikKatmani()
    karar = katman.denetle(komut, arac)
    assert not karar.izin and karar.oneri_komutu == oneri
    assert katman.denetle(oneri, arac).izin  # öneri gerçekten güvenli


def test_bina_icin_irtifa_onerilir():
    katman = GuvenlikKatmani(baglam=GuvenlikBaglami(bina_kaynagi=SabitBina(Bina("Rektörlük", 62))))
    karar = katman.denetle(Git(hedef=Nokta(x=0, y=100), irtifa_m=40), HAVADA)
    # Araç 30 m'de: yola çıkmadan önce yükselmeli.
    assert karar.kodlar == ("G9",) and karar.oneri_komutu == Yuksel(hedef_irtifa_m=72)


def test_cok_yuksek_binada_oneri_yok():
    katman = GuvenlikKatmani(baglam=GuvenlikBaglami(bina_kaynagi=SabitBina(Bina("Anten", 150))))
    assert katman.denetle(Git(hedef=Nokta(x=0, y=100)), HAVADA).oneri_komutu is None


@pytest.mark.parametrize("komut, arac", [
    (Git(hedef=Nokta(x=0, y=200)), HAVADA),                 # G3 yasak bölge: pilot seçmeli
    (Kalk(irtifa_m=30), HAVADA),                             # G8 durum
    (Git(nokta_adi="yok_boyle_yer"), HAVADA),                # G10
])
def test_pilotun_secmesi_gerekenlerde_oneri_yok(komut, arac):
    katman = GuvenlikKatmani(baglam=GuvenlikBaglami(yasak_bolgeler=[
        YasakBolge("NOTAM", (Nokta(x=-50, y=150), Nokta(x=50, y=150), Nokta(x=50, y=250), Nokta(x=-50, y=250)))]))
    assert katman.denetle(komut, arac).oneri_komutu is None


def test_pil_yetmezse_oneri_yok():
    arac = AracDurumu(irtifa_m=30, havada=True, mod=Mod.BEKLE, pil_yuzde=21)
    assert GuvenlikKatmani().denetle(Git(hedef=Nokta(x=0, y=640)), arac).oneri_komutu is None


def test_izinli_kararda_oneri_yok():
    assert GuvenlikKatmani().denetle(Kalk(irtifa_m=30), YERDE).oneri_komutu is None


# ------------------------------------------------------------ yönetici: evet / hayır

@pytest.mark.parametrize("metin, beklenen", [
    ("evet", True), ("Evet!", True), ("tamam", True), ("olur", True), ("evet, uygula", True),
    ("hayır", False), ("gerek yok", False),
    # Acil sözler onay cevabı sayılmaz: pilot görevi iptal etmek istiyor olabilir.
    ("iptal", None), ("Vazgeç", None),
    ("kuleye git", None), ("evet ama kuleye git", None),
])
def test_onay_cevabi(metin, beklenen):
    assert onay_cevabi(metin) is beklenen


class ModelCagrilmamali:
    def sohbet(self, *a):
        raise AssertionError("onay cevabı modele gitmemeli")


def yonetici():
    from iha_asistani.anlama import KomutAnlayici
    return UcusYoneticisi(BasitSimulator(), GuvenlikKatmani(), KomutAnlayici(ModelCagrilmamali()))


def test_evet_onerilen_komutu_uygular():
    y = yonetici()
    red = y.komut_isle(Kalk(irtifa_m=500))
    assert red.tur == YanitTuru.REDDEDILDI and y.bekleyen_oneri() == Kalk(irtifa_m=120)
    yanit = y.metin_isle("evet")
    assert yanit.tur == YanitTuru.UYGULANDI and yanit.mesaj == "Öneri uygulandı: 120 metreye kalkılıyor."
    assert y.bekleyen_oneri() is None and y.olaylar[-1]["oneri_cevabi"] == "evet"


def test_hayir_oneriyi_iptal_eder():
    y = yonetici()
    y.komut_isle(Kalk(irtifa_m=500))
    yanit = y.metin_isle("hayır")
    assert yanit.tur == YanitTuru.BILGI and not y.arac.durum.havada and y.bekleyen_oneri() is None


def test_baska_komut_gelince_oneri_duser():
    y = yonetici()
    y.komut_isle(Kalk(irtifa_m=500))
    y.komut_isle(Kalk(irtifa_m=20))
    assert y.bekleyen_oneri() is None


def test_oneri_60_saniye_sonra_duser():
    y = yonetici()
    y.komut_isle(Kalk(irtifa_m=20))
    y.calistir(12)
    y.komut_isle(Yuksel(miktar_m=200))
    assert y.bekleyen_oneri() is not None
    y.calistir(61)
    assert y.bekleyen_oneri() is None


def test_oneri_uygulanirken_yeniden_denetlenir():
    y = yonetici()
    y.komut_isle(Kalk(irtifa_m=500))
    y.arac.pil_ayarla(10)  # bu arada pil düştü: kalkış artık G6'ya takılır
    yanit = y.metin_isle("evet")
    assert yanit.tur == YanitTuru.REDDEDILDI and "G6" in yanit.karar.kodlar


def test_web_oneri_dugmesi_bilgisi():
    from fastapi.testclient import TestClient

    from iha_asistani.web.sunucu import uygulama_olustur
    from tests.test_web import sunucu_kur
    sunucu = sunucu_kur()
    with TestClient(uygulama_olustur(sunucu)) as istemci:
        y = istemci.post("/api/dogrudan", json={"eylem": "kalk", "irtifa_m": 500}).json()
        assert y["oneri_var"] is True
        y = istemci.post("/api/komut", json={"metin": "evet"}).json()
    assert y["tur"] == "uygulandi" and y["mesaj"] == "Öneri uygulandı: 120 metreye kalkılıyor."


def test_oneri_beklerken_iptal_gorevi_iptal_eder():
    """'iptal' öneriye 'hayır' sayılıp yutulmamalı: acil komut olarak görevi iptal etmeli."""
    y = yonetici()
    y.komut_isle(Kalk(irtifa_m=30))
    y.calistir(16)
    assert y.komut_isle(Git(hedef=Nokta(x=0, y=300))).basarili
    y.calistir(2)
    assert y.komut_isle(Yuksel(miktar_m=500)).tur == YanitTuru.REDDEDILDI and y.bekleyen_oneri() is not None
    yanit = y.metin_isle("iptal")
    assert yanit.tur == YanitTuru.UYGULANDI
    assert y.aktif_gorev is None and y.arac.durum.mod == Mod.BEKLE and y.bekleyen_oneri() is None


# ----------------------------------------------------- G4: yasak bölgeyi dolaşan rota

NOTAM = YasakBolge("NOTAM", (Nokta(x=-50, y=150), Nokta(x=50, y=150), Nokta(x=50, y=250), Nokta(x=-50, y=250)))


def g4_yonetici():
    from iha_asistani.anlama import KomutAnlayici
    sim = BasitSimulator()
    y = UcusYoneticisi(sim, GuvenlikKatmani(baglam=GuvenlikBaglami(yasak_bolgeler=[NOTAM])),
                       KomutAnlayici(ModelCagrilmamali()))
    y.komut_isle(Kalk(irtifa_m=30))
    y.calistir(20)
    return y


def test_g4_dolasan_rota_onerilir_ve_ilk_ayak_guvenli():
    katman = GuvenlikKatmani(baglam=GuvenlikBaglami(yasak_bolgeler=[NOTAM]))
    karar = katman.denetle(Git(hedef=Nokta(x=0, y=350)), HAVADA)
    assert karar.kodlar == ("G4",)
    assert isinstance(karar.oneri_komutu, Git) and karar.oneri_sonraki
    assert karar.oneri_sonraki[-1] == Git(hedef=Nokta(x=0, y=350))   # son ayak asıl hedef
    assert katman.denetle(karar.oneri_komutu, HAVADA).izin


def test_g4_evet_deyince_rota_sonuna_kadar_uculur():
    y = g4_yonetici()
    assert y.komut_isle(Git(hedef=Nokta(x=0, y=350))).tur == YanitTuru.REDDEDILDI
    oneri, reddedilen, sonraki = y.bekleyen_oneri_rotasi()
    assert reddedilen == Git(hedef=Nokta(x=0, y=350)) and sonraki
    yanit = y.oneri_cevabi("evet")
    assert yanit.tur == YanitTuru.UYGULANDI and "dolaşan rota" in yanit.mesaj
    olaylar = []
    for _ in range(200):
        y.calistir(1)
        olaylar += [o["olay"] for o in y.gorev_olaylarini_al()]
        if "hedefe_varildi" in olaylar:
            break
    d = y.arac.durum
    assert "ara_noktaya_varildi" in olaylar and "hedefe_varildi" in olaylar
    assert abs(d.x_m - 0) < 2 and abs(d.y_m - 350) < 2 and not y.rota_kalan
    # Rota hiçbir zaman yasak bölgeye girmedi: her ayak kayda "rota" kaynağıyla geçti ve uygulandı.
    ayaklar = [o for o in y.olaylar if o["kaynak"] == "rota"]
    assert ayaklar and all(o["tur"] == "uygulandi" for o in ayaklar)


def test_g4_rota_yeni_komutla_birakilir_dur_ile_birakilmaz():
    from iha_asistani.komutlar import Dur, Devam, EveDon
    y = g4_yonetici()
    y.komut_isle(Git(hedef=Nokta(x=0, y=350)))
    y.oneri_cevabi("evet")
    assert y.rota_kalan
    y.calistir(2)
    y.komut_isle(Dur())
    assert y.rota_kalan                       # duraklatma rotayı silmez
    y.calistir(5)
    assert y.rota_kalan and y.arac.durum.mod == Mod.BEKLE   # beklerken sıradaki ayak verilmez
    y.komut_isle(Devam())
    y.komut_isle(EveDon())
    assert not y.rota_kalan                   # yeni görev rotayı bırakır


# ------------------------------------------- takip cümleleri (9 Aralık, gerçek kullanımdan)

@pytest.mark.parametrize("metin, beklenen", [
    # Öneriyi onaylayan takip cümleleri (pilotun 4 Aralık'ta yazdıkları dahil)
    ("yapar mısın", True), ("uygular mısın", True), ("önerdiğin", True),
    ("önerdiğin rotaya gider misin", True), ("önerini uygula", True), ("dediğin gibi yap", True),
    ("güvenli rotayı uygula", True), ("kabul ediyorum", True), ("evet lütfen", True), ("tamam yap", True),
    # Olumsuzları ret
    ("uygulama", False), ("önerdiğin rotaya gitme", False), ("öneriyi uygulama", False), ("olmaz", False),
    ("önerdiğin rota yanlış", False),
    # Başka bir şey içeren ya da acil cümle onay sayılmaz
    ("parka git", None), ("yap git", None), ("dur", None), ("in", None),
    ("141 - 33 komutuna gider misin", None), ("verdiğim koordinata gider misin", None),
])
def test_onay_cevabi_takip_cumleleri(metin, beklenen):
    assert onay_cevabi(metin) is beklenen


@pytest.mark.parametrize("metin", ["yapar mısın", "önerdiğin rotaya gider misin", "güvenli rotayı uygula"])
def test_takip_cumlesi_oneriyi_modele_sormadan_uygular(metin):
    y = yonetici()
    y.komut_isle(Kalk(irtifa_m=500))
    yanit = y.metin_isle(metin)
    assert yanit.tur == YanitTuru.UYGULANDI and yanit.mesaj == "Öneri uygulandı: 120 metreye kalkılıyor."


def test_olumsuz_takip_cumlesi_oneriyi_dusurur():
    y = yonetici()
    y.komut_isle(Kalk(irtifa_m=500))
    yanit = y.metin_isle("önerdiğin rotaya gitme")
    assert yanit.tur == YanitTuru.BILGI and not y.arac.durum.havada and y.bekleyen_oneri() is None


@pytest.mark.parametrize("metin", ["uygula", "önerdiğin rotaya gider misin", "yapar mısın"])
def test_oneri_yokken_takip_cumlesi_acikca_soylenir(metin):
    from iha_asistani.yonetici.ucus_yoneticisi import ONERI_YOK
    y = yonetici()                                 # model çağrılırsa test düşer
    yanit = y.metin_isle(metin)
    assert yanit.tur == YanitTuru.BILGI and yanit.mesaj == ONERI_YOK
    assert y.olaylar[-1]["oneri_cevabi"] == "oneri_yok"


def test_oneri_yokken_yalin_evet_modele_gider():
    # "evet / tamam" başka bir soruya cevap ya da "anladım" olabilir: kısa yol yalnız açık göndermede.
    from iha_asistani.anlama import KomutAnlayici

    class Sahte:
        cagrildi = False

        def sohbet(self, *a):
            Sahte.cagrildi = True
            return '{"eylem":"netlestir","soru":"Ne yapmamı istiyorsunuz?"}'

    y = UcusYoneticisi(BasitSimulator(), GuvenlikKatmani(), KomutAnlayici(Sahte()))
    assert y.metin_isle("tamam").tur == YanitTuru.SORU and Sahte.cagrildi


def test_o_ile_baslayan_yer_adi_oneri_onayi_sayilmaz():
    # "o" zamiri kökten eşleşince "otoparka uç" bekleyen öneriyi onaylıyordu (kod incelemesi, 9 Aralık)
    assert onay_cevabi("otoparka uç") is None and onay_cevabi("oraya git") is None
    assert onay_cevabi("o zaman öyle yap") is True and onay_cevabi("bunu yap") is True
