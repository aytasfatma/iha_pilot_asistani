"""Hava modeli (A6).

Rüzgâr yönü meteorolojideki gibi rüzgârın ESTİĞİ yöndür: 0 = kuzeyden (kuzey
rüzgârı, güneye doğru eser), 90 = doğudan.

Pil ile ilişkisi (sade model):
- Çok rotorlu aracın harcadığı güç uçuş boyunca yaklaşık sabittir (havada asılı
  kalmak gücün çoğunu alır). Bu yüzden harcanan pil, havada geçen SÜREYLE orantılıdır.
- Araç normalde "seyir hızı" ile ilerler (ör. 5 m/s). Karşı rüzgârda hava hızını
  "azami hava hızı"na kadar (ör. 15 m/s) artırarak yere göre hızını korur.
- Karşı rüzgâr (azami hava hızı - seyir hızı)'nı aşarsa araç yavaşlar, yol uzar,
  pil daha çok harcanır:

      yere göre hız = min(seyir hızı, azami hava hızı - karşı rüzgâr)
      süre çarpanı  = seyir hızı / yere göre hız

Güvenlik hesapları (G5, S1, S2) rüzgârın yönünü bilmediğini varsayar ve en kötü
durumu (tam karşıdan) kullanır; simülatör ise gerçek yönü uygular.
Sınırlılık: hava hızı artınca gücün de biraz arttığı bu modelde yok sayılmıştır.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

KT_M_S = 0.514444  # 1 knot = 0.514444 m/s


@dataclass(frozen=True)
class HavaDurumu:
    ruzgar_kt: float = 0.0
    ruzgar_yonu_derece: float = 0.0  # rüzgârın estiği yön (0 = kuzeyden)
    gorus_m: float = 10_000.0
    yagis_mm_saat: float = 0.0

    @property
    def ruzgar_m_s(self) -> float:
        return self.ruzgar_kt * KT_M_S

    def ruzgar_vektoru(self) -> tuple[float, float]:
        """Havanın aktığı yön ve hız, (doğu, kuzey) m/s. Kuzeyden esen rüzgâr güneye akar."""
        aci = math.radians(self.ruzgar_yonu_derece)
        return -self.ruzgar_m_s * math.sin(aci), -self.ruzgar_m_s * math.cos(aci)


def yere_gore_hiz(seyir_m_s: float, azami_hava_m_s: float, karsi_m_s: float, yan_m_s: float = 0.0) -> float:
    """Rüzgârda ulaşılabilen yere göre hız (m/s). karsi_m_s > 0: karşıdan, < 0: arkadan."""
    if abs(yan_m_s) >= azami_hava_m_s:
        return 0.0
    ulasilabilir = math.sqrt(azami_hava_m_s**2 - yan_m_s**2) - karsi_m_s
    return max(0.0, min(seyir_m_s, ulasilabilir))


def karsi_ruzgar_carpani(seyir_m_s: float, azami_hava_m_s: float, ruzgar_kt: float) -> float:
    """En kötü durumda (tam karşıdan rüzgâr) yolun kaç kat uzun süreceği.

    Rüzgâr aracın azami hava hızına yaklaşırsa ilerleme durur: sonsuz döner.
    """
    hiz = yere_gore_hiz(seyir_m_s, azami_hava_m_s, ruzgar_kt * KT_M_S)
    if hiz < 0.1 * seyir_m_s:
        return math.inf
    return seyir_m_s / hiz
