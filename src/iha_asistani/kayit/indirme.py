"""Uçuş kayıtlarını rapor sayfasından indirmek için: tarihe göre seçme, ZIP ve CSV.

ZIP içinde her uçuş için ham kayıt (.jsonl, asıl veri) ve istenirse rapor sayfasındaki
"CSV indir" düğmeleriyle aynı sütunlarda iki CSV (olaylar, telemetri) bulunur.
CSV'ler Türkçe Excel için ";" ayırıcılı ve BOM'ludur (Türkçe harfler doğru açılsın).
"""

from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from datetime import date
from pathlib import Path
from typing import Any

from iha_asistani.kayit.rapor import rapor_olustur
from iha_asistani.kayit.ucus_kaydi import kayit_oku

KAYIT_ADI = re.compile(r"(\d{8})_[0-9_]+\.jsonl")


def kayit_tarihi(ad: str) -> date | None:
    """Kayıt adının başındaki tarih (20261208_214901.jsonl → 2026-12-08); ad uymuyorsa None."""
    m = KAYIT_ADI.fullmatch(ad)
    if not m:
        return None
    try:
        return date(int(m[1][:4]), int(m[1][4:6]), int(m[1][6:]))
    except ValueError:
        return None


def tarihe_gore_kayitlar(klasor: Path, baslangic: date, bitis: date) -> list[Path]:
    """Klasördeki, tarihi [baslangic, bitis] aralığında (ikisi dahil) olan kayıtlar, eskiden yeniye."""
    if baslangic > bitis:
        baslangic, bitis = bitis, baslangic
    secilen = []
    for dosya in sorted(klasor.glob("*.jsonl")):
        t = kayit_tarihi(dosya.name)
        if t is not None and baslangic <= t <= bitis:
            secilen.append(dosya)
    return secilen


def _sayi(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, float):
        return f"{v:g}"
    return str(v)


def komut_yazisi(k: dict[str, Any] | None) -> str:
    """Komutu okunur cümleye çevirir (rapor sayfasındaki komutYazisi ile aynı)."""
    if not k:
        return ""
    m = lambda v: "" if v is None else f"{_sayi(v)} m"  # noqa: E731
    e = k.get("eylem")
    if e == "kalk":
        return f"Kalkış ({m(k.get('irtifa_m'))})"
    if e in ("yuksel", "alcal"):
        ad = "Yüksel" if e == "yuksel" else "Alçal"
        if k.get("hedef_irtifa_m") is not None:
            return f"{ad} → {m(k['hedef_irtifa_m'])}"
        return f"{ad} {m(k.get('miktar_m'))}".strip()
    if e == "git":
        h = k.get("hedef")
        yer = k.get("nokta_adi") or (f"({_sayi(h.get('x'))}, {_sayi(h.get('y'))}) m" if h else "?")
        return f"Git → {yer}" + (f", {m(k['irtifa_m'])}" if k.get("irtifa_m") is not None else "")
    adlar = {"dur": "Dur", "devam": "Devam", "iptal": "İptal", "eve_don": "Eve dön", "in": "İniş",
             "durum": "Durum sor", "netlestir": "Netleştirme sorusu", "reddet": "Reddet"}
    return adlar.get(e, e or json.dumps(k, ensure_ascii=False))


def kaynak_adi(o: dict[str, Any]) -> str:
    """Olayın kaynağı (rapor sayfasındaki kaynakAdi ile aynı)."""
    if o["tur"] == "senaryo":
        return "Deney paneli"
    if o["tur"] == "gorev":
        return "Araç"
    if o["tur"] == "uyari" or o.get("kaynak") == "izleyici":
        return "İzleyici"
    if o.get("giris") == "ses":
        return "Pilot (ses)"
    return "Pilot (yazı)" if o.get("metin") else "Pilot (düğme / harita)"


def _hucre(v: Any) -> Any:
    """Türkçe Excel ondalık ayırıcı olarak virgül bekler: 38.2 → "38,2" (yoksa yazı/tarih sanılır)."""
    if v is None:
        return ""
    if isinstance(v, float):
        return repr(v).replace(".", ",")
    return v


def _csv(basliklar: list[str], satirlar: list[list[Any]]) -> bytes:
    akis = io.StringIO()
    yazici = csv.writer(akis, delimiter=";", lineterminator="\r\n")
    yazici.writerow(basliklar)
    for s in satirlar:
        yazici.writerow([_hucre(v) for v in s])
    return ("﻿" + akis.getvalue()).encode("utf-8")


def olaylar_csv(rapor: dict[str, Any]) -> bytes:
    return _csv(
        ["zaman_s", "kaynak", "metin", "komut", "komut_json", "sonuc", "mesaj", "kurallar", "model_sure_s",
         "uydurma_notu", "yerel_modele_gecis", "uyari_kodu", "seviye"],
        [[o["t"], kaynak_adi(o), o.get("metin"), komut_yazisi(o.get("komut")),
          json.dumps(o["komut"], ensure_ascii=False) if o.get("komut") else "", o.get("sonuc"), o.get("mesaj"),
          " ".join(o.get("kurallar") or []), o.get("model_sure_s"), o.get("kanit_notu"),
          "evet" if o.get("yedege_gecildi") else "", o.get("kod"), o.get("seviye")]
         for o in rapor["olaylar"]],
    )


def telemetri_csv(rapor: dict[str, Any]) -> bytes:
    t = rapor["telemetri"]
    return _csv(
        ["zaman_s", "dogu_m", "kuzey_m", "irtifa_m", "pil_yuzde", "mod", "havada"],
        [[t["t"][i], t["x"][i], t["y"][i], t["irtifa"][i], t["pil"][i], t["mod"][i], 1 if t["havada"][i] else 0]
         for i in range(len(t["t"]))],
    )


def zip_olustur(dosyalar: list[Path], csv_ekle: bool = True) -> bytes:
    """Seçilen kayıtları tek ZIP'te toplar: <ad>.jsonl ve istenirse <ad>_olaylar.csv, <ad>_telemetri.csv."""
    bellek = io.BytesIO()
    with zipfile.ZipFile(bellek, "w", zipfile.ZIP_DEFLATED) as z:
        for dosya in dosyalar:
            z.write(dosya, dosya.name)
            if csv_ekle:
                rapor = rapor_olustur(list(kayit_oku(dosya)))
                kok = dosya.stem
                z.writestr(f"{kok}_olaylar.csv", olaylar_csv(rapor))
                z.writestr(f"{kok}_telemetri.csv", telemetri_csv(rapor))
    return bellek.getvalue()
