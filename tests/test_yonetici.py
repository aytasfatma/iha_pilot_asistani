"""Uçuş yöneticisi testleri (sahte dil modeli ile)."""

import json

import pytest

from iha_asistani.anlama import DilModeliHatasi, KomutAnlayici
from iha_asistani.arac import BasitSimulator, Mod
from iha_asistani.guvenlik import GuvenlikBaglami, GuvenlikKatmani, YasakBolge
from iha_asistani.komutlar import Devam, Dur, EveDon, Git, In, Iptal, Kalk, Nokta, Yuksel
from iha_asistani.yonetici import UcusYoneticisi, YanitTuru


class SiraliSahteIstemci:
    """Her çağrıda sıradaki yanıtı döner."""

    def __init__(self, *yanitlar):
        self.yanitlar = list(yanitlar)

    def sohbet(self, model, mesajlar, bicim, secenekler):
        yanit = self.yanitlar.pop(0)
        if isinstance(yanit, Exception):
            raise yanit
        return json.dumps(yanit)


def yonetici_kur(*yanitlar, noktalar=None) -> UcusYoneticisi:
    baglam = GuvenlikBaglami(noktalar=noktalar or {})
    # Kanıt denetimi test_anlama.py'de ayrıca sınanır.
    anlayici = KomutAnlayici(SiraliSahteIstemci(*yanitlar), nokta_adlari=list(baglam.noktalar),
                             kanit_denetimi=False)
    return UcusYoneticisi(BasitSimulator(), GuvenlikKatmani(baglam=baglam), anlayici)


@pytest.fixture
def yon():
    """30 m'de bekleyen araçla yönetici (anlayıcısız)."""
    y = UcusYoneticisi(BasitSimulator(), GuvenlikKatmani())
    y.komut_isle(Kalk(irtifa_m=30))
    y.calistir(20)
    return y


# --------------------------------------------------------- metinden araca

def test_metin_anlasilir_denetlenir_ve_uygulanir():
    y = yonetici_kur({"eylem": "kalk", "irtifa_m": 30}, {"eylem": "git", "yon": "kuzey", "mesafe_m": 100})
    assert y.metin_isle("30 metreye kalk").tur == YanitTuru.UYGULANDI
    y.calistir(20)
    assert y.metin_isle("100 metre kuzeye git").tur == YanitTuru.UYGULANDI
    y.calistir(25)
    d = y.arac.durum
    assert (d.x_m, d.y_m, d.irtifa_m) == pytest.approx((0, 100, 30))


def test_guvensiz_komut_araca_ulasmaz():
    y = yonetici_kur({"eylem": "kalk", "irtifa_m": 500})
    yanit = y.metin_isle("500 metreye kalk")
    assert yanit.tur == YanitTuru.REDDEDILDI and not yanit.basarili
    assert yanit.karar.kodlar == ("G1",) and "120" in yanit.mesaj
    assert not y.arac.durum.havada


def test_anlasilamayan_cumle_hicbir_sey_yapmaz():
    y = yonetici_kur(DilModeliHatasi("Ollama'ya ulaşılamadı."))
    yanit = y.metin_isle("kalk")
    assert yanit.tur == YanitTuru.ANLASILAMADI
    assert not y.arac.durum.havada


def test_netlestir_pilota_soru_sorar_reddet_gerekce_verir():
    y = yonetici_kur({"eylem": "netlestir", "soru": "Ne kadar yükseleyim?"}, {"eylem": "reddet", "gerekce": "Tehlikeli."})
    assert y.metin_isle("yüksel ama").tur == YanitTuru.SORU
    yanit = y.metin_isle("insanların üstüne alçal")
    assert yanit.tur == YanitTuru.MODEL_REDDI and yanit.mesaj == "Tehlikeli."


def test_durum_bilgi_verir():
    y = yonetici_kur({"eylem": "durum"})
    yanit = y.metin_isle("pil ne kadar?")
    assert yanit.tur == YanitTuru.BILGI and "pil %100" in yanit.mesaj


def test_adli_nokta_koordinata_cevrilip_uygulanir():
    y = yonetici_kur({"eylem": "git", "nokta_adi": "kule"}, noktalar={"kule": Nokta(x=40, y=30)})
    y.komut_isle(Kalk(irtifa_m=20))
    y.calistir(15)
    assert y.metin_isle("kuleye git").tur == YanitTuru.UYGULANDI
    y.calistir(15)
    assert (y.arac.durum.x_m, y.arac.durum.y_m) == pytest.approx((40, 30))


def test_olaylar_kaydedilir():
    y = yonetici_kur({"eylem": "kalk", "irtifa_m": 500})
    y.metin_isle("500 metreye kalk")
    olay = y.olaylar[-1]
    assert olay["metin"] == "500 metreye kalk" and olay["tur"] == "reddedildi"
    assert olay["kurallar"] == ["G1"] and olay["komut"] == {"eylem": "kalk", "irtifa_m": 500}
    assert olay["model"] == "qwen2.5:7b" and olay["ham_cikti"] is not None


# ------------------------------------------------- dur / devam / iptal

def test_dur_gorevi_bekletir_devam_surdurur(yon):
    yon.komut_isle(Git(hedef=Nokta(x=0, y=100)))
    yon.calistir(4)
    assert yon.komut_isle(Dur()).tur == YanitTuru.UYGULANDI
    assert yon.bekleyen_gorev == Git(hedef=Nokta(x=0, y=100)) and yon.aktif_gorev is None
    yon.calistir(10)
    assert yon.arac.durum.y_m == pytest.approx(20)

    assert yon.komut_isle(Devam()).tur == YanitTuru.UYGULANDI
    assert yon.aktif_gorev is not None and yon.bekleyen_gorev is None
    yon.calistir(20)
    assert yon.arac.durum.y_m == pytest.approx(100)
    assert yon.aktif_gorev is None  # görev bitti


def test_devam_bekleyen_gorevi_yeniden_denetler(yon):
    yon.komut_isle(Git(hedef=Nokta(x=0, y=300)))
    yon.calistir(4)  # (0, 20)
    yon.komut_isle(Dur())
    # Beklerken rotanın üstünde yeni bir yasak bölge (NOTAM) açıldı.
    yon.guvenlik.baglam.yasak_bolgeler.append(
        YasakBolge("NOTAM-7", (Nokta(x=-600, y=100), Nokta(x=600, y=100), Nokta(x=600, y=200), Nokta(x=-600, y=200)))
    )
    yanit = yon.komut_isle(Devam())
    assert yanit.tur == YanitTuru.REDDEDILDI
    assert "Bekleyen görev artık güvenli değil" in yanit.mesaj and "G4" in yanit.karar.kodlar
    yon.calistir(10)
    assert yon.arac.durum.y_m == pytest.approx(20)  # yerinden kıpırdamadı
    assert yon.bekleyen_gorev is not None             # pilot iptal edebilir


def test_yarim_kalan_kalkisa_devam():
    y = UcusYoneticisi(BasitSimulator(), GuvenlikKatmani())
    y.komut_isle(Kalk(irtifa_m=40))
    y.calistir(5)  # 10 m
    y.komut_isle(Dur())
    assert y.komut_isle(Devam()).tur == YanitTuru.UYGULANDI
    y.calistir(20)
    assert y.arac.durum.irtifa_m == pytest.approx(40)


def test_iptal_bekleyen_gorevi_siler(yon):
    yon.komut_isle(Git(hedef=Nokta(x=0, y=100)))
    yon.calistir(4)
    yon.komut_isle(Dur())
    assert yon.komut_isle(Iptal()).tur == YanitTuru.UYGULANDI
    assert yon.bekleyen_gorev is None and yon.aktif_gorev is None
    yanit = yon.komut_isle(Devam())
    assert yanit.tur == YanitTuru.REDDEDILDI and yanit.mesaj == "Devam edilecek bir görev yok."


def test_gorev_yokken_devam_reddedilir(yon):
    assert yon.komut_isle(Devam()).tur == YanitTuru.REDDEDILDI


def test_yerdeyken_dur_g8_ile_reddedilir():
    y = UcusYoneticisi(BasitSimulator(), GuvenlikKatmani())
    yanit = y.komut_isle(Dur())
    assert yanit.tur == YanitTuru.REDDEDILDI and yanit.karar.kodlar == ("G8",)


def test_yeni_gorev_bekleyeni_siler(yon):
    yon.komut_isle(Git(hedef=Nokta(x=0, y=100)))
    yon.calistir(4)
    yon.komut_isle(Dur())
    yon.komut_isle(Git(hedef=Nokta(x=50, y=0)))
    assert yon.bekleyen_gorev is None and yon.aktif_gorev == Git(hedef=Nokta(x=50, y=0))


def test_eve_don_gorevi_yere_inince_biter(yon):
    yon.komut_isle(Git(hedef=Nokta(x=50, y=0)))
    yon.calistir(15)
    yon.komut_isle(EveDon())
    yon.calistir(15)
    assert yon.aktif_gorev == EveDon()  # hâlâ iniyor
    yon.calistir(40)
    assert yon.arac.durum.mod == Mod.YERDE and yon.aktif_gorev is None


def test_inerken_dur_ve_devam(yon):
    yon.komut_isle(In())
    yon.calistir(10)
    yon.komut_isle(Dur())
    assert yon.bekleyen_gorev == In()
    yon.komut_isle(Devam())
    yon.calistir(30)
    assert not yon.arac.durum.havada


def test_yuksel_gorev_sayilmaz(yon):
    yon.komut_isle(Yuksel(miktar_m=10))
    assert yon.aktif_gorev is None
