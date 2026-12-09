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


# ------------------------------------------- varsayılan kalkış yüksekliği (30 m)

from iha_asistani.anlama.komut_anlayici import kalkis_niyeti  # noqa: E402
from iha_asistani.arac import AracDurumu  # noqa: E402
from iha_asistani.komutlar import Kalk, Netlestir  # noqa: E402

YERDE = AracDurumu()


def anla(metin, cikti, varsayilan=30.0):
    istemci = SiraliSahte(cikti)
    return KomutAnlayici(istemci).anla(metin, YERDE, varsayilan_kalkis_m=varsayilan), istemci


def test_yukseklik_soylenmezse_varsayilan_kullanilir():
    s, istemci = anla("kalk", {"eylem": "kalk"})  # model yüksekliği boş bıraktı
    assert s.komut == Kalk(irtifa_m=30) and s.varsayilan_kullanildi
    assert "varsayılan 30 metreyi" in istemci.cagrilar[0][0]["content"]  # modele söylendi


def test_model_kendi_sayisini_yazarsa_yerine_varsayilan_gecer():
    s, _ = anla("havalan", {"eylem": "kalk", "irtifa_m": 50})
    assert s.komut == Kalk(irtifa_m=30) and s.varsayilan_kullanildi


def test_soylenen_yukseklik_varsayilandan_once_gelir():
    s, _ = anla("40 metreye kalk", {"eylem": "kalk", "irtifa_m": 40})
    assert s.komut == Kalk(irtifa_m=40) and not s.varsayilan_kullanildi


def test_soylenen_sayi_degistirilirse_yine_sorulur():
    s, _ = anla("40 metreye kalk", {"eylem": "kalk", "irtifa_m": 400})
    assert s.komut == Netlestir(soru="Kaç metreye kalkayım?")


def test_uydurma_kalkis_varsayilanla_gercek_kalkisa_donusmez():
    # Qwen "tamam" için kalkış uydurmuştu: cümlede kalkış yok, varsayılan kullanılmaz.
    for cikti in ({"eylem": "kalk"}, {"eylem": "kalk", "irtifa_m": 30}):
        s, _ = anla("tamam", cikti)
        assert not s.varsayilan_kullanildi and (s.komut is None or s.komut.eylem != "kalk")


def test_varsayilan_yoksa_eski_davranis():
    s, istemci = anla("kalk", {"eylem": "kalk", "irtifa_m": 30}, varsayilan=None)
    assert s.komut == Netlestir(soru="Kaç metreye kalkayım?")
    assert "varsayılan" not in istemci.cagrilar[0][0]["content"]


def test_kalkis_niyeti():
    assert kalkis_niyeti("Kalk!") and kalkis_niyeti("havalan") and kalkis_niyeti("kalkış yap")
    assert kalkis_niyeti("ayağa kaldır") and kalkis_niyeti("drone'u uçur")
    assert not kalkis_niyeti("tamam") and not kalkis_niyeti("20")


def test_yonetici_mesaji_varsayilani_soyler():
    y, _ = kur({"eylem": "kalk"})
    y.varsayilan_kalkis_m = 30.0
    yanit = y.metin_isle("kalk")
    assert yanit.tur == YanitTuru.UYGULANDI
    assert yanit.mesaj == "30 metreye kalkılıyor (yükseklik söylenmedi, varsayılan kullanıldı)."
    assert y.olaylar[-1]["varsayilan_kullanildi"] is True


def test_web_kutudaki_deger_gonderilir():
    from fastapi.testclient import TestClient

    from tests.test_web import sunucu_kur
    from iha_asistani.web.sunucu import uygulama_olustur
    sunucu = sunucu_kur({"eylem": "kalk"})
    sunucu.yonetici.anlayici.kanit_denetimi = True
    with TestClient(uygulama_olustur(sunucu)) as istemci:
        y = istemci.post("/api/komut", json={"metin": "kalk", "varsayilan_kalkis_m": 25}).json()
    assert y["tur"] == "uygulandi" and y["mesaj"].startswith("25 metreye kalkılıyor")
