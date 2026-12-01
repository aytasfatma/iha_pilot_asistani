"""Otopilot senkronu ve SITL aracının SITL'siz birim testleri."""

import math

import pytest

from iha_asistani.arac.basit_simulator import Mod
from iha_asistani.arac.konum import EvKonumu
from iha_asistani.arac.mavlink_baglantisi import M
from iha_asistani.arac.sitl_araci import modu_belirle
from iha_asistani.guvenlik import GuvenlikAyarlari, GuvenlikBaglami, YasakBolge
from iha_asistani.komutlar import Nokta
from iha_asistani.otopilot.senkron import cit_ogeleri, parametreler, toplanma_ogeleri

EV = EvKonumu(enlem=38.4955, boylam=27.7040)


# ------------------------------------------------------------ konum dönüşümü

@pytest.mark.parametrize("x, y", [(0, 0), (100, 0), (0, 100), (-350, 420), (500, -500)])
def test_konum_gidis_donus(x, y):
    enlem, boylam = EV.kuresele(x, y)
    assert EV.yerele(enlem, boylam) == pytest.approx((x, y), abs=1e-6)


def test_kuzey_ve_dogu_yonu():
    enlem, boylam = EV.kuresele(0, 111.32)   # yaklaşık 0.001 derece kuzey
    assert enlem > EV.enlem and boylam == pytest.approx(EV.boylam)
    assert enlem - EV.enlem == pytest.approx(0.001, rel=0.01)
    enlem, boylam = EV.kuresele(100, 0)
    assert boylam > EV.boylam and enlem == pytest.approx(EV.enlem)


def test_dogu_bati_mesafesi_enleme_gore_kisalir():
    _, boylam = EV.kuresele(100, 0)
    derece_basina_m = 100 / (boylam - EV.boylam)
    assert derece_basina_m == pytest.approx(111_319.5 * math.cos(math.radians(EV.enlem)), rel=1e-4)


# --------------------------------------------------------------- parametreler

def test_parametreler_guvenlik_ayarlarindan_gelir():
    p = parametreler(GuvenlikAyarlari(azami_irtifa_m=100, ev_yaricapi_m=300))
    assert p["FENCE_ALT_MAX"] == 100 and p["FENCE_RADIUS"] == 300
    assert p["FENCE_TYPE"] == 7          # azami irtifa + daire + çokgen
    assert p["FENCE_ENABLE"] == 1 and p["FENCE_ACTION"] == 1
    assert p["FS_GCS_ENABLE"] == 5       # O3: bağlantı koparsa olduğu yere in (Madde 18)
    assert 2 <= p["FS_GCS_TIMEOUT"] <= 120
    assert p["WPNAV_SPEED"] == 500       # uygulamanın seyir hızı (5 m/s), cm/s


# ----------------------------------------------------------------- O1 çit

def test_her_yasak_bolge_girilmez_cokgen_olur():
    kare = YasakBolge("NOTAM", (Nokta(x=0, y=100), Nokta(x=50, y=100), Nokta(x=50, y=150), Nokta(x=0, y=150)))
    daire = YasakBolge.daire("Havaalanı", Nokta(x=300, y=0), 100)
    ogeler = cit_ogeleri(GuvenlikBaglami(yasak_bolgeler=[kare, daire]), EV)
    assert len(ogeler) == 4 + len(daire.kose_noktalari)
    assert all(o.komut == M.MAV_CMD_NAV_FENCE_POLYGON_VERTEX_EXCLUSION for o in ogeler)
    assert [o.param1 for o in ogeler[:4]] == [4, 4, 4, 4]           # köşe sayısı
    assert (ogeler[0].enlem, ogeler[0].boylam) == pytest.approx(EV.kuresele(0, 100))


def test_yasak_bolge_yoksa_cit_bos():
    assert cit_ogeleri(GuvenlikBaglami(), EV) == []


# ----------------------------------------------------------- O2 toplanma

def test_guvenli_inis_noktalari_toplanma_noktasi_olur():
    baglam = GuvenlikBaglami(guvenli_inis_noktalari=[Nokta(x=-100, y=-200)])
    (oge,) = toplanma_ogeleri(baglam, EV)
    assert oge.komut == M.MAV_CMD_NAV_RALLY_POINT
    assert (oge.enlem, oge.boylam) == pytest.approx(EV.kuresele(-100, -200))
    assert oge.irtifa_m > 0


# ------------------------------------------------------------- mod eşleme

@pytest.mark.parametrize(
    "havada, silahli, ap_modu, ic_mod, beklenen",
    [
        (False, False, "STABILIZE", Mod.YERDE, Mod.YERDE),
        (False, True, "GUIDED", Mod.KALKIS, Mod.KALKIS),   # motorlar döndü, henüz yerden kesilmedi
        (False, False, "RTL", Mod.EVE_DON, Mod.YERDE),     # RTL bitti, indi
        (True, True, "RTL", Mod.GIT, Mod.EVE_DON),         # otopilot kendisi eve döndü (çit/failsafe)
        (True, True, "LAND", Mod.BEKLE, Mod.INIS),
        (True, True, "GUIDED", Mod.GIT, Mod.GIT),
        (True, True, "GUIDED", Mod.BEKLE, Mod.BEKLE),
        (True, True, "BRAKE", Mod.GIT, Mod.BEKLE),
    ],
)
def test_mod_eslemesi(havada, silahli, ap_modu, ic_mod, beklenen):
    assert modu_belirle(havada, silahli, ap_modu, ic_mod) == beklenen


# ------------------------------------------------------------ ev konumu dosyası

def test_ev_konumu_dosyadan_okunur(tmp_path):
    from iha_asistani.arac.konum import ev_bilgisi_yukle
    dosya = tmp_path / "ev.json"
    dosya.write_text('{"enlem": 38.5, "boylam": 27.7, "rakim_m": 90, "aciklama": "okul yanı", "dogrulandi": true}',
                     encoding="utf-8")
    b = ev_bilgisi_yukle(dosya)
    assert (b.konum.enlem, b.konum.boylam, b.konum.rakim_m) == (38.5, 27.7, 90) and b.dogrulandi


def test_ev_konumu_dosyasi_yoksa_ya_da_bozuksa_yedek(tmp_path):
    from iha_asistani.arac.konum import ev_bilgisi_yukle
    assert not ev_bilgisi_yukle(tmp_path / "yok.json").dogrulandi
    bozuk = tmp_path / "bozuk.json"
    bozuk.write_text("{enlem: ", encoding="utf-8")
    b = ev_bilgisi_yukle(bozuk)
    assert not b.dogrulandi and "okunamadı" in b.aciklama


def test_projedeki_ev_konumu_dosyasi_gecerli():
    from iha_asistani.arac.konum import EV_KONUMU_DOSYASI, ev_bilgisi_yukle
    assert EV_KONUMU_DOSYASI.exists()
    assert "okunamadı" not in ev_bilgisi_yukle().aciklama


# ------------------------------------------- SITL aracı: kalkış anı (sahte bağlantı)

class _SahteBaglanti:
    """MavlinkBaglantisi'nin SitlAraci'nın kullandığı kadarı; durum testte elle değiştirilir."""

    def __init__(self):
        from collections import deque
        from types import SimpleNamespace
        self._ns = SimpleNamespace
        self.durum_mesajlari = deque(maxlen=30)
        self.silahli = False
        self.irtifa_m = 0.0
        self.havada = False
        self.mod = "STABILIZE"

    def son(self, tur):
        if tur == "GLOBAL_POSITION_INT":
            return self._ns(lat=int(EV.enlem * 1e7), lon=int(EV.boylam * 1e7), relative_alt=int(self.irtifa_m * 1000))
        if tur == "EXTENDED_SYS_STATE":
            durum = M.MAV_LANDED_STATE_IN_AIR if self.havada else M.MAV_LANDED_STATE_ON_GROUND
            return self._ns(landed_state=durum)
        return None

    def silahli_mi(self):
        return self.silahli

    def mod_adi(self):
        return self.mod

    def mod_ayarla(self, ad, zaman_asimi_s=3.0):
        self.mod = ad
        return True

    def komut_gonder(self, *a, **k):
        return M.MAV_RESULT_ACCEPTED   # motorlar "kuruldu" ama HEARTBEAT henüz gelmedi


def test_kalkis_aninda_gec_gelen_silahli_bilgisi_kalkisi_silmez():
    """D2 SITL incelemesinde bulundu: ARM onayı ile HEARTBEAT arasındaki kısa sürede adim()
    kalkış görevini siliyordu; araç havalanınca 0,2 m'de "kalkış tamamlandı" sanılıyordu."""
    from iha_asistani.arac.sitl_araci import SitlAraci
    from iha_asistani.komutlar import Kalk

    b = _SahteBaglanti()
    a = SitlAraci(b, EV)
    assert a.uygula(Kalk(irtifa_m=30)).basarili
    a.adim(0.1)                         # HEARTBEAT henüz "silahlı" demiyor
    b.silahli, b.havada, b.irtifa_m = True, True, 0.2
    a.adim(0.1)
    assert a.durum.mod == Mod.KALKIS    # eskiden BEKLE'ydi
    b.irtifa_m = 29.8
    a.adim(0.1)
    assert a.durum.mod == Mod.BEKLE


def test_kalkis_hic_baslamazsa_gorev_silinir(monkeypatch):
    import iha_asistani.arac.sitl_araci as s
    from iha_asistani.komutlar import Kalk

    b = _SahteBaglanti()
    a = s.SitlAraci(b, EV)
    a.uygula(Kalk(irtifa_m=30))
    simdi = s.time.monotonic()
    monkeypatch.setattr(s.time, "monotonic", lambda: simdi + s._KALKIS_BASLAMA_SURESI_S + 1)
    a.adim(0.1)
    assert a.durum.mod == Mod.YERDE and a.durum.hedef_irtifa_m is None
