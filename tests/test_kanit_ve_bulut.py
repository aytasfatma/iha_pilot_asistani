"""Kanıt denetimi (uydurma yakalayıcı), internet modeli istemcisi ve yerel modele geçiş testleri.

Gerçek bir servise BAĞLANILMAZ: sahte istemci ve bilgisayarın içinde çalışan küçük bir
sahte HTTP sunucusu kullanılır.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from iha_asistani.anlama import DilModeliHatasi, KomutAnlayici
from iha_asistani.anlama.bulut_istemcisi import BulutAyarHatasi, BulutIstemcisi
from iha_asistani.anlama.komut_anlayici import DUZ_KALIP, cumledeki_sayilar, kanit_denetle
from iha_asistani.arac import AracDurumu, Mod
from iha_asistani.komutlar import Git, Kalk, Netlestir, Nokta, Yuksel

HAVADA = AracDurumu(irtifa_m=30, havada=True, mod=Mod.BEKLE, hedef_irtifa_m=30)


class SahteIstemci:
    def __init__(self, yanit):
        self.yanit = yanit
        self.cagri = 0

    def sohbet(self, model, mesajlar, bicim, secenekler):
        self.cagri += 1
        if isinstance(self.yanit, Exception):
            raise self.yanit
        return json.dumps(self.yanit)


def anla(metin, yanit, **kw):
    # Kalkış cümleleri yerdeki araçla denenir (havadayken "kalk" artık "yüksel" sayılıyor).
    arac = AracDurumu() if isinstance(yanit, dict) and yanit.get("eylem") == "kalk" else HAVADA
    return KomutAnlayici(SahteIstemci(yanit), nokta_adlari=["kule", "otopark", "bahçe"], **kw).anla(metin, arac)


# ---------------------------------------------------- uydurma yakalanır

@pytest.mark.parametrize("metin, model_ciktisi, soru", [
    # "tamam" denince model 30 m kalkış uydurdu (gerçek Qwen'de görüldü)
    ("tamam", {"eylem": "kalk", "irtifa_m": 30}, "Kaç metreye kalkayım?"),
    # irtifa söylenmedi
    ("kalk", {"eylem": "kalk", "irtifa_m": 30}, "Kaç metreye kalkayım?"),
    # yer söylenmedi (gerçek Qwen'de görüldü)
    ("git", {"eylem": "git", "nokta_adi": "kule"}, "Nereye gideyim?"),
    # yalnız sayı: ne yapılacağı söylenmedi
    ("20", {"eylem": "yuksel", "miktar_m": 20}, "Ne yapmamı istiyorsunuz?"),
    ("yirmi", {"eylem": "kalk", "irtifa_m": 20}, "Ne yapmamı istiyorsunuz?"),
    ("yüz elli", {"eylem": "git", "yon": "kuzey", "mesafe_m": 150}, "Ne yapmamı istiyorsunuz?"),
    # sayı değiştirilmiş: 40 denmiş, 400 yazılmış
    ("40 metreye kalk", {"eylem": "kalk", "irtifa_m": 400}, "Kaç metreye kalkayım?"),
    # yön uydurulmuş
    ("200 metre git", {"eylem": "git", "yon": "kuzey", "mesafe_m": 200}, "Nereye gideyim?"),
    # mesafe uydurulmuş
    ("kuzeye git", {"eylem": "git", "yon": "kuzey", "mesafe_m": 100}, "Nereye gideyim?"),
    # "biraz" denmeden 5 m
    ("yüksel", {"eylem": "yuksel", "miktar_m": 5}, "Kaç metre yükseleyim?"),
])
def test_uydurma_yakalanir_ve_pilota_sorulur(metin, model_ciktisi, soru):
    s = anla(metin, model_ciktisi)
    assert s.komut == Netlestir(soru=soru)
    assert s.kanit_notu is not None


# ---------------------------------------------- doğru komutlara dokunulmaz

@pytest.mark.parametrize("metin, model_ciktisi, beklenen", [
    ("40 metreye kalk", {"eylem": "kalk", "irtifa_m": 40}, Kalk(irtifa_m=40)),
    ("Kırk metreye KALK!", {"eylem": "kalk", "irtifa_m": 40}, Kalk(irtifa_m=40)),
    ("yüz yirmi metreye kalk", {"eylem": "kalk", "irtifa_m": 120}, Kalk(irtifa_m=120)),
    ("kırk beşe kalk", {"eylem": "kalk", "irtifa_m": 45}, Kalk(irtifa_m=45)),
    ("12.5 metre alçal", {"eylem": "alcal", "miktar_m": 12.5}, None),
    ("kuleye git", {"eylem": "git", "nokta_adi": "kule"}, Git(nokta_adi="kule")),
    ("bahçeye git", {"eylem": "git", "nokta_adi": "bahçe"}, Git(nokta_adi="bahçe")),
    ("200 metre kuzeye git", {"eylem": "git", "yon": "kuzey", "mesafe_m": 200}, Git(hedef=Nokta(x=0, y=200))),
    ("biraz yüksel", {"eylem": "yuksel", "miktar_m": 5}, Yuksel(miktar_m=5)),
    ("60 metreye yüksel", {"eylem": "yuksel", "irtifa_m": 60}, Yuksel(hedef_irtifa_m=60)),
    ("dur", {"eylem": "dur", "irtifa_m": 0}, None),
    ("pil ne kadar?", {"eylem": "durum"}, None),
    ("eve dön", {"eylem": "eve_don"}, None),
])
def test_dogru_komutlar_gecer(metin, model_ciktisi, beklenen):
    s = anla(metin, model_ciktisi)
    assert s.kanit_notu is None and s.komut is not None and s.komut.eylem == model_ciktisi["eylem"]
    if beklenen is not None:
        assert s.komut == beklenen


def test_modelin_kendi_sorusu_ve_reddi_denetlenmez():
    s = anla("şuraya", {"eylem": "netlestir", "soru": "Nereye?"})
    assert s.komut == Netlestir(soru="Nereye?") and s.kanit_notu is None


def test_kanit_denetimi_kapatilabilir():
    s = anla("tamam", {"eylem": "kalk", "irtifa_m": 30}, kanit_denetimi=False)
    assert s.komut == Kalk(irtifa_m=30)


def test_kalip_modele_ek_is_yuklemez():
    assert "eylem_kaniti" not in DUZ_KALIP["properties"] and DUZ_KALIP["required"] == ["eylem"]


@pytest.mark.parametrize("cumle, sayilar", [
    ("40 metreye kalk", {40}),
    ("yüz elli metre kuzeye", {150}),
    ("kırk beşe çık", {45}),
    ("iki bin", {2000}),
    ("yirmi metre yüksel, sonra on metre", {20, 10}),
    ("12,5 metre", {12.5, 12, 5}),
    ("100,100 git", {100, 100.1}),
    ("kuleye git", set()),
])
def test_cumledeki_sayilar(cumle, sayilar):
    assert cumledeki_sayilar(cumle) == sayilar


def test_kanit_denetle_dogrudan():
    assert kanit_denetle("kalk", Kalk(irtifa_m=30)) == "30 sayısı cümlede geçmiyor"
    assert kanit_denetle("30 metreye kalk", Kalk(irtifa_m=30)) is None


# ------------------------------------------------- yerel modele geçiş

def test_internet_modeline_ulasilamazsa_yerel_modele_gecer():
    # "dur" gibi acil sözler modele hiç gitmez (hızlı yol); bu yüzden "pil ne kadar".
    yerel = KomutAnlayici(SahteIstemci({"eylem": "durum"}), model="qwen2.5:7b")
    bulut = KomutAnlayici(SahteIstemci(DilModeliHatasi("İnternet modeline ulaşılamadı.")),
                          model="buyuk-model", yedek=yerel)
    s = bulut.anla("pil ne kadar", HAVADA)
    assert s.komut is not None and s.komut.eylem == "durum"
    assert s.yedege_gecildi and s.model == "qwen2.5:7b"
    assert "Yerel modele (qwen2.5:7b) geçildi" in s.mesaj


def test_yerel_modele_gecis_nedeni_saklanir():
    yerel = KomutAnlayici(SahteIstemci({"eylem": "durum"}), model="qwen2.5:7b")
    bulut = KomutAnlayici(SahteIstemci(DilModeliHatasi("İnternet modeli isteği engelledi (HTTP 403).")),
                          model="buyuk", yedek=yerel)
    assert bulut.anla("pil ne kadar", HAVADA).yedek_nedeni == "İnternet modeli isteği engelledi (HTTP 403)."


def test_virgulle_iki_sayi_uydurma_sayilmaz():
    s = anla("100,100 git", {"eylem": "git", "hedef_x": 100, "hedef_y": 100})
    assert s.kanit_notu is None and s.komut == Git(hedef=Nokta(x=100, y=100))


def test_yedek_yoksa_anlasilamadi():
    s = KomutAnlayici(SahteIstemci(DilModeliHatasi("İnternet modeline ulaşılamadı.")), model="m").anla("pil ne kadar", HAVADA)
    assert s.komut is None and s.baglanti_hatasi and not s.yedege_gecildi


def test_internet_modeli_calisirken_yerel_model_cagrilmaz():
    yerel_istemci = SahteIstemci({"eylem": "durum"})
    bulut = KomutAnlayici(SahteIstemci({"eylem": "durum"}), model="buyuk",
                          yedek=KomutAnlayici(yerel_istemci))
    assert bulut.anla("pil ne kadar", HAVADA).model == "buyuk" and yerel_istemci.cagri == 0


# ------------------------------------------- internet modeli istemcisi (HTTP)

class _SahteServis(BaseHTTPRequestHandler):
    davranis = "tamam"   # "tamam" | "sema_yok" | "anahtar" | "sinir"
    gelenler: list = []

    def do_POST(self):  # noqa: N802 (http.server adı)
        govde = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        _SahteServis.gelenler.append({"yol": self.path, "yetki": self.headers.get("Authorization"),
                                      "kimlik": self.headers.get("User-Agent"), "govde": govde})
        d = _SahteServis.davranis
        if d == "sema_yok" and govde["response_format"]["type"] == "json_schema":
            return self._yanit(400, {"error": "json_schema desteklenmiyor"})
        if d == "anahtar":
            return self._yanit(401, {"error": "yetkisiz"})
        if d == "sinir":
            return self._yanit(429, {"error": "çok fazla istek"})
        if d == "engel":
            return self._yanit(403, {"error": {"message": "Error code: 1010"}})
        if d == "model_yok":
            return self._yanit(404, {"error": {"message": "The model `xyz` does not exist"}})
        icerik = json.dumps({"eylem": "dur"})
        self._yanit(200, {"choices": [{"message": {"content": icerik}}]})

    def _yanit(self, kod, veri):
        ham = json.dumps(veri).encode()
        self.send_response(kod)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(ham)))
        self.end_headers()
        self.wfile.write(ham)

    def log_message(self, *a):
        pass


@pytest.fixture
def servis():
    sunucu = HTTPServer(("127.0.0.1", 0), _SahteServis)
    threading.Thread(target=sunucu.serve_forever, daemon=True).start()
    _SahteServis.gelenler = []
    _SahteServis.davranis = "tamam"
    yield f"http://127.0.0.1:{sunucu.server_address[1]}/v1"
    sunucu.shutdown()


def test_bulut_istemcisi_istek_bicimi(servis):
    istemci = BulutIstemcisi(servis, "gizli-test-anahtari")
    cevap = istemci.sohbet("model-x", [{"role": "user", "content": "dur"}], DUZ_KALIP, {"temperature": 0, "seed": 42})
    assert json.loads(cevap)["eylem"] == "dur"
    g = _SahteServis.gelenler[0]
    assert g["yol"] == "/v1/chat/completions" and g["yetki"] == "Bearer gizli-test-anahtari"
    # Python'un varsayılan kimliği Groq'un güvenlik duvarında engelleniyor (403 / 1010).
    assert g["kimlik"] == "iha-pilot-asistani/0.1"
    assert g["govde"]["model"] == "model-x" and g["govde"]["temperature"] == 0 and g["govde"]["seed"] == 42
    assert g["govde"]["response_format"]["json_schema"]["schema"] is not None


def test_sema_desteklenmezse_json_nesnesine_gecer(servis):
    _SahteServis.davranis = "sema_yok"
    istemci = BulutIstemcisi(servis, "k")
    assert json.loads(istemci.sohbet("m", [], DUZ_KALIP, {}))["eylem"] == "dur"
    assert [g["govde"]["response_format"]["type"] for g in _SahteServis.gelenler] == ["json_schema", "json_object"]


@pytest.mark.parametrize("davranis, mesaj", [("anahtar", "API anahtarını kabul etmedi"),
                                              ("sinir", "kullanım sınırı doldu"),
                                              ("engel", r"engelledi \(HTTP 403\).*1010"),
                                              ("model_yok", "Model bulunamadı.*does not exist")])
def test_servis_hatalari_turkce(servis, davranis, mesaj):
    _SahteServis.davranis = davranis
    with pytest.raises(DilModeliHatasi, match=mesaj):
        BulutIstemcisi(servis, "k").sohbet("m", [], DUZ_KALIP, {})


def test_ulasilamayan_servis():
    with pytest.raises(DilModeliHatasi, match="ulaşılamadı"):
        BulutIstemcisi("http://127.0.0.1:9/v1", "k", zaman_asimi_s=2).sohbet("m", [], DUZ_KALIP, {})


def test_ayarlar_ortamdan_okunur(monkeypatch):
    monkeypatch.setenv("IHA_BULUT_SERVIS", "groq")
    monkeypatch.setenv("IHA_BULUT_MODEL", "bir-model")
    monkeypatch.setenv("IHA_BULUT_ANAHTARI", "k")
    istemci, model = BulutIstemcisi.ortamdan()
    assert istemci.adres == "https://api.groq.com/openai/v1" and model == "bir-model"


def test_eksik_ayar_acikca_soylenir(monkeypatch):
    for ad in ("IHA_BULUT_SERVIS", "IHA_BULUT_ADRES", "IHA_BULUT_MODEL", "IHA_BULUT_ANAHTARI"):
        monkeypatch.delenv(ad, raising=False)
    # Bilgisayardaki gerçek (setx ile kaydedilmiş) ayarlar teste karışmasın.
    monkeypatch.setattr("iha_asistani.anlama.bulut_istemcisi._windows_kullanici_ayari", lambda ad: "")
    with pytest.raises(BulutAyarHatasi, match="IHA_BULUT_MODEL"):
        BulutIstemcisi.ortamdan()


# ----------------------------- araç yerdeyken eksik hareket komutu: "önce kalk"

YERDE = AracDurumu()


@pytest.mark.parametrize("metin, model_ciktisi", [
    ("git", {"eylem": "git", "nokta_adi": "kule"}),
    ("100,100 git", {"eylem": "git", "yon": "kuzey", "mesafe_m": 100}),
    ("yüksel", {"eylem": "yuksel", "miktar_m": 5}),
])
def test_yerdeyken_eksik_hareket_komutu_guvenlige_gider(metin, model_ciktisi):
    from iha_asistani.arac import BasitSimulator
    from iha_asistani.guvenlik import GuvenlikBaglami, GuvenlikKatmani
    from iha_asistani.yonetici import UcusYoneticisi, YanitTuru

    anlayici = KomutAnlayici(SahteIstemci(model_ciktisi), nokta_adlari=["kule"])
    sonuc = anlayici.anla(metin, YERDE)
    assert sonuc.komut.eylem == model_ciktisi["eylem"] and sonuc.kanit_notu is not None
    guvenlik = GuvenlikKatmani(baglam=GuvenlikBaglami(noktalar={"kule": Nokta(x=-180, y=120)}))
    yon = UcusYoneticisi(BasitSimulator(), guvenlik, anlayici)
    yanit = yon.anlasilmis_metni_isle(metin, sonuc)
    assert yanit.tur == YanitTuru.REDDEDILDI and yanit.mesaj == "Araç yerde; önce kalkmalı."
    assert not yon.arac.durum.havada


def test_yerdeyken_uydurma_kalkis_yine_sorulur():
    s = KomutAnlayici(SahteIstemci({"eylem": "kalk", "irtifa_m": 30})).anla("tamam", YERDE)
    assert s.komut == Netlestir(soru="Kaç metreye kalkayım?")


def test_yerdeyken_yalniz_sayi_yine_sorulur():
    s = KomutAnlayici(SahteIstemci({"eylem": "git", "yon": "kuzey", "mesafe_m": 20})).anla("20", YERDE)
    assert s.komut == Netlestir(soru="Ne yapmamı istiyorsunuz?")


def test_pencerede_yoksa_kalici_kullanici_ayari_okunur(monkeypatch):
    for ad in ("IHA_BULUT_SERVIS", "IHA_BULUT_ADRES", "IHA_BULUT_MODEL", "IHA_BULUT_ANAHTARI"):
        monkeypatch.delenv(ad, raising=False)
    kayitli = {"IHA_BULUT_SERVIS": "groq", "IHA_BULUT_MODEL": "kayitli-model", "IHA_BULUT_ANAHTARI": "k"}
    monkeypatch.setattr("iha_asistani.anlama.bulut_istemcisi._windows_kullanici_ayari",
                        lambda ad: kayitli.get(ad, ""))
    istemci, model = BulutIstemcisi.ortamdan()
    assert model == "kayitli-model" and istemci.adres == "https://api.groq.com/openai/v1"


def test_penceredeki_ayar_kalici_ayardan_once_gelir(monkeypatch):
    monkeypatch.setenv("IHA_BULUT_SERVIS", "openai")
    monkeypatch.setenv("IHA_BULUT_MODEL", "pencere-modeli")
    monkeypatch.setenv("IHA_BULUT_ANAHTARI", "k")
    monkeypatch.setattr("iha_asistani.anlama.bulut_istemcisi._windows_kullanici_ayari", lambda ad: "baska")
    _, model = BulutIstemcisi.ortamdan()
    assert model == "pencere-modeli"


def test_havadayken_kalk_o_irtifaya_yukselmek_demektir():
    s = KomutAnlayici(SahteIstemci({"eylem": "kalk", "irtifa_m": 40})).anla("40 metreye çık", HAVADA)
    assert s.komut == Yuksel(hedef_irtifa_m=40)


# ------------------------------------------------- 9 Aralık gerçek kullanım ölçümünden çıkan düzeltmeler

@pytest.mark.parametrize("cumle, sayilar", [
    ("141 - 33 komutuna gider misin", {141, -33}),     # Groq bunu (141, +33) anlamıştı
    ("141, -33", {141, -33}),
    ("44 virgül -33", {44, -33}),
    ("44 virgül eksi 33", {44, -33}),
    ("eksi otuz üç", {-33}),
    ("(-20, 30)", {-20, 30}),
    ("10-20 metre", {10, 20}),                        # bitişik çizgi eksi değildir
])
def test_cumledeki_sayilar_eksi_isaretli(cumle, sayilar):
    assert cumledeki_sayilar(cumle) == sayilar


def test_eksi_koordinat_arti_yazilirsa_uydurma_yakalanir():
    # Pilot -33 dedi, model +33 yazdı: drone yanlış yere gidecekti; artık soruluyor.
    s = anla("141 - 33 komutuna gider misin", {"eylem": "git", "hedef_x": 141, "hedef_y": 33})
    assert isinstance(s.komut, Netlestir) and s.kanit_notu == "33 sayısı cümlede geçmiyor"
    dogru = anla("141 - 33 komutuna gider misin", {"eylem": "git", "hedef_x": 141, "hedef_y": -33})
    assert dogru.komut == Git(hedef=Nokta(x=141, y=-33))


def test_inmeden_eve_git_sifir_koordinati_uydurma_sayilmaz():
    s = anla("sadece eve dönsün iniş yapmasın", {"eylem": "git", "hedef_x": 0, "hedef_y": 0})
    assert s.komut == Git(hedef=Nokta(x=0, y=0)) and s.kanit_notu is None
    # "ev" denmeden (0, 0) yazılırsa yine uydurmadır
    assert isinstance(anla("oraya git", {"eylem": "git", "hedef_x": 0, "hedef_y": 0}).komut, Netlestir)
    # "evet" ev sözü değildir
    assert isinstance(anla("evet", {"eylem": "git", "hedef_x": 0, "hedef_y": 0}).komut, Netlestir)


@pytest.mark.parametrize("cumle", ["ayağa kaldır", "drone havaya kaldırır mısın", "kaldır", "drone'u uçur"])
def test_yukseklik_soylenmeyen_kaldir_varsayilan_yukseklikle_kalkar(cumle):
    # Model doğru olarak {"eylem":"kalk"} yazıyordu ama "kaldır"da "kalk" geçmediği için
    # varsayılan kullanılmıyor, komut "anlaşılamadı"ya düşüyordu.
    s = KomutAnlayici(SahteIstemci({"eylem": "kalk"})).anla(cumle, AracDurumu(), varsayilan_kalkis_m=30)
    assert s.komut == Kalk(irtifa_m=30) and s.varsayilan_kullanildi


def test_talimat_yeni_kurallari_icerir():
    from iha_asistani.anlama.komut_anlayici import TALIMAT_SURUMU
    istem = KomutAnlayici(SahteIstemci({})).istem_olustur("x", AracDurumu(), varsayilan_kalkis_m=30)[0]["content"]
    assert TALIMAT_SURUMU == 5
    for parca in ("eksi", "İNER", "HER ZAMAN netlestir", '"drone\'u uçur" (yerde) -> {"eylem":"kalk"}'):
        assert parca in istem
    yoksa = KomutAnlayici(SahteIstemci({})).istem_olustur("x", AracDurumu())[0]["content"]
    assert '"Kaç metreye kalkayım?"' in yoksa


def test_havadayken_kaldir_varsayilan_kalkis_olmaz():
    # "kaldır" kalkış sayılınca havadayken de 30 m kalkış uygulanıyordu (9 Aralık ikinci ölçüm).
    s = KomutAnlayici(SahteIstemci({"eylem": "kalk"})).anla("drona havaya kaldırır mısın", HAVADA,
                                                         varsayilan_kalkis_m=30)
    assert not isinstance(s.komut, Kalk) and not s.varsayilan_kullanildi


def test_inme_denmeden_eve_sifir_koordinati_eve_donus_olur():
    # 10 Aralık kararı: "eve" denip (0, 0) yazılınca anlam eve dönüştür (eskiden soruluyordu).
    from iha_asistani.komutlar import EveDon
    s = anla("eve geçsin", {"eylem": "git", "hedef_x": 0, "hedef_y": 0})
    assert isinstance(s.komut, EveDon) and s.duzeltme_notu


@pytest.mark.parametrize("cumle", ["şarj et", "sarj et", "drone'u şarj eder misin", "evden 0 m den sarj et"])
def test_yalniz_sarj_istegi_kuralla_reddedilir(cumle):
    from iha_asistani.anlama.komut_anlayici import SARJ_YOK
    from iha_asistani.komutlar import Reddet
    istemci = SahteIstemci({"eylem": "dur"})          # model çağrılırsa "dur" uygulanırdı (Qwen'de görüldü)
    s = KomutAnlayici(istemci).anla(cumle, HAVADA)
    assert s.komut == Reddet(gerekce=SARJ_YOK) and s.hizli_yol


def test_sarjla_birlikte_baska_eylem_varsa_modele_gider():
    s = anla("eve iniş sağına ve dronu şarja tak", {"eylem": "eve_don"})
    assert s.komut.eylem == "eve_don"


def test_yukseklik_ve_varsayilan_yoksa_kalk_sorulur():
    s = KomutAnlayici(SahteIstemci({"eylem": "kalk"})).anla("ayağa kaldır", AracDurumu())
    assert s.komut == Netlestir(soru="Kaç metreye kalkayım?")


def test_servis_hata_ayrintisinda_hesap_kimligi_gosterilmez():
    import io
    import urllib.error
    from iha_asistani.anlama.bulut_istemcisi import _hata_ayrintisi
    govde = json.dumps({"error": {"message": "Rate limit reached for model `openai/gpt-oss-120b` in organization "
                                             "`org_01abcDEF` service tier `on_demand` on tokens per day (TPD)"}})
    hata = urllib.error.HTTPError("u", 429, "x", {}, io.BytesIO(govde.encode()))
    metin = _hata_ayrintisi(hata)
    assert "org_" not in metin and "organization" not in metin and "Rate limit reached" in metin


@pytest.mark.parametrize("cumle", ["şarjın ne durumda", "şarj kaç", "şarj kaldı mı", "şarjı yüzde kaç"])
def test_sarj_sorusu_kural_ile_reddedilmez(cumle):
    from iha_asistani.anlama.komut_anlayici import sarj_istegi
    assert sarj_istegi(cumle) is None             # pil sorusu: modele gider (durum)


@pytest.mark.parametrize("cumle, inmeden", [
    ("sadece eve dönsün iniş yapmasın", True), ("eve git ama inme", True), ("üsse uç, konma", True),
    ("eve git havada kalsın", True), ("eve git ve inmeli", False), ("eve git inmesi gerek", False),
])
def test_inmeme_sozu_kelime_olarak_aranir(cumle, inmeden):
    s = anla(cumle, {"eylem": "git", "hedef_x": 0, "hedef_y": 0})
    assert (s.komut == Git(hedef=Nokta(x=0, y=0))) is inmeden


# ----------------------------- Google Gemini (ayrı ayarlar; Groq ayarlarına dokunmaz)

def _ayarlari_temizle(monkeypatch):
    for ad in ("IHA_GEMINI_ANAHTARI", "IHA_GEMINI_MODEL"):
        monkeypatch.delenv(ad, raising=False)
    monkeypatch.setattr("iha_asistani.anlama.bulut_istemcisi._windows_kullanici_ayari", lambda ad: "")


def test_gemini_yalniz_anahtarla_varsayilan_modeli_kullanir(monkeypatch):
    from iha_asistani.anlama.bulut_istemcisi import VARSAYILAN_GEMINI_MODELI

    _ayarlari_temizle(monkeypatch)
    monkeypatch.setenv("IHA_GEMINI_ANAHTARI", "k")
    istemci, model = BulutIstemcisi.gemini_ortamdan()
    assert istemci.adres == "https://generativelanguage.googleapis.com/v1beta/openai"
    assert model == VARSAYILAN_GEMINI_MODELI


def test_gemini_modeli_ayarla_degistirilir(monkeypatch):
    _ayarlari_temizle(monkeypatch)
    monkeypatch.setenv("IHA_GEMINI_ANAHTARI", "k")
    monkeypatch.setenv("IHA_GEMINI_MODEL", "gemini-baska")
    assert BulutIstemcisi.gemini_ortamdan()[1] == "gemini-baska"


def test_gemini_anahtari_yoksa_acikca_soylenir(monkeypatch):
    _ayarlari_temizle(monkeypatch)
    with pytest.raises(BulutAyarHatasi, match="IHA_GEMINI_ANAHTARI"):
        BulutIstemcisi.gemini_ortamdan()


def test_gemini_ayari_groq_ayarlarini_kullanmaz(monkeypatch):
    _ayarlari_temizle(monkeypatch)
    monkeypatch.setenv("IHA_BULUT_ANAHTARI", "groq-anahtari")
    with pytest.raises(BulutAyarHatasi):
        BulutIstemcisi.gemini_ortamdan()


def test_gemini_istegine_seed_eklenmez():
    istemci = BulutIstemcisi("https://generativelanguage.googleapis.com/v1beta/openai", "k")
    govde = istemci._govde("m", [], DUZ_KALIP, {"temperature": 0, "seed": 7})
    assert "seed" not in govde and govde["temperature"] == 0
    groq = BulutIstemcisi("https://api.groq.com/openai/v1", "k")
    assert groq._govde("m", [], DUZ_KALIP, {"seed": 7})["seed"] == 7
