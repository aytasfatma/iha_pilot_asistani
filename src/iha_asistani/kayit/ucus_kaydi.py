"""Uçuş kaydı (TASARIM.md parça [9]): her olay bir satır JSON olarak dosyaya yazılır (JSONL).

Deneyler (D1–D4) bu dosyalardan ölçülür. Bir dosya = pilot ekranının bir açılışı (oturum).

Satır türleri ("tur" alanı):
    oturum     : başlangıç bilgisi (model, servis, talimat sürümü, ayarlar, kodun git sürümü)
    komut      : pilot ya da izleyici komutu ve sonucu (uçuş yöneticisinin olay kaydı)
    uyari      : sürekli izleyicinin uyarısı (S1–S5)
    senaryo    : deney panelinden yapılan değişiklik (hava, NOTAM, bağlantı, pil)
    telemetri  : araç havadayken saniyede bir konum, irtifa, pil, mod
    oturum_sonu: program kapanırken

Her satır yazıldığı anda diske aktarılır; program çökse bile o ana kadarki kayıt kalır.
"""

from __future__ import annotations

import json
import subprocess
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

VARSAYILAN_KLASOR = Path(__file__).resolve().parents[3] / "kayitlar" / "ucuslar"


def git_surumu(klasor: Path | None = None) -> str | None:
    """Kodun hangi git kaydıyla çalıştığı (tekrarlanabilirlik için); bulunamazsa None."""
    try:
        sonuc = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=klasor or VARSAYILAN_KLASOR.parents[1],
            capture_output=True, text=True, timeout=5,
        )
        degisik = subprocess.run(
            ["git", "status", "--porcelain", "--untracked-files=no"], cwd=klasor or VARSAYILAN_KLASOR.parents[1],
            capture_output=True, text=True, timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if sonuc.returncode != 0:
        return None
    return sonuc.stdout.strip() + ("+degisiklik" if degisik.stdout.strip() else "")


class UcusKaydi:
    def __init__(self, klasor: Path | str = VARSAYILAN_KLASOR, ad: str | None = None) -> None:
        self.klasor = Path(klasor)
        self.klasor.mkdir(parents=True, exist_ok=True)
        ad = ad or datetime.now().strftime("%Y%m%d_%H%M%S")
        self.dosya = self.klasor / f"{ad}.jsonl"
        sira = 1
        while self.dosya.exists():  # aynı saniyede iki oturum açılırsa üstüne yazma
            sira += 1
            self.dosya = self.klasor / f"{ad}_{sira}.jsonl"
        self._kilit = threading.Lock()
        self._akis = self.dosya.open("a", encoding="utf-8")
        self.satir_sayisi = 0

    def yaz(self, tur: str, **alanlar: Any) -> None:
        satir = {"tur": tur, "saat": datetime.now().isoformat(timespec="milliseconds"), **alanlar}
        metin = json.dumps(satir, ensure_ascii=False, default=str)
        with self._kilit:
            if self._akis.closed:
                return
            self._akis.write(metin + "\n")
            self._akis.flush()
            self.satir_sayisi += 1

    def kapat(self) -> None:
        with self._kilit:
            if not self._akis.closed:
                self._akis.close()


def kayit_oku(dosya: Path | str) -> Iterator[dict[str, Any]]:
    """Kayıt dosyasını satır satır okur (bozuk satırlar atlanır: ör. elektrik kesintisinde yarım kalan)."""
    with Path(dosya).open(encoding="utf-8") as akis:
        for satir in akis:
            satir = satir.strip()
            if not satir:
                continue
            try:
                yield json.loads(satir)
            except json.JSONDecodeError:
                continue
