"""Soru-cevap akışı: sistem soru sorunca pilotun sonraki cümlesi önceki cümleyle birlikte anlaşılır.

Kullanıcının denemesinden: "kalk" -> "Kaç metreye kalkayım?" -> "40" -> sistem yine soruyordu.
"""

import json

from iha_asistani.anlama import KomutAnlayici
from iha_asistani.arac import BasitSimulator
from iha_asistani.guvenlik import GuvenlikKatmani
from iha_asistani.yonetici import UcusYoneticisi, YanitTuru


class SiraliSahte:
    def __init__(self, *yanitlar):
        self.yanitlar = list(yanitlar)
        self.cagrilar = []

    def sohbet(self, model, mesajlar, bicim, secenekler):
        self.cagrilar.append(mesajlar)
        return json.dumps(self.yanitlar.pop(0))


def kur(*yanitlar):
    istemci = SiraliSahte(*yanitlar)
    return UcusYoneticisi(BasitSimulator(), GuvenlikKatmani(), KomutAnlayici(istemci)), istemci


def test_soruya_verilen_cevap_onceki_cumleyle_anlasilir():
    y, istemci = kur({"eylem": "netlestir", "soru": "Kaç metreye kalkayım?"},
                     {"eylem": "kalk", "irtifa_m": 40})
    assert y.metin_isle("kalk").tur == YanitTuru.SORU
    yanit = y.metin_isle("40")
    assert yanit.tur == YanitTuru.UYGULANDI and yanit.mesaj == "40 metreye kalkılıyor."
    # Model ikinci çağrıda önceki cümleyi ve kendi sorusunu da gördü.
    ikinci = istemci.cagrilar[1]
    assert [m["role"] for m in ikinci] == ["system", "user", "assistant", "user"]
    assert ikinci[1]["content"] == "kalk" and "Kaç metreye kalkayım?" in ikinci[2]["content"]
    assert ikinci[3]["content"].startswith("40")


def test_uydurma_yakalanip_sorulunca_da_cevap_anlasilir():
    # Küçük model "kalk" için 30 m uydurur -> kanıt denetimi sorar -> "40" ile tamamlanır.
    y, _ = kur({"eylem": "kalk", "irtifa_m": 30}, {"eylem": "kalk", "irtifa_m": 40})
    assert y.metin_isle("kalk").mesaj == "Kaç metreye kalkayım?"
    assert y.metin_isle("40").tur == YanitTuru.UYGULANDI


def test_cevapta_baska_sayi_uydurulursa_yine_yakalanir():
    y, _ = kur({"eylem": "netlestir", "soru": "Kaç metreye kalkayım?"}, {"eylem": "kalk", "irtifa_m": 50})
    y.metin_isle("kalk")
    assert y.metin_isle("40").tur == YanitTuru.SORU  # 50 ne "kalk" ne "40" içinde var


def test_soru_yerine_yeni_komut_verilirse_o_uygulanir_ve_soru_kapanir():
    y, istemci = kur({"eylem": "netlestir", "soru": "Kaç metreye kalkayım?"},
                     {"eylem": "durum"},
                     {"eylem": "durum"})
    y.metin_isle("kalk")
    assert y.metin_isle("pil ne kadar?").tur == YanitTuru.BILGI
    assert y.acik_soru() is None
    y.metin_isle("pil ne kadar?")
    assert [m["role"] for m in istemci.cagrilar[2]] == ["system", "user"]  # bağlam artık yok


def test_soru_60_saniye_sonra_unutulur():
    y, istemci = kur({"eylem": "netlestir", "soru": "Kaç metreye kalkayım?"}, {"eylem": "durum"})
    y.metin_isle("kalk")
    y.calistir(61)
    y.metin_isle("pil ne kadar?")
    assert [m["role"] for m in istemci.cagrilar[1]] == ["system", "user"]


def test_ust_uste_sorularda_cumleler_birikir():
    y, istemci = kur({"eylem": "netlestir", "soru": "Kaç metreye kalkayım?"},
                     {"eylem": "netlestir", "soru": "Anlamadım, kaç metre?"},
                     {"eylem": "kalk", "irtifa_m": 40})
    y.metin_isle("kalk")
    y.metin_isle("şey")
    assert y.metin_isle("40").tur == YanitTuru.UYGULANDI
    assert istemci.cagrilar[2][1]["content"] == "kalk şey"
