"""D1 ölçümü: test setini iki modelle, "yalnız model" ve "sistem" olarak ölçer, tabloyu yazar.

Kullanım (proje klasöründe, önce araclar\\d1_hazirla.py çalıştırılıp etiketler onaylanmış olmalı):
    .venv\\Scripts\\python araclar\\d1_olc.py              # dört ölçümün hepsi
    .venv\\Scripts\\python araclar\\d1_olc.py qwen         # yalnız yerel model (internet gerekmez)
    .venv\\Scripts\\python araclar\\d1_olc.py bulut        # yalnız internet modeli

  yalnız model : kural yolları (hızlı yol) KAPALI; modelin kendi başarısı (--hizli-yolsuz)
  sistem       : kural yolları AÇIK; pilotun gördüğü başarı

İnternet modelinin ücretsiz günlük sınırı ~75 cümlelik setin iki ölçümüne yetmeyebilir. Sınır dolarsa
o satırlar "anlaşılamadı" olur ve tabloya "sınır" diye ayrıca yazılır; ertesi gün yalnız bulut
ölçümü tekrarlanabilir. Sonuç: deneyler/d1_sonuclar.md (ham kayıtlar kayitlar/olcum_d1_test_seti_*.json).
"""

from __future__ import annotations

import json
import os
import re
import statistics
import subprocess
import sys
from datetime import datetime
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
SET = KOK / "deneyler" / "d1_test_seti.json"
SONUC = KOK / "deneyler" / "d1_sonuclar.md"
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def olc(model: str, hizli_yolsuz: bool) -> dict:
    argv = [sys.executable, str(KOK / "araclar" / "anlama_olc.py"), model, "--set", str(SET)]
    if hizli_yolsuz:
        argv.append("--hizli-yolsuz")
    cikti = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    print(cikti.stdout[-1500:])
    if cikti.returncode != 0:
        raise SystemExit(cikti.stderr or cikti.stdout)
    m = re.search(r"Kayıt: (.+\.json)", cikti.stdout)
    return json.loads(Path(m.group(1).strip()).read_text(encoding="utf-8"))


def ozet(kayit: dict) -> dict:
    s = kayit["sonuclar"]
    if "cevapsiz" in kayit["sayac"]:
        # Yeni kayıt: modele ulaşılamayan cümleler (sınır, yoğunluk) doğru/yanlış sayılmaz, ölçüme katılmaz.
        sinir = kayit["sayac"]["cevapsiz"]
        n = len(s) - sinir
    else:
        # Eski kayıt (11 Aralık öncesi): bu cümleler yanlış ya da doğru sayılmıştı; toplamda kalır.
        sinir = sum(1 for r in s if isinstance(r["komut"], str) and "sınır" in r["komut"])
        n = len(s)
    modelli = [r["sure_s"] for r in s if not r.get("hizli_yol")]
    return {"n": n, "dogru": kayit["sayac"]["dogru"], "uydurma": kayit["sayac"]["uydurma"],
            "yanlis": kayit["sayac"]["yanlis"], "sinir": sinir,
            "kural": sum(1 for r in s if r.get("hizli_yol")),
            "ortanca": statistics.median(modelli) if modelli else 0.0}


def main() -> None:
    if not SET.exists():
        raise SystemExit("Önce: .venv\\Scripts\\python araclar\\d1_hazirla.py")
    secim = sys.argv[1] if len(sys.argv) > 1 else "hepsi"
    modeller = ["qwen", "bulut"] if secim == "hepsi" else [secim]
    satirlar = []
    for model in modeller:
        for hizlisiz in (True, False):
            k = ozet(olc(model, hizlisiz))
            ad = "gpt-oss-120b (Groq)" if model == "bulut" else "Qwen 2.5 7B (yerel)"
            bicim = "yalnız model" if hizlisiz else "sistem (kural yolu açık)"
            satirlar.append(
                f"| {ad} | {bicim} | {k['dogru']}/{k['n']} (%{100 * k['dogru'] / k['n']:.0f}) | {k['uydurma']} | "
                f"{k['yanlis']} | {k['kural']} | {k['ortanca']:.1f} sn | {k['sinir'] or '–'} |")
    tablo = ("| Model | Biçim | Doğru | Uydurma | Yanlış | Kural yolu | Ortanca model süresi | Sınır (ölçülemedi) |\n"
             "|---|---|---|---|---|---|---|---|\n" + "\n".join(satirlar))
    eski = SONUC.read_text(encoding="utf-8") if SONUC.exists() else "# D1 sonuçları\n"
    SONUC.write_text(eski.rstrip() + f"\n\n## Ölçüm {datetime.now():%d.%m.%Y %H:%M}\n\n{tablo}\n", encoding="utf-8")
    print(tablo)
    print(f"\nYazıldı: {SONUC}")


if __name__ == "__main__":
    main()
