"""Pilot ekranını başlatır.

    .venv\\Scripts\\python -m iha_asistani.web             # Qwen ile
    .venv\\Scripts\\python -m iha_asistani.web --model llama

Sonra tarayıcıda: http://127.0.0.1:8000
"""

import argparse
import sys

import uvicorn

from iha_asistani.anlama import MODELLER
from iha_asistani.web.sunucu import uygulama_olustur, varsayilan_sunucu


def main() -> None:
    # Windows konsolu Türkçe harflerde çökmesin.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ayristirici = argparse.ArgumentParser(description="İHA Pilot Asistanı web arayüzü")
    ayristirici.add_argument("--model", choices=sorted(MODELLER), default="qwen")
    ayristirici.add_argument("--arac", choices=["basit", "sitl"], default="basit",
                             help="basit: kendi simülatörümüz, sitl: ArduPilot SITL")
    ayristirici.add_argument("--sitl-adresi", default="tcp:127.0.0.1:5760")
    ayristirici.add_argument("--port", type=int, default=8000)
    secim = ayristirici.parse_args()

    app = uygulama_olustur(varsayilan_sunucu(MODELLER[secim.model], secim.arac, secim.sitl_adresi))
    print(f"Pilot ekranı: http://127.0.0.1:{secim.port}  (model: {MODELLER[secim.model]}, araç: {secim.arac})")
    # Yalnızca bu bilgisayardan erişilir (127.0.0.1).
    uvicorn.run(app, host="127.0.0.1", port=secim.port, log_level="warning")


if __name__ == "__main__":
    main()
