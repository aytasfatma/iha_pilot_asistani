"""Hızlı yol: kalıbı tam tutan basit komutları dil modeline sormadan kuralla çözer.

Neden: Yerel model (Qwen 2.5 7B) bir komutu ortanca 6 saniyede anlıyor. İnternet modeli 1 saniyede
anlıyor, ama internet giderse ya da günlük sınır dolarsa yerel modele geçiliyor. "parka git",
"50 metreye kalk" gibi kısa ve kesin komutlar için bu bekleme gereksiz.

İlke: TEMKİNLİ OL. Yalnız cümlenin TAMAMI aşağıdaki kalıplardan birine uyuyorsa komut üretilir.
Fazladan tek bir tanınmayan kelime bile varsa None döner ve cümle eskisi gibi modele gider. Sayılar
yalnız rakamla yazılmışsa okunur ("kırk beş" modele gider). Bu yüzden hızlı yol uydurma yapamaz:
ürettiği her sayı ve yer cümlede birebir geçer. Komut yine güvenlik katmanından geçer.

Kalıplar:
  kalkış   : "[N metre(ye)] [ayağa | havaya] kalk / kaldır / havalan / uçur [mısın]"
  git (yer): "<bilinen yer + ek> git / uç / gidiş sağla [mısın]"
  git (x,y): "X, Y [noktasına | komutuna] git"  ve  "doğu X kuzey Y [noktasına] git"
  irtifa   : (havada) "N metreye çık / yüksel", "N metre [daha] yüksel / çık", "N metre alçal",
             "N metreye alçal"
  hız      : "[seyir] hızını N [m/s] [yap | ayarla | olsun]", "hızı N m/s'ye çıkar / düşür"
  durum    : "neredesin", "pil durumu nedir", "kaç metredesin" ...
  devam    : "devam", "devam et"
"""

from __future__ import annotations

import re

from iha_asistani.arac import AracDurumu
from iha_asistani.komutlar import Alcal, Devam, Durum, Git, Hiz, Kalk, Komut, Nokta, Yuksel

_TR = str.maketrans("çğıöşüâîû", "cgiosuaiu")
# Anlamı değiştirmeyen sözler (çıkarılır)
_DOLGU = {"lutfen", "hemen", "simdi", "hadi", "haydi", "bakalim", "drone", "dronu", "droneu", "drona", "dronun",
          "iha", "u", "yi", "abi", "ya", "artik", "bir"}
# Fiilin arkasına gelebilen soru / rica ekleri (ayrı yazılmış)
_SON_EK = {"mi", "misin", "musun", "misiniz", "musunuz", "mu", "sagla", "saglansin", "saglar", "yap", "et",
           "eder", "edebilir", "edebilirsin", "ver"}
_METRE = {"m", "mt", "metre", "metreye"}

_SAYI = r"\d+(?:\.\d+)?"


def _sade(metin: str) -> str:
    metin = metin.replace("I", "ı").replace("İ", "i").lower().translate(_TR)
    # Eksi işareti (başta, boşluk / virgül / parantez sonrası "-") "eksi" sözüne çevrilir.
    metin = re.sub(r"(^|[\s,;(])-\s*(?=\d)", r"\1 eksi ", metin)
    metin = re.sub(r"(\d),(\d)", r"\1 , \2", metin)          # "100,200" -> "100 , 200"
    metin = re.sub(r"[^0-9a-z,]+", " ", metin)
    kelimeler = [k for k in metin.replace(",", " , ").split() if k not in _DOLGU]
    return " ".join(kelimeler)


def _sonu_temizle(kelimeler: list[str]) -> list[str]:
    while kelimeler and kelimeler[-1] in _SON_EK:
        kelimeler = kelimeler[:-1]
    return kelimeler


def _kalkis_fiili(k: str) -> bool:
    """kalk / kalkar / kaldır / kaldırır / havalan / uçur ve "kalkış (sağla / yap)". Olumsuzu ("kalkma",
    "kaldırmasın", "uçurma") DEĞİL: yoksa "kalkma" yazınca drone kalkardı."""
    # Yalnız bilinen fiil biçimleri tam eşleşir: "kaldırıma", "kalkan", "uçurtma" gibi başka kelimeler
    # kalkış sayılmasın (kod incelemesi, 9 Aralık). Olumsuz biçimler bu listede zaten yok.
    return re.fullmatch(r"kalk(ar|alim|sin|in|abilir|abilirsin)?|kalkis|"
                        r"kaldir(ir|alim|sin|in|abilir|abilirsin)?|"
                        r"havalan(ir|alim|sin|in|abilir|abilirsin)?|ucur(ur|alim|sun|un|abilir|abilirsin)?", k) is not None


def _kalkis(kelimeler: list[str], arac: AracDurumu, varsayilan_m: float | None) -> Komut | None:
    k = _sonu_temizle(kelimeler)
    if not k:
        return None
    # "kalkış sağla / kalkış yap" -> son ek temizlenince "kalkis" kalır
    if not _kalkis_fiili(k[-1]):
        return None
    on = k[:-1]
    if on and on[-1] in {"ayaga", "havaya"}:
        on = on[:-1]
    irtifa: float | None = None
    if on:
        if len(on) == 2 and re.fullmatch(_SAYI, on[0]) and on[1] in _METRE:
            irtifa = float(on[0])
        elif len(on) == 1 and re.fullmatch(_SAYI, on[0]):
            irtifa = float(on[0])
        else:
            return None
    if arac.havada:
        # Havadayken "N metreye kalk" o irtifaya yükselmektir; yüksekliksiz "kaldır" belirsiz: modele.
        return Yuksel(hedef_irtifa_m=irtifa) if irtifa is not None else None
    if irtifa is None:
        if varsayilan_m is None:
            return None
        irtifa = varsayilan_m
    return Kalk(irtifa_m=irtifa)


def _yer_bul(kelime: str, nokta_adlari: list[str]) -> str | None:
    """'yurda' / 'yurta' -> 'yurt', 'kavsaka' -> 'kavşak'. Tek bir yere uyuyorsa onun adı."""
    adaylar = []
    for ad in nokta_adlari:
        kok = _sade(ad).replace(" ", "")
        if not kok:
            continue
        # Kelime ya tam adla ya da ünsüz yumuşamış adla başlamalı (yurt -> yurda, kavşak -> kavşağa),
        # ardından en çok 4 harf ek gelir. Gövdenin kısaltılması ("par") "paraşüte"yi de park sanıyordu.
        yumusak = {"t": "d", "k": "g", "p": "b", "c": "c"}
        govdeler = {kok} | ({kok[:-1] + yumusak[kok[-1]]} if kok[-1] in yumusak else set())
        if any(kelime.startswith(g) and len(kelime) - len(g) <= 4 for g in govdeler):
            adaylar.append(ad)
    return adaylar[0] if len(adaylar) == 1 else None


def _git_fiili(k: str) -> bool:
    return k in {"git", "gid", "gidis", "gider", "gidin", "gitsin", "uc", "uc", "ucar", "ucsun", "ilerle"}


def _git(kelimeler: list[str], nokta_adlari: list[str]) -> Komut | None:
    k = _sonu_temizle(kelimeler)
    if len(k) < 2 or not _git_fiili(k[-1]):
        return None
    on = k[:-1]
    if on and on[-1] in {"noktasina", "komutuna", "koordinatina", "konumuna", "noktaya"}:
        on = on[:-1]
    # "<yer> git"
    if len(on) == 1:
        yer = _yer_bul(on[0], nokta_adlari)
        return Git(nokta_adi=yer) if yer else None
    metin = " ".join(on)
    # "X , Y" (işaretli)
    m = re.fullmatch(rf"(eksi )?({_SAYI}) (?:,|virgul) (eksi )?({_SAYI})", metin)
    if m:
        x = float(m[2]) * (-1 if m[1] else 1)
        y = float(m[4]) * (-1 if m[3] else 1)
        return Git(hedef=Nokta(x=x, y=y))
    # "doğu X kuzey Y" (sıra serbest; batı / güney eksi)
    m = re.fullmatch(rf"(dogu|bati) (eksi )?({_SAYI}) ,? ?(kuzey|guney) (eksi )?({_SAYI})", metin) or \
        re.fullmatch(rf"(kuzey|guney) (eksi )?({_SAYI}) ,? ?(dogu|bati) (eksi )?({_SAYI})", metin)
    if m:
        deger = {}
        for yon, eksi, sayi in ((m[1], m[2], m[3]), (m[4], m[5], m[6])):
            v = float(sayi) * (-1 if eksi else 1) * (-1 if yon in ("bati", "guney") else 1)
            deger["x" if yon in ("dogu", "bati") else "y"] = v
        return Git(hedef=Nokta(x=deger["x"], y=deger["y"]))
    return None


def _irtifa(kelimeler: list[str], arac: AracDurumu) -> Komut | None:
    k = _sonu_temizle(kelimeler)
    metin = " ".join(k)
    m = re.fullmatch(rf"({_SAYI}) (metreye|m ye) (cik|yuksel|yukselt|alcal)", metin)
    if m:
        hedef = float(m[1])
        if not arac.havada:
            # Yerdeyken "40 metreye çık": güvenlik "araç yerde" der ve "40 metreye kalkayım mı?" diye önerir.
            return Yuksel(hedef_irtifa_m=hedef) if m[3] != "alcal" else None
        return Alcal(hedef_irtifa_m=hedef) if m[3] == "alcal" else Yuksel(hedef_irtifa_m=hedef)
    if not arac.havada:
        return None
    m = re.fullmatch(rf"({_SAYI}) (metre|m)( daha)? (cik|yuksel|yukselt|alcal|asagi in|asagi)", metin)
    if m:
        miktar = float(m[1])
        return Alcal(miktar_m=miktar) if m[4].startswith(("alcal", "asagi")) else Yuksel(miktar_m=miktar)
    return None


def _hiz(kelimeler: list[str]) -> Komut | None:
    """Seyir hızı (m/s). Birim yazılmazsa da m/s sayılır; başka birim ("km") kalıba uymaz, modele gider."""
    metin = " ".join(_sonu_temizle(kelimeler))
    m = re.fullmatch(rf"(?:seyir )?hiz(?:ini|i|in)? ({_SAYI})(?: ?m s| ms| metre saniye(?:ye)?)?(?: (?:e|a|ye|ya))?"
                     rf"(?: (?:ayarla|olsun|ol|cikar|dusur|indir|yukselt|getir))?", metin)
    return Hiz(hiz_m_s=float(m[1])) if m else None


_DURUM = {"neredesin", "nerdesin", "durum", "durum nedir", "durumun ne", "durumun nedir", "pil", "pil durumu",
          "pil durumu nedir", "pil durumun ne", "pil kac", "pil ne durumda", "pil ne kadar", "pilin ne kadar",
          "kac metredesin", "irtifa kac", "irtifan kac", "yuksekligin ne", "konumun ne", "neresi"}
_DEVAM = {"devam", "devam et", "devam edebilirsin", "kaldigin yerden devam et", "goreve devam et"}


def hizli_komut(metin: str, arac: AracDurumu, nokta_adlari: list[str] | None = None,
                varsayilan_kalkis_m: float | None = None) -> Komut | None:
    """Cümle kalıplardan birine TAMAMEN uyuyorsa komutu, uymuyorsa None döner (model çağrılır)."""
    sade = _sade(metin)
    if not sade:
        return None
    if sade in _DURUM:
        return Durum()
    if sade in _DEVAM:
        return Devam()
    kelimeler = sade.split()
    for coz in (lambda: _kalkis(kelimeler, arac, varsayilan_kalkis_m),
                lambda: _git(kelimeler, list(nokta_adlari or [])),
                lambda: _irtifa(kelimeler, arac),
                lambda: _hiz(kelimeler)):
        komut = coz()
        if komut is not None:
            return komut
    return None
