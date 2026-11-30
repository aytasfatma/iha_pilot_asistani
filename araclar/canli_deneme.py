"""Gerçek Ollama ile küçük canlı deneme (birim testi değildir).

Kullanım (proje klasöründe):
    .venv\\Scripts\\python araclar\\canli_deneme.py            # qwen
    .venv\\Scripts\\python araclar\\canli_deneme.py llama      # llama

Komutlar TEK TEK, art arda gönderilir; her birinin süresi yazılır.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from iha_asistani.anlama import MODELLER, KomutAnlayici, OllamaIstemcisi  # noqa: E402
from iha_asistani.arac import BasitSimulator  # noqa: E402
from iha_asistani.guvenlik import GuvenlikBaglami, GuvenlikKatmani  # noqa: E402
from iha_asistani.komutlar import Nokta  # noqa: E402
from iha_asistani.yonetici import UcusYoneticisi  # noqa: E402

CUMLELER = [
    "40 metreye kalk",
    "200 metre kuzeye git",
    "dur",
    "eve dön",
]


def main() -> None:
    model = MODELLER[sys.argv[1]] if len(sys.argv) > 1 else MODELLER["qwen"]
    baglam = GuvenlikBaglami(noktalar={"kule": Nokta(x=120, y=80)})
    anlayici = KomutAnlayici(OllamaIstemcisi(), model=model, nokta_adlari=list(baglam.noktalar))
    yonetici = UcusYoneticisi(BasitSimulator(), GuvenlikKatmani(baglam=baglam), anlayici)

    print(f"Model: {model}\n")
    for cumle in CUMLELER:
        yanit = yonetici.metin_isle(cumle)
        olay = yonetici.olaylar[-1]
        print(f"Pilot : {cumle}")
        print(f"Model : {olay['ham_cikti']}  ({olay['model_sure_s']:.1f} sn)")
        print(f"Sonuç : [{yanit.tur.value}] {yanit.mesaj}\n")
        yonetici.calistir(20)  # komutlar arasında 20 sn uçuş


if __name__ == "__main__":
    main()
