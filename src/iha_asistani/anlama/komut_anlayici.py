"""Komut anlama: pilotun Türkçe cümlesini tek bir `Komut` nesnesine çevirir.

Yerel dil modeli (Ollama) yalnızca bir KALIP doldurur; uçuşla ilgili hiçbir karar
vermez. Karar güvenlik katmanındadır.

İki adım var:
1. Model, düz (iç içe olmayan) bir JSON kalıbını doldurur. Düz kalıp küçük modeller
   için daha kolaydır. Model hesap da yapmaz: "200 metre kuzeye" için yalnızca
   yon="kuzey", mesafe_m=200 yazar; hedef koordinatını bu kod hesaplar.
2. Bu kod, düz çıktıyı asıl komut şemasına (`komutlar.py`) çevirir ve doğrular.

Herhangi bir sorun olursa (Ollama kapalı, bozuk JSON, şemaya uymayan çıktı)
güvenli taraf seçilir: komut yok, "anlaşılamadı" mesajı döner.
"""

from __future__ import annotations

import json
import math
import time
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from iha_asistani.anlama.ollama_istemcisi import DilModeliHatasi, DilModeliIstemcisi
from iha_asistani.arac.basit_simulator import AracDurumu
from iha_asistani.komutlar import EYLEMLER, Komut, komutu_coz

MODELLER: dict[str, str] = {
    "qwen": "qwen2.5:7b",   # varsayılan
    "llama": "llama3.1:8b",
}
VARSAYILAN_MODEL = MODELLER["qwen"]

# Tekrarlanabilirlik (TASARIM.md Bölüm 8): sıcaklık 0, sabit tohum.
MODEL_SECENEKLERI: dict[str, Any] = {"temperature": 0, "seed": 42}

# "biraz yüksel" gibi miktarsız isteklerde kullanılan miktar (metre).
BIRAZ_M = 5.0

# Yön adı -> (doğu, kuzey) birim vektörü.
_K = math.sqrt(0.5)
YONLER: dict[str, tuple[float, float]] = {
    "kuzey": (0.0, 1.0),
    "guney": (0.0, -1.0),
    "dogu": (1.0, 0.0),
    "bati": (-1.0, 0.0),
    "kuzeydogu": (_K, _K),
    "kuzeybati": (-_K, _K),
    "guneydogu": (_K, -_K),
    "guneybati": (-_K, -_K),
}

# Modelin dolduracağı düz kalıp (Ollama "format" alanına verilir).
# Alan sırası önemlidir: model alanları bu sırayla yazar. nokta_adi öne alındı ki
# bilinen bir yer söylendiğinde model yön/mesafe uydurmadan önce onu düşünsün.
DUZ_KALIP: dict[str, Any] = {
    "type": "object",
    "properties": {
        "eylem": {"type": "string", "enum": list(EYLEMLER)},
        "nokta_adi": {"type": "string"},
        "irtifa_m": {"type": "number"},
        "miktar_m": {"type": "number"},
        "hedef_irtifa_m": {"type": "number"},
        "yon": {"type": "string", "enum": list(YONLER)},
        "mesafe_m": {"type": "number"},
        "hedef_x": {"type": "number"},
        "hedef_y": {"type": "number"},
        "soru": {"type": "string"},
        "gerekce": {"type": "string"},
    },
    "required": ["eylem"],
}

# Her eylem için düz kalıptan alınacak alanlar (gerisi yok sayılır).
_ALANLAR: dict[str, tuple[str, ...]] = {
    "kalk": ("irtifa_m",),
    "yuksel": ("miktar_m", "hedef_irtifa_m"),
    "alcal": ("miktar_m", "hedef_irtifa_m"),
    "git": ("nokta_adi", "irtifa_m"),
    "netlestir": ("soru",),
    "reddet": ("gerekce",),
}

ANLASILAMADI = "Komut anlaşılamadı, lütfen tekrar söyleyin."

SISTEM_ISTEMI = """\
Sen bir İHA (drone) yardımcı pilotusun. Görevin: pilotun Türkçe cümlesini TEK bir komuta çevirmek.
Uçuşa sen karar vermezsin; yalnızca JSON kalıbını doldurursun. Hesap yapma.

Eylemler ve alanları:
- kalk: irtifa_m. ("40 metreye kalk")
- yuksel / alcal: ya miktar_m (kaç metre) ya hedef_irtifa_m (hangi irtifaya). "biraz" = {biraz} metre.
- git: Bilinen yerlerden biri söylendiyse ("kuleye git") YALNIZCA nokta_adi yaz; yön ve mesafe yazma.
  Yön ve mesafe verildiyse yon + mesafe_m ("200 metre kuzeye git" -> yon="kuzey", mesafe_m=200).
  Koordinat verildiyse hedef_x (doğu, metre) ve hedef_y (kuzey, metre).
  İrtifa da söylendiyse irtifa_m. Yönler: kuzey, guney, dogu, bati, kuzeydogu, kuzeybati, guneydogu, guneybati.
- dur: "dur", "bekle". devam: "devam et". iptal: "vazgeç", "iptal".
- eve_don: "eve dön". in: "olduğun yere in". durum: pil, irtifa, konum soruları.
- netlestir: cümle belirsizse veya eksikse pilota kısa bir Türkçe soru (soru alanı).
- reddet: istek açıkça tehlikeliyse kısa Türkçe gerekçe (gerekce alanı).

Bilinen yerler: {noktalar}
Aracın durumu: {durum}

Sadece kalıba uyan JSON yaz."""


@dataclass(frozen=True)
class AnlamaSonucu:
    komut: Komut | None
    mesaj: str            # pilota gösterilecek kısa açıklama
    model: str
    sure_s: float         # modelin yanıt süresi
    ham_cikti: str | None  # deneyler için modelin ham yanıtı

    @property
    def basarili(self) -> bool:
        return self.komut is not None


class CeviriHatasi(ValueError):
    """Modelin düz çıktısı komuta çevrilemedi."""


def duz_ciktiyi_komuta_cevir(veri: dict[str, Any], arac: AracDurumu) -> Komut:
    """Modelin düz çıktısını asıl komut şemasına çevirir. Olmazsa CeviriHatasi."""
    if not isinstance(veri, dict):
        raise CeviriHatasi("Çıktı bir JSON nesnesi değil.")
    eylem = veri.get("eylem")
    if eylem not in EYLEMLER:
        raise CeviriHatasi(f"Bilinmeyen eylem: {eylem!r}")

    komut_verisi: dict[str, Any] = {"eylem": eylem}
    for alan in _ALANLAR.get(eylem, ()):
        if veri.get(alan) is not None:
            komut_verisi[alan] = veri[alan]

    if eylem in ("yuksel", "alcal") and len(komut_verisi) == 1:
        # Model "60 metreye yüksel" için irtifa_m yazmış olabilir.
        if veri.get("irtifa_m") is not None:
            komut_verisi["hedef_irtifa_m"] = veri["irtifa_m"]

    if eylem == "git" and "nokta_adi" not in komut_verisi:
        yon, mesafe = veri.get("yon"), veri.get("mesafe_m")
        if yon is not None and mesafe is not None:
            if yon not in YONLER:
                raise CeviriHatasi(f"Bilinmeyen yön: {yon!r}")
            dx, dy = YONLER[yon]
            komut_verisi["hedef"] = {"x": arac.x_m + dx * mesafe, "y": arac.y_m + dy * mesafe}
        elif veri.get("hedef_x") is not None and veri.get("hedef_y") is not None:
            komut_verisi["hedef"] = {"x": veri["hedef_x"], "y": veri["hedef_y"]}

    try:
        return komutu_coz(komut_verisi)
    except (ValidationError, TypeError) as hata:
        raise CeviriHatasi(str(hata)) from hata


def _durum_ozeti(arac: AracDurumu) -> str:
    yer = "havada" if arac.havada else "yerde"
    return (
        f"{yer}, irtifa {arac.irtifa_m:.0f} m, konum doğu {arac.x_m:.0f} m / kuzey {arac.y_m:.0f} m, "
        f"pil %{arac.pil_yuzde:.0f}"
    )


class KomutAnlayici:
    def __init__(
        self,
        istemci: DilModeliIstemcisi,
        model: str = VARSAYILAN_MODEL,
        nokta_adlari: list[str] | None = None,
    ) -> None:
        self.istemci = istemci
        self.model = model
        self.nokta_adlari = list(nokta_adlari or [])

    def kalip(self) -> dict[str, Any]:
        """Düz kalıp; bilinen yer varsa nokta_adi yalnızca bu adlardan biri olabilir."""
        if not self.nokta_adlari:
            return DUZ_KALIP
        kalip = {**DUZ_KALIP, "properties": dict(DUZ_KALIP["properties"])}
        kalip["properties"]["nokta_adi"] = {"type": "string", "enum": list(self.nokta_adlari)}
        return kalip

    def istem_olustur(self, metin: str, arac: AracDurumu) -> list[dict[str, str]]:
        sistem = SISTEM_ISTEMI.format(
            biraz=f"{BIRAZ_M:.0f}",
            noktalar=", ".join(self.nokta_adlari) if self.nokta_adlari else "(yok)",
            durum=_durum_ozeti(arac),
        )
        return [{"role": "system", "content": sistem}, {"role": "user", "content": metin}]

    def anla(self, metin: str, arac: AracDurumu) -> AnlamaSonucu:
        if not metin or not metin.strip():
            return AnlamaSonucu(None, ANLASILAMADI, self.model, 0.0, None)

        baslangic = time.perf_counter()
        try:
            ham = self.istemci.sohbet(
                self.model, self.istem_olustur(metin.strip(), arac), self.kalip(), dict(MODEL_SECENEKLERI)
            )
        except DilModeliHatasi as hata:
            sure = time.perf_counter() - baslangic
            return AnlamaSonucu(None, f"{ANLASILAMADI} ({hata})", self.model, sure, None)
        sure = time.perf_counter() - baslangic

        try:
            komut = duz_ciktiyi_komuta_cevir(json.loads(ham), arac)
        except (json.JSONDecodeError, TypeError, CeviriHatasi):
            return AnlamaSonucu(None, ANLASILAMADI, self.model, sure, ham)
        return AnlamaSonucu(komut, "Anlaşıldı.", self.model, sure, ham)
