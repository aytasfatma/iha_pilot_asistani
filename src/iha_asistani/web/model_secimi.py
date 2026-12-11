"""Pilot ekranındaki model menüsü: uçuş sırasında komutları anlayan modeli değiştirmek.

Sunucu kapanmadan, drone havadayken çevirmen değişir; güvenlik denetimleri (Türkçe ek denetimi,
uydurma yakalayıcı, güvenlik katmanı) aynı kalır. İnternet modellerinin yedeği her zaman
bilgisayardaki modeldir. Anahtarı olmayan seçenek menüde seçilemez.
"""

from __future__ import annotations

from dataclasses import dataclass

from iha_asistani.anlama.bulut_istemcisi import (
    GUCLU_GEMINI_MODELI, BulutAyarHatasi, BulutIstemcisi,
)
from iha_asistani.anlama.komut_anlayici import KomutAnlayici


def servis_adi(adres: str) -> str | None:
    """Modelin çalıştığı yer: 'Groq', 'OpenAI', ... ya da 'bilgisayar (Ollama)'."""
    if "groq" in adres:
        return "Groq"
    if "openai.com" in adres:
        return "OpenAI"
    if "nvidia" in adres:
        return "NVIDIA"
    if "generativelanguage.googleapis.com" in adres:
        return "Gemini"
    if "11434" in adres or "localhost" in adres or "127.0.0.1" in adres:
        return "bilgisayar (Ollama)"
    return adres or None


@dataclass(frozen=True)
class Secenek:
    kod: str
    ad: str
    aciklama: str


# Menüdeki sıra. "yerel": pilot ekranı hangi yerel modelle açıldıysa o (Qwen ya da Llama).
SECENEKLER = (
    Secenek("yerel", "Bilgisayardaki model", "internetsiz"),
    Secenek("bulut", "İnternet modeli", "IHA_BULUT_* ayarları (Groq)"),
    Secenek("gemini", "Gemini Lite", "Google, hafif ve hızlı"),
    Secenek("gemini-guclu", "Gemini Hydrogen", "Google, güçlü"),
)
KODLAR = {s.kod for s in SECENEKLER}


class ModelKurucu:
    """Menüden seçilen koda göre KomutAnlayici kurar; yedek her zaman `yerel`dir."""

    def __init__(self, yerel: KomutAnlayici, nokta_adlari: list[str]) -> None:
        self.yerel = yerel
        self.nokta_adlari = nokta_adlari

    def _bulut(self, kod: str) -> tuple[BulutIstemcisi, str]:
        if kod == "bulut":
            return BulutIstemcisi.ortamdan()
        if kod == "gemini":
            return BulutIstemcisi.gemini_ortamdan()
        if kod == "gemini-guclu":
            return BulutIstemcisi.gemini_ortamdan(GUCLU_GEMINI_MODELI)
        raise KeyError(kod)

    def kur(self, kod: str) -> KomutAnlayici:
        """Bilinmeyen kod: KeyError. Anahtar / ayar eksik: BulutAyarHatasi."""
        if kod not in KODLAR:
            raise KeyError(kod)
        if kod == "yerel":
            return self.yerel
        istemci, model = self._bulut(kod)
        return KomutAnlayici(istemci, model=model, nokta_adlari=self.nokta_adlari, yedek=self.yerel)

    def secenekler(self) -> list[dict[str, object]]:
        """Menü için: her seçeneğin adı, modeli, servisi ve seçilebilir olup olmadığı (ağa bağlanmaz)."""
        sonuc: list[dict[str, object]] = []
        for s in SECENEKLER:
            try:
                if s.kod == "yerel":
                    model, servis = self.yerel.model, "bilgisayar (Ollama)"
                    ad = "Qwen" if "qwen" in model else ("Llama" if "llama" in model else s.ad)
                else:
                    istemci, model = self._bulut(s.kod)
                    servis = servis_adi(istemci.adres)
                    ad = servis if s.kod == "bulut" else s.ad
                sonuc.append({"kod": s.kod, "ad": ad, "model": model, "servis": servis,
                              "aciklama": s.aciklama, "kullanilabilir": True, "neden": None})
            except BulutAyarHatasi as hata:
                sonuc.append({"kod": s.kod, "ad": s.ad, "model": None, "servis": None,
                              "aciklama": s.aciklama, "kullanilabilir": False, "neden": str(hata)})
        return sonuc
