"""Canlı hava: Open-Meteo'dan evin konumu için anlık hava (pilot ekranı).

Kaynak: Open-Meteo Forecast API (https://open-meteo.com/), veri lisansı CC BY 4.0.
Ücretsiz sürüm ticari olmayan kullanım içindir (kamu kurumundaki araştırma / eğitim uygundur).
Anahtar gerekmez. 5 dakikada bir çekilir (günlük sınır 10 000 istek; bu ~288 istek eder).

Alınanlar (current): 10 / 80 / 120 m rüzgâr hızı (knot), 10 m rüzgâr yönü, 10 m hamle,
görüş (m) ve yağış. Yağış son 15 dakikanın toplamıdır (interval = 900 sn); güvenlik
kuralları saatlik yağış (mm/sa) kullandığı için 4 ile çarpılır (yaklaşık değer).

Rüzgâr yükseklikle artar: güvenlik katmanına aracın o anki irtifasındaki rüzgâr verilir
(10, 80, 120 m değerleri arasında doğrusal ara değer). Yerdeyken 10 m değeri kullanılır.
Hamle şimdilik yalnız ekranda gösterilir, kurallara girmez.

Gökyüzü (12 Aralık): sıcaklık (2 m, °C), bulut oranı (%), gündüz mü (is_day) ve WMO hava kodu da alınır.
Bunlar YALNIZ ekrandaki hava simgesi ve panel rengi içindir; güvenlik kurallarına girmez. (Soğukta pil
daha çabuk biter; bunun kurala dönüşmesi gelecek çalışmadır.) Eski kayıtlarda bu alanlar yoktur: None.

Bu modül deney ölçümlerinde (D2, D3) ve testlerde kullanılmaz; yalnız pilot ekranı açar.
"""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass

from iha_asistani.hava import HavaDurumu

ADRES = "https://api.open-meteo.com/v1/forecast"
ALANLAR = ("wind_speed_10m", "wind_speed_80m", "wind_speed_120m", "wind_direction_10m",
           "wind_gusts_10m", "visibility", "precipitation",
           "temperature_2m", "cloud_cover", "is_day", "weather_code")
KAYNAK_ADI = "Open-Meteo"


@dataclass(frozen=True)
class CanliOlcum:
    ruzgar_10m_kt: float
    ruzgar_80m_kt: float
    ruzgar_120m_kt: float
    ruzgar_yonu_derece: float
    hamle_kt: float
    gorus_m: float
    yagis_mm_saat: float
    zaman: str          # Open-Meteo'nun verdiği geçerlilik zamanı (yerel saat)
    # Yalnız ekran için (kurallara girmez); yanıtta yoksa None.
    sicaklik_c: float | None = None
    bulut_yuzde: float | None = None
    gunduz: bool | None = None
    hava_kodu: int | None = None   # WMO kodu: 45/48 sis, 71-77 ve 85/86 kar, 95-99 fırtına

    def yukseklikteki_ruzgar_kt(self, irtifa_m: float) -> float:
        """10 / 80 / 120 m değerleri arasında doğrusal ara değer; dışında uçtaki değer."""
        noktalar = ((10.0, self.ruzgar_10m_kt), (80.0, self.ruzgar_80m_kt), (120.0, self.ruzgar_120m_kt))
        if irtifa_m <= noktalar[0][0]:
            return noktalar[0][1]
        for (h1, v1), (h2, v2) in zip(noktalar, noktalar[1:]):
            if irtifa_m <= h2:
                return v1 + (v2 - v1) * (irtifa_m - h1) / (h2 - h1)
        return noktalar[-1][1]

    def hava_durumu(self, irtifa_m: float) -> HavaDurumu:
        return HavaDurumu(ruzgar_kt=round(self.yukseklikteki_ruzgar_kt(irtifa_m), 1),
                          ruzgar_yonu_derece=self.ruzgar_yonu_derece,
                          gorus_m=self.gorus_m, yagis_mm_saat=self.yagis_mm_saat)


def yanittan_olcum(veri: dict) -> CanliOlcum:
    c = veri["current"]
    aralik_s = float(c.get("interval") or 900)
    return CanliOlcum(
        ruzgar_10m_kt=float(c["wind_speed_10m"]),
        ruzgar_80m_kt=float(c["wind_speed_80m"]),
        ruzgar_120m_kt=float(c["wind_speed_120m"]),
        ruzgar_yonu_derece=float(c["wind_direction_10m"]) % 360,
        hamle_kt=float(c["wind_gusts_10m"]),
        gorus_m=float(c["visibility"]),
        yagis_mm_saat=round(float(c["precipitation"]) * 3600 / aralik_s, 2),
        zaman=str(c["time"]),
        sicaklik_c=_sayi(c.get("temperature_2m")),
        bulut_yuzde=_sayi(c.get("cloud_cover")),
        gunduz=None if c.get("is_day") is None else bool(c["is_day"]),
        hava_kodu=None if c.get("weather_code") is None else int(c["weather_code"]),
    )


def _sayi(deger: object) -> float | None:
    return None if deger is None else float(deger)


def open_meteo_cek(enlem: float, boylam: float, zaman_asimi_s: float = 10.0) -> CanliOlcum:
    sorgu = urllib.parse.urlencode({
        "latitude": f"{enlem:.4f}", "longitude": f"{boylam:.4f}",
        "current": ",".join(ALANLAR), "wind_speed_unit": "kn", "timezone": "auto",
    })
    istek = urllib.request.Request(f"{ADRES}?{sorgu}", headers={"User-Agent": "iha-pilot-asistani"})
    with urllib.request.urlopen(istek, timeout=zaman_asimi_s) as yanit:
        return yanittan_olcum(json.loads(yanit.read().decode("utf-8")))


class CanliHava:
    """Son ölçümü ve hatayı tutar. yenile() ağ isteği yapar: kilit dışında çağrılmalı."""

    def __init__(self, enlem: float, boylam: float, aralik_s: float = 300.0,
                 cekici: Callable[[float, float], CanliOlcum] = open_meteo_cek,
                 saat: Callable[[], float] = time.time) -> None:
        self.enlem, self.boylam, self.aralik_s = enlem, boylam, aralik_s
        self._cekici, self._saat = cekici, saat
        self.olcum: CanliOlcum | None = None
        self.alindi_s: float | None = None   # son başarılı çekimin zamanı
        self.hata: str | None = None

    def yenile(self) -> bool:
        try:
            self.olcum = self._cekici(self.enlem, self.boylam)
        except Exception as h:  # ağ yok, zaman aşımı, beklenmeyen yanıt
            self.hata = f"{type(h).__name__}: {h}"[:160]
            return False
        self.alindi_s, self.hata = self._saat(), None
        return True

    def yas_dk(self) -> float | None:
        return None if self.alindi_s is None else (self._saat() - self.alindi_s) / 60

    def bayat_mi(self, sinir_dk: float = 30.0) -> bool:
        yas = self.yas_dk()
        return yas is None or yas > sinir_dk
