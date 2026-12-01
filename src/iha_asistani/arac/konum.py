"""Yerel metre koordinatı <-> enlem/boylam dönüşümü.

Uygulama içinde konumlar evden metre olarak tutulur (x doğu, y kuzey).
ArduPilot ise enlem/boylam ister. 1 km'lik uçuş alanında yerküreyi düz kabul
etmek (eşdikdörtgensel yaklaşım) santimetre düzeyinde hata verir; yeterlidir.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

DUNYA_YARICAPI_M = 6_378_137.0  # WGS-84 ekvator yarıçapı


@dataclass(frozen=True)
class EvKonumu:
    enlem: float
    boylam: float
    rakim_m: float = 0.0

    def kuresele(self, x_m: float, y_m: float) -> tuple[float, float]:
        """Yerel (doğu, kuzey) metre -> (enlem, boylam) derece."""
        enlem = self.enlem + math.degrees(y_m / DUNYA_YARICAPI_M)
        boylam = self.boylam + math.degrees(x_m / (DUNYA_YARICAPI_M * math.cos(math.radians(self.enlem))))
        return enlem, boylam

    def yerele(self, enlem: float, boylam: float) -> tuple[float, float]:
        """(enlem, boylam) derece -> yerel (doğu, kuzey) metre."""
        y_m = math.radians(enlem - self.enlem) * DUNYA_YARICAPI_M
        x_m = math.radians(boylam - self.boylam) * DUNYA_YARICAPI_M * math.cos(math.radians(self.enlem))
        return x_m, y_m


# Ev konumunun tek kaynağı: proje kökündeki ev_konumu.json (pilot ekranı, otopilot senkronu
# ve araclar/sitl_baslat.sh aynı dosyayı okur). TASARIM.md karar 5: kesin koordinat
# haritadan seçilip doğrulanacak; dosyadaki "dogrulandi" alanı bunu söyler.
EV_KONUMU_DOSYASI = Path(__file__).resolve().parents[3] / "ev_konumu.json"
_YEDEK_EV = EvKonumu(enlem=38.4955, boylam=27.7040, rakim_m=100.0)  # dosya yoksa (yaklaşık)


@dataclass(frozen=True)
class EvBilgisi:
    konum: EvKonumu
    aciklama: str
    dogrulandi: bool


def ev_bilgisi_yukle(dosya: Path = EV_KONUMU_DOSYASI) -> EvBilgisi:
    """Ev konumunu dosyadan okur; dosya yoksa ya da bozuksa yaklaşık yedek konum."""
    try:
        veri = json.loads(dosya.read_text(encoding="utf-8"))
        konum = EvKonumu(enlem=float(veri["enlem"]), boylam=float(veri["boylam"]),
                         rakim_m=float(veri.get("rakim_m", 0.0)))
        return EvBilgisi(konum, str(veri.get("aciklama", "")), bool(veri.get("dogrulandi", False)))
    except (OSError, ValueError, KeyError, TypeError):
        return EvBilgisi(_YEDEK_EV, "Ayar dosyası okunamadı; yaklaşık konum kullanılıyor.", False)


VARSAYILAN_EV = ev_bilgisi_yukle().konum
