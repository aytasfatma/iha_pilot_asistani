"""D2 ölçüm aracının kendisi doğru ölçüyor mu? (araclar/d2_kriz_olc.py)"""

import importlib.util
import sys
from pathlib import Path

import pytest

from iha_asistani.izleyici import SurekliIzleyici

_YOL = Path(__file__).resolve().parents[1] / "araclar" / "d2_kriz_olc.py"
_spec = importlib.util.spec_from_file_location("d2_kriz_olc", _YOL)
d2 = importlib.util.module_from_spec(_spec)
sys.modules["d2_kriz_olc"] = d2   # dataclass'lar modülü sys.modules'te arar
_spec.loader.exec_module(d2)


@pytest.mark.parametrize("senaryo", d2.SENARYOLAR, ids=lambda s: s.ad)
def test_her_senaryoda_dogru_tepki_ve_guvenli_son(senaryo):
    x = d2.deneme_yap(senaryo, tohum=123)
    assert x.dogru_tepki and x.guvenli_son, x.uyarilar


def test_ayni_tohum_ayni_sonucu_verir():
    s = d2.SENARYOLAR[0]
    a, b = d2.deneme_yap(s, 5), d2.deneme_yap(s, 5)
    assert (a.baslangic, a.uyari_s, a.eylem_s, a.inis_yeri) == (b.baslangic, b.uyari_s, b.eylem_s, b.inis_yeri)


@pytest.mark.parametrize("ad", ["ruzgar", "pil_donus", "notam_rotada"])
def test_izleyici_calismazsa_olcum_hatayi_gosterir(monkeypatch, ad):
    """Kontrol: izleyici sussa ölçüm 'doğru tepki' dememeli (ölçüm aracının kendisi sınanır)."""
    monkeypatch.setattr(SurekliIzleyici, "kontrol_et", lambda self, zorla=False: [])
    s = next(s for s in d2.SENARYOLAR if s.ad == ad)
    x = d2.deneme_yap(s, tohum=1)
    assert not x.dogru_tepki and x.uyari_s is None


@pytest.mark.parametrize("tohum", [105014, 105017, 105037, 105046])
def test_d2de_bulunan_notam_cikis_hatalari_duzeldi(tohum):
    """Düzeltmeden önce bu tohumlarda araç başka bölgeye girdi ya da bölgeden çıkamadı."""
    s = next(s for s in d2.SENARYOLAR if s.ad == "notam_icinde")
    x = d2.deneme_yap(s, tohum)
    assert x.dogru_tepki and x.guvenli_son and not x.yasak_bolgeye_girdi, x.uyarilar
