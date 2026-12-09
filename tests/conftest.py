"""Ortak test ayarları."""

import pytest

from iha_asistani.anlama import KomutAnlayici


@pytest.fixture(autouse=True)
def _hizli_yol_kapali(monkeypatch):
    """Testlerin çoğu model yolunu (kanıt denetimi, yerel modele geçiş, soru-cevap) "40 metreye kalk"
    gibi basit cümlelerle sınar; hızlı yol bunları modelsiz çözeceği için varsayılan olarak kapatılır.
    Hızlı yol testleri KomutAnlayici(..., hizli_yol=True) ile açıkça açar (tests/test_hizli_yol.py)."""
    monkeypatch.setattr(KomutAnlayici, "VARSAYILAN_HIZLI_YOL", False)
