"""Görev olayları: "Kalkış tamamlandı", "Hedefe varıldı", "İniş tamamlandı" ..."""

from fastapi.testclient import TestClient

from iha_asistani.arac import BasitSimulator
from iha_asistani.guvenlik import GuvenlikKatmani
from iha_asistani.kayit import UcusKaydi, kayit_oku
from iha_asistani.kayit.rapor import rapor_olustur
from iha_asistani.komutlar import Alcal, Devam, Dur, EveDon, Git, In, Iptal, Kalk, Nokta, Yuksel
from iha_asistani.web.sunucu import ornek_baglam, uygulama_olustur
from iha_asistani.yonetici import UcusYoneticisi
from tests.test_web import sunucu_kur


def kur():
    return UcusYoneticisi(BasitSimulator(), GuvenlikKatmani(baglam=ornek_baglam()))


def ucur(y, sure_s):
    y.calistir(sure_s)
    return [o["olay"] for o in y.gorev_olaylarini_al()]


def test_kalkis_tamamlandi():
    y = kur()
    y.komut_isle(Kalk(irtifa_m=30))
    assert ucur(y, 10) == []
    olaylar = y.calistir(10) or y.gorev_olaylarini_al()
    assert [o["olay"] for o in olaylar] == ["kalkis_tamam"]
    assert olaylar[0]["mesaj"] == "Kalkış tamamlandı: 30 m'de bekliyor."


def test_hedefe_varildi_yer_adiyla():
    y = kur()
    y.komut_isle(Kalk(irtifa_m=30))
    ucur(y, 20)
    y.komut_isle(Git(nokta_adi="park"))
    y.calistir(50)
    (o,) = y.gorev_olaylarini_al()
    assert o["olay"] == "hedefe_varildi" and o["mesaj"] == "Hedefe varıldı: park (-135, 116). Bekliyor."


def test_dur_ve_iptal_varis_sayilmaz():
    y = kur()
    y.komut_isle(Kalk(irtifa_m=30))
    ucur(y, 20)
    y.komut_isle(Git(hedef=Nokta(x=0, y=-100)))
    ucur(y, 5)
    y.komut_isle(Dur())
    assert ucur(y, 5) == []
    y.komut_isle(Devam())
    assert ucur(y, 30) == ["hedefe_varildi"]
    y.komut_isle(Git(hedef=Nokta(x=0, y=-50)))
    ucur(y, 3)
    y.komut_isle(Iptal())
    assert ucur(y, 10) == []


def test_irtifaya_ulasildi():
    y = kur()
    y.komut_isle(Kalk(irtifa_m=30))
    ucur(y, 20)
    y.komut_isle(Yuksel(miktar_m=10))
    assert ucur(y, 10) == ["irtifaya_ulasildi"]
    y.komut_isle(Alcal(hedef_irtifa_m=20))
    y.calistir(15)
    assert y.gorev_olaylarini_al()[0]["mesaj"] == "20 metreye ulaşıldı."


def test_eve_donus_ve_inis():
    y = kur()
    y.komut_isle(Kalk(irtifa_m=20))
    ucur(y, 15)
    y.komut_isle(Git(hedef=Nokta(x=0, y=-100)))
    ucur(y, 25)
    y.komut_isle(EveDon())
    y.calistir(60)
    olaylar = y.gorev_olaylarini_al()
    assert [o["olay"] for o in olaylar] == ["eve_varildi", "inis_tamam"]
    assert olaylar[1]["mesaj"] == "Eve dönüş ve iniş tamamlandı, araç yerde."


def test_oldugu_yere_inis():
    y = kur()
    y.komut_isle(Kalk(irtifa_m=15))
    ucur(y, 10)
    y.komut_isle(In())
    y.calistir(20)
    (o,) = y.gorev_olaylarini_al()
    assert o["mesaj"] == "İniş tamamlandı, araç yerde."


def test_baglanti_kopunca_kendi_inis_bildirilir_eve_donmez():
    y = kur()
    y.komut_isle(Kalk(irtifa_m=20))
    ucur(y, 15)
    y.komut_isle(Git(hedef=Nokta(x=0, y=-50)))
    ucur(y, 15)
    y.arac.baglanti_kes()
    assert ucur(y, 6) == ["kendi_iniyor"]
    olaylar = y.calistir(30) or y.gorev_olaylarini_al()
    assert [o["mesaj"] for o in olaylar] == ["İniş tamamlandı, araç yerde."]
    assert y.arac.evden_uzaklik_m() > 45      # eve dönmedi, olduğu yere indi


def test_eve_donerken_baglanti_kopunca_da_olduğu_yere_iner():
    y = kur()
    y.komut_isle(Kalk(irtifa_m=20))
    ucur(y, 15)
    y.komut_isle(Git(hedef=Nokta(x=0, y=-100)))
    ucur(y, 25)
    y.komut_isle(EveDon())
    ucur(y, 3)
    y.arac.baglanti_kes()
    assert ucur(y, 6) == ["kendi_iniyor"]   # "eve varıldı" denmez
    y.calistir(30)
    assert [o["olay"] for o in y.gorev_olaylarini_al()] == ["inis_tamam"]
    assert y.arac.evden_uzaklik_m() > 40


def test_evin_ustunde_baglanti_kopunca_kendi_inis_bildirilir():
    y = kur()
    y.komut_isle(Kalk(irtifa_m=20))
    ucur(y, 15)
    y.arac.baglanti_kes()
    assert ucur(y, 6) == ["kendi_iniyor"]


def test_pilot_ekranina_ve_kayda_gider(tmp_path):
    sunucu = sunucu_kur(zamani_otomatik_ilerlet=False)
    k = UcusKaydi(tmp_path, ad="gorev")
    sunucu.kaydedici = k
    sunucu.yonetici.kaydedici = k
    with TestClient(uygulama_olustur(sunucu)):
        sunucu.yonetici.komut_isle(Kalk(irtifa_m=10))
        sunucu.yonetici.calistir(8)
        with sunucu.kilit:
            sunucu._gorev_olaylarini_yayinla()
        assert {"tur": "gorev", "olay": "kalkis_tamam"}.items() <= sunucu._bekleyen_yayinlar[-1].items()
    satir = next(s for s in kayit_oku(k.dosya) if s["tur"] == "gorev")
    assert satir["olay"] == "kalkis_tamam" and "Kalkış tamamlandı" in satir["mesaj"]
    rapor = rapor_olustur(list(kayit_oku(k.dosya)))
    assert rapor["gorev_olaylari"] == {"kalkis_tamam": 1}
    assert any(o["tur"] == "gorev" for o in rapor["olaylar"])
