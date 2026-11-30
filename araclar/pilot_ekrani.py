"""Pilot ekranını başlatır (proje klasöründe çalıştırın).

    .venv\\Scripts\\python araclar\\pilot_ekrani.py
    .venv\\Scripts\\python araclar\\pilot_ekrani.py --model llama

Sonra tarayıcıda: http://127.0.0.1:8000
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from iha_asistani.web.__main__ import main  # noqa: E402

if __name__ == "__main__":
    main()
