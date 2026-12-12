"""Canlı hava (Open-Meteo): ayrıştırma, yüksekliğe göre rüzgâr, sunucuda canlı / elle geçişi.
Ağa çıkılmaz; sahte çekici kullanılır."""

import pytest
from fastapi.testclient import TestClient

from iha_asistani.arac import BasitSimulator
from iha_asistani.canli_hava import CanliHava, CanliOlcum, yanittan_olcum
from iha_asistani.guvenlik import GuvenlikKatmani
from iha_asistani.komutlar import Kalk
from iha_asistani.web.sunucu import Sunucu, ornek_baglam, uygulama_olustur
from iha_asistani.yonetici import UcusYoneticisi

ORNEK_YANIT = {  # 8 Aralık 2026'da Open-Meteo'dan alınan yanıtın biçimi
    "current_units": {"wind_speed_10m": "kn", "visibility": "m", "precipitation": "mm"},
    "current": {"time": "2026-12-08T18:45", "interval": 900, "wind_speed_10m": 6.0,
                "wind_direction_10m": 171, "wind_gusts_10m": 11.0, "precipitation": 0.5,
                "visibility": 8000.0, "wind_speed_80m": 13.0, "wind_speed_120m": 15.0},
}


def olcum(**degisen):
    o = yanittan_olcum(ORNEK_YANIT)
    return CanliOlcum(**{**o.__dict__, **degisen})


def test_yanit_ayristirilir_yagis_saatlige_cevrilir():
    o = yanittan_olcum(ORNEK_YANIT)
    assert (o.ruzgar_10m_kt, o.ruzgar_80m_kt, o.ruzgar_120m_kt) == (6.0, 13.0, 15.0)
    assert o.ruzgar_yonu_derece == 171 and o.hamle_kt == 11.0 and o.gorus_m == 8000
    assert o.yagis_mm_saat == 2.0          # 15 dk'da 0,5 mm -> saatte 2 mm


def test_ruzgar_yukseklige_gore_ara_deger():
    o = yanittan_olcum(ORNEK_YANIT)
    assert o.yukseklikteki_ruzgar_kt(0) == 6.0
    assert o.yukseklikteki_ruzgar_kt(45) == pytest.approx(9.5)     # 10 ile 80 m arası
    assert o.yukseklikteki_ruzgar_kt(100) == pytest.approx(14.0)   # 80 ile 120 m arası
    assert o.yukseklikteki_ruzgar_kt(150) == 15.0


def test_cekim_hatasi_saklanir_son_olcum_korunur():
    sira = [olcum(), OSError("ağ yok")]

    def cekici(enlem, boylam):
        v = sira.pop(0)
        if isinstance(v, Exception):
            raise v
        return v

    saat = [1000.0]
    c = CanliHava(38.5, 27.7, cekici=cekici, saat=lambda: saat[0])
    assert c.bayat_mi() and c.yenile() and not c.bayat_mi()
    saat[0] += 31 * 60
    assert not c.yenile() and "ağ yok" in c.hata
    assert c.olcum is not None and c.bayat_mi()


def kur(o):
    c = CanliHava(38.5, 27.7, cekici=lambda e, b: o)
    c.yenile()
    yon = UcusYoneticisi(BasitSimulator(), GuvenlikKatmani(baglam=ornek_baglam()))
    return Sunucu(yon, zamani_otomatik_ilerlet=False, canli_hava=c)


def test_sunucu_canli_havayi_irtifaya_gore_uygular():
    s = kur(olcum(ruzgar_10m_kt=4.0, ruzgar_80m_kt=12.0, ruzgar_120m_kt=16.0))
    s._dongu_adimi(1)
    assert s.yonetici.guvenlik.baglam.hava.ruzgar_kt == 4.0      # yerde: 10 m rüzgârı
    s.yonetici.komut_isle(Kalk(irtifa_m=80))
    s.yonetici.calistir(40)
    assert s.yonetici.arac.durum.irtifa_m == pytest.approx(80, abs=0.5)
    s._canli_havayi_uygula()
    assert s.yonetici.guvenlik.baglam.hava.ruzgar_kt == 12.0     # 80 m'de: 80 m rüzgârı
    assert s.yonetici.arac.hava.ruzgar_kt == 12.0                # simülatörün fiziğine de


def test_elle_hava_canliyi_durdurur_canli_hava_dugmesi_geri_getirir():
    s = kur(olcum(ruzgar_10m_kt=4.0))
    with TestClient(uygulama_olustur(s)) as istemci:
        istemci.post("/api/senaryo/hava", json={"ruzgar_kt": 30, "ruzgar_yonu_derece": 0,
                                                "gorus_m": 10000, "yagis_mm_saat": 0})
        s._dongu_adimi(1)
        t = istemci.get("/api/durum").json()
        assert t["hava"]["ruzgar_kt"] == 30 and t["hava_kaynagi"]["tur"] == "elle"
        assert istemci.post("/api/senaryo/hava/canli").json()["kaynak"] == "canli"
        t = istemci.get("/api/durum").json()
        assert t["hava"]["ruzgar_kt"] == 4.0 and t["hava_kaynagi"]["tur"] == "canli"
        assert t["hava_kaynagi"]["hamle_kt"] == 11.0


def test_canli_hava_kapaliysa_dugme_409_doner():
    yon = UcusYoneticisi(BasitSimulator(), GuvenlikKatmani(baglam=ornek_baglam()))
    with TestClient(uygulama_olustur(Sunucu(yon, zamani_otomatik_ilerlet=False))) as istemci:
        assert istemci.post("/api/senaryo/hava/canli").status_code == 409
        assert istemci.get("/api/durum").json()["hava_kaynagi"] == {
            "tur": "elle", "canli_var": False, "kaynak": "Open-Meteo"}


def test_canli_hava_alinamadiysa_guvenlik_panelinde_sari():
    def cekici(enlem, boylam):
        raise TimeoutError("zaman aşımı")
    c = CanliHava(38.5, 27.7, cekici=cekici)
    c.yenile()
    yon = UcusYoneticisi(BasitSimulator(), GuvenlikKatmani(baglam=ornek_baglam()))
    s = Sunucu(yon, zamani_otomatik_ilerlet=False, canli_hava=c)
    hava = next(x for x in s.telemetri()["guvenlik"] if x["ad"] == "Hava")
    assert hava["durum"] == "uyari" and "alınamadı" in hava["metin"]


def test_gokyuzu_alanlari_ayristirilir_yoksa_none():
    """12 Aralık: simge ve panel rengi için sıcaklık, bulut, gündüz ve hava kodu (kurallara girmez)."""
    yanit = {"current": {**ORNEK_YANIT["current"], "temperature_2m": -2.5, "cloud_cover": 85,
                         "is_day": 0, "weather_code": 71}}
    o = yanittan_olcum(yanit)
    assert (o.sicaklik_c, o.bulut_yuzde, o.gunduz, o.hava_kodu) == (-2.5, 85.0, False, 71)
    eski = yanittan_olcum(ORNEK_YANIT)   # eski biçim: bu alanlar yok
    assert (eski.sicaklik_c, eski.bulut_yuzde, eski.gunduz, eski.hava_kodu) == (None, None, None, None)


def test_gokyuzu_guvenlik_havasina_girmez():
    o = yanittan_olcum({"current": {**ORNEK_YANIT["current"], "temperature_2m": -10, "cloud_cover": 100}})
    assert o.hava_durumu(0) == yanittan_olcum(ORNEK_YANIT).hava_durumu(0)
