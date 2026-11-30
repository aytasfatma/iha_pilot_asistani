"""Güvenlik kuralları için basit düzlem geometrisi (metre, x doğu, y kuzey)."""

from __future__ import annotations

import math

from iha_asistani.komutlar import Nokta


def uzaklik(a: Nokta, b: Nokta) -> float:
    return math.hypot(b.x - a.x, b.y - a.y)


def cokgen_icinde_mi(p: Nokta, kose_noktalari: tuple[Nokta, ...]) -> bool:
    """Nokta çokgenin içinde mi? (ışın atma yöntemi; kenar üstü belirsiz sayılabilir)"""
    icinde = False
    n = len(kose_noktalari)
    for i in range(n):
        a, b = kose_noktalari[i], kose_noktalari[(i + 1) % n]
        if (a.y > p.y) != (b.y > p.y):
            kesisim_x = a.x + (p.y - a.y) * (b.x - a.x) / (b.y - a.y)
            if p.x < kesisim_x:
                icinde = not icinde
    return icinde


def _yon(a: Nokta, b: Nokta, c: Nokta) -> float:
    return (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x)


def _dogru_parcasi_ustunde(a: Nokta, b: Nokta, p: Nokta) -> bool:
    return min(a.x, b.x) <= p.x <= max(a.x, b.x) and min(a.y, b.y) <= p.y <= max(a.y, b.y)


def dogru_parcalari_kesisir_mi(a: Nokta, b: Nokta, c: Nokta, d: Nokta) -> bool:
    d1, d2 = _yon(c, d, a), _yon(c, d, b)
    d3, d4 = _yon(a, b, c), _yon(a, b, d)
    if ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)) and 0 not in (d1, d2, d3, d4):
        return True
    return (
        (d1 == 0 and _dogru_parcasi_ustunde(c, d, a))
        or (d2 == 0 and _dogru_parcasi_ustunde(c, d, b))
        or (d3 == 0 and _dogru_parcasi_ustunde(a, b, c))
        or (d4 == 0 and _dogru_parcasi_ustunde(a, b, d))
    )


def rota_cokgenden_gecer_mi(a: Nokta, b: Nokta, kose_noktalari: tuple[Nokta, ...]) -> bool:
    """a'dan b'ye düz rota çokgene giriyor ya da dokunuyor mu?"""
    if cokgen_icinde_mi(a, kose_noktalari) or cokgen_icinde_mi(b, kose_noktalari):
        return True
    n = len(kose_noktalari)
    return any(
        dogru_parcalari_kesisir_mi(a, b, kose_noktalari[i], kose_noktalari[(i + 1) % n])
        for i in range(n)
    )


def daire_cokgeni(merkez: Nokta, yaricap_m: float, kose_sayisi: int = 32) -> tuple[Nokta, ...]:
    """Daireyi DIŞINDAN saran çokgen (daireyi tamamen kapsar, güvenli taraf)."""
    # Köşeleri biraz dışarı alarak kenarların daireyi kesmemesini sağla.
    r = yaricap_m / math.cos(math.pi / kose_sayisi)
    return tuple(
        Nokta(
            x=merkez.x + r * math.cos(2 * math.pi * i / kose_sayisi),
            y=merkez.y + r * math.sin(2 * math.pi * i / kose_sayisi),
        )
        for i in range(kose_sayisi)
    )


_YONLER = (
    "doğusundan", "kuzeydoğusundan", "kuzeyinden", "kuzeybatısından",
    "batısından", "güneybatısından", "güneyinden", "güneydoğusundan",
)


def yon_eki(merkez: Nokta, p: Nokta) -> str:
    """merkez'e göre p hangi yönde? Türkçe ekli söyler: 'doğusundan', 'kuzeyinden' ..."""
    aci = math.degrees(math.atan2(p.y - merkez.y, p.x - merkez.x)) % 360
    return _YONLER[int((aci + 22.5) // 45) % 8]
