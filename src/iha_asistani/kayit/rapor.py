"""Uçuş raporu: kayıt dosyasından (JSONL) özet, grafik verisi ve tablolar çıkarır.

Pilot ekranındaki "Uçuş raporları" sayfası bunu kullanır; tezde tablo ve grafik
üretmek için de doğrudan çağrılabilir:

    from iha_asistani.kayit import kayit_oku
    from iha_asistani.kayit.rapor import rapor_olustur
    rapor = rapor_olustur(list(kayit_oku("kayitlar/ucuslar/20261130_193000.jsonl")))
"""

from __future__ import annotations

import math
import statistics
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

from iha_asistani.kayit.ucus_kaydi import kayit_oku


def _saat(metin: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(metin) if metin else None
    except ValueError:
        return None


def _ortanca(degerler: list[float]) -> float | None:
    return round(statistics.median(degerler), 2) if degerler else None


def rapor_olustur(satirlar: list[dict[str, Any]]) -> dict[str, Any]:
    oturum = next((s for s in satirlar if s.get("tur") == "oturum"), {})
    komutlar = [s for s in satirlar if s.get("tur") == "komut"]
    pilot = [k for k in komutlar if k.get("kaynak") == "pilot"]
    # Model süresi istatistiğine hızlı yoldan geçen acil komutlar katılmaz (model çağrılmadı).
    metinli = [k for k in pilot if k.get("metin") and k.get("model_sure_s") is not None and not k.get("hizli_yol")]
    telemetri = [s for s in satirlar if s.get("tur") == "telemetri"]
    havada = [t for t in telemetri if t.get("havada")]

    # Uçulan yol: havadaki ardışık telemetri noktaları arası mesafe.
    yol = 0.0
    for a, b in zip(havada, havada[1:]):
        yol += math.hypot(b["x_m"] - a["x_m"], b["y_m"] - a["y_m"])

    saatler = [s for s in (_saat(x.get("saat")) for x in satirlar) if s is not None]
    kurallar = Counter(kod for k in pilot for kod in (k.get("kurallar") or []))
    pil = [t["pil_yuzde"] for t in telemetri if t.get("pil_yuzde") is not None]
    gecikmeler = [s for s in satirlar if s.get("tur") == "gecikme"]

    def _g(alan: str) -> list[float]:
        return [s[alan] for s in gecikmeler if s.get(alan) is not None]

    return {
        "oturum": {
            "baslangic": saatler[0].isoformat(timespec="seconds") if saatler else None,
            "sure_s": round((saatler[-1] - saatler[0]).total_seconds(), 1) if len(saatler) > 1 else 0,
            "duzgun_kapandi": any(s.get("tur") == "oturum_sonu" for s in satirlar),
            **{k: oturum.get(k) for k in ("model", "model_servisi", "yedek_model", "talimat_surumu",
                                          "kanit_denetimi", "arac", "kod_surumu", "model_secenekleri")},
        },
        "ucus": {
            "havada_s": len(havada),  # havadayken saniyede bir satır yazılır
            "yol_m": round(yol, 1),
            "azami_irtifa_m": round(max((t["irtifa_m"] for t in telemetri), default=0), 1),
            "azami_evden_uzaklik_m": round(max((t.get("evden_uzaklik_m", 0) for t in telemetri), default=0), 1),
            "pil_baslangic": round(pil[0], 1) if pil else None,
            "pil_son": round(pil[-1], 1) if pil else None,
        },
        # Sesli komutlarda konuşmanın bitişinden aracın harekete geçtiğinin görülmesine kadar.
        "gecikme": {
            "sayi": len(gecikmeler),
            "uctan_uca_ortanca_s": _ortanca(_g("uctan_uca_s")),
            "uctan_uca_en_uzun_s": max(_g("uctan_uca_s"), default=None),
            "tanima_ortanca_s": _ortanca(_g("tanima_s")),
            "istek_ortanca_s": _ortanca(_g("istek_s")),
            "arac_ortanca_s": _ortanca(_g("arac_s")),
        },
        "gorev_olaylari": dict(Counter(s.get("olay") for s in satirlar if s.get("tur") == "gorev")),
        "komutlar": {
            "pilot": len(pilot),
            "izleyici": sum(1 for k in komutlar if k.get("kaynak") == "izleyici"),
            "sonuclar": dict(Counter(k.get("sonuc") for k in pilot)),
            "sesli": sum(1 for k in pilot if (k.get("giris") or {}).get("tur") == "ses"),
            "yazili": sum(1 for k in pilot if k.get("metin") and (k.get("giris") or {}).get("tur") != "ses"),
            "dugme": sum(1 for k in pilot if not k.get("metin")),
            "uydurma_yakalanan": sum(1 for k in pilot if k.get("kanit_notu")),
            "yerel_modele_gecis": sum(1 for k in pilot if k.get("yedege_gecildi")),
            "hizli_yol": sum(1 for k in pilot if k.get("hizli_yol")),
            "model_sure_ortanca_s": _ortanca([k["model_sure_s"] for k in metinli]),
            "model_sure_en_uzun_s": round(max((k["model_sure_s"] for k in metinli), default=0), 2) or None,
            "kurallar": dict(sorted(kurallar.items(), key=lambda x: int(x[0][1:]))),
        },
        "harita": {
            "ev_yaricapi_m": (oturum.get("guvenlik_ayarlari") or {}).get("ev_yaricapi_m"),
            "yasak_bolgeler": oturum.get("yasak_bolge_koseleri") or [],
            "noktalar": oturum.get("noktalar") or {},
            "guvenli_inis_noktalari": oturum.get("guvenli_inis_noktalari") or [],
            "senaryo_notamlari": [
                {"ad": s.get("ad"), "merkez": s.get("merkez"), "boyut_m": s.get("boyut_m")}
                for s in satirlar if s.get("tur") == "senaryo" and s.get("olay") == "notam_ac"
            ],
        },
        "telemetri": {
            "t": [t.get("sim_zaman_s") for t in telemetri],
            "x": [t["x_m"] for t in telemetri],
            "y": [t["y_m"] for t in telemetri],
            "irtifa": [t["irtifa_m"] for t in telemetri],
            "pil": [t["pil_yuzde"] for t in telemetri],
            "mod": [t["mod"] for t in telemetri],
            "havada": [t["havada"] for t in telemetri],
        },
        "olaylar": [
            {
                "t": s.get("sim_zaman_s"),
                "tur": s["tur"],
                "kaynak": s.get("kaynak"),
                "giris": (s.get("giris") or {}).get("tur") if s["tur"] == "komut" else None,
                "metin": s.get("metin"),
                "komut": s.get("komut"),
                "sonuc": s.get("sonuc"),
                "mesaj": s.get("mesaj") if s["tur"] != "senaryo" else _senaryo_metni(s),
                "kurallar": s.get("kurallar") or [],
                "model_sure_s": s.get("model_sure_s"),
                "kanit_notu": s.get("kanit_notu"),
                "duzeltme_notu": s.get("duzeltme_notu"),
                "yedege_gecildi": s.get("yedege_gecildi"),
                "hizli_yol": s.get("hizli_yol"),
                "kod": s.get("kod"),
                "seviye": s.get("seviye"),
            }
            for s in satirlar if s.get("tur") in ("komut", "uyari", "senaryo", "gorev")
        ],
    }


def _senaryo_metni(s: dict[str, Any]) -> str:
    olay = s.get("olay")
    if olay == "hava":
        return (f"Hava: rüzgâr {_g(s.get('ruzgar_kt'))} kt, görüş {_g(s.get('gorus_m'))} m, "
                f"yağış {_g(s.get('yagis_mm_saat'))} mm/sa")
    if olay == "notam_ac":
        return f"{s.get('ad')} açıldı: merkez {s.get('merkez')}, {s.get('boyut_m')} m"
    if olay == "notam_kapat":
        return f"{s.get('ad')} kapatıldı"
    if olay == "baglanti":
        return "Bağlantı geri getirildi" if s.get("var") else "Bağlantı kesildi"
    if olay == "hava_canli":
        return "Canlı havaya dönüldü (Open-Meteo)"
    if olay == "pil":
        return f"Pil %{_g(s.get('yuzde'))} yapıldı"
    return str(olay)


def _g(deger: Any) -> Any:
    """Sayıyı gereksiz ondalıksız yazar (50.0 → 50, 2.5 → 2.5); sayı değilse olduğu gibi."""
    return f"{deger:g}" if isinstance(deger, (int, float)) and not isinstance(deger, bool) else deger


def kayit_listesi(klasor: Path) -> list[dict[str, Any]]:
    """Klasördeki kayıtlar, en yenisi önce: ad, başlangıç, model, komut sayısı."""
    liste = []
    for dosya in sorted(klasor.glob("*.jsonl"), reverse=True):
        oturum, komut = {}, 0
        for s in kayit_oku(dosya):
            if s.get("tur") == "oturum":
                oturum = s
            elif s.get("tur") == "komut" and s.get("kaynak") == "pilot":
                komut += 1
        liste.append({"ad": dosya.name, "baslangic": oturum.get("saat"), "model": oturum.get("model"),
                      "arac": oturum.get("arac"), "komut_sayisi": komut,
                      "boyut_kb": round(dosya.stat().st_size / 1024, 1)})
    return liste
