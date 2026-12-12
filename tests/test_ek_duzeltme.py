"""Türkçe eklerle düzeltme (10 Aralık): Fatma'nın 47 cümlelik yapay zekâ denemesinde Qwen'in gerçekten
yazdığı yanlış komutlar. Model aynısını yazsa bile kod pilotun istemediği hareketi yaptırmamalı."""

import json

import pytest

from iha_asistani.anlama import KomutAnlayici
from iha_asistani.anlama.komut_anlayici import eklerle_duzelt, olumsuz_fiil, soylenen_hedef_irtifa
from iha_asistani.arac import AracDurumu, BasitSimulator, Mod
from iha_asistani.guvenlik import GuvenlikKatmani
from iha_asistani.komutlar import Alcal, EveDon, Git, In, Kalk, Netlestir, Nokta, Yuksel
from iha_asistani.yonetici import UcusYoneticisi, YanitTuru

YERDE = AracDurumu()
HAVADA = AracDurumu(irtifa_m=50, havada=True, mod=Mod.BEKLE, hedef_irtifa_m=50)
NOKTALAR = ["fakülte", "park", "yurt"]


class Sahte:
    def __init__(self, yanit):
        self.yanit = yanit

    def sohbet(self, model, mesajlar, bicim, secenekler):
        return json.dumps(self.yanit)


def anla(metin, yanit, arac=HAVADA):
    return KomutAnlayici(Sahte(yanit), nokta_adlari=NOKTALAR, hizli_yol=False).anla(metin, arac, None, 30)


# ------------------------------------------------------------------ 1. olumsuz fiil

@pytest.mark.parametrize("metin, model", [
    ("parka gitme", {"eylem": "git", "nokta_adi": "park"}),        # Qwen: parka gitti
    ("inme", {"eylem": "in"}),                                     # Qwen: indi
    ("yükselme", {"eylem": "yuksel", "miktar_m": 5}),              # Qwen: 5 m yükselmek istedi
    ("fakülteye gitmesin", {"eylem": "git", "nokta_adi": "fakülte"}),
    ("sakın inmeyin", {"eylem": "in"}),
    ("alçalma", {"eylem": "alcal", "miktar_m": 5}),
    ("eve dönme", {"eylem": "eve_don"}),
])
def test_olumsuz_fiilde_eylem_uygulanmaz_sorulur(metin, model):
    s = anla(metin, model)
    assert isinstance(s.komut, Netlestir) and "söylediniz" in s.komut.soru
    assert s.duzeltme_notu.startswith("olumsuz fiil")


def test_yerdeyken_kalkma_denince_kalkilmaz():
    s = anla("kalkma", {"eylem": "kalk", "irtifa_m": 30}, YERDE)
    assert isinstance(s.komut, Netlestir)


@pytest.mark.parametrize("metin, eylem", [
    ("parka gitmek istiyorum", "git"),           # mastar: olumsuz değil
    ("parka git", "git"),
    ("inmeli", "in"),                             # "inmeli" = insin
    ("hemen in", "in"),
    ("yükselmek lazım", "yuksel"),
])
def test_olumsuz_olmayan_bicimler_karismaz(metin, eylem):
    assert not olumsuz_fiil(metin, eylem)


def test_baska_eylemin_olumsuzu_engellemez():
    # "parka gitme, yüksel": yükselme isteği olumsuz değil; model yuksel yazarsa uygulanır.
    s = anla("parka gitme 10 metre yüksel", {"eylem": "yuksel", "miktar_m": 10})
    assert s.komut == Yuksel(miktar_m=10)


# ------------------------------------------------------------------ 2. "-ye" eki = hedef

@pytest.mark.parametrize("metin, model, beklenen", [
    ("5 metreye alçal", {"eylem": "alcal", "miktar_m": 5}, Alcal(hedef_irtifa_m=5)),      # Qwen: 45 m'ye indi
    ("kırk beş metreye alçal", {"eylem": "alcal", "miktar_m": 15}, Alcal(hedef_irtifa_m=45)),  # Qwen: 15 uydurdu
    ("70 metreye yüksel", {"eylem": "yuksel", "miktar_m": 70}, Yuksel(hedef_irtifa_m=70)),
    ("irtifayı 30 metre yap", {"eylem": "yuksel", "miktar_m": 30}, Alcal(hedef_irtifa_m=30)),  # 50'den 30'a
])
def test_ye_eki_hedef_yuksekliktir(metin, model, beklenen):
    s = anla(metin, model)
    assert s.komut == beklenen and s.duzeltme_notu and s.kanit_notu is None


@pytest.mark.parametrize("metin, model", [
    ("10 metre daha yüksel", {"eylem": "yuksel", "miktar_m": 10}),
    ("20 metre aşağı in", {"eylem": "alcal", "miktar_m": 20}),
    ("5 metre alçal", {"eylem": "alcal", "miktar_m": 5}),
])
def test_miktar_dokunulmadan_kalir(metin, model):
    s = anla(metin, model)
    assert s.komut.miktar_m == model["miktar_m"] and s.duzeltme_notu is None


def test_hedef_yukseklik_okuma():
    assert soylenen_hedef_irtifa("5 metreye alçal") == 5
    assert soylenen_hedef_irtifa("50 metre yüksekliğe çık") == 50
    assert soylenen_hedef_irtifa("10 metre daha yüksel") is None
    assert soylenen_hedef_irtifa("fakülteye git 40 metreye çık 60 metreye in") is None   # iki sayı


def test_bes_metreye_alcal_guvenlikte_reddedilir():
    y = UcusYoneticisi(BasitSimulator(baslangic=HAVADA), GuvenlikKatmani(),
                       KomutAnlayici(Sahte({"eylem": "alcal", "miktar_m": 5}), hizli_yol=False))
    yanit = y.metin_isle("5 metreye alçal")
    assert yanit.tur == YanitTuru.REDDEDILDI and "10" in yanit.mesaj     # en az güvenli irtifa


# ------------------------------------------------- 3. yerdeyken yükseklik -> "kalkayım mı?"

@pytest.mark.parametrize("metin, model", [
    ("irtifayı 50 metre yap", {"eylem": "netlestir", "soru": "Şu anda yerde misiniz?"}),   # Groq
    ("50 metre yüksekliğe çık", {"eylem": "kalk", "irtifa_m": 50}),                         # Groq: kalktı
    ("50 metreye çık", {"eylem": "yuksel", "hedef_irtifa_m": 50}),
])
def test_yerdeyken_yukseklik_istegi_kalkis_onerisi_olur(metin, model):
    y = UcusYoneticisi(BasitSimulator(), GuvenlikKatmani(), KomutAnlayici(Sahte(model), hizli_yol=False))
    yanit = y.metin_isle(metin)
    assert yanit.tur == YanitTuru.REDDEDILDI and "önce kalkmalı" in yanit.mesaj
    assert yanit.alternatif == "50 metreye kalkayım mı?"
    assert not y.arac.durum.havada                                # kendiliğinden kalkmadı
    assert y.bekleyen_oneri() == Kalk(irtifa_m=50)
    evet = y.metin_isle("evet")
    assert evet.tur == YanitTuru.UYGULANDI and y.arac.durum.mod.name == "KALKIS"


def test_yerdeyken_kalkis_onerisine_hayir():
    y = UcusYoneticisi(BasitSimulator(), GuvenlikKatmani(),
                       KomutAnlayici(Sahte({"eylem": "yuksel", "hedef_irtifa_m": 50}), hizli_yol=False))
    y.metin_isle("50 metreye çık")
    assert y.metin_isle("hayır").tur == YanitTuru.BILGI and not y.arac.durum.havada


def test_kalk_denince_dogrudan_kalkar():
    s = anla("50 metreye kalk", {"eylem": "kalk", "irtifa_m": 50}, YERDE)
    assert s.komut == Kalk(irtifa_m=50)


def test_yerdeyken_yuksek_irtifada_kalkis_onerilmez():
    karar = GuvenlikKatmani().denetle(Yuksel(hedef_irtifa_m=150), YERDE)
    assert not karar.izin and karar.oneri_komutu is None


# ------------------------------------------------------------------ 4. ev

def test_eve_gel_eve_donus_olur():
    s = anla("hadi artık eve gel", {"eylem": "git", "hedef_x": 0, "hedef_y": 0})   # Qwen
    assert s.komut == EveDon() and s.kanit_notu is None


@pytest.mark.parametrize("metin", ["sadece eve dönsün iniş yapmasın", "eve dön ama inme"])
def test_eve_don_inmeme_ile_eve_gidip_bekler(metin):
    s = anla(metin, {"eylem": "eve_don"})
    assert s.komut == Git(hedef=Nokta(x=0, y=0))


def test_eve_gel_hizli_yolda():
    s = KomutAnlayici(Sahte({"eylem": "dur"})).anla("hadi artık eve gel", HAVADA)
    assert s.komut == EveDon() and s.hizli_yol


def test_eklerle_duzelt_dokunmadigi_komut():
    assert eklerle_duzelt("fakülteye git", Git(nokta_adi="fakülte"), HAVADA) == (Git(nokta_adi="fakülte"), None)
    assert eklerle_duzelt("in", In(), HAVADA) == (In(), None)


def test_yerdeyken_alcal_icin_kalkis_onerilmez():
    y = UcusYoneticisi(BasitSimulator(), GuvenlikKatmani(),
                       KomutAnlayici(Sahte({"eylem": "alcal", "miktar_m": 5}), hizli_yol=False))
    yanit = y.metin_isle("5 metreye alçal")
    assert yanit.tur == YanitTuru.REDDEDILDI and yanit.alternatif is None and y.bekleyen_oneri() is None


# ------------------------------------------------------------------ yön çelişkisi (11 Aralık, Llama denemesi)

OTUZDA = AracDurumu(irtifa_m=30, havada=True, mod=Mod.BEKLE, hedef_irtifa_m=30)


@pytest.mark.parametrize("metin, model, arac, kelime", [
    ("kırk beş metreye alçal", {"eylem": "alcal", "miktar_m": 15}, OTUZDA, "yukarıda"),     # 30 m'de: yükseliyordu
    ("kırk beş metreye alçal", {"eylem": "alcal", "hedef_irtifa_m": 45}, OTUZDA, "yukarıda"),
    ("40 metreye çık", {"eylem": "yuksel", "hedef_irtifa_m": 40}, HAVADA, "aşağıda"),       # 50 m'de
    ("40 metreye yüksel", {"eylem": "yuksel", "miktar_m": 10}, HAVADA, "aşağıda"),
])
def test_yon_celiskisinde_kendiliginden_yon_secilmez_sorulur(metin, model, arac, kelime):
    s = anla(metin, model, arac)
    assert isinstance(s.komut, Netlestir) and kelime in s.komut.soru and "yön çelişkisi" in s.duzeltme_notu


@pytest.mark.parametrize("metin, model, arac, beklenen", [
    ("kırk beş metreye alçal", {"eylem": "alcal", "miktar_m": 15}, HAVADA, Alcal(hedef_irtifa_m=45)),  # 50'de: doğru yön
    ("45 metreye çık", {"eylem": "yuksel", "miktar_m": 15}, OTUZDA, Yuksel(hedef_irtifa_m=45)),
    ("irtifayı 45 metre yap", {"eylem": "yuksel", "hedef_irtifa_m": 45}, OTUZDA, Yuksel(hedef_irtifa_m=45)),  # yön yok
    ("45 metre yüksekliğe alçal", {"eylem": "alcal", "hedef_irtifa_m": 45}, HAVADA, Alcal(hedef_irtifa_m=45)),
])
def test_yon_tutarliysa_ya_da_soylenmediyse_soru_sorulmaz(metin, model, arac, beklenen):
    assert anla(metin, model, arac).komut == beklenen


# ------------------------------------------------------------------ 12 Aralık: Gemini elle denemesi

def test_hizini_dusur_sonra_yalniz_sayi_yukseltmez():
    """Olay: "Hızını düşür" -> "Hızı ne kadar düşüreyim?" -> "10" -> yedek Qwen "10 m yüksel" -> 30'dan 40 m'ye.
    Sayı cümlede geçiyordu; ama yükseklik sözcüğü yok: sorulur."""
    from iha_asistani.anlama.komut_anlayici import AcikSoru
    onceki = AcikSoru(cumle="Önümüzdeki bölgede rüzgar biraz kuvvetleniyor. Hızını düşür",
                      soru="Hızı ne kadar düşüreyim?")
    s = KomutAnlayici(Sahte({"eylem": "yuksel", "miktar_m": 10}), nokta_adlari=NOKTALAR, hizli_yol=False).anla(
        "10", HAVADA, onceki, 30)
    assert isinstance(s.komut, Netlestir) and "yükseklik sözcüğü" in s.kanit_notu
    assert "10 metre yüksel" in s.komut.soru


@pytest.mark.parametrize("metin, model, beklenen", [
    ("biraz daha yüksel", {"eylem": "yuksel", "miktar_m": 5}, Yuksel(miktar_m=5)),
    ("irtifayı 60 metreye çıkar", {"eylem": "yuksel", "hedef_irtifa_m": 60}, Yuksel(hedef_irtifa_m=60)),
    ("10 metre aşağı in", {"eylem": "alcal", "miktar_m": 10}, Alcal(miktar_m=10)),
    ("60 metreye kalk", {"eylem": "kalk", "irtifa_m": 60}, Yuksel(hedef_irtifa_m=60)),   # havada: yükselme
    ("Biraz daha yüksel, 20 metreye kadar çık.", {"eylem": "yuksel", "hedef_irtifa_m": 20}, Alcal(hedef_irtifa_m=20)),
])
def test_yukseklik_sozu_olan_cumleler_eskisi_gibi(metin, model, beklenen):
    # Son örnek 50 m'deyken: 20 m hedefi aşağıda, "yüksel" denmiş -> yön çelişkisi (11 Aralık kuralı) sorar.
    s = anla(metin, model)
    if metin.startswith("Biraz daha yüksel, 20"):
        assert isinstance(s.komut, Netlestir) and "yön çelişkisi" in s.duzeltme_notu
    else:
        assert s.komut == beklenen


@pytest.mark.parametrize("yon, yazi", [("bati", "Batıya"), ("kuzeydogu", "Kuzeydoğuya"), ("guney", "Güneye")])
def test_mesafesiz_yon_anlasilamadi_degil_mesafe_sorulur(yon, yazi):
    s = anla("batıya doğru uç", {"eylem": "git", "yon": yon})
    assert isinstance(s.komut, Netlestir) and s.komut.soru.startswith(f"{yazi} ne kadar gideyim?")


def test_mesafe_sorusunun_cevabi_yonle_birlesir():
    from iha_asistani.anlama.komut_anlayici import AcikSoru
    onceki = AcikSoru(cumle="batıya doğru uç", soru="Batıya ne kadar gideyim?")
    s = KomutAnlayici(Sahte({"eylem": "git", "yon": "bati", "mesafe_m": 100}), nokta_adlari=NOKTALAR,
                      hizli_yol=False).anla("100", HAVADA, onceki, 30)
    assert isinstance(s.komut, Git) and s.komut.hedef == Nokta(x=-100, y=0) and s.kanit_notu is None


def test_evin_ustundeyken_eve_don_mesaji():
    ustunde = AracDurumu(irtifa_m=30, havada=True, mod=Mod.BEKLE, hedef_irtifa_m=30)
    y = UcusYoneticisi(BasitSimulator(baslangic=ustunde), GuvenlikKatmani())
    cevap = y.komut_isle(EveDon())
    assert cevap.mesaj == "Araç zaten evin üstünde (30 m); iniş başlıyor."
    uzakta = AracDurumu(x_m=100, y_m=50, irtifa_m=30, havada=True, mod=Mod.BEKLE, hedef_irtifa_m=30)
    y2 = UcusYoneticisi(BasitSimulator(baslangic=uzakta), GuvenlikKatmani())
    assert y2.komut_isle(EveDon()).mesaj == "Eve dönülüyor; varınca inilecek."
