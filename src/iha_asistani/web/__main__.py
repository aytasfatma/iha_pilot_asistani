"""Pilot ekranını başlatır.

    .venv\\Scripts\\python -m iha_asistani.web             # Qwen ile
    .venv\\Scripts\\python -m iha_asistani.web --model llama

Sonra tarayıcıda: http://127.0.0.1:8000
"""

import argparse
import sys

import uvicorn

from iha_asistani.anlama import MODELLER
from iha_asistani.anlama.bulut_istemcisi import BulutAyarHatasi
from iha_asistani.web.sunucu import uygulama_olustur, varsayilan_sunucu


def main() -> None:
    # Windows konsolu Türkçe harflerde çökmesin.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ayristirici = argparse.ArgumentParser(description="İHA Pilot Asistanı web arayüzü")
    ayristirici.add_argument(
        "--model", choices=[*sorted(MODELLER), "bulut", "gemini"], default="qwen",
        help="qwen / llama: bilgisayardaki model; bulut: internetteki büyük model "
             "(IHA_BULUT_SERVIS, IHA_BULUT_MODEL, IHA_BULUT_ANAHTARI gerekir; ulaşılamazsa qwen'e geçer); "
             "gemini: Google Gemini (IHA_GEMINI_ANAHTARI gerekir, IHA_GEMINI_MODEL isteğe bağlı)",
    )
    ayristirici.add_argument("--arac", choices=["basit", "sitl"], default="basit",
                             help="basit: kendi simülatörümüz, sitl: ArduPilot SITL")
    ayristirici.add_argument("--sitl-adresi", default="tcp:127.0.0.1:5760")
    ayristirici.add_argument("--port", type=int, default=8000)
    ayristirici.add_argument("--kayit-yok", action="store_true",
                             help="uçuş kaydını dosyaya yazma (varsayılan: kayitlar/ucuslar/ altına yazar)")
    ayristirici.add_argument("--canli-hava-yok", action="store_true",
                             help="Open-Meteo'dan canlı hava çekme; hava yalnız deney panelinden girilir")
    secim = ayristirici.parse_args()

    model = secim.model if secim.model in ("bulut", "gemini") else MODELLER[secim.model]
    try:
        sunucu = varsayilan_sunucu(model, secim.arac, secim.sitl_adresi, kayit=not secim.kayit_yok,
                                   canli_hava=not secim.canli_hava_yok)
    except BulutAyarHatasi as hata:
        print(f"İnternet modeli ayarlanmamış: {hata}. Bkz. README, 'İnternetteki büyük model'.")
        sys.exit(1)
    app = uygulama_olustur(sunucu)
    gercek_model = sunucu.yonetici.anlayici.model if sunucu.yonetici.anlayici else "-"
    print(f"Pilot ekranı: http://127.0.0.1:{secim.port}  (model: {gercek_model}, araç: {secim.arac})")
    if sunucu.kaydedici is not None:
        print(f"Uçuş kaydı: {sunucu.kaydedici.dosya}")
    # Yalnızca bu bilgisayardan erişilir (127.0.0.1).
    uvicorn.run(app, host="127.0.0.1", port=secim.port, log_level="warning")


if __name__ == "__main__":
    main()
