"""G12: pilotun "in" komutunda aracın altı yasak bölge ya da kalabalık alan mı? (16 Aralık)"""

from iha_asistani.arac import AracDurumu, BasitSimulator, Mod
from iha_asistani.guvenlik import KALABALIK, GuvenlikBaglami, GuvenlikKatmani, YasakBolge
from iha_asistani.komutlar import EveDon, Git, In, Nokta
from iha_asistani.yonetici import UcusYoneticisi, YanitTuru

CARSI = YasakBolge.daire("Çarşı", Nokta(x=200, y=0), 40, tur=KALABALIK)
NOTAM = YasakBolge.daire("NOTAM", Nokta(x=-200, y=0), 40)
PARK = Nokta(x=0, y=150)


def havada(x, y, pil=100.0):
    return AracDurumu(x_m=x, y_m=y, irtifa_m=30, pil_yuzde=pil, havada=True, mod=Mod.BEKLE)


def katman(inis=(PARK,)):
    return GuvenlikKatmani(baglam=GuvenlikBaglami(yasak_bolgeler=[CARSI, NOTAM], guvenli_inis_noktalari=list(inis)))


def test_kalabalik_ustune_inis_reddedilir_guvenli_noktaya_gidip_inmek_onerilir():
    k = katman().denetle(In(), havada(200, 0))
    assert k.kodlar == ("G12",) and "Çarşı kalabalık alanının üstünde" in k.mesaj and "P2" in k.mesaj
    assert k.oneri_komutu == Git(hedef=PARK) and k.oneri_sonraki == (In(),)


def test_yasak_bolgede_guvenli_nokta_yoksa_eve_donus_onerilir():
    k = katman(inis=()).denetle(In(), havada(-200, 0))
    assert k.kodlar == ("G12",) and "NOTAM yasak bölgesinin üstünde" in k.mesaj
    assert k.oneri_komutu == EveDon()


def test_baska_yere_pil_yetmiyorsa_inis_engellenmez():
    # Acil komut ilkesi: %3 pille çarşının üstünde "in" -> iner (gidecek pil yok, düşmek daha kötü).
    assert katman().denetle(In(), havada(200, 0, pil=3)).izin


def test_acik_alanda_inis_serbest_yerde_g8():
    assert katman().denetle(In(), havada(50, 50)).izin
    yerde = AracDurumu(x_m=200, y_m=0, irtifa_m=0, pil_yuzde=100, havada=False, mod=Mod.YERDE)
    assert katman().denetle(In(), yerde).kodlar == ("G8",)


def test_pilot_evet_derse_guvenli_noktaya_gidip_iner_acil_inis_kurali_atlar():
    sim = BasitSimulator(baslangic=havada(200, 0))
    y = UcusYoneticisi(sim, katman())
    red = y.komut_isle(In())
    assert red.tur == YanitTuru.REDDEDILDI and sim.durum.mod == Mod.BEKLE   # araç inmedi
    evet = y.oneri_cevabi("evet")
    assert evet.tur == YanitTuru.UYGULANDI and "varınca inilecek" in evet.mesaj and sim.durum.mod == Mod.GIT
    # Acil iniş (izleyici, yalnız G8): kalabalığın üstünde de iner (pil bitiyorsa beklemek daha tehlikeli).
    sim2 = BasitSimulator(baslangic=havada(200, 0))
    y2 = UcusYoneticisi(sim2, katman())
    assert y2.otomatik_isle(In(), "S2: kritik pil", kurallar=("G8",)).tur == YanitTuru.UYGULANDI


def test_oneri_beklerken_arac_bolgeden_cikarsa_yeni_rota_onerilir_inis_unutulmaz():
    """16 Aralık (Fatma'nın denemesi): G12 önerisi verildiğinde araç kalabalığın içindeydi; "evet" gelene kadar
    izleyici dışarı çıkardı, parka düz yol artık bölgeden geçiyordu (G4). Yeni dolaşan rota saklanmalı ve
    sonunda yine inilmeli."""
    sim = BasitSimulator(baslangic=havada(200, 0))
    y = UcusYoneticisi(sim, GuvenlikKatmani(baglam=GuvenlikBaglami(
        yasak_bolgeler=[CARSI], guvenli_inis_noktalari=[Nokta(x=100, y=0)])))
    assert y.komut_isle(In()).tur == YanitTuru.REDDEDILDI                   # içeride: parka gidip in önerisi
    sim._durum.x_m = 260.0                                                 # izleyici dışarı çıkardı (doğu)
    red = y.oneri_cevabi("evet")
    assert red.tur == YanitTuru.REDDEDILDI and "G4" in red.karar.kodlar    # düz yol bölgeden geçiyor
    oneri, _, sonraki = y.bekleyen_oneri_rotasi()                           # yeni öneri saklandı
    assert isinstance(oneri, Git) and isinstance(sonraki[-1], In)          # ... ve iniş unutulmadı
    evet = y.oneri_cevabi("evet")
    assert evet.tur == YanitTuru.UYGULANDI and evet.mesaj.endswith("varınca inilecek.")
    assert isinstance(y.rota_kalan[-1], In)
    # Sonuna kadar uç: son ara noktada "iniliyor" yazmalı (dolaşan rotaya devam değil) ve araç yere inmeli.
    for _ in range(400):
        y.calistir(5.0)
        if sim.durum.mod == Mod.YERDE:
            break
    assert sim.durum.mod == Mod.YERDE and abs(sim.durum.x_m - 100) < 5 and abs(sim.durum.y_m) < 5
    mesajlar = [o["mesaj"] for o in y._gorev_olaylari]
    assert any(m.startswith("Ara noktaya varıldı (100, 0); iniliyor") for m in mesajlar), mesajlar
