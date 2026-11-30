"""Araç arayüzü: uçuş yöneticisinin her araçtan beklediği işlemler.

Basit simülatör ve ArduPilot SITL aracı bu arayüzü sağlar; böylece yönetici,
güvenlik katmanı ve web arayüzü hangi araçla çalıştığını bilmek zorunda kalmaz.
"""

from __future__ import annotations

from typing import Protocol

from iha_asistani.arac.basit_simulator import AracDurumu, UygulamaSonucu
from iha_asistani.komutlar import Komut


class Arac(Protocol):
    @property
    def durum(self) -> AracDurumu: ...

    @property
    def bekleyen_gorev_var(self) -> bool: ...

    def uygula(self, komut: Komut) -> UygulamaSonucu: ...

    def adim(self, dt_s: float) -> None: ...

    def evden_uzaklik_m(self) -> float: ...

    def durum_metni(self) -> str: ...
