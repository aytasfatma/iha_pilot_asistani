"""Komut anlama: Türkçe cümle -> Komut (yerel dil modeli, Ollama)."""

from iha_asistani.anlama.komut_anlayici import (
    MODELLER,
    VARSAYILAN_MODEL,
    AnlamaSonucu,
    KomutAnlayici,
    duz_ciktiyi_komuta_cevir,
)
from iha_asistani.anlama.ollama_istemcisi import (
    DilModeliHatasi,
    DilModeliIstemcisi,
    OllamaIstemcisi,
)

__all__ = [
    "MODELLER",
    "VARSAYILAN_MODEL",
    "AnlamaSonucu",
    "DilModeliHatasi",
    "DilModeliIstemcisi",
    "KomutAnlayici",
    "OllamaIstemcisi",
    "duz_ciktiyi_komuta_cevir",
]
