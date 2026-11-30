"""Komut şeması testleri."""

import json

import pytest
from pydantic import ValidationError

from iha_asistani.komutlar import (
    EYLEMLER,
    Alcal,
    Dur,
    EveDon,
    Git,
    Kalk,
    Netlestir,
    Nokta,
    Reddet,
    Yuksel,
    komut_json_semasi,
    komutu_coz,
)


@pytest.mark.parametrize(
    "veri, beklenen_tur",
    [
        ({"eylem": "kalk", "irtifa_m": 40}, Kalk),
        ({"eylem": "yuksel", "miktar_m": 10}, Yuksel),
        ({"eylem": "alcal", "hedef_irtifa_m": 20}, Alcal),
        ({"eylem": "git", "hedef": {"x": 0, "y": 200}}, Git),
        ({"eylem": "git", "nokta_adi": "kule", "irtifa_m": 50}, Git),
        ({"eylem": "dur"}, Dur),
        ({"eylem": "eve_don"}, EveDon),
        ({"eylem": "netlestir", "soru": "Hangi binayı kastettiniz?"}, Netlestir),
        ({"eylem": "reddet", "gerekce": "Havaalanına uçuş istendi."}, Reddet),
    ],
)
def test_gecerli_komutlar_cozulur(veri, beklenen_tur):
    assert isinstance(komutu_coz(veri), beklenen_tur)


@pytest.mark.parametrize("eylem", ["dur", "devam", "iptal", "eve_don", "in", "durum"])
def test_parametresiz_komutlar(eylem):
    assert komutu_coz({"eylem": eylem}).eylem == eylem


def test_butun_eylemler_semada_var():
    sema = json.dumps(komut_json_semasi())
    for eylem in EYLEMLER:
        assert f'"{eylem}"' in sema
    assert len(EYLEMLER) == 12


def test_json_metninden_cozulur():
    komut = komutu_coz('{"eylem": "git", "hedef": {"x": 100, "y": -50}}')
    assert komut == Git(hedef=Nokta(x=100, y=-50))


@pytest.mark.parametrize(
    "veri",
    [
        {"eylem": "uc"},                                        # bilinmeyen eylem
        {"irtifa_m": 40},                                       # eylem yok
        {"eylem": "kalk"},                                      # irtifa eksik
        {"eylem": "kalk", "irtifa_m": "kırk"},                  # sayı değil
        {"eylem": "kalk", "irtifa_m": 40, "hiz": 5},            # fazladan alan
        {"eylem": "dur", "irtifa_m": 10},                       # dur parametre almaz
        {"eylem": "yuksel"},                                    # ne miktar ne hedef
        {"eylem": "yuksel", "miktar_m": 5, "hedef_irtifa_m": 50},  # ikisi birden
        {"eylem": "git"},                                       # hedef yok
        {"eylem": "git", "hedef": {"x": 1, "y": 2}, "nokta_adi": "kule"},  # iki hedef
        {"eylem": "git", "hedef": {"x": 1}},                    # y eksik
        {"eylem": "netlestir", "soru": ""},                     # boş soru
        {"eylem": "reddet"},                                    # gerekçe yok
    ],
)
def test_hatali_komutlar_reddedilir(veri):
    with pytest.raises(ValidationError):
        komutu_coz(veri)


def test_bozuk_json_reddedilir():
    with pytest.raises(ValidationError):
        komutu_coz("{eylem: kalk")


def test_komutlar_degistirilemez():
    komut = Kalk(irtifa_m=40)
    with pytest.raises(ValidationError):
        komut.irtifa_m = 500
