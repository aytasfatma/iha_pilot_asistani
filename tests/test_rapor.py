"""Uçuş raporu testleri: kayıttan özet çıkarma ve rapor adresleri."""

import pytest
from fastapi.testclient import TestClient

from iha_asistani.kayit import UcusKaydi, kayit_oku
from iha_asistani.kayit.rapor import kayit_listesi, rapor_olustur
from iha_asistani.web.sunucu import uygulama_olustur
from tests.test_web import sunucu_kur


def ornek_kayit(klasor, ad="20261130_120000"):
    k = UcusKaydi(klasor, ad=ad)
    k.yaz("oturum", model="openai/gpt-oss-120b", model_servisi="Groq", yedek_model="qwen2.5:7b",
          talimat_surumu=2, kanit_denetimi=True, arac="basit", kod_surumu="abc123",
          guvenlik_ayarlari={"ev_yaricapi_m": 500},
          yasak_bolge_koseleri=[{"ad": "NOTAM", "koseler": [[0, 0], [10, 0], [10, 10]]}],
          noktalar={"kule": [-180, 120]}, guvenli_inis_noktalari=[[-120, -200]])
    k.yaz("komut", sim_zaman_s=1.0, kaynak="pilot", metin="kalk", giris={"tur": "ses", "guven": 0.9},
          sonuc="uygulandi", mesaj="30 metreye kalkılıyor", kurallar=[], model_sure_s=1.2, kanit_notu=None)
    k.yaz("komut", sim_zaman_s=5.0, kaynak="pilot", metin="tamam", giris={"tur": "yazi"},
          sonuc="soru", mesaj="Ne yapmamı istiyorsunuz?", kurallar=[], model_sure_s=0.8,
          kanit_notu="cümlede yalnız sayı var")
    k.yaz("komut", sim_zaman_s=6.0, kaynak="pilot", metin=None, giris={"tur": "yazi"},
          sonuc="reddedildi", mesaj="500 m istendi", kurallar=["G1", "G8"], model_sure_s=None)
    k.yaz("komut", sim_zaman_s=8.0, kaynak="pilot", metin="git kuleye", giris={"tur": "yazi"},
          sonuc="uygulandi", mesaj="...", kurallar=[], model_sure_s=3.0, yedege_gecildi=True)
    for i, (x, y, z) in enumerate([(0, 0, 0), (0, 0, 10), (30, 40, 20), (60, 80, 20)]):
        k.yaz("telemetri", sim_zaman_s=float(i), x_m=x, y_m=y, irtifa_m=z, pil_yuzde=100 - i,
              mod="GIT", havada=z > 0, evden_uzaklik_m=(x * x + y * y) ** 0.5)
    k.yaz("senaryo", sim_zaman_s=9.0, olay="notam_ac", ad="NOTAM-1", merkez=[100, 100], boyut_m=150)
    k.yaz("uyari", sim_zaman_s=9.5, kod="S4", seviye="bilgi", mesaj="Yeni yasak bölge açıldı")
    k.yaz("komut", sim_zaman_s=10.0, kaynak="izleyici", metin="S3: eve dönüş", sonuc="uygulandi", mesaj="",
          kurallar=[], model_sure_s=None)
    k.yaz("oturum_sonu", olay_sayisi=5)
    k.kapat()
    return k.dosya


def test_rapor_ozeti(tmp_path):
    r = rapor_olustur(list(kayit_oku(ornek_kayit(tmp_path))))
    o, u, k = r["oturum"], r["ucus"], r["komutlar"]
    assert o["model"] == "openai/gpt-oss-120b" and o["model_servisi"] == "Groq" and o["duzgun_kapandi"]
    assert u["havada_s"] == 3 and u["yol_m"] == pytest.approx(100)  # (0,0)->(30,40)->(60,80)
    assert u["azami_irtifa_m"] == 20 and u["azami_evden_uzaklik_m"] == 100
    assert u["pil_baslangic"] == 100 and u["pil_son"] == 97
    assert k["pilot"] == 4 and k["izleyici"] == 1
    assert k["sonuclar"] == {"uygulandi": 2, "soru": 1, "reddedildi": 1}
    assert (k["sesli"], k["yazili"], k["dugme"]) == (1, 2, 1)
    assert k["uydurma_yakalanan"] == 1 and k["yerel_modele_gecis"] == 1
    assert k["model_sure_ortanca_s"] == 1.2 and k["model_sure_en_uzun_s"] == 3.0
    assert k["kurallar"] == {"G1": 1, "G8": 1}
    assert r["harita"]["senaryo_notamlari"] == [{"ad": "NOTAM-1", "merkez": [100, 100], "boyut_m": 150}]
    assert r["harita"]["yasak_bolgeler"][0]["ad"] == "NOTAM"
    assert [e["tur"] for e in r["olaylar"]] == ["komut"] * 4 + ["senaryo", "uyari", "komut"]
    assert r["olaylar"][4]["mesaj"].startswith("NOTAM-1 açıldı")
    assert r["telemetri"]["irtifa"] == [0, 10, 20, 20]


def test_bos_ya_da_yarim_kayit_cokmez(tmp_path):
    k = UcusKaydi(tmp_path, ad="yarim")
    k.yaz("oturum", model="qwen2.5:7b")
    k.kapat()
    r = rapor_olustur(list(kayit_oku(k.dosya)))
    assert r["ucus"]["havada_s"] == 0 and r["komutlar"]["pilot"] == 0
    assert not r["oturum"]["duzgun_kapandi"] and r["komutlar"]["model_sure_ortanca_s"] is None


def test_kayit_listesi_en_yeni_once(tmp_path):
    ornek_kayit(tmp_path, "20261130_100000")
    ornek_kayit(tmp_path, "20261130_120000")
    liste = kayit_listesi(tmp_path)
    assert [x["ad"] for x in liste] == ["20261130_120000.jsonl", "20261130_100000.jsonl"]
    assert liste[0]["komut_sayisi"] == 4 and liste[0]["model"] == "openai/gpt-oss-120b"


@pytest.fixture
def rapor_istemcisi(tmp_path):
    ornek_kayit(tmp_path)
    (tmp_path.parent / "gizli.jsonl").write_text('{"tur": "oturum"}\n', encoding="utf-8")
    sunucu = sunucu_kur()
    sunucu.kaydedici = UcusKaydi(tmp_path, ad="20261130_130000")  # bu oturumun kendi dosyası
    with TestClient(uygulama_olustur(sunucu)) as istemci:
        yield istemci


def test_rapor_sayfasi_ve_liste(rapor_istemcisi):
    assert "Uçuş raporu" in rapor_istemcisi.get("/rapor").text
    assert rapor_istemcisi.get("/statik/rapor.js").status_code == 200
    adlar = [k["ad"] for k in rapor_istemcisi.get("/api/kayitlar").json()]
    assert adlar == ["20261130_130000.jsonl", "20261130_120000.jsonl"]


def test_rapor_getirilir(rapor_istemcisi):
    r = rapor_istemcisi.get("/api/kayitlar/20261130_120000.jsonl").json()
    assert r["ad"] == "20261130_120000.jsonl" and r["komutlar"]["pilot"] == 4
    assert r["oturum"]["suren_oturum"] is False
    assert rapor_istemcisi.get("/api/kayitlar/20261130_130000.jsonl").json()["oturum"]["suren_oturum"] is True


@pytest.mark.parametrize("ad, kod", [
    ("..%2Fgizli.jsonl", 404),     # yol dışına çıkma denemesi (ad kalıbına uymaz ya da bulunmaz)
    ("gizli.jsonl", 400),
    ("20261130_120000.txt", 400),
    ("20991231_000000.jsonl", 404),
])
def test_gecersiz_kayit_adi_reddedilir(rapor_istemcisi, ad, kod):
    assert rapor_istemcisi.get(f"/api/kayitlar/{ad}").status_code in (kod, 400, 404)
    assert rapor_istemcisi.get(f"/api/kayitlar/{ad}").status_code != 200


def test_pilot_ekraninda_rapor_baglantisi(rapor_istemcisi):
    assert 'href="/rapor"' in rapor_istemcisi.get("/").text


def test_rapor_uctan_uca_gecikme(tmp_path):
    k = UcusKaydi(tmp_path, ad="gecikme")
    k.yaz("oturum", model="m")
    for u, a in ((1.0, 0.2), (2.0, 0.4), (4.0, None)):
        k.yaz("gecikme", sim_zaman_s=1.0, metin="dur", tanima_s=0.5, istek_s=0.3, arac_s=a, uctan_uca_s=u)
    k.kapat()
    g = rapor_olustur(list(kayit_oku(k.dosya)))["gecikme"]
    assert g["sayi"] == 3 and g["uctan_uca_ortanca_s"] == 2.0 and g["uctan_uca_en_uzun_s"] == 4.0
    assert g["tanima_ortanca_s"] == 0.5 and g["istek_ortanca_s"] == 0.3 and g["arac_ortanca_s"] == 0.3


def test_senaryo_metninde_gereksiz_ondalik_yok():
    """Deney paneli olayı raporda '%50.0' değil '%50' yazılır; küsurat varsa korunur."""
    from iha_asistani.kayit.rapor import _senaryo_metni

    assert _senaryo_metni({"olay": "pil", "yuzde": 50.0}) == "Pil %50 yapıldı"
    assert _senaryo_metni({"olay": "pil", "yuzde": 37.5}) == "Pil %37.5 yapıldı"
    assert _senaryo_metni({"olay": "hava", "ruzgar_kt": 10.0, "gorus_m": 800, "yagis_mm_saat": 2.5}) == (
        "Hava: rüzgâr 10 kt, görüş 800 m, yağış 2.5 mm/sa")
