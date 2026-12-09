"""Hızlı yol: kalıbı tam tutan basit komutlar modelsiz çözülür; şüpheli her cümle modele kalır."""

import pytest

from iha_asistani.anlama import KomutAnlayici
from iha_asistani.anlama.hizli_yol import hizli_komut
from iha_asistani.arac import AracDurumu, Mod
from iha_asistani.komutlar import Alcal, Devam, Durum, Git, Kalk, Nokta, Yuksel

YERDE = AracDurumu()
HAVADA = AracDurumu(irtifa_m=30, havada=True, mod=Mod.BEKLE, hedef_irtifa_m=30)
YERLER = ["fakülte", "park", "yurt", "çarşı", "kavşak"]


def hk(metin, arac=HAVADA, varsayilan=30):
    return hizli_komut(metin, arac, YERLER, varsayilan)


@pytest.mark.parametrize("metin, arac, beklenen", [
    # Pilotun gerçek cümleleri (deneyler/kullanim_seti.json)
    ("10 metre ayaga kalk", YERDE, Kalk(irtifa_m=10)),
    ("30 metreye kalk", YERDE, Kalk(irtifa_m=30)),
    ("50 metre ayağa kaldırır mısın", YERDE, Kalk(irtifa_m=50)),
    ("50 metre kalkış sağla", YERDE, Kalk(irtifa_m=50)),
    ("ayağa kaldır", YERDE, Kalk(irtifa_m=30)),                    # ekrandaki varsayılan
    ("drone havaya kaldırır mısın", YERDE, Kalk(irtifa_m=30)),
    ("kalk", YERDE, Kalk(irtifa_m=30)),
    ("parka git", HAVADA, Git(nokta_adi="park")),
    ("yurda git", HAVADA, Git(nokta_adi="yurt")),
    ("yurta gidiş sağla", HAVADA, Git(nokta_adi="yurt")),
    ("yurda gidiş sağlansın", HAVADA, Git(nokta_adi="yurt")),
    ("kavşaka git", HAVADA, Git(nokta_adi="kavşak")),
    ("fakülteye git", HAVADA, Git(nokta_adi="fakülte")),
    ("10,10 git", HAVADA, Git(hedef=Nokta(x=10, y=10))),
    ("100,200 komutuna git", HAVADA, Git(hedef=Nokta(x=100, y=200))),
    ("doğu 150 kuzey 100 noktasına git", HAVADA, Git(hedef=Nokta(x=150, y=100))),
    # Diğer kalıplar
    ("141, -33 noktasına git", HAVADA, Git(hedef=Nokta(x=141, y=-33))),
    ("batı 50 güney 20 noktasına git", HAVADA, Git(hedef=Nokta(x=-50, y=-20))),
    ("40 metreye çık", HAVADA, Yuksel(hedef_irtifa_m=40)),
    ("20 metre daha yüksel", HAVADA, Yuksel(miktar_m=20)),
    ("10 metre alçal", HAVADA, Alcal(miktar_m=10)),
    ("40 metreye kalk", HAVADA, Yuksel(hedef_irtifa_m=40)),        # havadayken kalk = o irtifaya çık
    ("neredesin", HAVADA, Durum()),
    ("pil durumu nedir", YERDE, Durum()),
    ("devam et", HAVADA, Devam()),
])
def test_kalibi_tutan_cumle_kuralla_cozulur(metin, arac, beklenen):
    assert hk(metin, arac) == beklenen


@pytest.mark.parametrize("metin, arac", [
    # Olumsuz: asla komut olmamalı
    ("kalkma", YERDE), ("kaldırma", YERDE), ("drone kalkmasın", YERDE), ("havalanma", YERDE),
    ("parka gitme", HAVADA), ("gitme", HAVADA),
    # Belirsiz ya da eksik: soruyu model sorar
    ("10", YERDE), ("200,200", HAVADA), ("yurt", HAVADA), ("ayağa kalk", HAVADA),
    ("141 - 33 komutuna git", HAVADA),            # virgülsüz çizgi: eksi mi ayraç mı belli değil
    ("50 metreye in", HAVADA), ("10 metre in", HAVADA),   # "in" iniş de olabilir
    ("kırk metreye kalk", YERDE),                 # yazıyla sayı: modele
    ("kuleye git", HAVADA),                       # bilinmeyen yer
    ("kuleye 50 metre irtifada git", HAVADA),     # fazladan söz
    ("sadece eve dönsün iniş yapmasın", HAVADA), ("evet", HAVADA), ("yap git", HAVADA),
])
def test_suphe_varsa_modele_kalir(metin, arac):
    assert hk(metin, arac) is None


def test_varsayilan_yoksa_yukseksiz_kalkis_modele_kalir():
    assert hizli_komut("kalk", YERDE, YERLER, None) is None
    assert hizli_komut("40 metreye kalk", YERDE, YERLER, None) == Kalk(irtifa_m=40)


def test_iki_yere_uyan_kelime_modele_kalir():
    assert hizli_komut("parkura git", HAVADA, ["park", "parkur"], 30) is None   # iki yere de uyar
    assert hizli_komut("parka git", HAVADA, ["park", "parke"], 30) == Git(nokta_adi="park")


class ModelCagrilmamali:
    def sohbet(self, *a):
        raise AssertionError("hızlı yolda model çağrılmamalı")


def test_anlayici_hizli_yolda_modeli_cagirmaz():
    a = KomutAnlayici(ModelCagrilmamali(), nokta_adlari=YERLER, hizli_yol=True)
    s = a.anla("yurda git", HAVADA)
    assert s.komut == Git(nokta_adi="yurt") and s.hizli_yol and s.model == "kural" and s.ham_cikti is None
    k = a.anla("ayağa kaldır", YERDE, varsayilan_kalkis_m=30)
    assert k.komut == Kalk(irtifa_m=30) and k.varsayilan_kullanildi


def test_soru_cevap_sirasinda_hizli_yol_kullanilmaz():
    from iha_asistani.anlama.komut_anlayici import AcikSoru

    class Sahte:
        def sohbet(self, *a):
            return '{"eylem":"kalk","irtifa_m":40}'

    a = KomutAnlayici(Sahte(), hizli_yol=True)
    s = a.anla("40 metreye kalk", YERDE, onceki=AcikSoru("kalk", "Kaç metreye kalkayım?"))
    assert not s.hizli_yol and s.komut == Kalk(irtifa_m=40)


def test_hizli_yol_kapatilabilir():
    class Sahte:
        cagrildi = False

        def sohbet(self, *a):
            Sahte.cagrildi = True
            return '{"eylem":"git","nokta_adi":"yurt"}'

    s = KomutAnlayici(Sahte(), nokta_adlari=YERLER, hizli_yol=False).anla("yurda git", HAVADA)
    assert Sahte.cagrildi and not s.hizli_yol


# ------------------------------------------- kod incelemesi (9 Aralık) ile bulunan gevşek eşleşmeler

@pytest.mark.parametrize("metin, arac", [
    ("paraşüte git", HAVADA),       # "par" gövdesi park sanıyordu
    ("kaldırıma", YERDE), ("uçurtma", YERDE), ("kalkan", YERDE),   # kalkış fiili değil
])
def test_benzer_kelimeler_komut_sayilmaz(metin, arac):
    assert hk(metin, arac) is None


@pytest.mark.parametrize("metin", ["kavşağa git", "kavşaka git", "yurda git", "yurta git"])
def test_unsuz_yumusamasi_taninir(metin):
    assert hk(metin) is not None


def test_yerdeyken_hedef_yukseklik_yukselme_olur():
    # Güvenlik "araç yerde" der ve "40 metreye kalkayım mı?" diye önerir (10 Aralık kararı).
    assert hk("40 metreye çık", YERDE) == Yuksel(hedef_irtifa_m=40)
    assert hk("40 metreye alçal", YERDE) is None
