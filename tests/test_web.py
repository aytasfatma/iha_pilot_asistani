"""Web arayüzü testleri. Gerçek Ollama'ya bağlanılmaz; sahte dil modeli kullanılır."""

import json

import pytest
from fastapi.testclient import TestClient

from iha_asistani.anlama import DilModeliHatasi, KomutAnlayici
from iha_asistani.arac import BasitSimulator
from iha_asistani.guvenlik import GuvenlikKatmani
from iha_asistani.komutlar import Git, Kalk, Nokta
from iha_asistani.web.sunucu import Sunucu, ornek_baglam, uygulama_olustur
from iha_asistani.yonetici import UcusYoneticisi


class SiraliSahteIstemci:
    def __init__(self, *yanitlar):
        self.yanitlar = list(yanitlar)

    def sohbet(self, model, mesajlar, bicim, secenekler):
        yanit = self.yanitlar.pop(0)
        if isinstance(yanit, Exception):
            raise yanit
        return json.dumps(yanit)


def sunucu_kur(*yanitlar, zamani_otomatik_ilerlet=False) -> Sunucu:
    baglam = ornek_baglam()
    # Kanıt denetimi test_anlama.py'de ayrıca sınanır.
    anlayici = KomutAnlayici(SiraliSahteIstemci(*yanitlar), nokta_adlari=list(baglam.noktalar),
                             kanit_denetimi=False)
    yonetici = UcusYoneticisi(BasitSimulator(), GuvenlikKatmani(baglam=baglam), anlayici)
    return Sunucu(yonetici, zamani_otomatik_ilerlet=zamani_otomatik_ilerlet)


@pytest.fixture
def istemci_ve_sunucu():
    sunucu = sunucu_kur({"eylem": "kalk", "irtifa_m": 40}, {"eylem": "kalk", "irtifa_m": 500})
    with TestClient(uygulama_olustur(sunucu)) as istemci:
        yield istemci, sunucu


def test_ana_sayfa_ve_statik_dosyalar(istemci_ve_sunucu):
    istemci, _ = istemci_ve_sunucu
    sayfa = istemci.get("/")
    assert sayfa.status_code == 200 and "İHA Pilot Asistanı" in sayfa.text
    for dosya in ("stil.css", "uygulama.js"):
        assert istemci.get(f"/statik/{dosya}").status_code == 200


def test_harita_bilgisi(istemci_ve_sunucu):
    istemci, _ = istemci_ve_sunucu
    h = istemci.get("/api/harita").json()
    assert h["ev"] == [0.0, 0.0] and h["ev_yaricapi_m"] == 500
    assert {b["ad"]: b["tur"] for b in h["yasak_bolgeler"]} == {
        "Örnek NOTAM": "yasak", "Akaryakıt istasyonu": "yasak", "Alphard Çarşı": "kalabalik"}
    assert all(b["kaynak"] for b in h["yasak_bolgeler"])
    assert "İHATTYS" in h["hava_sahasi_notu"] and "Madde 12" in h["hava_sahasi_notu"]
    assert "fakülte" in h["noktalar"] and h["model"] == "qwen2.5:7b"


def test_durum_yerde_baslar(istemci_ve_sunucu):
    istemci, _ = istemci_ve_sunucu
    d = istemci.get("/api/durum").json()
    assert d["mod"] == "YERDE" and d["havada"] is False and d["pil_yuzde"] == 100


def test_yazili_komut_anlasilir_ve_uygulanir(istemci_ve_sunucu):
    istemci, sunucu = istemci_ve_sunucu
    y = istemci.post("/api/komut", json={"metin": "40 metreye kalk"}).json()
    assert y["tur"] == "uygulandi" and y["basarili"] is True
    assert y["komut"] == {"eylem": "kalk", "irtifa_m": 40.0}
    assert "model_sure_s" in y
    assert istemci.get("/api/durum").json()["havada"] is True


def test_guvensiz_yazili_komut_reddedilir(istemci_ve_sunucu):
    istemci, _ = istemci_ve_sunucu
    istemci.post("/api/komut", json={"metin": "40 metreye kalk"})
    y = istemci.post("/api/komut", json={"metin": "500 metreye kalk"}).json()
    # Araç havada: "500 metreye kalk" -> 500 m'ye yüksel; irtifa sınırı (G1) reddeder.
    assert y["tur"] == "reddedildi" and y["kurallar"] == ["G1"]


def test_bos_metin_kabul_edilmez(istemci_ve_sunucu):
    istemci, _ = istemci_ve_sunucu
    assert istemci.post("/api/komut", json={"metin": ""}).status_code == 422


def test_ollama_kapaliysa_anlasilamadi():
    sunucu = sunucu_kur(DilModeliHatasi("Ollama'ya ulaşılamadı."))
    with TestClient(uygulama_olustur(sunucu)) as istemci:
        y = istemci.post("/api/komut", json={"metin": "kalk"}).json()
    assert y["tur"] == "anlasilamadi" and "ulaşılamadı" in y["mesaj"]


def test_dugme_komutu_modeli_atlar_guvenlikten_gecer(istemci_ve_sunucu):
    istemci, sunucu = istemci_ve_sunucu
    y = istemci.post("/api/dogrudan", json={"eylem": "kalk", "irtifa_m": 30}).json()
    assert y["tur"] == "uygulandi"
    assert sunucu.yonetici.anlayici.istemci.yanitlar  # model hiç çağrılmadı
    y = istemci.post("/api/dogrudan", json={"eylem": "kalk", "irtifa_m": 30}).json()
    assert y["tur"] == "reddedildi" and y["kurallar"] == ["G8"]


def test_haritadan_yasak_bolgeye_git_reddedilir(istemci_ve_sunucu):
    istemci, sunucu = istemci_ve_sunucu
    istemci.post("/api/dogrudan", json={"eylem": "kalk", "irtifa_m": 30})
    y = istemci.post("/api/dogrudan", json={"eylem": "git", "hedef": {"x": 0, "y": 200}}).json()
    assert y["tur"] == "reddedildi" and "G3" in y["kurallar"]


def test_rota_yasak_bolgeden_gecince_oneri_doner(istemci_ve_sunucu):
    istemci, _ = istemci_ve_sunucu
    istemci.post("/api/dogrudan", json={"eylem": "kalk", "irtifa_m": 30})
    y = istemci.post("/api/dogrudan", json={"eylem": "git", "hedef": {"x": 0, "y": 350}}).json()
    assert y["kurallar"] == ["G4"] and "dolaşan rota" in y["alternatif"]


def test_hatali_dogrudan_komut_422(istemci_ve_sunucu):
    istemci, _ = istemci_ve_sunucu
    cevap = istemci.post("/api/dogrudan", json={"eylem": "uc"})
    assert cevap.status_code == 422 and cevap.json()["detail"] == "Komut biçimi hatalı."


def test_komutlar_kaydedilir(istemci_ve_sunucu):
    istemci, sunucu = istemci_ve_sunucu
    istemci.post("/api/komut", json={"metin": "40 metreye kalk"})
    istemci.post("/api/dogrudan", json={"eylem": "dur"})
    olaylar = sunucu.yonetici.olaylar
    assert [o["metin"] for o in olaylar] == ["40 metreye kalk", None]


def test_websocket_ilk_telemetriyi_hemen_gonderir(istemci_ve_sunucu):
    istemci, _ = istemci_ve_sunucu
    with istemci.websocket_connect("/ws") as ws:
        m = ws.receive_json()
    assert m["tur"] == "telemetri" and m["mod"] == "YERDE"


def test_zaman_dongusu_araci_ilerletir_ve_yayinlar():
    sunucu = sunucu_kur(zamani_otomatik_ilerlet=True)
    with TestClient(uygulama_olustur(sunucu)) as istemci:
        istemci.post("/api/dogrudan", json={"eylem": "kalk", "irtifa_m": 30})
        with istemci.websocket_connect("/ws") as ws:
            ilk = ws.receive_json()
            for _ in range(5):
                son = ws.receive_json()
    assert son["zaman_s"] > ilk["zaman_s"]
    assert son["irtifa_m"] > 0 and son["mod"] == "KALKIS"


# ----------------------------------------------- A6: izleyici ve deney paneli

def test_telemetride_hava_ve_baglanti_var(istemci_ve_sunucu):
    istemci, _ = istemci_ve_sunucu
    d = istemci.get("/api/durum").json()
    assert d["baglanti_var"] is True and d["hava"]["ruzgar_kt"] == 0


def test_deney_hava_izleyiciyi_tetikler(istemci_ve_sunucu):
    istemci, sunucu = istemci_ve_sunucu
    istemci.post("/api/dogrudan", json={"eylem": "kalk", "irtifa_m": 30})
    sunucu.yonetici.calistir(20)
    cevap = istemci.post("/api/senaryo/hava", json={"ruzgar_kt": 26, "ruzgar_yonu_derece": 90})
    assert cevap.status_code == 200
    assert sunucu.yonetici.guvenlik.baglam.hava.ruzgar_kt == 26
    assert sunucu.yonetici.arac.hava.ruzgar_yonu_derece == 90       # simülatöre de verildi
    assert any(m.get("kod") == "S3" for m in sunucu._bekleyen_yayinlar)
    assert sunucu.yonetici.arac.durum.mod.value == "EVE_DON"


def test_deney_notam_ac_kapat(istemci_ve_sunucu):
    istemci, sunucu = istemci_ve_sunucu
    assert istemci.post("/api/senaryo/notam", json={"x": 300, "y": 300}).json()["ad"] == "NOTAM-1"
    assert "NOTAM-1" in {b["ad"] for b in istemci.get("/api/harita").json()["yasak_bolgeler"]}
    assert {"tur": "harita"} in sunucu._bekleyen_yayinlar
    assert istemci.delete("/api/senaryo/notam").json()["ad"] == "NOTAM-1"
    assert istemci.delete("/api/senaryo/notam").status_code == 404


def test_deney_baglanti_ve_pil(istemci_ve_sunucu):
    istemci, sunucu = istemci_ve_sunucu
    istemci.post("/api/senaryo/baglanti", json={"var": False})
    assert istemci.get("/api/durum").json()["baglanti_var"] is False
    y = istemci.post("/api/dogrudan", json={"eylem": "kalk", "irtifa_m": 30}).json()
    assert y["tur"] == "reddedildi" and "bağlantı yok" in y["mesaj"]
    istemci.post("/api/senaryo/baglanti", json={"var": True})
    istemci.post("/api/senaryo/pil", json={"yuzde": 15})
    assert istemci.get("/api/durum").json()["pil_yuzde"] == 15
    assert istemci.post("/api/senaryo/pil", json={"yuzde": 150}).status_code == 422


def test_zaman_dongusu_uyarilari_yayinlar():
    sunucu = sunucu_kur(zamani_otomatik_ilerlet=True)
    with TestClient(uygulama_olustur(sunucu)) as istemci:
        istemci.post("/api/dogrudan", json={"eylem": "kalk", "irtifa_m": 15})
        with istemci.websocket_connect("/ws") as ws:
            ws.receive_json()
            istemci.post("/api/senaryo/baglanti", json={"var": False})
            mesajlar = [ws.receive_json() for _ in range(6)]
    assert any(m["tur"] == "uyari" and m["kod"] == "S5" for m in mesajlar)


# ------------------------------------------------------------ A7: sesli komut

def test_sesli_komut_ayri_kaydedilir(istemci_ve_sunucu):
    istemci, sunucu = istemci_ve_sunucu
    y = istemci.post("/api/komut", json={
        "metin": "40 metreye kalk", "kaynak": "ses", "ses_guveni": 0.91, "ses_sure_s": 1.8,
    }).json()
    assert y["tur"] == "uygulandi"
    assert sunucu.yonetici.olaylar[-1]["giris"] == {"tur": "ses", "guven": 0.91, "sure_s": 1.8}


def test_yazili_komut_varsayilan(istemci_ve_sunucu):
    istemci, sunucu = istemci_ve_sunucu
    istemci.post("/api/komut", json={"metin": "40 metreye kalk"})
    assert sunucu.yonetici.olaylar[-1]["giris"] == {"tur": "yazi"}


def test_sesli_komut_guveni_bilinmeyebilir(istemci_ve_sunucu):
    istemci, sunucu = istemci_ve_sunucu
    istemci.post("/api/komut", json={"metin": "40 metreye kalk", "kaynak": "ses"})
    assert sunucu.yonetici.olaylar[-1]["giris"] == {"tur": "ses", "guven": None, "sure_s": None}


@pytest.mark.parametrize("govde", [
    {"metin": "kalk", "kaynak": "telefon"},
    {"metin": "kalk", "kaynak": "ses", "ses_guveni": 1.5},
    {"metin": "kalk", "kaynak": "ses", "ses_sure_s": -1},
])
def test_hatali_ses_bilgisi_reddedilir(istemci_ve_sunucu, govde):
    istemci, _ = istemci_ve_sunucu
    assert istemci.post("/api/komut", json=govde).status_code == 422


def test_sayfada_mikrofon_dugmesi_var(istemci_ve_sunucu):
    istemci, _ = istemci_ve_sunucu
    assert 'id="ses-dugmesi"' in istemci.get("/").text
    js = istemci.get("/statik/uygulama.js").text
    assert 't.lang = "tr-TR"' in js and "webkitSpeechRecognition" in js


# ------------------------------------------- büyük model ve kanıt denetimi

def test_yanitta_model_ve_kanit_notu_var(istemci_ve_sunucu):
    istemci, sunucu = istemci_ve_sunucu
    sunucu.yonetici.anlayici.kanit_denetimi = True
    y = istemci.post("/api/komut", json={"metin": "40 metreye kalk"}).json()
    assert y["model"] == "qwen2.5:7b" and y["kanit_notu"] is None and y["yedege_gecildi"] is False
    olay = sunucu.yonetici.olaylar[-1]
    assert olay["kanit_notu"] is None and olay["yedege_gecildi"] is False


def test_uydurma_pilota_soru_olarak_doner(istemci_ve_sunucu):
    istemci, sunucu = istemci_ve_sunucu
    sunucu.yonetici.anlayici.kanit_denetimi = True
    # Sahte model ilk yanıtı ({"eylem": "kalk", "irtifa_m": 40}) "tamam" cümlesine veriyor.
    y = istemci.post("/api/komut", json={"metin": "tamam"}).json()
    assert y["tur"] == "soru" and y["mesaj"] == "Kaç metreye kalkayım?"
    assert "40 sayısı" in y["kanit_notu"]
    assert not sunucu.yonetici.arac.durum.havada


def test_bulut_modeli_ayarsizsa_acik_hata(monkeypatch):
    from iha_asistani.anlama.bulut_istemcisi import BulutAyarHatasi
    from iha_asistani.web.sunucu import varsayilan_sunucu
    for ad in ("IHA_BULUT_SERVIS", "IHA_BULUT_ADRES", "IHA_BULUT_MODEL", "IHA_BULUT_ANAHTARI"):
        monkeypatch.delenv(ad, raising=False)
    monkeypatch.setattr("iha_asistani.anlama.bulut_istemcisi._windows_kullanici_ayari", lambda ad: "")
    with pytest.raises(BulutAyarHatasi):
        varsayilan_sunucu("bulut", kayit=False)


def test_bulut_modeli_yerel_yedekle_kurulur(monkeypatch):
    from iha_asistani.web.sunucu import varsayilan_sunucu
    monkeypatch.setenv("IHA_BULUT_SERVIS", "openai")
    monkeypatch.setenv("IHA_BULUT_MODEL", "bir-model")
    monkeypatch.setenv("IHA_BULUT_ANAHTARI", "test")
    anlayici = varsayilan_sunucu("bulut", kayit=False).yonetici.anlayici
    assert anlayici.model == "bir-model" and anlayici.yedek.model == "qwen2.5:7b"


def test_harita_model_servisini_soyler(istemci_ve_sunucu):
    istemci, sunucu = istemci_ve_sunucu
    for adres, beklenen in (("https://api.groq.com/openai/v1", "Groq"),
                            ("https://generativelanguage.googleapis.com/v1beta/openai", "Gemini"),
                            ("http://localhost:11434", "bilgisayar (Ollama)")):
        sunucu.yonetici.anlayici.istemci.adres = adres
        assert istemci.get("/api/harita").json()["model_servisi"] == beklenen


def test_web_soru_cevap_akisi():
    sunucu = sunucu_kur({"eylem": "netlestir", "soru": "Kaç metreye kalkayım?"}, {"eylem": "kalk", "irtifa_m": 40})
    with TestClient(uygulama_olustur(sunucu)) as istemci:
        assert istemci.post("/api/komut", json={"metin": "kalk"}).json()["tur"] == "soru"
        y = istemci.post("/api/komut", json={"metin": "40"}).json()
    assert y["tur"] == "uygulandi" and y["mesaj"] == "40 metreye kalkılıyor."


# ------------------------------------------------------------ gerçek harita / ev konumu

def test_harita_ev_konumunu_verir(istemci_ve_sunucu):
    istemci, _ = istemci_ve_sunucu
    ev = istemci.get("/api/harita").json()["ev_konumu"]
    assert {"enlem", "boylam", "aciklama", "dogrulandi"} <= set(ev)
    assert 35 < ev["enlem"] < 43 and 25 < ev["boylam"] < 45  # Türkiye


def test_sayfada_gercek_harita_ve_yedegi_var(istemci_ve_sunucu):
    istemci, _ = istemci_ve_sunucu
    sayfa = istemci.get("/").text
    assert 'id="gercek-harita"' in sayfa and 'id="harita"' in sayfa and "leaflet@1.9.4" in sayfa
    assert 'integrity="sha256-' in sayfa  # internetten gelen dosyanın değiştirilmediği denetlenir
    js = istemci.get("/statik/gercek_harita.js").text
    assert "OpenStreetMap" in js and "kullanilabilir" in js


def test_ornek_haritada_gercek_yerler_ve_g4_ornegi(istemci_ve_sunucu):
    istemci, _ = istemci_ve_sunucu
    istemci.post("/api/dogrudan", json={"eylem": "kalk", "irtifa_m": 30})
    # Fakülteye doğrudan gidilebilir; kavşağa giden rota akaryakıt istasyonunun üstünden geçer (G4).
    assert istemci.post("/api/dogrudan", json={"eylem": "git", "nokta_adi": "fakülte"}).json()["tur"] == "uygulandi"
    y = istemci.post("/api/dogrudan", json={"eylem": "git", "nokta_adi": "kavşak"}).json()
    assert y["kurallar"] == ["G4"] and "Akaryakıt istasyonu" in y["mesaj"] and "dolaşan rota" in y["alternatif"]


def test_kilit_tutulurken_sunucu_donmaz():
    """Bir komut kilidi uzun tutsa da (SITL'de otopilot cevabı 3 sn sürebilir) zaman döngüsü
    olay döngüsünü kilitlememeli: kilitsiz istekler hemen cevaplanmalı."""
    import threading
    import time
    sunucu = sunucu_kur(zamani_otomatik_ilerlet=True)
    with TestClient(uygulama_olustur(sunucu)) as istemci:
        istemci.get("/api/harita")
        tutuldu = threading.Event()

        def tut():
            with sunucu.kilit:
                tutuldu.set()
                time.sleep(1.5)

        t = threading.Thread(target=tut)
        t.start()
        tutuldu.wait()
        time.sleep(0.3)  # zaman döngüsü kilidi beklemeye başlasın
        bas = time.monotonic()
        assert istemci.get("/api/harita").status_code == 200
        gecen = time.monotonic() - bas
        t.join()
    assert gecen < 0.5


# ------------------------------------------------ uçtan uca gecikme (sesli komut)

def test_gecikme_kayda_yazilir(tmp_path):
    from iha_asistani.kayit import UcusKaydi, kayit_oku
    sunucu = sunucu_kur()
    sunucu.kaydedici = UcusKaydi(tmp_path, ad="g")
    with TestClient(uygulama_olustur(sunucu)) as istemci:
        c = istemci.post("/api/gecikme", json={
            "metin": "dur", "tanima_s": 0.6, "istek_s": 0.2, "arac_s": 0.3, "uctan_uca_s": 1.1})
        assert c.status_code == 200
        assert istemci.post("/api/gecikme", json={"metin": "dur", "uctan_uca_s": -1}).status_code == 422
    sunucu.kaydedici.kapat()
    (g,) = [s for s in kayit_oku(sunucu.kaydedici.dosya) if s["tur"] == "gecikme"]
    assert g["metin"] == "dur" and g["uctan_uca_s"] == 1.1 and g["arac_s"] == 0.3


def test_arayuz_uctan_uca_gecikmeyi_olcer(istemci_ve_sunucu):
    istemci, _ = istemci_ve_sunucu
    js = istemci.get("/statik/uygulama.js").text
    assert "onspeechend" in js and "/api/gecikme" in js


def test_arayuz_sesli_yanit_verir(istemci_ve_sunucu):
    """Cevaplar, uyarılar ve görev olayları sesli okunur; açılıp kapatılabilir; mikrofon dinlerken susar."""
    istemci, _ = istemci_ve_sunucu
    assert 'id="sesli-yanit"' in istemci.get("/").text
    js = istemci.get("/statik/uygulama.js").text
    assert "speechSynthesis" in js and "tr-TR" in js and "function seslendir" in js
    assert "speechSynthesis.cancel()" in js


def test_yeni_pilot_ekrani_duzeni(istemci_ve_sunucu):
    """Yeni düzen: üst bilgi kartları, uydu/sokak katmanı, kontrol paneli, sohbet, sistem durumu şeridi.
    Ekranda yalnız sistemin ürettiği bilgiler olmalı (sahte nem, sinyal yok). Sıcaklık 12 Aralık'tan beri
    gerçek: Open-Meteo'dan gelir, canlı hava yoksa "—" yazar (test_canli_hava)."""
    istemci, _ = istemci_ve_sunucu
    sayfa = istemci.get("/").text
    for oge in ("t-mod", "t-irtifa", "t-hiz", "t-pil", "pil-cubuk", "t-kalan-ucus", "guvenlik-listesi",
                "guvenlik-ozet", "t-gorev", "t-hava", "t-eve-donus", "t-eve-pil", "s-ruzgar", "s-gorus", "s-yagis",
                "s-hamle", "s-sicaklik", "hava-kaynak", "s-zaman", "s-sure", "konsol", "komut-formu", "menu-deney", "menu-yardim",
                "yardim-kutusu", "zil", "zil-sayi", "uyari-listesi", "uyari-satirlari", "t-son-karar", "t-son-komut", "oneri-uygula", "guvenlik-kart",
                "t-ucus-sure", "t-irtifa-degisim", "telemetri-grafik", "hava-karar",
                "nokta-ara", "kalk-azalt", "kalk-artir", "sekme-kontrol", "sekme-deney",
                "dugme-notu", "s-firtina", "s-pil-kritik", "s-baglanti", "s-notam-rota", "s-normal"):
        assert f'id="{oge}"' in sayfa, oge
    for sahte in ("Nem", "Sinyal", "Yağış ihtimali", "Kurs", "Görevler", "Ayarlar"):
        assert sahte not in sayfa, sahte
    assert set(istemci.get("/api/harita").json()["hava_sinirlari"]) == {
        "azami_ruzgar_kt", "asgari_gorus_m", "azami_yagis_mm_saat"}
    js = istemci.get("/statik/gercek_harita.js").text
    assert "World_Imagery" in js and "Esri" in js and "OpenStreetMap" in js
    ujs = istemci.get("/statik/uygulama.js").text
    assert "yerHizi" in ujs and "pil-cubuk" in ujs


def test_sayfa_ve_statik_dosyalar_onbellege_alinmaz(istemci_ve_sunucu):
    """Güncellenen sayfa eski CSS ile görünmesin: tarayıcı her açılışta dosyaları yeniden denetlesin."""
    istemci, _ = istemci_ve_sunucu
    for adres in ("/", "/statik/stil.css", "/statik/uygulama.js"):
        assert istemci.get(adres).headers.get("cache-control") == "no-cache", adres


def test_sesli_yanit_koordinatlari_okur(istemci_ve_sunucu):
    """'(100, 100) noktasına gidiliyor' sesle 'doğu 100, kuzey 100 noktasına…' diye okunmalı (atlanmamalı)."""
    istemci, _ = istemci_ve_sunucu
    js = istemci.get("/statik/uygulama.js").text
    assert "function koordinatiOku" in js and "batı" in js and "güney" in js


def test_grafik_gecmisi_ve_pil_siniri():
    """Telemetri grafiği: sunucu saniyede bir örnek tutar (sayfa yenilenince silinmez);
    pil sınırı yerde kalkış için en az pil (G6), havada eve dönüş sınırı (S1)."""
    sunucu = sunucu_kur()
    with TestClient(uygulama_olustur(sunucu)) as istemci:
        assert istemci.get("/api/gecmis").json() == []
        assert istemci.get("/api/durum").json()["pil_siniri_yuzde"] == 30.0
        istemci.post("/api/dogrudan", json={"eylem": "kalk", "irtifa_m": 30})
        for i in range(1, 201):                     # 20 sn (adım 0,1 sn)
            sunucu._dongu_adimi(i)
        gecmis = istemci.get("/api/gecmis").json()
        assert len(gecmis) == 20
        assert gecmis[-1]["irtifa"] > gecmis[0]["irtifa"]
        assert set(gecmis[0]) == {"z", "x", "y", "irtifa", "hiz", "pil", "pil_siniri"}
        sinir = istemci.get("/api/durum").json()["pil_siniri_yuzde"]
        assert sinir == 20.0                          # evin üstünde: dönüş 0 + %20 yedek


def test_ozet_kartlari_kalan_ucus_eve_donus_komut_sayaci():
    """Üst kartlar: kalan uçuş (en az 30 sn uçuş verisi gerekir), eve dönüş (havadayken),
    güvenlik sayacı (pilot komutları, engellenenler ve hangi kurallar)."""
    sunucu = sunucu_kur()
    with TestClient(uygulama_olustur(sunucu)) as istemci:
        d = istemci.get("/api/durum").json()
        assert d["kalan_ucus_dk"] is None and d["pil_bitimine_dk"] is None and d["eve_donus"] is None
        assert d["komut_sayaci"] == {"komut": 0, "engellenen": 0, "kurallar": {}, "otomatik": 0, "son": None}

        istemci.post("/api/dogrudan", json={"eylem": "kalk", "irtifa_m": 500})   # G1: 120 m üstü
        istemci.post("/api/dogrudan", json={"eylem": "kalk", "irtifa_m": 30})
        sayac = istemci.get("/api/durum").json()["komut_sayaci"]
        assert sayac["komut"] == 2 and sayac["engellenen"] == 1 and "G1" in sayac["kurallar"]
        assert sayac["son"]["tur"] == "uygulandi" and sayac["son"]["komut"]["eylem"] == "kalk"
        istemci.post("/api/dogrudan", json={"eylem": "kalk", "irtifa_m": 30})   # havadayken tekrar kalk
        son = istemci.get("/api/durum").json()["komut_sayaci"]["son"]
        assert son["tur"] == "reddedildi" and son["kurallar"] and son["mesaj"]

        for i in range(1, 101):                      # 10 sn: henüz tahmin yok
            sunucu._dongu_adimi(i)
        d = istemci.get("/api/durum").json()
        assert d["havada"] and d["kalan_ucus_dk"] is None
        assert d["eve_donus"] is not None and d["eve_donus"]["sure_s"] >= 0

        istemci.post("/api/dogrudan", json={"eylem": "git", "hedef": {"x": -150, "y": 0}})  # yasak bölgelerden uzak
        for i in range(101, 601):                    # 50 sn daha
            sunucu._dongu_adimi(i)
        d = istemci.get("/api/durum").json()
        assert d["kalan_ucus_dk"] is not None and d["kalan_ucus_dk"] > 0
        assert d["eve_donus"]["sure_s"] > 0 and d["eve_donus"]["pil_yuzde"] > 0
        # Elle hesapla karşılaştır: basit simülatör saniyede sabit %0,05 harcar.
        hiz_dk = sunucu.yonetici.arac.ayarlar.pil_harcama_yuzde_s * 60      # % / dk
        assert d["pil_bitimine_dk"] == pytest.approx(d["pil_yuzde"] / hiz_dk, abs=0.2)
        assert d["kalan_ucus_dk"] == pytest.approx((d["pil_yuzde"] - d["pil_siniri_yuzde"]) / hiz_dk, abs=0.2)
        assert d["pil_bitimine_dk"] > d["kalan_ucus_dk"]

        # Deney panelinden pil bir anda %40 yapılınca sıçrama hıza katılmaz; tahmin yine tutar.
        istemci.post("/api/senaryo/pil", json={"yuzde": 40})
        for i in range(601, 1001):                   # 40 sn daha
            sunucu._dongu_adimi(i)
        d = istemci.get("/api/durum").json()
        assert d["pil_bitimine_dk"] == pytest.approx(d["pil_yuzde"] / hiz_dk, abs=0.1)
        assert d["kalan_ucus_dk"] == pytest.approx((d["pil_yuzde"] - d["pil_siniri_yuzde"]) / hiz_dk, abs=0.1)


def test_son_karar_karti_bekleyen_oneri():
    """Güvenlik katmanı komutu reddedip düzeltilmiş komut önerirse (ör. 500 m yerine 120 m)
    telemetri öneriyi taşır (Son karar kartındaki "Öneriyi uygula"); "evet" ile uygulanınca düşer."""
    sunucu = sunucu_kur()
    with TestClient(uygulama_olustur(sunucu)) as istemci:
        assert istemci.get("/api/durum").json()["bekleyen_oneri"] is None
        y = istemci.post("/api/dogrudan", json={"eylem": "kalk", "irtifa_m": 500}).json()
        assert y["tur"] == "reddedildi" and "G1" in y["kurallar"] and y["oneri_var"]
        d = istemci.get("/api/durum").json()
        assert d["komut_sayaci"]["son"]["tur"] == "reddedildi"
        assert d["bekleyen_oneri"]["komut"] == {"eylem": "kalk", "irtifa_m": 120.0} and d["bekleyen_oneri"]["rota"] == []
        with sunucu.kilit:
            cevap = sunucu.yonetici.oneri_cevabi("evet")
        assert cevap is not None and cevap.tur.value == "uygulandi"
        d = istemci.get("/api/durum").json()
        assert d["bekleyen_oneri"] is None and d["komut_sayaci"]["son"]["tur"] == "uygulandi"


def test_harita_icin_g4_rotalari():
    """G4 reddinde telemetri haritaya reddedilen hedefi, ✕ noktasını ve önerilen rotayı verir;
    öneri kabul edilince kalan ayaklar 'rota_kalan' ile gelir."""
    sunucu = sunucu_kur()
    with TestClient(uygulama_olustur(sunucu)) as istemci:
        istemci.post("/api/dogrudan", json={"eylem": "kalk", "irtifa_m": 30})
        for i in range(1, 201):
            sunucu._dongu_adimi(i)
        y = istemci.post("/api/dogrudan", json={"eylem": "git", "hedef": {"x": 150, "y": 0}}).json()
        assert y["kurallar"] == ["G4"] and y["oneri_var"]
        o = istemci.get("/api/durum").json()["bekleyen_oneri"]
        assert o["reddedilen_hedef"] == [150.0, 0.0] and len(o["rota"]) >= 2 and o["rota"][-1] == [150.0, 0.0]
        assert o["carpi"] is not None and 0 < o["carpi"][0] < 150
        with sunucu.kilit:
            assert sunucu.yonetici.oneri_cevabi("evet").tur.value == "uygulandi"
        d = istemci.get("/api/durum").json()
        assert d["bekleyen_oneri"] is None and d["rota_kalan"] and d["rota_kalan"][-1] == [150.0, 0.0]


def test_uyari_gecmisi_ve_izleyicinin_yaptigi():
    """Zilin altındaki liste: izleyici uyarıları sunucuda tutulur (sayfa yenilense de kaybolmaz)
    ve izleyicinin o anda kendi başına verdiği komut sade Türkçeyle eklenir."""
    sunucu = sunucu_kur()
    with TestClient(uygulama_olustur(sunucu)) as istemci:
        assert istemci.get("/api/uyarilar").json() == []
        istemci.post("/api/dogrudan", json={"eylem": "kalk", "irtifa_m": 30})
        for i in range(1, 201):
            sunucu._dongu_adimi(i)
        istemci.post("/api/senaryo/pil", json={"yuzde": 15})
        liste = istemci.get("/api/uyarilar").json()
        s1 = [u for u in liste if u["kod"] == "S1"]
        assert s1 and s1[0]["seviye"] == "uyari" and s1[0]["yapilan"] == "Eve döndürüldü"
        assert set(s1[0]) == {"zaman", "zaman_s", "kod", "seviye", "mesaj", "yapilan"}
        istemci.post("/api/senaryo/baglanti", json={"var": False})
        for i in range(201, 221):
            sunucu._dongu_adimi(i)
        s5 = [u for u in istemci.get("/api/uyarilar").json() if u["kod"] == "S5"]
        assert s5 and s5[0]["yapilan"] is None       # bağlantı kopunca inişi otopilot kendisi yapar


def test_secili_nokta_onizlemesi_komut_uygulamaz(istemci_ve_sunucu):
    """Haritada seçilen nokta (15 Aralık): düğmeye basmadan önce mesafe, yön, süre, pil ve güvenlik kararı."""
    istemci, sunucu = istemci_ve_sunucu
    sunucu.yonetici.arac.uygula(Kalk(irtifa_m=30))
    sunucu.yonetici.calistir(sure_s=20)
    o = istemci.get("/api/onizleme", params={"x": 0, "y": -200}).json()
    assert o["mesafe_m"] == 200 and o["yon"] == "güney" and o["izin"] is True
    assert o["sure_s"] == 40 and o["pil_yuzde"] == 2.0          # 5 m/s, rüzgârsız: 200 m = 40 sn, %2
    yasak = istemci.get("/api/onizleme", params={"x": 190, "y": -72}).json()   # çarşı (kalabalık alan)
    assert yasak["izin"] is False and "G3" in yasak["kurallar"] and "kalabalık" in yasak["mesaj"]
    assert sunucu.yonetici.arac.durum.hedef is None                  # hiçbir komut uygulanmadı


def test_onizleme_yerdeyken_g8_der(istemci_ve_sunucu):
    istemci, _ = istemci_ve_sunucu
    o = istemci.get("/api/onizleme", params={"x": 100, "y": 0}).json()
    assert o["izin"] is False and o["kurallar"] == ["G8"]


def test_kalabalik_senaryosu_rotadaki_araci_durdurur_ve_inisi_engeller(istemci_ve_sunucu):
    """Deney paneli "Seçili noktada kalabalık" (16 Aralık): yuvarlak kalabalık alan, S4 NOTAM gibi tepki verir."""
    istemci, sunucu = istemci_ve_sunucu
    y = sunucu.yonetici
    y.komut_isle(Kalk(irtifa_m=30))
    y.calistir(sure_s=20)
    y.komut_isle(Git(hedef=Nokta(x=0, y=-300)))
    y.calistir(sure_s=4)
    v = istemci.post("/api/senaryo/notam", json={"x": 0, "y": -150, "boyut_m": 80, "tur": "kalabalik"}).json()
    assert v["ad"] == "Kalabalık-1"
    bolge = y.guvenlik.baglam.yasak_bolgeler[-1]
    assert bolge.tur == "kalabalik" and bolge.ad == "Kalabalık-1"
    uyarilar = [u["mesaj"] for u in istemci.get("/api/uyarilar").json()]
    assert any(m.startswith("Yeni kalabalık alan Kalabalık-1 rotanın üstünde") for m in uyarilar), uyarilar
    assert y.arac.durum.hedef is None                                   # araç durduruldu
    # Önerilen dolaşan rota "olur" ile uygulanır (16 Aralık: öneri saklanmıyordu, model "Ne yapmamı?" dedi).
    o = istemci.get("/api/durum").json()["bekleyen_oneri"]
    assert o and len(o["rota"]) > 1 and o["reddedilen_hedef"] == [0, -300]
    cevap = istemci.post("/api/komut", json={"metin": "olur"}).json()
    assert cevap["tur"] == "uygulandi" and "dolaşan rota" in cevap["mesaj"]
    assert y.arac.durum.hedef is not None and y.rota_kalan                # ilk ayakta, asıl hedef sırada
    assert y.rota_kalan[-1] == Git(hedef=Nokta(x=0, y=-300))
    assert istemci.delete("/api/senaryo/notam").json()["ad"] == "Kalabalık-1"
