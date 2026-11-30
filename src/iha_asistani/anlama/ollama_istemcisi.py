"""Ollama ile konuşan küçük HTTP istemcisi (yalnızca Python standart kütüphanesi).

Ollama yerel bilgisayarda çalışır: http://localhost:11434
Belge: https://github.com/ollama/ollama/blob/main/docs/api.md (POST /api/chat)
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Protocol

VARSAYILAN_ADRES = "http://localhost:11434"

# Model, son kullanımdan sonra bu kadar süre ekran kartında hazır tutulur (Ollama varsayılanı
# 5 dakika). Uçuş boyunca model boşaltılırsa sonraki komut yeniden yükleme yüzünden
# 30-60 sn sürer; bu yüzden süre uzun tutuldu.
HAZIR_TUTMA_SURESI = "60m"


class DilModeliHatasi(Exception):
    """Dil modeline ulaşılamadı ya da yanıtı okunamadı."""


class DilModeliIstemcisi(Protocol):
    """Komut anlayıcının ihtiyaç duyduğu tek işlem. Testlerde sahtesi kullanılır."""

    def sohbet(
        self,
        model: str,
        mesajlar: list[dict[str, str]],
        bicim: dict[str, Any],
        secenekler: dict[str, Any],
    ) -> str:
        """Modelin yanıt metnini döner. Sorun olursa DilModeliHatasi fırlatır."""
        ...


class OllamaIstemcisi:
    def __init__(self, adres: str = VARSAYILAN_ADRES, zaman_asimi_s: float = 300.0) -> None:
        # İlk çağrıda model ekran kartına yükleneceği için zaman aşımı uzun tutuldu.
        self.adres = adres.rstrip("/")
        self.zaman_asimi_s = zaman_asimi_s

    def sohbet(
        self,
        model: str,
        mesajlar: list[dict[str, str]],
        bicim: dict[str, Any],
        secenekler: dict[str, Any],
    ) -> str:
        govde = {
            "model": model,
            "messages": mesajlar,
            "format": bicim,  # JSON şeması: model yalnızca bu kalıpta yanıt verir
            "options": secenekler,
            "stream": False,
            "keep_alive": HAZIR_TUTMA_SURESI,
        }
        istek = urllib.request.Request(
            f"{self.adres}/api/chat",
            data=json.dumps(govde).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(istek, timeout=self.zaman_asimi_s) as yanit:
                veri = json.loads(yanit.read().decode("utf-8"))
        except urllib.error.HTTPError as hata:
            raise DilModeliHatasi(f"Ollama hata döndü (HTTP {hata.code}).") from hata
        except (urllib.error.URLError, TimeoutError, OSError) as hata:
            raise DilModeliHatasi("Ollama'ya ulaşılamadı.") from hata
        except json.JSONDecodeError as hata:
            raise DilModeliHatasi("Ollama yanıtı okunamadı.") from hata

        try:
            return veri["message"]["content"]
        except (KeyError, TypeError) as hata:
            raise DilModeliHatasi("Ollama yanıtında mesaj yok.") from hata

    def isit(self, model: str) -> bool:
        """Modeli önceden ekran kartına yükler ("ısındırma"); ilk komut beklemesin.

        Ollama'da boş istemli bir /api/generate isteği modeli yalnızca yükler.
        Başarılıysa True; Ollama kapalıysa False (program yine çalışır).
        """
        istek = urllib.request.Request(
            f"{self.adres}/api/generate",
            data=json.dumps({"model": model, "keep_alive": HAZIR_TUTMA_SURESI}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(istek, timeout=self.zaman_asimi_s) as yanit:
                yanit.read()
            return True
        except (urllib.error.URLError, TimeoutError, OSError):
            return False
