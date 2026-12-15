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
import re
import time
from dataclasses import dataclass, replace
from typing import Any

from pydantic import ValidationError

from iha_asistani.anlama.hizli_yol import hizli_komut
from iha_asistani.anlama.ollama_istemcisi import DilModeliHatasi, DilModeliIstemcisi
from iha_asistani.arac.basit_simulator import AracDurumu
from iha_asistani.komutlar import (
    BILGI_KONULARI, EYLEMLER, Alcal, Bilgi, Dur, EveDon, Git, In, Iptal, Kalk, Komut, Netlestir, Nokta, Reddet, Yuksel, komutu_coz,
)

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

# Yön adı -> yönelme hâli (pilota soru sorarken).
_YON_YONELME = {"kuzey": "kuzeye", "guney": "güneye", "dogu": "doğuya", "bati": "batıya",
                "kuzeydogu": "kuzeydoğuya", "kuzeybati": "kuzeybatıya",
                "guneydogu": "güneydoğuya", "guneybati": "güneybatıya"}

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
        "hiz_m_s": {"type": "number"},
        "konu": {"type": "string", "enum": list(BILGI_KONULARI)},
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
    "hiz": ("hiz_m_s",),
    "bilgi": ("konu",),
    "netlestir": ("soru",),
    "reddet": ("gerekce",),
}

ANLASILAMADI = "Komut anlaşılamadı, lütfen tekrar söyleyin."

# Talimat (istem), sürüm 3. Geliştirme setiyle ölçülerek yazıldı (araclar/anlama_olc.py).
# Sürüm 3 (9 Aralık 2026): gerçek kullanım setindeki (deneyler/kullanim_seti.json) hatalara göre
# eksi koordinat, "inmeden eve git", yarım cümlede soru ve "kaldır / uçur" kuralları eklendi.
# Şarj isteği modele bırakılmaz (talimata "olmayan işi reddet" yazınca modeller anlaşılmayan cümleleri
# de reddetmeye başladı): sarj_istegi() kuralla cevaplar.
# Örnekler bilerek geliştirme setindeki cümlelerden FARKLI seçildi; aksi hâlde ölçüm
# kendini kandırır. D1 test cümleleri talimat ayarlanırken kullanılmaz (TASARIM.md Bölüm 8).
# Sürüm 4 (12 Aralık 2026): "bilgi" eylemi (C yolu). Model sorunun türünü seçer, cevabı kod kurar.
# Sürüm 5 (15 Aralık 2026): "hiz" eylemi (seyir hızı, m/s; sınırı G11 denetler). Sayısız hız isteği
# eskisi gibi bilgi/hiz: kod şu anki hızı ve sınırları söyler, sayı sorar. Örnek cümle yeni yazıldı;
# geliştirme ve kullanım setlerinde hız cümlesi yok, D1 cümlelerine bakılmadı.
TALIMAT_SURUMU = 5
SISTEM_ISTEMI = """\
İHA yardımcı pilotusun. Pilotun Türkçe cümlesini TEK komuta çevir, yalnız JSON yaz.
Uçuşa karar vermezsin, hesap yapmazsın. Söylenmeyen sayı, yer ya da yön UYDURMA;
eksik ya da belirsizse netlestir ile kısa soru sor.

Eylemler:
{kalk_satiri}
- yuksel / alcal (havadayken): miktar_m = kaç metre, hedef_irtifa_m = hangi irtifaya. "biraz" = {biraz} m.
- git: bilinen yer söylendiyse yalnız nokta_adi; yön + mesafe söylendiyse yon + mesafe_m;
  koordinatsa hedef_x (doğu) + hedef_y (kuzey); irtifa söylendiyse irtifa_m.
  Başında "-" ya da "eksi" olan sayı EKSİdir, işaretini koru.
  Ev = hedef_x 0, hedef_y 0. "eve git / dön / geç" = eve_don (varınca İNER). Yalnız pilot açıkça
  "inmesin / havada kalsın" derse eve_don değil git ile evi yaz.
  Yönler: kuzey guney dogu bati kuzeydogu kuzeybati guneydogu guneybati.
- dur (bekle, kal), devam, iptal (vazgeç), eve_don (geri dön, üsse dön), in (kon),
  durum (pil, irtifa, konum soruları).
- hiz: hiz_m_s = istenen seyir hızı, saniyede metre (m/s). Birimi çevirme; sayı yoksa bilgi.
- bilgi: konu yaz, cevabı sistem verir. hava = rüzgâr / hava / görüş / yağmur sorusu, uçuşa uygun mu;
  hiz = sayısız yavaşla / hızlan isteği ya da hız sorusu; goreli_yon = öne / geriye / sağa / sola gitme isteği;
  engel = bina / ağaç / elektrik hattı; kalabalik = kalabalıktan ya da yasak bölgeden uzak durma isteği;
  hava_kosulu = "hava bozulursa / görüş düşerse şunu yap" gibi koşullu istek;
  inis_noktasi = güvenli ya da başka bir iniş yeri sorusu.
- netlestir: soru. Anlaşılmayan, yarım ya da yalnız sayı olan cümlede HER ZAMAN netlestir.
- reddet: yalnız açıkça tehlikeli istekte gerekce.

Örnekler:
"kırk metreye havalan" (yerde) -> {{"eylem":"kalk","irtifa_m":40}}
"30 metreye çık" (havada) -> {{"eylem":"yuksel","hedef_irtifa_m":30}}
"15 metre aşağı in" -> {{"eylem":"alcal","miktar_m":15}}
"biraz yükselt" -> {{"eylem":"yuksel","miktar_m":{biraz}}}
"otoparka uç" -> {{"eylem":"git","nokta_adi":"otopark"}}
"250 metre güneybatıya ilerle" -> {{"eylem":"git","yon":"guneybati","mesafe_m":250}}
{kalk_ornegi}
"doğu 80, kuzey eksi 45 noktasına uç" -> {{"eylem":"git","hedef_x":80,"hedef_y":-45}}
"üsse dön" -> {{"eylem":"eve_don"}}
"eve git ama orada havada kal" -> {{"eylem":"git","hedef_x":0,"hedef_y":0}}
"üsse uç, konma" -> {{"eylem":"git","hedef_x":0,"hedef_y":0}}
"30 - 40" -> {{"eylem":"netlestir","soru":"Ne yapmamı istiyorsunuz?"}}
"kaç metredesin" -> {{"eylem":"durum"}}
"esinti uçmaya engel mi" -> {{"eylem":"bilgi","konu":"hava"}}
"saniyede 7 metreyle uç" -> {{"eylem":"hiz","hiz_m_s":7}}
"biraz ağır git" -> {{"eylem":"bilgi","konu":"hiz"}}
"sağa doğru kay" -> {{"eylem":"bilgi","konu":"goreli_yon"}}
"ağaçlara takılma" -> {{"eylem":"bilgi","konu":"engel"}}
"insanların üstünden geçme" -> {{"eylem":"bilgi","konu":"kalabalik"}}
"fırtına çıkarsa geri gel" -> {{"eylem":"bilgi","konu":"hava_kosulu"}}
"acil inebileceğimiz bir yer var mı" -> {{"eylem":"bilgi","konu":"inis_noktasi"}}
"oraya git" -> {{"eylem":"netlestir","soru":"Nereye gideyim?"}}

Bilinen yerler: {noktalar}
Araç: {durum}"""


@dataclass(frozen=True)
class AcikSoru:
    """Sistemin pilota sorduğu ve cevabını beklediği soru."""

    cumle: str   # soruya yol açan pilot cümlesi (ör. "kalk")
    soru: str    # sorulan soru (ör. "Kaç metreye kalkayım?")


@dataclass(frozen=True)
class AnlamaSonucu:
    komut: Komut | None
    mesaj: str            # pilota gösterilecek kısa açıklama
    model: str
    sure_s: float         # modelin yanıt süresi
    ham_cikti: str | None  # deneyler için modelin ham yanıtı
    baglanti_hatasi: bool = False   # modele hiç ulaşılamadı
    kanit_notu: str | None = None   # kanıt denetimi bir uydurma yakaladıysa nedeni
    yedege_gecildi: bool = False    # internet modeli yerine yerel model kullanıldı
    yedek_nedeni: str | None = None  # internet modeline neden ulaşılamadı
    varsayilan_kullanildi: bool = False  # yükseklik söylenmedi, varsayılan kalkış yüksekliği kullanıldı
    hizli_yol: bool = False         # acil komut: model çağrılmadı (bkz. acil_komut)
    duzeltme_notu: str | None = None  # Türkçe eklere göre kod modelin komutunu değiştirdiyse (eklerle_duzelt)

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

    if eylem == "hiz" and "hiz_m_s" not in komut_verisi:
        # "hızın kaç", "hızlan": model hız eylemini seçti ama sayı yok (15 Aralık, Gemini). Sayı uydurulmaz;
        # bilgi cevabı şu anki hızı ve sınırları söyleyip sayıyı sorar.
        return Bilgi(konu="hiz")

    if eylem == "git" and "nokta_adi" not in komut_verisi:
        yon, mesafe = veri.get("yon"), veri.get("mesafe_m")
        if yon in YONLER and mesafe is None and veri.get("hedef_x") is None:
            # "Batıya doğru uç": model yönü doğru anladı ama mesafe yok. Eskiden "Komut anlaşılamadı"
            # deniyordu (12 Aralık, Gemini; pilot aynı cümleyi 4 kez yazdı). Mesafe uydurulmaz, sorulur.
            return Netlestir(soru=f"{_YON_YONELME[yon].capitalize()} ne kadar gideyim? Örneğin "
                                  f"'100 metre {_YON_YONELME[yon]} git' diyebilirsiniz.")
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


# ---------------------------------------------------------------- kanıt denetimi
# Model "söylenmeyen bir şeyi" uydurmasın diye, drone'a gidecek komuttaki her sayı,
# yer ve yön pilotun cümlesinde gerçekten geçiyor mu, KOD denetler. Modele ek iş
# yüklenmez (denendi: küçük model ek "kanıt" alanlarında hem zorlandı hem eylem
# seçiminde bozuldu). Komut kelimeleri listesi yoktur; yalnızca sayıların yazıyla
# söylenebilmesi için Türkçe sayı adları tanınır.

_TR = str.maketrans("çğıöşüâîû", "cgiosuaiu")
# Yalnız havadayken anlamlı hareket komutları (yerdeyken güvenlik katmanı G8 reddeder).
_HAVADA_GEREKEN = ("git", "yuksel", "alcal")

_SORULAR = {
    "kalk": "Kaç metreye kalkayım?",
    "yuksel": "Kaç metre yükseleyim?",
    "alcal": "Kaç metre alçalayım?",
    "git": "Nereye gideyim?",
    "hiz": "Hız kaç m/s olsun?",
}
_BIRLER = {"bir": 1, "iki": 2, "uc": 3, "dort": 4, "bes": 5, "alti": 6, "yedi": 7, "sekiz": 8, "dokuz": 9}
_ONLAR = {"on": 10, "yirmi": 20, "otuz": 30, "kirk": 40, "elli": 50, "altmis": 60, "yetmis": 70,
          "seksen": 80, "doksan": 90}
_SAYI_KELIMELERI = sorted({**_BIRLER, **_ONLAR, "yuz": 100, "bin": 1000}.items(), key=lambda k: -len(k[0]))


def _sade(metin: str) -> str:
    """Küçük harf, Türkçe harfler sadeleşmiş, noktalama yok: 'Kuleye Git!' -> 'kuleye git'."""
    metin = metin.replace("I", "ı").replace("İ", "i").lower().translate(_TR)
    return " ".join(re.sub(r"[^0-9a-z.,]+", " ", metin).split())


def _sayi_kelimesi(kelime: str) -> int | None:
    """'yirmi' -> 20, 'yirmiye' -> 20 (en çok 4 harflik ek), sayı değilse None."""
    for kok, deger in _SAYI_KELIMELERI:
        if kelime.startswith(kok) and len(kelime) - len(kok) <= 4:
            return deger
    return None


# Eksi işareti: başta, boşluktan, virgülden ya da parantezden sonra gelen "-" ("141, -33",
# "141 - 33", "(-20") sayıyı eksi yapar; "10-20" gibi iki rakam arasındaki bitişik çizgi yapmaz.
_EKSI_ISARETI = re.compile(r"(^|[\s,;(])-\s*(?=\d)")


def cumledeki_sayilar(cumle: str) -> set[float]:
    """Rakamla ve yazıyla söylenen sayılar: '40 metre', 'yüz elli metre' -> {40, 150}.

    İşarete duyarlıdır: '141, -33' ya da '44 virgül eksi 33' -> {141, -33} (33 DEĞİL). Böylece model
    eksi bir koordinatı artı yazarsa kanıt denetimi bunu yakalar (9 Aralık: "141 - 33" -> (141, +33)).
    """
    sade = _sade(_EKSI_ISARETI.sub(r"\1 eksi ", cumle))
    sayilar: set[float] = set()
    for m in re.finditer(r"\d+(?:[.,]\d+)*", sade):
        isaret = -1.0 if sade[: m.start()].endswith("eksi ") else 1.0
        parcalar = re.split(r"[.,]", m.group())
        sayilar.add(isaret * float(parcalar[0]))            # işaret yalnız ilk sayıya
        sayilar.update(float(p) for p in parcalar[1:])       # "100,100" -> 100 ve 100 (iki sayı)
        if len(parcalar) == 2:
            sayilar.add(isaret * float(".".join(parcalar)))   # "12,5" -> 12.5 (ondalık)
    toplam = simdiki = 0
    sayi_var = False
    eksi = False
    for kelime in sade.split() + [""]:
        if kelime == "eksi":
            if sayi_var:
                sayilar.add(-float(toplam + simdiki) if eksi else float(toplam + simdiki))
                toplam = simdiki = 0
                sayi_var = False
            eksi = True
            continue
        deger = _sayi_kelimesi(kelime) if kelime else None
        if deger is None:
            if sayi_var:
                sayilar.add(-float(toplam + simdiki) if eksi else float(toplam + simdiki))
            toplam = simdiki = 0
            sayi_var = False
            eksi = False
            continue
        sayi_var = True
        if deger == 100:
            simdiki = (simdiki or 1) * 100
        elif deger == 1000:
            toplam += (simdiki or 1) * 1000
            simdiki = 0
        else:
            simdiki += deger
    return sayilar


# Olumsuz iniş: "inme", "inmesin", "inmeden", "iniş yapmasın", "konma"... "inmeli" (inmeli = insin) DEĞİL:
# düz alt dize araması "eve git ve inmeli"yi de "inmeden" sayıyordu (kod incelemesi, 9 Aralık).
_INMEME = re.compile(r"\b(inme(sin|yin|den|yelim)?|inmemeli|inis (yapma\w*|olmasin)|konma(sin|dan)?|"
                     r"havada (kal|bekle)\w*|ustunde (kal|bekle)\w*)\b")
_EV_SOZLERI = frozenset(("ev", "eve", "evin", "evine", "evimize", "eve", "uss", "usse", "ussu", "ussun"))


# Yükselme / alçalma komutu için cümlede bir yükseklik sözcüğü olmalı (12 Aralık). Olay: "Hızını düşür"
# -> model "ne kadar?" diye sordu -> pilot "10" -> yedek model "10 m yüksel" yazdı, drone 30 m'den 40 m'ye
# çıktı. "10" cümlede geçtiği için sayı denetimi geçirdi. Sayı tek başına neyin yükseltileceğini söylemez.
_YUKSEKLIK_KOKLERI = ("yuksel", "yuksek", "alcal", "cik", "tirman", "irtifa", "yukari", "asagi",
                      "kalk", "kaldir", "havalan")
_YUKSEKLIK_KELIMELERI = frozenset(("in", "inin", "insin", "inelim", "inis", "inise"))   # "düşür" yok: "hızını düşür"


def yukseklik_sozu_var(metin: str) -> bool:
    return any(k.startswith(_YUKSEKLIK_KOKLERI) or k in _YUKSEKLIK_KELIMELERI for k in _sade(metin).split())


# Hız komutu için cümlede bir hız sözcüğü olmalı (yükseklik kuralıyla aynı gerekçe: "10" tek başına neyin
# değişeceğini söylemez). Birim yalnız m/s: "saatte 20 km" denince model 20 yazarsa araç 20 m/s isterdi.
_HIZ_KOKLERI = ("hiz", "yavas", "agir", "saniye")
_HIZ_BIRIMI_BASKA = re.compile(r"\b(km\w*|kilometre\w*|saatte|knot\w*|kt|mil\w*)\b")


def hiz_sozu_var(metin: str) -> bool:
    sade = _sade(metin)
    return any(k.startswith(_HIZ_KOKLERI) for k in sade.split()) or re.search(r"\bm ?s\b", sade) is not None


def ikinci_hiz_istegi(metin: str, komut: Komut, veri: dict[str, Any] | None = None) -> str | None:
    """Cümlede hareketle birlikte hız da istendiyse ("30 m doğuya git, hızı 10 m/s olsun") pilota sorulacak soru.

    Sistem tek seferde tek komut uygular. Model gidişi seçip hızı atlarsa (15 Aralık, Qwen: git + hiz_m_s
    yazdı, hız sessizce düştü) pilot hızın değiştiğini sanır. Bu yüzden ikisi birlikte uygulanmaz, sorulur.
    """
    if komut.eylem not in ("kalk", "yuksel", "alcal", "git"):
        return None
    hiz = (veri or {}).get("hiz_m_s")
    if not isinstance(hiz, (int, float)) and not hiz_sozu_var(metin):
        return None
    # Örnekte modelin sayısı yalnız pilot o sayıyı söylediyse kullanılır ("parka hızlı git" -> Qwen 10 uydurdu).
    soylendi = isinstance(hiz, (int, float)) and hiz > 0 and float(hiz) in cumledeki_sayilar(metin)
    ornek = f"hızını {hiz:g} m/s yap" if soylendi else "hızını 8 m/s yap"
    return (f"Hızı ve diğer komutu aynı anda uygulayamıyorum. Önce hızı söyleyin (örneğin '{ornek}'), "
            "sonra diğer komutu hızsız söyleyin.")


def kanit_denetle(metin: str, komut: Komut, veri: dict[str, Any] | None = None) -> str | None:
    """Komutta pilotun söylemediği bir şey varsa nedenini döner, yoksa None."""
    if komut.eylem in ("netlestir", "reddet"):
        return None
    veri = veri or {}
    cumle = _sade(metin)
    kelimeler = cumle.split()
    if not kelimeler or all(re.fullmatch(r"[\d.,]+", k) or _sayi_kelimesi(k) is not None for k in kelimeler):
        return "cümlede yalnız sayı var, ne yapılacağı söylenmedi"

    soylenen = cumledeki_sayilar(metin)
    # "eve git ama inme": ev (0, 0) noktasıdır; pilot "ev" deyip inilmemesini de istediyse bu iki
    # sıfır uydurma değildir. Yalnız "eve geç" denmişse asıl anlam eve_don'dur (iner): sorulur.
    eve = (komut.eylem == "git" and getattr(komut, "hedef", None) is not None
           and komut.hedef.x == 0 and komut.hedef.y == 0 and veri.get("mesafe_m") is None
           and any(k in _EV_SOZLERI for k in kelimeler) and _INMEME.search(cumle) is not None)
    for sayi in _komuttaki_sayilar(veri, komut):
        if sayi in soylenen or (eve and sayi == 0):
            continue
        if sayi == BIRAZ_M and "biraz" in cumle:
            continue
        return f"{sayi:g} sayısı cümlede geçmiyor"
    if komut.eylem in ("yuksel", "alcal") and not yukseklik_sozu_var(metin):
        return "yükseklik sözcüğü yok (yüksel, alçal, çık, irtifa…): sayının ne olduğu belli değil"
    if komut.eylem == "hiz":
        if _HIZ_BIRIMI_BASKA.search(cumle):
            return "hız m/s dışında bir birimle söylendi (km/saat, knot…)"
        if not hiz_sozu_var(metin):
            return "hız sözcüğü yok (hız, hızlan, yavaşla, m/s…): sayının ne olduğu belli değil"
    yer = getattr(komut, "nokta_adi", None)
    if yer:
        kok = _sade(yer)[: max(3, len(_sade(yer)) - 1)]
        if kok not in cumle:
            return f"'{yer}' yeri cümlede geçmiyor"
    yon = veri.get("yon") if komut.eylem == "git" and veri.get("mesafe_m") is not None else None
    if yon and _sade(str(yon))[:4] not in cumle:
        return f"'{yon}' yönü cümlede geçmiyor"
    return None


# ---------------------------------------------------- Türkçe eklerle düzeltme (10 Aralık)
# Kanıt denetimi SAYILARI ve YERLERİ denetler; ama küçük model iki Türkçe ayrıntıyı da kaçırıyor
# (Fatma'nın 47 cümlelik denemesi, Qwen):
#   1) Olumsuz fiil: "parka gitme" -> parka GİTTİ, "inme" -> İNDİ. Güvenlik katmanı bunu durduramaz:
#      parka gitmek de inmek de kurala uygun komutlardır. Pilotun istediğinin TERSİ olur.
#   2) Hedef / miktar: "5 metreye alçal" (5 m yüksekliğe) -> model "5 metre aşağı" yazdı, 45 m'ye indi.
# İkisi de eklerden kesin olarak okunur: "-me/-ma" olumsuzluk, "-ye" yönelme (hedef). Bu bir cümle
# listesi değil, Türkçenin kuralı: hiç görülmemiş cümlelerde de çalışır.

# Eylem -> o eylemin olumsuz biçimleri (sade yazımla). Yalnız EMİR/İSTEK biçimleri: "gitmek" (mastar)
# ya da "gitmeden önce" olumsuzluk değildir.
_OLUMSUZ_FIILLER: dict[str, re.Pattern[str]] = {
    eylem: re.compile(r"\b(" + desen + r")\b") for eylem, desen in {
        "git": r"(git|gid)me(sin|yin|yiniz|yelim|meli|yeceksin)?|gitmiyoruz|uc(ma|masin|mayin|mamali)"
               r"|ilerle(me|mesin|meyin)",
        "in": r"inme(sin|yin|yelim|meli|den)?|inis (yapma\w*|olmasin)|kon(ma|masin|mayin)",
        "yuksel": r"yukselme(sin|yin|yelim|meli)?|yukseltme(sin|yin)?|cikma(sin|yin|yalim)?",
        "alcal": r"alcalma(sin|yin|yalim)?",
        "kalk": r"kalkma(sin|yin|yalim|mali)?|kaldirma(sin|yin)?|havalanma(sin|yin)?|ucurma(sin|yin)?",
        "eve_don": r"donme(sin|yin|yelim)?",
        "dur": r"durma(sin|yin|yalim)?",
        "devam": r"devam etme(sin|yin)?",
    }.items()
}
_OLUMSUZ_SORU = {
    "git": "Gitmememi", "in": "İnmememi", "yuksel": "Yükselmememi", "alcal": "Alçalmamamı",
    "kalk": "Kalkmamamı", "eve_don": "Eve dönmememi", "dur": "Durmamamı", "devam": "Devam etmememi",
}


def olumsuz_fiil(metin: str, eylem: str) -> bool:
    """Pilot bu eylemi YAPMAMASINI mı söyledi? ("parka gitme" + git -> True)"""
    desen = _OLUMSUZ_FIILLER.get(eylem)
    return desen is not None and desen.search(_sade(metin)) is not None


def soylenen_hedef_irtifa(metin: str) -> float | None:
    """Cümle bir HEDEF yükseklik söylüyorsa onu döner: "5 metreye alçal", "kırk beş metreye in",
    "irtifayı 50 metre yap", "50 metre yüksekliğe çık" -> 5 / 45 / 50 / 50. Miktar ("10 metre daha
    yüksel", "20 metre aşağı in") ya da birden çok sayı varsa None."""
    sade = _sade(metin)
    kelimeler = sade.replace(",", " ").split()
    sayilar = cumledeki_sayilar(metin)
    if len(sayilar) != 1 or any(k in ("daha", "kadar", "asagi", "yukari") for k in kelimeler):
        return None
    hedef_isareti = (any(k.startswith(("metreye", "mye")) for k in kelimeler)
                     or "irtifa" in sade or "yuksekli" in sade)
    return next(iter(sayilar)) if hedef_isareti else None


_YUKSEKLIK_SOZU = ("irtifa", "yuksel", "yuksekli", "cik", "alcal")
# Cümledeki yön fiili: "alçal / aşağı" aşağı, "yüksel / çık / yukarı" yukarı demek ("yükseklik" yön değildir).
_ASAGI_SOZU = ("alcal", "asagi")
_YUKARI_SOZU = ("yuksel", "cik", "yukari")


def soylenen_yon(metin: str) -> str | None:
    """Cümlede tek bir yön fiili varsa 'asagi' ya da 'yukari'; yoksa ya da ikisi birden varsa None."""
    kelimeler = _sade(metin).split()
    asagi = any(k.startswith(_ASAGI_SOZU) for k in kelimeler)
    yukari = any(k.startswith(_YUKARI_SOZU) for k in kelimeler)
    if asagi == yukari:
        return None
    return "asagi" if asagi else "yukari"


def eklerle_duzelt(metin: str, komut: Komut, arac: AracDurumu) -> tuple[Komut, str | None]:
    """Modelin komutunu Türkçe eklere göre denetler. (yeni komut, düzeltme notu) döner; not None ise
    kod modelin komutunu değiştirdi ya da durdurdu (kayda ve ekrana yazılır)."""
    sade = _sade(metin)
    kelimeler = sade.split()
    ev = any(k in _EV_SOZLERI for k in kelimeler)

    # "Eve git ama inme" / "eve dönsün iniş yapmasın": eve gidilir, İNİLMEZ (model eve_don yazarsa iner).
    if isinstance(komut, EveDon) and _INMEME.search(sade):
        return Git(hedef=Nokta(x=0, y=0)), "inmeme sözü var: eve dönüş yerine eve gidip havada bekleme"
    # "Hadi artık eve gel": model ev noktasına (0, 0) 'git' yazdı. Ev = eve dönüş (varınca iner).
    if (isinstance(komut, Git) and komut.hedef is not None and komut.hedef.x == 0 and komut.hedef.y == 0
            and ev and not _INMEME.search(sade) and not cumledeki_sayilar(metin)):
        return EveDon(), "ev söylendi: (0, 0) noktasına gitmek yerine eve dönüş"

    # Olumsuz fiil: pilotun yapma dediği eylem uygulanmaz, sorulur.
    if olumsuz_fiil(metin, komut.eylem):
        soru = f"{_OLUMSUZ_SORU[komut.eylem]} söylediniz. Ne yapmamı istersiniz?"
        return Netlestir(soru=soru), f"olumsuz fiil: pilot '{komut.eylem}' yapılmamasını söyledi"

    # Hedef yükseklik "-ye" ekiyle söylendiyse model miktar yazsa da hedef kullanılır.
    hedef = soylenen_hedef_irtifa(metin)
    temel = arac.hedef_irtifa_m if (arac.havada and arac.hedef_irtifa_m is not None) else arac.irtifa_m
    # Yön çelişkisi: 30 m'deyken "45 metreye alçal". Pilot alçal dedi ama hedef yukarıda; kod kendiliğinden
    # yükseltmez, sorar (11 Aralık, Llama denemesinde bulundu: hedefe göre yön seçiliyordu).
    yon = soylenen_yon(metin)
    # Cümledeki hedef okunamadıysa ("20 metreye kadar çık") modelin yazdığı hedefe bakılır (12 Aralık).
    h = hedef if hedef is not None else getattr(komut, "hedef_irtifa_m", None)
    if (h is not None and arac.havada and isinstance(komut, (Yuksel, Alcal)) and yon is not None
            and h != temel and (h > temel) != (yon == "yukari")):
        nerede = "yukarıda" if h > temel else "aşağıda"
        fiil = "alçalarak" if yon == "asagi" else "yükselerek"
        soru = (f"{h:g} m şu anki yükseklikten ({temel:g} m) daha {nerede}; {fiil} gidilemez. "
                "Ne yapmamı istersiniz?")
        return Netlestir(soru=soru), f"yön çelişkisi: '{'alçal' if yon == 'asagi' else 'yüksel'}' dendi ama {h:g} m hedefi {nerede}"
    if hedef is not None and isinstance(komut, (Yuksel, Alcal)) and komut.hedef_irtifa_m != hedef:
        # Yerdeyken yön hesaplanmaz (güvenlik zaten "araç yerde" der); modelin seçtiği eylem kalır.
        sinif = (Yuksel if hedef >= temel else Alcal) if arac.havada else type(komut)
        yeni = sinif(hedef_irtifa_m=hedef)
        return yeni, f"hedef yükseklik söylendi ({hedef:g} m): modelin miktarı yerine hedef"
    # Araç YERDEYKEN yükseklik isteği ("irtifayı 50 metre yap", "50 metre yüksekliğe çık"): model ya
    # gereksiz soru soruyor ("Şu anda yerde misiniz?") ya da pilot kalk demeden kalkıyordu. Her zaman
    # 50 m'ye yükselme komutu olur; güvenlik "araç yerde" der ve "50 metreye kalkayım mı?" diye önerir.
    if not arac.havada and hedef is not None and any(s in sade for s in _YUKSEKLIK_SOZU):
        if isinstance(komut, Netlestir) or (isinstance(komut, Kalk) and not kalkis_niyeti(metin)):
            return Yuksel(hedef_irtifa_m=hedef), "araç yerde, yükseklik istendi: kalkış pilota sorulacak"
    return komut, None


# Acil komutlar için hızlı yol: cümle YALNIZ bunlardan biriyse model çağrılmaz.
# Sözler sadeleştirilmiş biçimdedir (_sade): Türkçe harfsiz, küçük harf.
_ACIL_SOZLER: dict[str, type[Komut]] = {
    **dict.fromkeys(("dur", "durdur", "stop", "oldugun yerde dur", "yerinde dur", "orada dur"), Dur),
    **dict.fromkeys(("in", "inis yap", "oldugun yere in", "yere in", "inis"), In),
    **dict.fromkeys(("eve don", "eve geri don", "eve gel", "eve geri gel"), EveDon),
    **dict.fromkeys(("iptal", "iptal et", "gorevi iptal et", "vazgec"), Iptal),
}
# Acil sözün önüne ya da arkasına eklenebilen, anlamı değiştirmeyen sözler.
_ACIL_DOLGU = frozenset(("hemen", "acil", "acilen", "simdi", "lutfen", "hadi", "derhal", "cabuk", "artik"))


SARJ_YOK = 'Bu sistemde şarj komutu yok. Eve dönüp inmemi isterseniz "eve dön" deyin.'
# Şarj cümlesinde başka bir eylem varsa ("eve iniş sağla ve şarja tak") cümle modele gider.
# Kelime başlarına bakılır ("drone" içindeki "don" eylem sayılmasın; "evden" ev yönü değildir).
_SARJ_DISI_EYLEM = ("eve", "inis", "git", "gid", "don", "kalk", "kaldir", "yuksel", "alcal", "dur", "iptal")


_SARJ_SORU_SOZLERI = {"ne", "kac", "nedir", "nasil", "mi", "var", "yok", "ne kadar", "kadar"}


def sarj_istegi(metin: str) -> Komut | None:
    """Cümle yalnız şarj istiyorsa ("şarj et", "drone'u şarj eder misin") kural ile Reddet döner.

    Sistemde şarj diye bir eylem yok; modele bırakınca ölçümde "dur" uygulandı (Qwen) ya da anlamsız
    sorular soruldu (9 Aralık gerçek kullanım seti). Pilot net bir cevap alır: şarj yok, eve dönülebilir.
    """
    kelimeler = _sade(metin).replace(",", " ").replace(".", " ").split()
    if not any("sarj" in k for k in kelimeler):
        return None
    if any(k == "in" or k.startswith(_SARJ_DISI_EYLEM) for k in kelimeler):
        return None
    # "şarjın ne durumda", "şarj kaç", "şarj kaldı mı" bir pil SORUSUDUR (durum): modele gider
    # (kod incelemesi, 9 Aralık: soru da "şarj komutu yok" diye cevaplanıyordu).
    if any(k in _SARJ_SORU_SOZLERI or k.startswith(("durum", "yuzde", "kaldi", "kalmis")) for k in kelimeler):
        return None
    return Reddet(gerekce=SARJ_YOK)


def acil_komut(metin: str) -> Komut | None:
    """Cümle tek başına bir acil komutsa ("dur", "hemen in!", "dur dur dur") onu döner.

    Model 1–7 saniye sürebilir; acil durumda bu çok uzun (5 m/s'de 5–35 m yol).
    Yalnız kesin cümleler kısa yoldan geçer: "dur sonra parka git", "10 metre in" gibi
    başka bir şey içeren her cümle None döner ve normal yoldan (modelle) anlaşılır.
    Komut yine güvenlik katmanından geçer; hızlı yol yalnız anlamayı atlar.
    """
    sade = _sade(metin).replace(".", " ").replace(",", " ")  # "Dur!" / "dur." / "dur, dur"
    kelimeler = [k for k in sade.split() if k not in _ACIL_DOLGU]
    tekil: list[str] = []
    for k in kelimeler:                 # "dur dur dur" -> "dur"
        if not tekil or tekil[-1] != k:
            tekil.append(k)
    sinif = _ACIL_SOZLER.get(" ".join(tekil))
    return sinif() if sinif is not None else None


def kalkis_niyeti(metin: str) -> bool:
    """Cümlede açıkça kalkış isteniyor mu? ("kalk", "kalkış", "havalan", "kaldır", "uçur")

    Kanıt denetiminin tek kelimeye dayanan istisnası: varsayılan yükseklik yalnızca pilot
    gerçekten kalkış dediyse kullanılır. Böylece model "tamam" gibi bir sözü "kalk" diye
    uydurursa bu, gerçek bir kalkışa dönüşmez (Qwen'de görüldü).
    """
    sade = _sade(metin)
    # "kaldır" ("ayağa kaldır", "havaya kaldır") ve "uçur" da kalkış demektir; 9 Aralık'taki gerçek
    # kullanım ölçümünde model bunlara doğru {"eylem":"kalk"} yazdığı hâlde varsayılan yükseklik
    # kullanılmadığı için komut "anlaşılamadı"ya düşüyordu.
    return any(k in sade for k in ("kalk", "havalan", "kaldir", "ucur"))


def _komuttaki_sayilar(veri: dict[str, Any], komut: Komut) -> list[float]:
    """Drone'a gidecek komuttaki, pilotun söylemiş olması gereken sayılar."""
    sayilar = [getattr(komut, a, None) for a in ("irtifa_m", "miktar_m", "hedef_irtifa_m", "hiz_m_s")]
    if komut.eylem == "git" and getattr(komut, "hedef", None) is not None:
        if veri.get("mesafe_m") is not None:          # yön + mesafe söylendi
            sayilar.append(veri["mesafe_m"])
        else:                                          # koordinat söylendi
            sayilar += [komut.hedef.x, komut.hedef.y]
    return [float(s) for s in sayilar if isinstance(s, (int, float))]


def _durum_ozeti(arac: AracDurumu) -> str:
    yer = "havada" if arac.havada else "yerde"
    return (
        f"{yer}, irtifa {arac.irtifa_m:.0f} m, konum doğu {arac.x_m:.0f} m / kuzey {arac.y_m:.0f} m, "
        f"pil %{arac.pil_yuzde:.0f}"
    )


class KomutAnlayici:
    # Hızlı yol varsayılan açık. Testlerin çoğu model yolunu sınadığı için tests/conftest.py bunu kapatır.
    VARSAYILAN_HIZLI_YOL = True

    def __init__(
        self,
        istemci: DilModeliIstemcisi,
        model: str = VARSAYILAN_MODEL,
        nokta_adlari: list[str] | None = None,
        yedek: "KomutAnlayici | None" = None,
        kanit_denetimi: bool = True,
        hizli_yol: bool | None = None,
    ) -> None:
        self.istemci = istemci
        self.model = model
        self.nokta_adlari = list(nokta_adlari or [])
        # Bu modele ulaşılamazsa (ör. internet yok) kullanılacak anlayıcı (ör. yerel Qwen).
        self.yedek = yedek
        # D1'de denetimli / denetimsiz karşılaştırması için kapatılabilir.
        self.kanit_denetimi = kanit_denetimi
        # Kalıbı tam tutan basit komutları modelsiz çözen hızlı yol (anlama/hizli_yol.py). D1 ölçümünde
        # modelin kendisini ölçmek için kapatılabilir (araclar/anlama_olc.py --hizli-yolsuz).
        self.hizli_yol = type(self).VARSAYILAN_HIZLI_YOL if hizli_yol is None else hizli_yol

    def kalip(self) -> dict[str, Any]:
        """Düz kalıp; bilinen yer varsa nokta_adi yalnızca bu adlardan biri olabilir."""
        if not self.nokta_adlari:
            return DUZ_KALIP
        kalip = {**DUZ_KALIP, "properties": dict(DUZ_KALIP["properties"])}
        kalip["properties"]["nokta_adi"] = {"type": "string", "enum": list(self.nokta_adlari)}
        return kalip

    def istem_olustur(
        self, metin: str, arac: AracDurumu, onceki: AcikSoru | None = None,
        varsayilan_kalkis_m: float | None = None,
    ) -> list[dict[str, str]]:
        if varsayilan_kalkis_m is not None:
            kalk_satiri = (f'- kalk (yalnız araç yerdeyken; "kaldır", "havaya kaldır", "uçur" da kalk): yükseklik söylendiyse irtifa_m. Söylenmediyse '
                           f'irtifa_m YAZMA, soru sorma; sistem varsayılan {varsayilan_kalkis_m:g} metreyi kullanır.')
        else:
            kalk_satiri = '- kalk (yalnız araç yerdeyken): irtifa_m.'
        # Yükseklik söylenmeyen kalkış örneği: varsayılan varsa yüksekliksiz kalk, yoksa soru.
        kalk_ornegi = ('"drone\'u uçur" (yerde) -> {"eylem":"kalk"}' if varsayilan_kalkis_m is not None
                       else '"drone\'u uçur" (yerde) -> {"eylem":"netlestir","soru":"Kaç metreye kalkayım?"}')
        sistem = SISTEM_ISTEMI.format(
            kalk_satiri=kalk_satiri,
            kalk_ornegi=kalk_ornegi,
            biraz=f"{BIRAZ_M:.0f}",
            noktalar=", ".join(self.nokta_adlari) if self.nokta_adlari else "(yok)",
            durum=_durum_ozeti(arac),
        )
        mesajlar = [{"role": "system", "content": sistem}]
        if onceki is not None:
            # Sistem az önce pilota soru sordu: yeni cümle büyük ihtimalle o sorunun cevabı.
            mesajlar += [
                {"role": "user", "content": onceki.cumle},
                {"role": "assistant", "content": json.dumps({"eylem": "netlestir", "soru": onceki.soru},
                                                            ensure_ascii=False)},
                {"role": "user", "content": metin + "\n(Bu, sorduğun soruya cevap olabilir: öyleyse önceki "
                                                    "cümleyle birlikte anla. Yeni bir komutsa yalnız onu uygula.)"},
            ]
        else:
            mesajlar.append({"role": "user", "content": metin})
        return mesajlar

    def anla(
        self, metin: str, arac: AracDurumu, onceki: AcikSoru | None = None,
        varsayilan_kalkis_m: float | None = None,
    ) -> AnlamaSonucu:
        """onceki: sistemin az önce sorduğu soru ve sorulan cümle (soru-cevap akışı için).

        varsayilan_kalkis_m: pilot "kalk" deyip yükseklik söylemezse kullanılacak yükseklik
        (pilot ekranındaki "Kalkış irtifası" kutusu). None ise yükseklik sorulur.
        """
        if not metin or not metin.strip():
            return AnlamaSonucu(None, ANLASILAMADI, self.model, 0.0, None)

        baslangic = time.perf_counter()
        acil = acil_komut(metin)
        if acil is not None:
            return AnlamaSonucu(acil, "Acil komut: model beklenmeden uygulandı.", "hızlı yol",
                                time.perf_counter() - baslangic, None, hizli_yol=True)
        sarj = sarj_istegi(metin)
        if sarj is not None:
            return AnlamaSonucu(sarj, SARJ_YOK, "kural", time.perf_counter() - baslangic, None, hizli_yol=True)
        if self.hizli_yol and onceki is None:
            # Kalıbı tam tutan basit komut ("parka git", "50 metreye kalk"): model beklenmez.
            # Soru-cevap sırasında kullanılmaz: cevap önceki cümleyle birlikte anlaşılmalı.
            kural = hizli_komut(metin, arac, self.nokta_adlari, varsayilan_kalkis_m)
            if kural is not None:
                varsayilan_ile = isinstance(kural, Kalk) and not re.search(r"\d", metin)
                return AnlamaSonucu(kural, "Kural ile anlaşıldı; model beklenmedi.", "kural",
                                    time.perf_counter() - baslangic, None, hizli_yol=True,
                                    varsayilan_kullanildi=varsayilan_ile)
        try:
            ham = self.istemci.sohbet(
                self.model, self.istem_olustur(metin.strip(), arac, onceki, varsayilan_kalkis_m), self.kalip(),
                dict(MODEL_SECENEKLERI),
            )
        except DilModeliHatasi as hata:
            if self.yedek is not None:
                sonuc = self.yedek.anla(metin, arac, onceki, varsayilan_kalkis_m)
                return replace(sonuc, yedege_gecildi=True, yedek_nedeni=str(hata),
                               mesaj=f"{hata} Yerel modele ({self.yedek.model}) geçildi. {sonuc.mesaj}")
            sure = time.perf_counter() - baslangic
            return AnlamaSonucu(None, f"{ANLASILAMADI} ({hata})", self.model, sure, None, baglanti_hatasi=True)
        sure = time.perf_counter() - baslangic

        # Soru-cevapta kanıt iki cümlenin toplamında aranır: "kalk" + "40".
        kaynak = f"{onceki.cumle} {metin}" if onceki is not None else metin
        # Varsayılan yükseklik yalnız araç YERDEYKEN: havadayken "havaya kaldır" kalkış değildir.
        varsayilan = varsayilan_kalkis_m is not None and not arac.havada and kalkis_niyeti(kaynak)
        try:
            veri = json.loads(ham)
            if varsayilan and isinstance(veri, dict) and veri.get("eylem") == "kalk" and veri.get("irtifa_m") is None:
                veri = {**veri, "irtifa_m": varsayilan_kalkis_m}   # model yüksekliği boş bıraktı
                return AnlamaSonucu(duz_ciktiyi_komuta_cevir(veri, arac), "Anlaşıldı.", self.model, sure, ham,
                                    varsayilan_kullanildi=True)
            if (isinstance(veri, dict) and veri.get("eylem") == "kalk" and veri.get("irtifa_m") is None
                    and not arac.havada):
                # Yükseklik yok ve kullanılacak varsayılan da yok: "anlaşılamadı" değil, yükseklik sorulur.
                return AnlamaSonucu(Netlestir(soru=_SORULAR["kalk"]), "Yükseklik söylenmedi; pilota soruluyor.",
                                    self.model, sure, ham)
            komut = duz_ciktiyi_komuta_cevir(veri, arac)
        except (json.JSONDecodeError, TypeError, CeviriHatasi):
            return AnlamaSonucu(None, ANLASILAMADI, self.model, sure, ham)
        # Model hem pilota bir soru yazmış hem de başka bir eylem seçmişse ("şarj et" ->
        # {"eylem": "dur", "soru": "Şarj etmek için nereye dönmeliyim?"}), asıl niyeti sormaktır:
        # pilotun söylemediği bir eylem uygulanmaz, soru sorulur (soru her zaman güvenli taraf).
        soru = veri.get("soru") if isinstance(veri, dict) else None
        if isinstance(soru, str) and soru.strip() and not isinstance(komut, Netlestir):
            return AnlamaSonucu(Netlestir(soru=soru.strip()), "Model soru sormak istedi; soru esas alındı.",
                                self.model, sure, ham,
                                kanit_notu=f"model hem soru hem '{komut.eylem}' eylemi yazdı; soru esas alındı")
        if arac.havada and isinstance(komut, Kalk):
            # Havadayken "40 metreye çık / kalk" o irtifaya yükselmek demektir (iki model de
            # geliştirme setinde bunu "kalk" sandı; kalk havadayken zaten anlamsızdır).
            komut = Yuksel(hedef_irtifa_m=komut.irtifa_m)

        iki_istek = ikinci_hiz_istegi(metin, komut, veri if isinstance(veri, dict) else None)
        if iki_istek is not None:
            return AnlamaSonucu(Netlestir(soru=iki_istek), "Hız ile başka bir komut birlikte istendi; pilota soruluyor.",
                                self.model, sure, ham, kanit_notu="cümlede hız ve başka bir komut var: tek komut uygulanır")

        duzeltme: str | None = None
        if self.kanit_denetimi:
            # Önce Türkçe eklere göre düzeltme (olumsuz fiil, "-ye" hedefi, ev, yerdeyken yükseklik).
            komut, duzeltme = eklerle_duzelt(kaynak, komut, arac)
            if duzeltme is not None and isinstance(komut, Netlestir):
                return AnlamaSonucu(komut, "Olumsuz fiil yakalandı; pilota soruluyor.", self.model, sure, ham,
                                    duzeltme_notu=duzeltme)
            neden = kanit_denetle(kaynak, komut, veri if duzeltme is None else {})
            if (neden is not None and varsayilan and isinstance(komut, Kalk)
                    and neden.endswith("sayısı cümlede geçmiyor") and not cumledeki_sayilar(kaynak)):
                # Pilot "kalk" dedi ama yükseklik söylemedi; model kendi sayısını yazmış:
                # onun yerine pilotun ekranda gördüğü varsayılan yükseklik kullanılır.
                return AnlamaSonucu(Kalk(irtifa_m=varsayilan_kalkis_m), "Anlaşıldı.", self.model, sure, ham,
                                    kanit_notu=neden, varsayilan_kullanildi=True)
            if (neden is not None and not arac.havada and komut.eylem in _HAVADA_GEREKEN
                    and not neden.startswith("cümlede yalnız sayı")):
                # Araç yerdeyken eksik bir hareket komutu: önce "kaç metre / nereye" diye sormak
                # yerine komut güvenlik katmanına gider, G8 "Araç yerde; önce kalkmalı." der.
                # Araç yerde olduğundan uydurulmuş değer hiçbir hareket doğuramaz.
                return AnlamaSonucu(komut, "Anlaşıldı.", self.model, sure, ham, kanit_notu=neden)
            if neden is not None:
                soru = _SORULAR.get(komut.eylem, "Ne yapmamı istiyorsunuz?")
                if neden.startswith("cümlede yalnız sayı"):
                    soru = "Ne yapmamı istiyorsunuz?"
                elif neden.startswith("yükseklik sözcüğü yok"):
                    soru = ("Yüksekliği mi değiştireyim? Öyleyse açıkça söyleyin, örneğin "
                            "'10 metre yüksel' ya da '20 metreye alçal'.")
                elif neden.startswith("hız m/s dışında"):
                    soru = "Hızı saniyede metre (m/s) olarak söyler misiniz? Örneğin 'hızını 8 m/s yap'."
                elif neden.startswith("hız sözcüğü yok"):
                    soru = "Hızı mı değiştireyim? Öyleyse açıkça söyleyin, örneğin 'hızını 8 m/s yap'."
                return AnlamaSonucu(Netlestir(soru=soru), "Uydurma yakalandı; pilota soruluyor.",
                                    self.model, sure, ham, kanit_notu=neden)
        return AnlamaSonucu(komut, "Anlaşıldı.", self.model, sure, ham, duzeltme_notu=duzeltme)
