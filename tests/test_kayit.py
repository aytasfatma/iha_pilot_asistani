"""Uçuş kaydı (JSONL) testleri. Geçici klasör kullanılır; gerçek kayitlar/ klasörüne yazılmaz."""

import json

from fastapi.testclient import TestClient

from iha_asistani.kayit import UcusKaydi, kayit_oku
from iha_asistani.web.sunucu import uygulama_olustur
from tests.test_web import sunucu_kur


def test_satirlar_aninda_diske_yazilir(tmp_path):
    k = UcusKaydi(tmp_path, ad="deneme")
    k.yaz("komut", metin="kalk", sonuc="uygulandi")
    # Kapatmadan okunabilmeli (program çökse bile kayıt kalsın).
    (satir,) = list(kayit_oku(tmp_path / "deneme.jsonl"))
    assert satir["tur"] == "komut" and satir["metin"] == "kalk" and "saat" in satir
    k.kapat()
    k.yaz("komut", metin="kapandıktan sonra")  # hata vermez, yazmaz
    assert len(list(kayit_oku(k.dosya))) == 1


def test_ayni_adla_ikinci_oturum_uzerine_yazmaz(tmp_path):
    a, b = UcusKaydi(tmp_path, ad="x"), UcusKaydi(tmp_path, ad="x")
    assert a.dosya != b.dosya and b.dosya.name == "x_2.jsonl"


def test_bozuk_satir_atlanir(tmp_path):
    dosya = tmp_path / "bozuk.jsonl"
    dosya.write_text('{"tur": "komut"}\n{"tur": "yarım\n\n{"tur": "uyari"}\n', encoding="utf-8")
    assert [s["tur"] for s in kayit_oku(dosya)] == ["komut", "uyari"]


def test_turkce_karakterler_okunabilir_kalir(tmp_path):
    k = UcusKaydi(tmp_path, ad="tr")
    k.yaz("komut", metin="bahçeye git, yükseklik ölç")
    assert "bahçeye git, yükseklik ölç" in k.dosya.read_text(encoding="utf-8")


def test_pilot_ekrani_oturumu_bastan_sona_kaydeder(tmp_path):
    sunucu = sunucu_kur({"eylem": "kalk", "irtifa_m": 40}, zamani_otomatik_ilerlet=False)
    sunucu.kaydedici = None
    k = UcusKaydi(tmp_path, ad="oturum")
    # Sunucu oluşturulurken verilmiş gibi bağla:
    sunucu.kaydedici = k
    sunucu.yonetici.kaydedici = k
    k.yaz("oturum", **sunucu.oturum_bilgisi())
    with TestClient(uygulama_olustur(sunucu)) as istemci:
        istemci.post("/api/komut", json={"metin": "40 metreye kalk", "kaynak": "ses", "ses_guveni": 0.9})
        sunucu.yonetici.calistir(25)
        with sunucu.kilit:
            sunucu._telemetri_kaydet()
        istemci.post("/api/dogrudan", json={"eylem": "git", "hedef": {"x": 0, "y": 200}})  # yasak bölge
        istemci.post("/api/senaryo/hava", json={"ruzgar_kt": 26})
        assert istemci.get("/api/harita").json()["kayit_dosyasi"] == "oturum.jsonl"
    satirlar = list(kayit_oku(k.dosya))
    turler = [s["tur"] for s in satirlar]
    assert turler[0] == "oturum" and turler[-1] == "oturum_sonu"
    assert {"komut", "telemetri", "senaryo", "uyari"} <= set(turler)

    oturum = satirlar[0]
    assert oturum["model"] == "qwen2.5:7b" and oturum["talimat_surumu"] == 5
    assert oturum["model_secenekleri"] == {"temperature": 0, "seed": 42}
    assert oturum["guvenlik_ayarlari"]["azami_irtifa_m"] == 120

    kalk, git = [s for s in satirlar if s["tur"] == "komut" and s["kaynak"] == "pilot"]
    otomatik = [s for s in satirlar if s["tur"] == "komut" and s["kaynak"] == "izleyici"]
    assert otomatik and otomatik[0]["komut"] == {"eylem": "eve_don"}  # S3'ün kendi kararı da kayıtta
    assert kalk["metin"] == "40 metreye kalk" and kalk["sonuc"] == "uygulandi"
    assert kalk["giris"] == {"tur": "ses", "guven": 0.9, "sure_s": None}
    assert kalk["komut"] == {"eylem": "kalk", "irtifa_m": 40.0} and "sim_zaman_s" in kalk
    assert git["sonuc"] == "reddedildi" and "G3" in git["kurallar"]

    tel = next(s for s in satirlar if s["tur"] == "telemetri")
    assert tel["havada"] and tel["irtifa_m"] == 40
    uyari = next(s for s in satirlar if s["tur"] == "uyari")
    assert uyari["kod"] == "S3"
    json.dumps(satirlar)  # hepsi JSON'a çevrilebilir


def test_kayit_kapaliyken_sorunsuz_calisir():
    sunucu = sunucu_kur({"eylem": "kalk", "irtifa_m": 40})
    assert sunucu.kaydedici is None
    with TestClient(uygulama_olustur(sunucu)) as istemci:
        assert istemci.post("/api/komut", json={"metin": "40 metreye kalk"}).json()["tur"] == "uygulandi"
        assert istemci.get("/api/harita").json()["kayit_dosyasi"] is None
