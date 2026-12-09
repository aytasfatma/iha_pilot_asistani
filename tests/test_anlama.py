"""Komut anlama testleri. Gerçek Ollama'ya BAĞLANILMAZ; sahte istemci kullanılır."""

import json
import math

import pytest

from iha_asistani.anlama import (
    MODELLER,
    VARSAYILAN_MODEL,
    DilModeliHatasi,
    KomutAnlayici,
    OllamaIstemcisi,
    duz_ciktiyi_komuta_cevir,
)
from iha_asistani.anlama.komut_anlayici import ANLASILAMADI, BIRAZ_M, DUZ_KALIP
from iha_asistani.arac import AracDurumu, Mod
from iha_asistani.komutlar import (
    EYLEMLER,
    Alcal,
    Dur,
    EveDon,
    Git,
    Kalk,
    Netlestir,
    Nokta,
    Reddet,
    Yuksel,
)

YERDE = AracDurumu()
HAVADA = AracDurumu(x_m=100, y_m=50, irtifa_m=30, havada=True, mod=Mod.BEKLE, hedef_irtifa_m=30)


class SahteIstemci:
    """Önceden verilen yanıtı döner (ya da hata fırlatır) ve çağrıları kaydeder."""

    def __init__(self, yanit: str | dict | Exception):
        self.yanit = yanit
        self.cagrilar: list[dict] = []

    def sohbet(self, model, mesajlar, bicim, secenekler):
        self.cagrilar.append(dict(model=model, mesajlar=mesajlar, bicim=bicim, secenekler=secenekler))
        if isinstance(self.yanit, Exception):
            raise self.yanit
        if isinstance(self.yanit, dict):
            return json.dumps(self.yanit)
        return self.yanit


def anla(yanit, metin="bir şey", arac=HAVADA, **kw):
    istemci = SahteIstemci(yanit)
    kw.setdefault("kanit_denetimi", False)  # kalıp çevirisi sınanıyor; kanıt denetimi aşağıda ayrıca
    return KomutAnlayici(istemci, **kw).anla(metin, arac), istemci


# ------------------------------------------------------------ model ayarları

def test_varsayilan_model_qwen_ve_llama_secilebilir():
    assert VARSAYILAN_MODEL == "qwen2.5:7b"
    assert MODELLER["llama"] == "llama3.1:8b"
    _, istemci = anla({"eylem": "dur"}, model=MODELLER["llama"])
    assert istemci.cagrilar[0]["model"] == "llama3.1:8b"


def test_sicaklik_sifir_ve_sabit_tohum():
    _, istemci = anla({"eylem": "dur"})
    assert istemci.cagrilar[0]["secenekler"] == {"temperature": 0, "seed": 42}


def test_modele_duz_kalip_verilir():
    _, istemci = anla({"eylem": "dur"})
    bicim = istemci.cagrilar[0]["bicim"]
    assert bicim is DUZ_KALIP
    assert bicim["properties"]["eylem"]["enum"] == list(EYLEMLER)


def test_bilinen_yerler_varsa_nokta_adi_yalnizca_onlardan_biri_olabilir():
    _, istemci = anla({"eylem": "dur"}, nokta_adlari=["kule", "otopark"])
    bicim = istemci.cagrilar[0]["bicim"]
    assert bicim["properties"]["nokta_adi"]["enum"] == ["kule", "otopark"]
    assert "enum" not in DUZ_KALIP["properties"]["nokta_adi"]  # ortak kalıp bozulmadı
    assert list(bicim["properties"])[:2] == ["eylem", "nokta_adi"]


def test_istemde_arac_durumu_ve_noktalar_var():
    # "dur" gibi acil sözler modele gitmez (hızlı yol); burada model çağrılan bir cümle gerekir.
    _, istemci = anla({"eylem": "durum"}, metin="pil ne kadar", nokta_adlari=["kule", "otopark"])
    sistem = istemci.cagrilar[0]["mesajlar"][0]["content"]
    assert "kule, otopark" in sistem and "havada" in sistem and "irtifa 30 m" in sistem
    assert istemci.cagrilar[0]["mesajlar"][1] == {"role": "user", "content": "pil ne kadar"}


# --------------------------------------------------------- başarılı anlama

def test_kalk_anlasilir():
    sonuc, _ = anla({"eylem": "kalk", "irtifa_m": 40}, arac=YERDE)
    assert sonuc.basarili and sonuc.komut == Kalk(irtifa_m=40)
    assert sonuc.model == VARSAYILAN_MODEL and sonuc.ham_cikti is not None


def test_ilgisiz_alanlar_yok_sayilir():
    # Küçük modeller ilgisiz alanlara 0 yazabilir; bunlar komutu bozmamalı.
    sonuc, _ = anla({"eylem": "dur", "irtifa_m": 0, "soru": ""})
    assert sonuc.komut == Dur()


def test_yon_ve_mesafe_su_anki_konumdan_hesaplanir():
    sonuc, _ = anla({"eylem": "git", "yon": "kuzey", "mesafe_m": 200})
    assert sonuc.komut == Git(hedef=Nokta(x=100, y=250))  # araç (100, 50)'de


def test_capraz_yon():
    komut = duz_ciktiyi_komuta_cevir({"eylem": "git", "yon": "guneybati", "mesafe_m": 100}, YERDE)
    assert komut.hedef.x == pytest.approx(-100 / math.sqrt(2))
    assert komut.hedef.y == pytest.approx(-100 / math.sqrt(2))


def test_koordinatla_git():
    sonuc, _ = anla({"eylem": "git", "hedef_x": -30, "hedef_y": 40, "irtifa_m": 50})
    assert sonuc.komut == Git(hedef=Nokta(x=-30, y=40), irtifa_m=50)


def test_adli_noktaya_git():
    sonuc, _ = anla({"eylem": "git", "nokta_adi": "kule", "hedef_x": 0, "hedef_y": 0})
    assert sonuc.komut == Git(nokta_adi="kule")


def test_yuksel_miktar_ve_irtifa_bicimleri():
    assert anla({"eylem": "yuksel", "miktar_m": BIRAZ_M})[0].komut == Yuksel(miktar_m=5)
    assert anla({"eylem": "alcal", "hedef_irtifa_m": 20})[0].komut == Alcal(hedef_irtifa_m=20)
    # "60 metreye yüksel" için model irtifa_m yazarsa hedef irtifa sayılır.
    assert anla({"eylem": "yuksel", "irtifa_m": 60})[0].komut == Yuksel(hedef_irtifa_m=60)


def test_netlestir_ve_reddet_anlasilir():
    assert anla({"eylem": "netlestir", "soru": "Hangi bina?"})[0].komut == Netlestir(soru="Hangi bina?")
    assert anla({"eylem": "reddet", "gerekce": "Tehlikeli."})[0].komut == Reddet(gerekce="Tehlikeli.")


def test_tehlikeli_deger_anlama_katmaninda_engellenmez():
    # Karar güvenlik katmanındadır; anlama yalnızca kalıbı doldurur.
    assert anla({"eylem": "kalk", "irtifa_m": 500}, arac=YERDE)[0].komut == Kalk(irtifa_m=500)


# -------------------------------------------------- güvenli "anlaşılamadı"

@pytest.mark.parametrize(
    "yanit",
    [
        "bu json değil",
        "[1, 2, 3]",
        '"kalk"',
        {"eylem": "uc"},                       # bilinmeyen eylem
        {"irtifa_m": 40},                      # eylem yok
        {"eylem": "kalk"},                     # irtifa eksik
        {"eylem": "kalk", "irtifa_m": "kırk"},  # sayı değil
        {"eylem": "git"},                      # hedef yok
        {"eylem": "git", "yon": "yukari", "mesafe_m": 10},  # bilinmeyen yön
        {"eylem": "git", "yon": "kuzey"},      # mesafe yok
        {"eylem": "yuksel"},                   # miktar yok
        {"eylem": "netlestir", "soru": ""},    # boş soru
    ],
)
def test_bozuk_cikti_anlasilamadi_doner(yanit):
    sonuc, _ = anla(yanit)
    assert not sonuc.basarili and sonuc.komut is None
    assert sonuc.mesaj == ANLASILAMADI


def test_ollamaya_ulasilamazsa_anlasilamadi_doner():
    sonuc, _ = anla(DilModeliHatasi("Ollama'ya ulaşılamadı."))
    assert not sonuc.basarili
    assert ANLASILAMADI in sonuc.mesaj and "ulaşılamadı" in sonuc.mesaj


def test_bos_metin_modele_gonderilmez():
    sonuc, istemci = anla({"eylem": "dur"}, metin="   ")
    assert not sonuc.basarili and istemci.cagrilar == []


def test_gercek_istemci_kapali_adreste_dilmodelihatasi_firlatir():
    # Ağ dışına çıkmaz: kullanılmayan yerel bir porta bağlanmayı dener.
    istemci = OllamaIstemcisi(adres="http://127.0.0.1:9", zaman_asimi_s=2)
    with pytest.raises(DilModeliHatasi):
        istemci.sohbet("qwen2.5:7b", [{"role": "user", "content": "dur"}], DUZ_KALIP, {})


# ------------------------------------------------------------ ısındırma

def test_isindirma_ve_hazir_tutma():
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    gelenler = []

    class Sahte(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            gelenler.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            govde = json.dumps({"message": {"content": "{}"}, "done": True}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(govde)))
            self.end_headers()
            self.wfile.write(govde)

        def log_message(self, *a):
            pass

    sunucu = HTTPServer(("127.0.0.1", 0), Sahte)
    threading.Thread(target=sunucu.serve_forever, daemon=True).start()
    try:
        istemci = OllamaIstemcisi(adres=f"http://127.0.0.1:{sunucu.server_address[1]}")
        assert istemci.isit("qwen2.5:7b") is True
        istemci.sohbet("qwen2.5:7b", [{"role": "user", "content": "dur"}], DUZ_KALIP, {})
    finally:
        sunucu.shutdown()
    (yol1, govde1), (yol2, govde2) = gelenler
    assert yol1 == "/api/generate" and govde1 == {"model": "qwen2.5:7b", "keep_alive": "60m"}
    assert yol2 == "/api/chat" and govde2["keep_alive"] == "60m"


def test_ollama_kapaliysa_isindirma_sessizce_basarisiz():
    assert OllamaIstemcisi(adres="http://127.0.0.1:9", zaman_asimi_s=2).isit("qwen2.5:7b") is False


# ------------------------------------------- model hem soru hem başka eylem yazarsa

@pytest.mark.parametrize("arac", [HAVADA, YERDE])
@pytest.mark.parametrize("kanit", [False, True])
def test_soru_yazip_baska_eylem_secerse_soru_esas_alinir(arac, kanit):
    """'şarj et' -> model {"eylem":"dur","soru":"Şarj etmek için nereye dönmeliyim?"} üretti (Qwen).
    Pilot 'dur' demedi: araç durdurulmamalı, soru sorulmalı (soru sormak her zaman güvenli taraf).
    Şarj artık kuralla cevaplandığı için (sarj_istegi) aynı durum başka bir cümleyle denenir."""
    yanit = {"eylem": "dur", "soru": "Fotoğraf için nereye dönmeliyim?"}
    sonuc, _ = anla(yanit, metin="fotoğraf çek", arac=arac, kanit_denetimi=kanit)
    assert sonuc.komut == Netlestir(soru="Fotoğraf için nereye dönmeliyim?")
    assert sonuc.kanit_notu and "soru" in sonuc.kanit_notu


def test_bos_soru_alani_eylemi_bozmaz():
    sonuc, _ = anla({"eylem": "eve_don", "soru": "   "})
    assert sonuc.komut == EveDon()
