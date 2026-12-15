"""Otopilot güvenlik senkronu — ikinci savunma hattı (TASARIM.md Bölüm 7).

Uygulamanın güvenlik katmanı bir hatayı kaçırsa bile ArduPilot'un kendisi aracı
korusun diye kurallar otopilota da yazılır:

    O1  Yasak bölgeler / NOTAM -> otopilot çiti (girilmez çokgenler)
        + ev çevresinde daire çit (G2) + azami irtifa çiti (G1)
    O2  Güvenli iniş noktaları -> otopilot toplanma (rally) noktaları
    O3  Yer istasyonu bağlantısı koparsa -> olduğu yere in (GCS failsafe, Land).
        Eve dönmez: dönüş yolu yerleşim yerinin üstünden geçebilir (SHT-İHA 2026, Madde 18
        "uçuş sonlandırma" seçeneği).

Dinamiktir: yeni NOTAM açılınca `yasak_bolgeleri_guncelle()` uçuş sırasında çiti
yeniden yazar.

Ayar adları ve anlamları ArduCopter 4.5.7 kaynak kodundan doğrulanmıştır
(belge: docs/otopilot_ayarlari.md).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from iha_asistani.arac.konum import EvKonumu
from iha_asistani.arac.mavlink_baglantisi import M, ListeOgesi, MavlinkBaglantisi
from iha_asistani.guvenlik.kurallar import GuvenlikAyarlari, GuvenlikBaglami

# FENCE_TYPE bitleri (AC_Fence.cpp): 0 azami irtifa, 1 evde merkezli daire, 2 çokgenler.
FENCE_TIPI_AZAMI_IRTIFA = 1 << 0
FENCE_TIPI_DAIRE = 1 << 1
FENCE_TIPI_COKGEN = 1 << 2

FENCE_EYLEMI_RTL_YA_DA_IN = 1   # FENCE_ACTION: 1 = RTL or Land
FS_GCS_IN = 5                   # FS_GCS_ENABLE: 5 = Land (defines.h: FS_GCS_ENABLED_ALWAYS_LAND)
GCS_ZAMAN_ASIMI_S = 5           # FS_GCS_TIMEOUT (aralık 2–120 s)
TOPLANMA_IRTIFASI_M = 30.0      # toplanma noktasına varış irtifası


def parametreler(ayarlar: GuvenlikAyarlari, seyir_hizi_m_s: float | None = None) -> dict[str, float]:
    """Otopilota yazılacak parametreler (O1, O3 ve seyir hızı).

    seyir_hizi_m_s: pilotun "hız" komutuyla seçtiği hız (yeniden bağlanınca korunur); None: başlangıç hızı.
    """
    hiz = seyir_hizi_m_s if seyir_hizi_m_s is not None else ayarlar.seyir_hizi_m_s
    return {
        # O1: çit
        "FENCE_TYPE": FENCE_TIPI_AZAMI_IRTIFA | FENCE_TIPI_DAIRE | FENCE_TIPI_COKGEN,
        "FENCE_ALT_MAX": ayarlar.azami_irtifa_m,
        "FENCE_RADIUS": ayarlar.ev_yaricapi_m,
        "FENCE_ACTION": FENCE_EYLEMI_RTL_YA_DA_IN,
        "FENCE_ENABLE": 1,
        # O2: ev de güvenli iniş yeri sayılsın
        "RALLY_INCL_HOME": 1,
        # O3: bağlantı kopması
        "FS_GCS_ENABLE": FS_GCS_IN,
        "FS_GCS_TIMEOUT": GCS_ZAMAN_ASIMI_S,
        # Seyir hızı: uygulamanın pil, rüzgâr ve fren hesapları seyir_hizi_m_s'ye göredir.
        # ArduCopter varsayılanı 10 m/s; D2'de (SITL) araç bu hızla frenlerken rotaya yeni açılan
        # NOTAM'ın 10–31 m içine girdi. Eve dönüş hızı da bu olur (RTL_SPEED = 0).
        "WPNAV_SPEED": hiz * 100,   # cm/s
    }


def cit_ogeleri(baglam: GuvenlikBaglami, ev: EvKonumu) -> list[ListeOgesi]:
    """O1: her yasak bölge, otopilotta bir 'girilmez çokgen' olur."""
    ogeler: list[ListeOgesi] = []
    for bolge in baglam.yasak_bolgeler:
        n = len(bolge.kose_noktalari)
        for kose in bolge.kose_noktalari:
            enlem, boylam = ev.kuresele(kose.x, kose.y)
            ogeler.append(ListeOgesi(
                komut=M.MAV_CMD_NAV_FENCE_POLYGON_VERTEX_EXCLUSION,
                enlem=enlem, boylam=boylam, param1=n, cerceve=M.MAV_FRAME_GLOBAL,
            ))
    return ogeler


def toplanma_ogeleri(baglam: GuvenlikBaglami, ev: EvKonumu) -> list[ListeOgesi]:
    """O2: güvenli iniş noktaları -> otopilot toplanma noktaları."""
    ogeler = []
    for nokta in baglam.guvenli_inis_noktalari:
        enlem, boylam = ev.kuresele(nokta.x, nokta.y)
        ogeler.append(ListeOgesi(
            komut=M.MAV_CMD_NAV_RALLY_POINT, enlem=enlem, boylam=boylam, irtifa_m=TOPLANMA_IRTIFASI_M,
        ))
    return ogeler


@dataclass
class SenkronRaporu:
    """Her adımın sonucu: (kod, açıklama, başarılı mı)."""

    adimlar: list[tuple[str, str, bool]] = field(default_factory=list)

    @property
    def basarili(self) -> bool:
        return all(b for _, _, b in self.adimlar)

    def ekle(self, kod: str, aciklama: str, basarili: bool) -> None:
        self.adimlar.append((kod, aciklama, basarili))

    def metin(self) -> str:
        return "\n".join(f"[{'tamam' if b else 'HATA'}] {k}: {a}" for k, a, b in self.adimlar)


class OtopilotSenkronu:
    def __init__(
        self,
        baglanti: MavlinkBaglantisi,
        ayarlar: GuvenlikAyarlari,
        baglam: GuvenlikBaglami,
        ev: EvKonumu,
    ) -> None:
        self.baglanti = baglanti
        self.ayarlar = ayarlar
        self.baglam = baglam
        self.ev = ev

    def senkronla(self) -> SenkronRaporu:
        """Bağlanınca bir kez: O1, O2, O3'ün hepsini yazar ve doğrular."""
        rapor = SenkronRaporu()
        self._cit_yukle(rapor)
        self._toplanma_yukle(rapor)
        for ad, deger in parametreler(self.ayarlar, self.baglam.seyir_hizi_m_s).items():
            kod = "O3" if ad.startswith("FS_GCS") else "O2" if ad.startswith("RALLY") else "O1"
            rapor.ekle(kod, f"{ad} = {deger:g}", self.baglanti.parametre_ayarla(ad, deger))
        return rapor

    def yasak_bolgeleri_guncelle(self) -> SenkronRaporu:
        """Uçuş sırasında NOTAM açılıp kapanınca çiti yeniden yazar (dinamik O1)."""
        rapor = SenkronRaporu()
        self._cit_yukle(rapor)
        return rapor

    def _cit_yukle(self, rapor: SenkronRaporu) -> None:
        ogeler = cit_ogeleri(self.baglam, self.ev)
        yuklendi = self.baglanti.liste_yukle(M.MAV_MISSION_TYPE_FENCE, ogeler)
        sayi = self.baglanti.liste_sayisi(M.MAV_MISSION_TYPE_FENCE) if yuklendi else None
        rapor.ekle(
            "O1",
            f"{len(self.baglam.yasak_bolgeler)} yasak bölge, {len(ogeler)} çit köşesi yüklendi "
            f"(otopilotta {sayi} köşe)",
            yuklendi and sayi == len(ogeler),
        )

    def _toplanma_yukle(self, rapor: SenkronRaporu) -> None:
        ogeler = toplanma_ogeleri(self.baglam, self.ev)
        yuklendi = self.baglanti.liste_yukle(M.MAV_MISSION_TYPE_RALLY, ogeler)
        sayi = self.baglanti.liste_sayisi(M.MAV_MISSION_TYPE_RALLY) if yuklendi else None
        rapor.ekle(
            "O2",
            f"{len(ogeler)} güvenli iniş noktası yüklendi (otopilotta {sayi})",
            yuklendi and sayi == len(ogeler),
        )
