"""Yerel metre koordinatı <-> enlem/boylam dönüşümü.

Uygulama içinde konumlar evden metre olarak tutulur (x doğu, y kuzey).
ArduPilot ise enlem/boylam ister. 1 km'lik uçuş alanında yerküreyi düz kabul
etmek (eşdikdörtgensel yaklaşım) santimetre düzeyinde hata verir; yeterlidir.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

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


# Manisa, Turgutlu civarı YAKLAŞIK nokta (araclar/sitl_baslat.sh ile aynı).
# TASARIM.md karar 5: kesin koordinat haritadan seçilip doğrulanacak.
VARSAYILAN_EV = EvKonumu(enlem=38.4955, boylam=27.7040, rakim_m=100.0)
