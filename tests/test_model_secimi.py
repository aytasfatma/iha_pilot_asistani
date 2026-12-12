"""Pilot ekranındaki model menüsü: uçuş sırasında çevirmeni değiştirmek (ağa bağlanmaz)."""

import pytest
from fastapi.testclient import TestClient

from iha_asistani.anlama import KomutAnlayici
from iha_asistani.anlama.bulut_istemcisi import (
    GUCLU_GEMINI_MODELI, VARSAYILAN_GEMINI_MODELI, BulutIstemcisi,
)
from iha_asistani.arac import AracDurumu, BasitSimulator, Mod
from iha_asistani.guvenlik import GuvenlikKatmani
from iha_asistani.kayit import UcusKaydi, kayit_oku
from iha_asistani.web.model_secimi import ModelKurucu
from iha_asistani.web.sunucu import Sunucu, ornek_baglam, uygulama_olustur
from iha_asistani.yonetici import UcusYoneticisi


class Sahte:
    adres = "http://localhost:11434"

    def __init__(self, yanit: str = '{"eylem":"dur"}') -> None:
        self.yanit = yanit

    def sohbet(self, model, mesajlar, bicim, secenekler):
        return self.yanit


def _ayarlar(monkeypatch, **degerler):
    """Bilgisayardaki gerçek ayarlar teste karışmasın; yalnız verilenler var sayılır."""
    monkeypatch.setattr("iha_asistani.anlama.bulut_istemcisi.ayar_oku", lambda ad: degerler.get(ad, ""))


def _kurucu():
    return ModelKurucu(KomutAnlayici(Sahte(), model="qwen2.5:7b", nokta_adlari=["park"]), ["park"])


def test_anahtari_olmayan_model_secilemez(monkeypatch):
    _ayarlar(monkeypatch, IHA_GEMINI_ANAHTARI="k")
    s = {x["kod"]: x for x in _kurucu().secenekler()}
    assert s["qwen"]["kullanilabilir"] and s["qwen"]["ad"] == "Qwen"
    assert s["llama"]["model"] == "llama3.1:8b" and s["llama"]["servis"] == "bilgisayar (Ollama)"
    assert not s["bulut"]["kullanilabilir"] and "IHA_BULUT" in s["bulut"]["neden"]
    assert s["gemini"]["model"] == VARSAYILAN_GEMINI_MODELI and s["gemini"]["servis"] == "Gemini"


def test_menude_dort_farkli_sirket_hydrogen_gizli_ama_kurulabilir(monkeypatch):
    _ayarlar(monkeypatch, IHA_GEMINI_ANAHTARI="k")
    kurucu = _kurucu()
    assert [x["kod"] for x in kurucu.secenekler()] == ["qwen", "llama", "bulut", "gemini"]
    assert kurucu.kur("gemini-guclu").model == GUCLU_GEMINI_MODELI


def test_llama_ayni_bilgisayar_istemcisini_kullanir_ve_saklanir(monkeypatch):
    _ayarlar(monkeypatch)
    kurucu = _kurucu()
    llama = kurucu.kur("llama")
    assert llama.model == "llama3.1:8b" and llama.istemci is kurucu.yerel.istemci
    assert kurucu.kur("llama") is llama and llama.yedek is None


def test_groq_secenegi_servis_adini_tasir(monkeypatch):
    _ayarlar(monkeypatch, IHA_BULUT_SERVIS="groq", IHA_BULUT_MODEL="gpt-oss", IHA_BULUT_ANAHTARI="k")
    s = {x["kod"]: x for x in _kurucu().secenekler()}
    assert s["bulut"]["ad"] == "Groq" and s["bulut"]["model"] == "gpt-oss"
    assert not s["gemini"]["kullanilabilir"]


def test_internet_modelinin_yedegi_bilgisayardaki_modeldir(monkeypatch):
    _ayarlar(monkeypatch, IHA_GEMINI_ANAHTARI="k")
    kurucu = _kurucu()
    gemini = kurucu.kur("gemini")
    assert gemini.yedek is kurucu.yerel and kurucu.kur("qwen") is kurucu.yerel


HAVADA = AracDurumu(x_m=40, y_m=-20, irtifa_m=50, havada=True, mod=Mod.BEKLE, hedef_irtifa_m=50)


def _sunucu(monkeypatch, kaydedici=None):
    _ayarlar(monkeypatch, IHA_GEMINI_ANAHTARI="k")
    # İnternete gidilmez: Gemini istemcisi sahte bir "dur" cevabı verir.
    monkeypatch.setattr(BulutIstemcisi, "sohbet", lambda self, *a: '{"eylem":"dur"}')
    baglam = ornek_baglam()
    kurucu = ModelKurucu(KomutAnlayici(Sahte(), model="qwen2.5:7b", nokta_adlari=list(baglam.noktalar)),
                         list(baglam.noktalar))
    yonetici = UcusYoneticisi(BasitSimulator(baslangic=HAVADA), GuvenlikKatmani(baglam=baglam), kurucu.kur("qwen"))
    return Sunucu(yonetici, zamani_otomatik_ilerlet=False, kaydedici=kaydedici,
                  model_kurucu=kurucu, model_kodu="qwen")


def test_ucus_surerken_model_degisir_arac_durumu_korunur(monkeypatch):
    sunucu = _sunucu(monkeypatch)
    with TestClient(uygulama_olustur(sunucu)) as istemci:
        once = sunucu.yonetici.arac.durum
        cevap = istemci.post("/api/model", json={"kod": "gemini"})
        assert cevap.status_code == 200 and cevap.json()["model"] == VARSAYILAN_GEMINI_MODELI
        assert cevap.json()["model_servisi"] == "Gemini"
        assert sunucu.yonetici.anlayici.model == VARSAYILAN_GEMINI_MODELI
        sonra = sunucu.yonetici.arac.durum
        assert sonra.havada and (sonra.x_m, sonra.y_m, sonra.irtifa_m) == (once.x_m, once.y_m, once.irtifa_m)
        # Bir sonraki cümle yeni modelle anlaşılır (sahte istemci: "dur").
        assert istemci.post("/api/komut", json={"metin": "bekle orada"}).json()["model"] == VARSAYILAN_GEMINI_MODELI
        assert istemci.get("/api/modeller").json()["secili"] == "gemini"
        assert istemci.get("/api/harita").json()["model_servisi"] == "Gemini"


@pytest.mark.parametrize("kod, kelime", [("yok-boyle", "Bilinmeyen"), ("bulut", "kullanılamıyor")])
def test_secilemeyen_model_reddedilir_eskisi_kalir(monkeypatch, kod, kelime):
    sunucu = _sunucu(monkeypatch)
    with TestClient(uygulama_olustur(sunucu)) as istemci:
        cevap = istemci.post("/api/model", json={"kod": kod})
        assert cevap.status_code == 400 and kelime in cevap.json()["detail"]
        assert sunucu.yonetici.anlayici.model == "qwen2.5:7b" and sunucu.model_kodu == "qwen"


def test_model_degisikligi_kayda_yazilir(monkeypatch, tmp_path):
    kaydedici = UcusKaydi(tmp_path)
    sunucu = _sunucu(monkeypatch, kaydedici)
    sunucu.model_degistir("gemini-guclu")
    kaydedici.kapat()
    satir = next(s for s in kayit_oku(kaydedici.dosya) if s["tur"] == "model_degisti")
    assert satir["eski_model"] == "qwen2.5:7b" and satir["yeni_model"] == GUCLU_GEMINI_MODELI


def test_menusuz_oturumda_model_degistirilemez():
    baglam = ornek_baglam()
    sunucu = Sunucu(UcusYoneticisi(BasitSimulator(), GuvenlikKatmani(baglam=baglam),
                                   KomutAnlayici(Sahte(), nokta_adlari=[])), zamani_otomatik_ilerlet=False)
    with TestClient(uygulama_olustur(sunucu)) as istemci:
        assert istemci.get("/api/modeller").json()["secenekler"] == []
        assert istemci.post("/api/model", json={"kod": "gemini"}).status_code == 409


class IsinanSahte(Sahte):
    """Bilgisayardaki model gibi: belleğe yüklenebilir (Ollama'nın isit'i)."""


IsinanSahte.isit = lambda self, model: True


def test_internet_modeline_gecince_yedek_qwen_isitilir(monkeypatch):
    """12 Aralık: Llama seçilip Gemini'ye dönülünce Qwen bellekte değildi; Gemini 503 verince yedek 212 sn sürdü."""
    import threading
    import iha_asistani.web.sunucu as sunucu_modulu

    isitilanlar: list[str] = []
    monkeypatch.setattr(sunucu_modulu, "_isit", lambda anlayici: isitilanlar.append(anlayici.model))
    monkeypatch.setattr(threading.Thread, "start", lambda self: self.run())   # ısıtma hemen olsun
    sunucu = _sunucu(monkeypatch)
    sunucu.model_kurucu.yerel.istemci = IsinanSahte()
    sunucu.model_degistir("llama")
    sunucu.model_degistir("gemini")
    assert isitilanlar == ["llama3.1:8b", "qwen2.5:7b"]
