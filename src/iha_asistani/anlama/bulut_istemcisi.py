"""İnternetteki büyük dil modeli ("büyük beyin") istemcisi.

OpenAI'nin sohbet API biçimini (POST {adres}/chat/completions) kullanan her servisle
çalışır: OpenAI (ChatGPT), Groq, NVIDIA vb. Hangi servisin kullanılacağı ve model adı
ortam değişkenleriyle seçilir; API anahtarı KODA YAZILMAZ:

    IHA_BULUT_SERVIS   openai | groq | nvidia   (ya da IHA_BULUT_ADRES ile tam adres)
    IHA_BULUT_MODEL    servisteki model adı (servisin model listesinden seçilir)
    IHA_BULUT_ANAHTARI API anahtarı

Not: Komut metni internete, seçilen servise gönderilir (tezde gizlilik sınırlılığı).
"""

from __future__ import annotations

import json
import re
import os
import sys
import urllib.error
import urllib.request
from typing import Any

from iha_asistani.anlama.ollama_istemcisi import DilModeliHatasi

# Bazı servislerin güvenlik duvarı Python'un varsayılan kimliğini ("Python-urllib")
# engelliyor (Groq'ta 403 / "Error code: 1010" görüldü). Kendi program adımızı gönderiyoruz.
PROGRAM_KIMLIGI = "iha-pilot-asistani/0.1"

SERVIS_ADRESLERI: dict[str, str] = {
    "openai": "https://api.openai.com/v1",
    "groq": "https://api.groq.com/openai/v1",
    "nvidia": "https://integrate.api.nvidia.com/v1",
}


def _windows_kullanici_ayari(ad: str) -> str:
    """Windows'ta `setx` ile kaydedilmiş kullanıcı ayarını doğrudan okur.

    Önceden açılmış bir uygulamanın içindeki terminaller `setx` sonrası ayarları
    göremez; bu yüzden pencerede yoksa kayıtlı yerden okunur.
    """
    if sys.platform != "win32":
        return ""
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as anahtar:
            deger, _ = winreg.QueryValueEx(anahtar, ad)
            return str(deger)
    except OSError:
        return ""


def ayar_oku(ad: str) -> str:
    """Önce bu penceredeki ayar, yoksa Windows'ta kalıcı kaydedilmiş kullanıcı ayarı."""
    return (os.environ.get(ad) or _windows_kullanici_ayari(ad)).strip()


class BulutAyarHatasi(ValueError):
    """İnternet modeli için gereken ayar eksik."""


class BulutIstemcisi:
    def __init__(self, adres: str, anahtar: str, zaman_asimi_s: float = 20.0) -> None:
        if not anahtar:
            raise BulutAyarHatasi("API anahtarı verilmedi.")
        self.adres = adres.rstrip("/")
        self._anahtar = anahtar
        self.zaman_asimi_s = zaman_asimi_s
        # Bazı servis/modeller JSON şemasını desteklemez; ilk reddedişte "json_object"e geçilir.
        self._sema_destekli = True

    @classmethod
    def ortamdan(cls) -> tuple["BulutIstemcisi", str]:
        """Ortam değişkenlerinden istemci ve model adı üretir."""
        servis = ayar_oku("IHA_BULUT_SERVIS").lower()
        adres = ayar_oku("IHA_BULUT_ADRES") or SERVIS_ADRESLERI.get(servis, "")
        model = ayar_oku("IHA_BULUT_MODEL")
        anahtar = ayar_oku("IHA_BULUT_ANAHTARI")
        eksik = [ad for ad, deger in (("IHA_BULUT_SERVIS ya da IHA_BULUT_ADRES", adres),
                                      ("IHA_BULUT_MODEL", model),
                                      ("IHA_BULUT_ANAHTARI", anahtar)) if not deger]
        if eksik:
            raise BulutAyarHatasi("Eksik ayar: " + ", ".join(eksik))
        return cls(adres, anahtar), model

    def _govde(self, model: str, mesajlar: list[dict[str, str]], bicim: dict[str, Any],
               secenekler: dict[str, Any]) -> dict[str, Any]:
        govde: dict[str, Any] = {
            "model": model,
            "messages": mesajlar,
            "temperature": secenekler.get("temperature", 0),
        }
        if "seed" in secenekler:
            govde["seed"] = secenekler["seed"]
        if self._sema_destekli:
            govde["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "komut", "schema": bicim, "strict": False},
            }
        else:
            govde["response_format"] = {"type": "json_object"}
        return govde

    def _gonder(self, govde: dict[str, Any]) -> dict[str, Any]:
        istek = urllib.request.Request(
            f"{self.adres}/chat/completions",
            data=json.dumps(govde).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self._anahtar}",
                "User-Agent": PROGRAM_KIMLIGI,
            },
            method="POST",
        )
        with urllib.request.urlopen(istek, timeout=self.zaman_asimi_s) as yanit:
            return json.loads(yanit.read().decode("utf-8"))

    def sohbet(self, model: str, mesajlar: list[dict[str, str]], bicim: dict[str, Any],
               secenekler: dict[str, Any]) -> str:
        try:
            try:
                veri = self._gonder(self._govde(model, mesajlar, bicim, secenekler))
            except urllib.error.HTTPError as hata:
                if hata.code != 400 or not self._sema_destekli:
                    raise
                self._sema_destekli = False  # şema desteklenmiyor: JSON nesnesi moduyla tekrar dene
                veri = self._gonder(self._govde(model, mesajlar, bicim, secenekler))
        except urllib.error.HTTPError as hata:
            ayrinti = _hata_ayrintisi(hata)
            if hata.code == 401:
                raise DilModeliHatasi(f"İnternet modeli API anahtarını kabul etmedi.{ayrinti}") from hata
            if hata.code == 403:
                raise DilModeliHatasi(f"İnternet modeli isteği engelledi (HTTP 403).{ayrinti}") from hata
            if hata.code == 429:
                raise DilModeliHatasi(f"İnternet modelinin kullanım sınırı doldu.{ayrinti}") from hata
            if hata.code == 404:
                raise DilModeliHatasi(f"Model bulunamadı; model adını kontrol edin.{ayrinti}") from hata
            raise DilModeliHatasi(f"İnternet modeli hata döndü (HTTP {hata.code}).{ayrinti}") from hata
        except (urllib.error.URLError, TimeoutError, OSError) as hata:
            raise DilModeliHatasi("İnternet modeline ulaşılamadı.") from hata
        except json.JSONDecodeError as hata:
            raise DilModeliHatasi("İnternet modelinin yanıtı okunamadı.") from hata
        try:
            return veri["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as hata:
            raise DilModeliHatasi("İnternet modelinin yanıtında mesaj yok.") from hata


def _hata_ayrintisi(hata: urllib.error.HTTPError) -> str:
    """Servisin hata açıklamasından kısa bir parça (anahtar içermez; tanı için)."""
    try:
        govde = hata.read().decode("utf-8", errors="replace")
    except Exception:
        return ""
    try:
        veri = json.loads(govde)
        mesaj = veri.get("error", {}).get("message") if isinstance(veri.get("error"), dict) else veri.get("error")
    except (json.JSONDecodeError, AttributeError):
        mesaj = govde
    mesaj = " ".join(str(mesaj or "").split())
    # Servis hesap kimliğini ("organization `org_...`") de yazıyor: pilot ekranında ve kayıtta görünmesin.
    mesaj = re.sub(r"\s*in organization\s+`?[^`\s]+`?", "", mesaj)
    mesaj = re.sub(r"\borg_[A-Za-z0-9]+", "(hesap)", mesaj)
    mesaj = mesaj[:160]
    return f" ({mesaj})" if mesaj else ""
