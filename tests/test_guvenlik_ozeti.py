"""Güvenlik Durumu paneli: canlı kural özeti (yalnız okur, komut göndermez)."""

from iha_asistani.arac import BasitSimulator
from iha_asistani.guvenlik import GuvenlikBaglami, GuvenlikKatmani, HavaDurumu, YasakBolge
from iha_asistani.izleyici.guvenlik_ozeti import guvenlik_ozeti
from iha_asistani.komutlar import Git, Kalk, Nokta
from iha_asistani.yonetici import UcusYoneticisi


def kare(ad, x1, y1, x2, y2):
    return YasakBolge(ad, (Nokta(x=x1, y=y1), Nokta(x=x2, y=y1), Nokta(x=x2, y=y2), Nokta(x=x1, y=y2)))


def kur(**baglam):
    sim = BasitSimulator()
    yon = UcusYoneticisi(sim, GuvenlikKatmani(baglam=GuvenlikBaglami(**baglam)))
    return sim, yon


def satir(yon, ad):
    return next(s for s in guvenlik_ozeti(yon) if s["ad"] == ad)


def test_yerde_her_sey_yolunda():
    _, yon = kur(yasak_bolgeler=[kare("A", 100, 100, 150, 150)])
    ozet = guvenlik_ozeti(yon)
    assert [s["ad"] for s in ozet] == ["Bağlantı", "Hava", "Pil", "Yasak bölge", "Uçuş alanı", "İrtifa"]
    assert all(s["durum"] == "iyi" for s in ozet)
    assert "1 bölge" in satir(yon, "Yasak bölge")["metin"]


def test_hava_siniri_asilinca_kotu():
    _, yon = kur(hava=HavaDurumu(ruzgar_kt=30, gorus_m=500))
    s = satir(yon, "Hava")
    assert s["durum"] == "kotu" and "rüzgâr 30 kt" in s["metin"] and "görüş 500 m" in s["metin"]


def test_pil_dusukse_kalkista_uyari_havada_eve_donus():
    sim, yon = kur()
    sim.pil_ayarla(20)
    assert satir(yon, "Pil")["durum"] == "uyari"          # G6: kalkış için az
    sim.pil_ayarla(100)
    yon.komut_isle(Kalk(irtifa_m=30)); yon.calistir(16)
    assert yon.komut_isle(Git(hedef=Nokta(x=400, y=0))).basarili
    yon.calistir(81)
    sim.pil_ayarla(22)                                     # eve ~%4 + %20 yedek -> S1
    assert satir(yon, "Pil")["durum"] == "uyari"
    sim.pil_ayarla(5)                                      # eve ~%4 + %5 kritik pay -> S2
    assert satir(yon, "Pil")["durum"] == "kotu"


def test_rota_yasak_bolgeden_gecerse_uyari():
    sim, yon = kur()
    yon.komut_isle(Kalk(irtifa_m=30)); yon.calistir(16)
    assert yon.komut_isle(Git(hedef=Nokta(x=300, y=0))).basarili
    yon.calistir(2)
    # Uçuş sırasında rotanın üstüne yeni bir bölge açılır (ör. NOTAM)
    yon.guvenlik.baglam.yasak_bolgeler.append(kare("NOTAM", 150, -20, 200, 20))
    s = satir(yon, "Yasak bölge")
    assert s["durum"] == "uyari" and "NOTAM" in s["metin"]


def test_ozet_komut_gondermez():
    sim, yon = kur(hava=HavaDurumu(ruzgar_kt=40))
    yon.komut_isle(Kalk(irtifa_m=30))
    once = (sim.durum.mod, sim.durum.hedef)
    guvenlik_ozeti(yon)
    assert (sim.durum.mod, sim.durum.hedef) == once
