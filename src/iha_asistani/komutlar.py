"""Komut şeması (TASARIM.md Bölüm 5).

Dil modeli her cümleden TEK bir komut çıkarır ve bu kalıplardan birini doldurur.
Model uçuşu doğrudan yönetmez.

Burada yalnızca BİÇİM denetlenir (alan var mı, türü doğru mu, fazladan alan var mı).
Değerin mantıklı olup olmadığı (ör. negatif irtifa, 120 m sınırı) güvenlik
katmanının işidir (G1, G10 — A2 aşaması).
"""

from __future__ import annotations

from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator


class _TemelKomut(BaseModel):
    """Bütün komutların ortak ayarı: bilinmeyen alan kabul edilmez."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class Nokta(BaseModel):
    """Ev noktasına göre konum, metre cinsinden. x: doğu (+), y: kuzey (+)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    x: float
    y: float


class Kalk(_TemelKomut):
    """"40 metreye kalk" """

    eylem: Literal["kalk"] = "kalk"
    irtifa_m: float


class _IrtifaDegisimi(_TemelKomut):
    """Yükselme / alçalma: ya 'miktar_m' ya 'hedef_irtifa_m' verilir, ikisi birden değil."""

    miktar_m: float | None = None
    hedef_irtifa_m: float | None = None

    @model_validator(mode="after")
    def _tam_bir_tane(self) -> "_IrtifaDegisimi":
        if (self.miktar_m is None) == (self.hedef_irtifa_m is None):
            raise ValueError("miktar_m veya hedef_irtifa_m alanlarından tam olarak biri verilmeli")
        return self


class Yuksel(_IrtifaDegisimi):
    """"biraz yüksel", "60 metreye yüksel" """

    eylem: Literal["yuksel"] = "yuksel"


class Alcal(_IrtifaDegisimi):
    """"20 metre alçal" """

    eylem: Literal["alcal"] = "alcal"


class Git(_TemelKomut):
    """"200 metre kuzeye git" veya "kuleye git".

    Hedef ya 'hedef' (x, y) ya da 'nokta_adi' (haritadaki adlı nokta) ile verilir.
    """

    eylem: Literal["git"] = "git"
    hedef: Nokta | None = None
    nokta_adi: str | None = None
    irtifa_m: float | None = None

    @model_validator(mode="after")
    def _tam_bir_hedef(self) -> "Git":
        if (self.hedef is None) == (self.nokta_adi is None):
            raise ValueError("hedef veya nokta_adi alanlarından tam olarak biri verilmeli")
        return self


class Dur(_TemelKomut):
    """"dur", "bekle" """

    eylem: Literal["dur"] = "dur"


class Devam(_TemelKomut):
    """"devam et" """

    eylem: Literal["devam"] = "devam"


class Iptal(_TemelKomut):
    """"vazgeç" """

    eylem: Literal["iptal"] = "iptal"


class EveDon(_TemelKomut):
    """"eve dön" """

    eylem: Literal["eve_don"] = "eve_don"


class In(_TemelKomut):
    """"olduğun yere in" """

    eylem: Literal["in"] = "in"


class Hiz(_TemelKomut):
    """"hızını 8 m/s yap", "saniyede 3 metreyle git": seyir hızı (m/s). Görev değildir; yürüyen görev
    yeni hızla sürer. Sınırı güvenlik katmanı denetler (G10, G11)."""

    eylem: Literal["hiz"] = "hiz"
    hiz_m_s: float


class Durum(_TemelKomut):
    """"pil ne kadar?" """

    eylem: Literal["durum"] = "durum"


# Bilgi konuları (12 Aralık, C yolu): model yalnız sorunun / isteğin TÜRÜNÜ seçer; cevabı, içindeki
# sayıları ve "uygun mu" kararını uçuş yöneticisi gerçek verilerden kurar. Model hava verisini görmez;
# cevabı ona bırakınca "rüzgârı ölçemiyorum" gibi yanlış şeyler söyledi (Gemini elle denemesi).
BILGI_KONULARI: tuple[str, ...] = (
    "hava",          # rüzgâr / görüş / yağış nasıl, uçuşa uygun mu
    "hiz",           # sayısız hız isteği ("hızlan", "yavaşla") ya da hız sorusu: şu anki hız ve sınırlar
    "goreli_yon",    # öne, sağa, ileri: araca göre yön yok
    "engel",         # bina, ağaç, elektrik hattı: verisi yok
    "kalabalik",     # kalabalıktan / yasak bölgeden uzak dur: zaten yapılıyor (G3, G4)
    "hava_kosulu",   # hava bozulursa dön, görüş yetersizse kalkma: zaten yapılıyor (G6, G7, S3)
    "inis_noktasi",  # güvenli / alternatif iniş yeri: öneri, "evet" ile gidilir
)


class Bilgi(_TemelKomut):
    """Pilotun sorusu ya da sistemin yapamadığı / zaten yaptığı bir istek. Araç hareket etmez."""

    eylem: Literal["bilgi"] = "bilgi"
    konu: Literal["hava", "hiz", "goreli_yon", "engel", "kalabalik", "hava_kosulu", "inis_noktasi"]


class Netlestir(_TemelKomut):
    """Cümle belirsizse modelin pilota sorduğu soru."""

    eylem: Literal["netlestir"] = "netlestir"
    soru: Annotated[str, Field(min_length=1)]


class Reddet(_TemelKomut):
    """Modelin kendisinin güvensiz bulduğu istek."""

    eylem: Literal["reddet"] = "reddet"
    gerekce: Annotated[str, Field(min_length=1)]


Komut = Annotated[
    Union[Kalk, Yuksel, Alcal, Git, Dur, Devam, Iptal, EveDon, In, Hiz, Durum, Bilgi, Netlestir, Reddet],
    Field(discriminator="eylem"),
]
"""Herhangi bir komut. 'eylem' alanına bakılarak doğru kalıp seçilir."""

EYLEMLER: tuple[str, ...] = (
    "kalk", "yuksel", "alcal", "git", "dur", "devam",
    "iptal", "eve_don", "in", "hiz", "durum", "bilgi", "netlestir", "reddet",
)

_komut_cozucu: TypeAdapter[Komut] = TypeAdapter(Komut)


def komutu_coz(veri: dict[str, Any] | str) -> Komut:
    """Sözlükten ya da JSON metninden komut nesnesi üretir.

    Biçim yanlışsa pydantic.ValidationError fırlatır.
    """
    if isinstance(veri, str):
        return _komut_cozucu.validate_json(veri)
    return _komut_cozucu.validate_python(veri)


def komut_json_semasi() -> dict[str, Any]:
    """Komutun JSON şeması (A3'te dil modeline verilecek)."""
    return _komut_cozucu.json_schema()
