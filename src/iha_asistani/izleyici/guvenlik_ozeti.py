"""Güvenlik Durumu paneli için canlı özet.

Pilot ekranı her telemetri mesajında güvenlik katmanının (G1–G10) ve sürekli izleyicinin
(S1–S5) o anki koşullara göre ne gördüğünü gösterir. Bu modül yalnız OKUR: hiçbir komut
göndermez, izleyicinin bayraklarına dokunmaz. Eşikler güvenlik katmanının kendi ayarlarından
gelir; böylece ekrandaki ışık ile sistemin gerçekte uyguladığı kural aynı kalır.

Her satır: {"ad", "kodlar", "durum": "iyi" | "uyari" | "kotu", "metin"}.
"""

from __future__ import annotations

import math
from typing import Any

from iha_asistani.guvenlik.geometri import cokgen_icinde_mi, rota_cokgenden_gecer_mi
from iha_asistani.komutlar import Nokta

IYI, UYARI, KOTU = "iyi", "uyari", "kotu"


def _satir(ad: str, kodlar: str, durum: str, metin: str) -> dict[str, str]:
    return {"ad": ad, "kodlar": kodlar, "durum": durum, "metin": metin}


def guvenlik_ozeti(yonetici: Any, hava_notu: str | None = None) -> list[dict[str, str]]:
    """hava_notu: canlı hava seçili ama alınamadıysa / eskidiyse (sarı uyarı olarak gösterilir)."""
    g = yonetici.guvenlik
    a, baglam = g.ayarlar, g.baglam
    d = yonetici.arac.durum
    konum = Nokta(x=d.x_m, y=d.y_m)
    satirlar = []

    # Bağlantı (S5)
    if getattr(yonetici.arac, "baglanti_var", True):
        satirlar.append(_satir("Bağlantı", "S5", IYI, "Araçla bağlantı var"))
    else:
        satirlar.append(_satir("Bağlantı", "S5", KOTU, "Bağlantı koptu; otopilot olduğu yere iner"))

    # Hava (G6, G7, S3)
    h = baglam.hava
    nedenler = []
    if h.ruzgar_kt > a.ucus_azami_ruzgar_kt:
        nedenler.append(f"rüzgâr {h.ruzgar_kt:.0f} kt > {a.ucus_azami_ruzgar_kt:.0f}")
    if h.gorus_m < a.asgari_gorus_m:
        nedenler.append(f"görüş {h.gorus_m:.0f} m < {a.asgari_gorus_m:.0f}")
    if h.yagis_mm_saat > a.azami_yagis_mm_saat:
        nedenler.append(f"yağış {h.yagis_mm_saat:.0f} > {a.azami_yagis_mm_saat:.0f} mm/sa")
    if nedenler:
        satirlar.append(_satir("Hava", "G6 G7 S3", KOTU, ", ".join(nedenler)))
    elif hava_notu:
        satirlar.append(_satir("Hava", "G6 G7 S3", UYARI, hava_notu))
    else:
        satirlar.append(_satir("Hava", "G6 G7 S3", IYI, "Sınırlar içinde"))

    # Pil (G5, G6, S1, S2)
    pil = d.pil_yuzde
    if not d.havada:
        if pil < a.kalkis_asgari_pil_yuzde:
            satirlar.append(_satir("Pil", "G6", UYARI,
                                   f"%{math.floor(pil)}; kalkış için en az %{a.kalkis_asgari_pil_yuzde:.0f}"))
        else:
            satirlar.append(_satir("Pil", "G5 G6", IYI, f"%{math.floor(pil)}; kalkışa yeter"))
    else:
        eve = g.eve_donus_pil_yuzde(konum)
        if math.isinf(eve):
            satirlar.append(_satir("Pil", "S1 S2", UYARI, "Rüzgâra karşı eve ilerlenemiyor"))
        elif pil <= eve + a.kritik_pil_payi_yuzde:
            satirlar.append(_satir("Pil", "S2", KOTU,
                                   f"%{math.floor(pil)}; eve dönmeye yetmiyor (gereken %{math.ceil(eve + a.kritik_pil_payi_yuzde)})"))
        elif pil <= eve + a.yedek_pil_yuzde:
            satirlar.append(_satir("Pil", "S1", UYARI,
                                   f"%{math.floor(pil)}; eve dönme zamanı (sınır %{math.ceil(eve + a.yedek_pil_yuzde)})"))
        else:
            satirlar.append(_satir("Pil", "G5 S1", IYI,
                                   f"%{math.floor(pil)}; eve dönüş sınırı %{math.ceil(eve + a.yedek_pil_yuzde)}"))

    # Yasak bölge (G3, G4, S4)
    bolgeler = baglam.yasak_bolgeler
    icinde = next((b for b in bolgeler if cokgen_icinde_mi(konum, b.kose_noktalari)), None)
    rota = None
    if d.havada and d.hedef is not None:
        hedef = Nokta(x=d.hedef.x, y=d.hedef.y)
        rota = next((b for b in bolgeler if b is not icinde
                     and rota_cokgenden_gecer_mi(konum, hedef, b.kose_noktalari)), None)
    if icinde is not None:
        satirlar.append(_satir("Yasak bölge", "G3 S4", KOTU if d.havada else UYARI, f"{icinde.ad} içinde"))
    elif rota is not None:
        satirlar.append(_satir("Yasak bölge", "G4 S4", UYARI, f"Rota {rota.ad} üstünden geçiyor"))
    else:
        satirlar.append(_satir("Yasak bölge", "G3 G4 S4", IYI, f"Dışında ({len(bolgeler)} bölge izleniyor)"))

    # Uçuş alanı (G2)
    evden = yonetici.arac.evden_uzaklik_m()
    sinir = a.ev_yaricapi_m
    durum = KOTU if evden > sinir else UYARI if evden > 0.9 * sinir else IYI
    satirlar.append(_satir("Uçuş alanı", "G2", durum, f"Evden {evden:.0f} m / {sinir:.0f} m"))

    # İrtifa (G1)
    durum = KOTU if d.irtifa_m > a.azami_irtifa_m + 1 else IYI
    satirlar.append(_satir("İrtifa", "G1", durum, f"{d.irtifa_m:.0f} m / en çok {a.azami_irtifa_m:.0f} m"))
    return satirlar
