"""D1 hazırlık araçları: CSV -> ölçüm seti çevirisi (kurallarla, modelsiz) ve ölçüm özeti."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK / "araclar"))

import d1_hazirla  # noqa: E402
import d1_olc  # noqa: E402

ORNEK = """yazan;arac;cumle;ne_olmali
AB;yerde;bi havalan bakalım;kalkmalı
AB;yerde;otuz beşe çık;35 metreye kalkmalı
AB;havada;biraz in;biraz alçalmalı
AB;havada;60a çık;60 metreye yükselmeli
CD;havada;10 metre daha yüksel;10 metre yükselmeli
CD;havada;yurda uç;yurda gitmeli
CD;havada;200 metre kuzeye;200 metre kuzeye gitmeli
CD;havada;bekle;durmalı
EF;havada;git;nereye diye sormalı
EF;havada;kuleye git;kule diye bir yer yok, sormalı
EF;havada;şuraya bi uç;bir yere gitmeli ama neresi belli değil
EF;uçuyor;eve dön;eve dönmeli
"""


@pytest.fixture
def csv_yolu(tmp_path):
    def yaz(metin=ORNEK, kodlama="utf-8-sig"):
        p = tmp_path / "d1.csv"
        p.write_bytes(metin.encode(kodlama))
        return p
    return yaz


def test_csv_kurallarla_cevrilir_ve_belirsizler_elle_isaretlenir(csv_yolu, tmp_path):
    js, md = tmp_path / "set.json", tmp_path / "kontrol.md"
    sayac = d1_hazirla.hazirla(csv_yolu(), js, md)
    veri = json.loads(js.read_text(encoding="utf-8"))
    b = {o["cumle"]: o["beklenen"] for o in veri["cumleler"]}
    assert b["bi havalan bakalım"] == {"eylem": "kalk", "irtifa_m": 30.0}
    assert b["otuz beşe çık"] == {"eylem": "kalk", "irtifa_m": 35.0}
    assert b["biraz in"] == {"eylem": "alcal", "miktar_m": 5.0}
    assert b["60a çık"] == {"eylem": "yuksel", "hedef_irtifa_m": 60.0}
    assert b["10 metre daha yüksel"] == {"eylem": "yuksel", "miktar_m": 10.0}
    assert b["yurda uç"] == {"eylem": "git", "nokta_adi": "yurt"}
    assert b["200 metre kuzeye"] == {"eylem": "git", "hedef": [0.0, 200.0]}
    assert b["bekle"] == {"eylem": "dur"}
    assert b["git"] == "SORU" and b["kuleye git"] == "SORU"
    assert b["şuraya bi uç"] is None                      # kural çeviremedi: elle
    assert b["eve dön"] is None                           # 'arac' geçersiz: elle
    assert sayac == {"otomatik": 10, "elle": 2, "hatali_arac": 1}
    kontrol = md.read_text(encoding="utf-8")
    assert "**ELLE**" in kontrol and "Elle tamamlanacak: 2" in kontrol
    assert all(o["yazan"] in ("AB", "CD", "EF") for o in veri["cumleler"])
    assert veri["noktalar"] == ["fakülte", "park", "yurt", "çarşı", "kavşak"]


def test_excel_turkce_kodlamasiyla_kaydedilen_csv_de_okunur(csv_yolu, tmp_path):
    sayac = d1_hazirla.hazirla(csv_yolu(kodlama="cp1254"), tmp_path / "s.json", tmp_path / "k.md")
    assert sayac["otomatik"] == 10


def test_bos_csv_cokmez(csv_yolu, tmp_path):
    sayac = d1_hazirla.hazirla(csv_yolu("yazan;arac;cumle;ne_olmali\n"), tmp_path / "s.json", tmp_path / "k.md")
    assert sayac == {"otomatik": 0, "elle": 0, "hatali_arac": 0}


def test_olcum_elle_tamamlanmamis_satir_varken_baslamaz(csv_yolu, tmp_path):
    js = tmp_path / "set.json"
    d1_hazirla.hazirla(csv_yolu(), js, tmp_path / "k.md")
    cikti = subprocess.run([sys.executable, str(KOK / "araclar" / "anlama_olc.py"), "qwen", "--set", str(js)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    assert cikti.returncode != 0 and "beklenen değeri boş" in (cikti.stderr + cikti.stdout)


def test_olcum_ozeti_sinir_ve_kural_yolunu_ayri_sayar():
    kayit = {"sayac": {"dogru": 2, "uydurma": 0, "yanlis": 2},
             "sonuclar": [{"komut": {"eylem": "dur"}, "sure_s": 0.0, "hizli_yol": True},
                          {"komut": {"eylem": "git"}, "sure_s": 1.2, "hizli_yol": False},
                          {"komut": "Komut anlaşılamadı (İnternet modelinin kullanım sınırı doldu.)", "sure_s": 0.3,
                           "hizli_yol": False},
                          {"komut": {"eylem": "kalk"}, "sure_s": 0.8, "hizli_yol": False}]}
    o = d1_olc.ozet(kayit)
    assert o["n"] == 4 and o["sinir"] == 1 and o["kural"] == 1 and o["ortanca"] == 0.8


def test_yeni_kayitta_cevapsiz_cumle_olcume_katilmaz():
    kayit = {"sayac": {"dogru": 2, "uydurma": 0, "yanlis": 0, "cevapsiz": 1},
             "sonuclar": [{"komut": {"eylem": "dur"}, "sure_s": 0.0, "hizli_yol": True, "sonuc": "dogru"},
                          {"komut": "Komut anlaşılamadı (HTTP 503)", "sure_s": 0.3, "hizli_yol": False,
                           "sonuc": "cevapsiz"},
                          {"komut": {"eylem": "kalk"}, "sure_s": 0.8, "hizli_yol": False, "sonuc": "dogru"}]}
    o = d1_olc.ozet(kayit)
    assert o["n"] == 2 and o["sinir"] == 1 and o["dogru"] == 2
