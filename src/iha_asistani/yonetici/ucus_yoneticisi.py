"""Uçuş yöneticisi (TASARIM.md Bölüm 4, parça [4]).

Pilotun cümlesi buradan girer ve şu yolu izler:

    metin -> komut anlama -> güvenlik katmanı -> araç (simülatör)

Yönetici ayrıca uçuş sırasındaki işi tutar:
- aktif görev: şu an yürüyen kalk / git / eve_don / in
- bekleyen görev: "dur" ile yarıda bırakılan görev. "devam" denince bu görev
  O ANKİ koşullara göre güvenlik katmanından YENİDEN geçirilir (bekleme sırasında
  pil azalmış ya da yeni yasak bölge açılmış olabilir).
- "iptal" bekleyen ve aktif görevi siler.
"""

from __future__ import annotations

import dataclasses
import math

from dataclasses import dataclass
from enum import Enum
from typing import Any

from iha_asistani.anlama.komut_anlayici import ANLASILAMADI, AcikSoru, AnlamaSonucu, KomutAnlayici
from iha_asistani.arac.arayuz import Arac
from iha_asistani.arac.basit_simulator import Mod
from iha_asistani.guvenlik.kurallar import EV as EV_NOKTASI
from iha_asistani.guvenlik.kurallar import GuvenlikKatmani, Karar
from iha_asistani.komutlar import (
    Alcal,
    Bilgi,
    Devam,
    Dur,
    Durum,
    EveDon,
    Git,
    Hiz,
    In,
    Iptal,
    Kalk,
    Komut,
    Netlestir,
    Nokta,
    Reddet,
    Yuksel,
)

_GOREVLER = (Kalk, Git, EveDon, In)

# Rüzgârın estiği yön, 8 dilim (0° = kuzeyden).
_ESTIGI_YON = ("kuzeyden", "kuzeydoğudan", "doğudan", "güneydoğudan", "güneyden", "güneybatıdan",
               "batıdan", "kuzeybatıdan")


def _sayi(x: float) -> str:
    return f"{x:.0f}" if abs(x - round(x)) < 0.05 else f"{x:.1f}"
_EVIN_USTU_M = 5.0   # bu kadar yakınsa araç "evin üstünde" sayılır

# Bekleyen bir öneri varken bu cevaplar modele sorulmadan işlenir (hızlı ve kesin).
_EVET = {"evet", "tamam", "olur", "onayla", "onayliyorum", "uygula", "evet uygula", "evet yap", "yap", "peki"}
# "iptal" ve "vazgeç" burada YOK: bunlar acil sözlerdir (görevi iptal et). Öneriye "hayır" sayılırsa
# görev iptal edilmeden yutulurdu. Öneri yine düşer (onay sözü değil), cümle acil yoldan işlenir.
_HAYIR = {"hayir", "istemiyorum", "hayir istemiyorum", "gerek yok", "olmaz", "istemem", "yok"}

# Gerçek kullanımda (4 Aralık) pilot öneriyi "yapar mısın", "önerdiğin", "önerdiğin rotaya gider misin"
# diye de onayladı. Bu cümleler yalnız şu kelimelerden oluşuyorsa onaydır:
_ONAY_KOKLERI = ("evet", "tamam", "olur", "peki", "uygula", "yap", "onayla", "kabul")
# Uzun kökler başından eşleşir ("önerdiğin", "rotayı"); kısa zamirler yalnız TAM kelime olarak:
# "o" kökü "otoparka uç"u da yakalıyordu (kod incelemesi, 9 Aralık) ve bekleyen öneriyi onaylatıyordu.
_ONERI_ATFI = ("oner", "dedigin", "soyledigin", "guvenli", "rota")
_ONERI_ZAMIRI = {"o", "bu", "sen", "onu", "bunu", "oyle", "boyle", "onun", "bunun"}
_HAREKET = {"git", "gider", "gidelim", "gidin", "gitsin", "gidebilir", "gidersin", "uc", "ucar", "ucsun", "ucalim"}
_DOLGU = {"mi", "misin", "misiniz", "musun", "musunuz", "bakalim", "lutfen", "hadi", "haydi", "et", "ediyorum",
          "edelim", "zaman", "simdi", "hemen", "ya", "abi", "ama", "olarak", "gibi"}
# Olumsuz söz varsa onay değildir ("uygulama", "önerdiğin rotaya gitme").
_OLUMSUZ = {"hayir", "degil", "istemiyorum", "istemem", "yapma", "yapmayalim", "yapmasin", "uygulama",
            "uygulamayalim", "uygulanmasin", "gitme", "gitmesin", "gitmeyelim", "olmaz", "yanlis", "yok"}


def _sade_kelimeler(metin: str) -> list[str]:
    sade = (metin.replace("İ", "i").replace("I", "ı").lower()
            .translate(str.maketrans("çğıöşü", "cgiosu")))
    for isaret in ",.!?;:'\"":
        sade = sade.replace(isaret, " ")
    return sade.split()


def oneriye_gonderme(metin: str) -> bool:
    """Cümle açıkça bir öneriye mi gönderme yapıyor ("uygula", "yapar mısın", "önerdiğin rota")?
    Yalın "evet / tamam / olur" sayılmaz: bunlar başka bir şeye cevap ya da "anladım" olabilir."""
    return any(k.startswith(("uygula", "yap", "onayla", "kabul", "oner", "dedigin", "soyledigin", "guvenli", "rota"))
               for k in _sade_kelimeler(metin))


def _sonraki_eki(sonraki: tuple[Komut, ...]) -> str:
    """Uygulanan önerinin devamı için cevap eki: "; ardından 1 ayak daha (dolaşan rota), varınca inilecek."."""
    ayak = sum(not isinstance(k, In) for k in sonraki)
    inis = bool(sonraki) and isinstance(sonraki[-1], In)
    if ayak and inis:
        return f"; ardından {ayak} ayak daha (dolaşan rota), varınca inilecek."
    if ayak:
        return f"; ardından {ayak} ayak daha (dolaşan rota)."
    return "; varınca inilecek." if inis else "."


def onay_cevabi(metin: str) -> bool | None:
    """'evet' -> True, 'hayır' -> False, başka bir şey -> None.

    Öneriye gönderme yapan kısa cümleler de onaydır: "yapar mısın", "önerdiğin rotaya gider misin",
    "dediğin gibi yap", "güvenli rotayı uygula". Olumsuzu ("uygulama", "önerdiğin rotaya gitme") ret.
    Başka bir şey içeren cümle ("evet ama kuleye git") None döner: normal yoldan anlaşılır.
    """
    kelimeler = _sade_kelimeler(metin)
    sade = " ".join(kelimeler)
    if sade in _EVET:
        return True
    if sade in _HAYIR:
        return False
    if not kelimeler:
        return None
    onay = atif = hareket = False
    for k in kelimeler:
        if k in _DOLGU:
            continue
        if k in _OLUMSUZ:
            continue
        if k.startswith(_ONAY_KOKLERI):
            onay = True
        elif k.startswith(_ONERI_ATFI) or k in _ONERI_ZAMIRI:
            atif = True
        elif k in _HAREKET:                                # git, gider, gidelim, uç, uçar...
            hareket = True
        else:
            return None                                    # tanınmayan kelime: başka bir komut olabilir
    olumsuz = any(k in _OLUMSUZ for k in kelimeler)
    if olumsuz and not (onay or atif or hareket):          # yalnız "uygulama", "yapma"
        return False
    if not (onay or atif):                                 # yalnız "git" gibi bir şey: öneriye gönderme yok
        return None
    if hareket and not atif:                               # "yap git" gibi belirsiz: modele kalsın
        return None
    if olumsuz:
        return False if (atif or onay) else None
    return True


ONERI_YOK = "Şu an onay bekleyen bir öneri yok. Ne yapmamı istediğinizi söyleyin."
ACIK_SORU_OMRU_S = 60.0  # pilot bu süre içinde cevap vermezse soru unutulur


# Görev olaylarında aracın "evde" sayılacağı uzaklık (eve varış ile yolda iniş ayrımı).
_EVDE_SAYILAN_M = 5.0

class YanitTuru(str, Enum):
    UYGULANDI = "uygulandi"        # komut araca uygulandı
    REDDEDILDI = "reddedildi"      # güvenlik katmanı ya da araç reddetti
    ANLASILAMADI = "anlasilamadi"  # cümle komuta çevrilemedi
    SORU = "soru"                  # model pilota soru soruyor (netlestir)
    MODEL_REDDI = "model_reddi"    # model isteği kendisi reddetti (reddet)
    BILGI = "bilgi"                # durum bilgisi


@dataclass(frozen=True)
class YoneticiYaniti:
    tur: YanitTuru
    mesaj: str
    komut: Komut | None = None
    karar: Karar | None = None

    @property
    def basarili(self) -> bool:
        return self.tur in (YanitTuru.UYGULANDI, YanitTuru.BILGI)

    @property
    def alternatif(self) -> str | None:
        return self.karar.alternatif if self.karar else None


class UcusYoneticisi:
    def __init__(
        self,
        arac: Arac,
        guvenlik: GuvenlikKatmani,
        anlayici: KomutAnlayici | None = None,
    ) -> None:
        self.arac = arac
        self.guvenlik = guvenlik
        self.anlayici = anlayici
        self.aktif_gorev: Komut | None = None
        self.bekleyen_gorev: Komut | None = None
        # Deney kaydı (TASARIM.md parça [9]): bellekte tutulur; kaydedici verilirse
        # her olay ayrıca dosyaya (JSONL) yazılır (iha_asistani.kayit).
        self.olaylar: list[dict[str, Any]] = []
        self.kaydedici: Any = None
        # Pilota sorulan ve cevabı beklenen soru (ör. "kalk" -> "Kaç metreye kalkayım?").
        self._acik_soru: AcikSoru | None = None
        # "kalk" deyip yükseklik söylenmezse kullanılacak yükseklik (None: sorulur).
        self.varsayilan_kalkis_m: float | None = None
        # Güvenliğin reddettiği komutun düzeltilmiş hâli; pilot "evet" derse uygulanır.
        self._bekleyen_oneri: Komut | None = None
        self._bekleyen_oneri_sonraki: tuple[Komut, ...] = ()
        self._bekleyen_oneri_hedefi: Komut | None = None  # reddedilen asıl komut (haritada kırmızı)
        self._bekleyen_oneri_zamani_s = 0.0
        # Kabul edilmiş çok ayaklı rotanın (G4 dolaşma) kalan ayakları. Araç bir ayağı bitirip
        # beklemeye geçince sıradaki ayak verilir; her ayak yine güvenlik denetiminden geçer.
        self.rota_kalan: list[Komut] = []
        self._acik_soru_zamani_s = 0.0
        # Hava bilgisi canlı ölçüm mü (Open-Meteo) yoksa elle / deney panelinden mi? (Sunucu ayarlar.)
        self.hava_canli = False
        # Görev olayları ("hedefe varıldı" gibi): aracın mod değişiminden çıkarılır.
        self._onceki_mod: Mod = self.arac.durum.mod
        self._son_gorev: Komut | None = None
        self._irtifa_hedefi: float | None = None
        self._gorev_olaylari: list[dict[str, Any]] = []

    # ---------------------------------------------------------------- girişler

    def metin_isle(self, metin: str) -> YoneticiYaniti:
        """Pilotun cümlesini anlar ve işler."""
        if self.anlayici is None:
            raise RuntimeError("Komut anlayıcı verilmedi.")
        oneri_yaniti = self.oneri_cevabi(metin)
        if oneri_yaniti is not None:
            return oneri_yaniti
        onceki = self.acik_soru()
        anlama = self.anlayici.anla(metin, self.arac.durum, onceki, self.varsayilan_kalkis_m)
        return self.anlasilmis_metni_isle(metin, anlama, onceki=onceki)

    def bekleyen_oneri(self) -> Komut | None:
        """Pilotun onayını bekleyen öneri; 60 saniyeden eskiyse unutulur."""
        if self._bekleyen_oneri is not None and (
                self.arac.durum.zaman_s - self._bekleyen_oneri_zamani_s > ACIK_SORU_OMRU_S):
            self._oneriyi_unut()
        return self._bekleyen_oneri

    def bekleyen_oneri_rotasi(self) -> tuple[Komut, Komut | None, tuple[Komut, ...]] | None:
        """(önerilen ilk komut, reddedilen asıl komut, sonraki ayaklar); öneri yoksa None."""
        oneri = self.bekleyen_oneri()
        if oneri is None:
            return None
        return oneri, self._bekleyen_oneri_hedefi, self._bekleyen_oneri_sonraki

    def _oneriyi_unut(self) -> None:
        self._bekleyen_oneri = None
        self._bekleyen_oneri_sonraki = ()
        self._bekleyen_oneri_hedefi = None

    def oneri_cevabi(self, metin: str, giris: dict[str, Any] | None = None) -> YoneticiYaniti | None:
        """Bekleyen bir öneri varken "evet" / "hayır" cevabını modele sormadan işler.

        Onay sözü değilse None döner (cümle normal yoldan anlaşılır, öneri düşer).
        """
        oneri = self.bekleyen_oneri()
        if oneri is None:
            # Öneri yokken "uygula / önerdiğin rotaya git" (4 Aralık: model "Ne komut vermek istiyorsunuz?"
            # diye sordu). Sistem az önce soru sorduysa "evet" o sorunun cevabı olabilir: modele bırakılır.
            cevap = onay_cevabi(metin)
            if cevap is None or not oneriye_gonderme(metin) or self.acik_soru() is not None:
                return None
            yanit = YoneticiYaniti(YanitTuru.BILGI, ONERI_YOK if cevap else "Tamam.")
            self._kaydet(yanit, metin=metin, giris=giris or {"tur": "yazi"}, anlama_ek={"oneri_cevabi": "oneri_yok"})
            return yanit
        cevap = onay_cevabi(metin)
        sonraki = self._bekleyen_oneri_sonraki
        self._oneriyi_unut()
        if cevap is None:
            return None  # pilot başka bir şey söyledi: öneri geçersiz
        if cevap:
            yanit = self._komutu_isle(oneri)  # yine güvenlik denetiminden geçer
            if yanit.tur == YanitTuru.UYGULANDI:
                # Pilot neyi onayladığını görsün (15 Aralık: düğmeye basıp hızın 10 olduğunu sonradan fark etti).
                yanit = dataclasses.replace(yanit, mesaj="Öneri uygulandı: " + yanit.mesaj[:1].lower() + yanit.mesaj[1:])
            if yanit.tur == YanitTuru.UYGULANDI and sonraki:
                self.rota_kalan = list(sonraki)
                yanit = dataclasses.replace(yanit, mesaj=yanit.mesaj.rstrip(".") + _sonraki_eki(sonraki))
            elif yanit.tur == YanitTuru.REDDEDILDI:
                # Durum değişmiş olabilir (16 Aralık: G12 önerisi verilirken araç kalabalığın içindeydi, "evet"
                # gelene kadar izleyici dışarı çıkardı; parka düz yol artık bölgeden geçiyordu). Yeni öneri
                # saklanır ve eski önerinin devamı (ör. "varınca in") kaybolmaz.
                self._oneri_sakla(yanit)
                if self._bekleyen_oneri is not None and sonraki:
                    self._bekleyen_oneri_sonraki = (*self._bekleyen_oneri_sonraki, *sonraki)
        else:
            yanit = YoneticiYaniti(YanitTuru.BILGI, "Tamam, öneri uygulanmadı.")
        self._kaydet(yanit, metin=metin, giris=giris or {"tur": "yazi"},
                     anlama_ek={"oneri_cevabi": "evet" if cevap else "hayir"})
        return yanit

    def donus_hedefi(self) -> tuple[Nokta, str | None]:
        """"Eve dön" denince aracın şu an gerçekten gideceği yer ve adı (ev ise ad None).

        ArduPilot (SITL) evle güvenli iniş noktalarından en yakınına döner; basit simülatör
        her zaman eve döner. Pilota "eve dönülüyor" deyip aracın parka gitmesi yanıltıcıdır.
        """
        if not getattr(self.arac, "toplanma_noktalarina_doner", False):
            return EV_NOKTASI, None
        d = self.arac.durum
        konum = Nokta(x=d.x_m, y=d.y_m)
        adaylar = [EV_NOKTASI, *self.guvenlik.baglam.guvenli_inis_noktalari]
        en_yakin = min(adaylar, key=lambda n: math.hypot(n.x - konum.x, n.y - konum.y))
        if en_yakin == EV_NOKTASI:
            return EV_NOKTASI, None
        return en_yakin, self._nokta_adi(en_yakin)

    def _nokta_adi(self, n: Nokta) -> str:
        for ad, p in self.guvenlik.baglam.noktalar.items():
            if math.hypot(p.x - n.x, p.y - n.y) < 1.0:
                return f"{ad} ({n.x:.0f}, {n.y:.0f})"
        return f"({n.x:.0f}, {n.y:.0f})"

    def donus_metni(self) -> str:
        """İzleyici mesajları için: "Eve dönülüyor" ya da gerçek dönüş yeri."""
        _, ad = self.donus_hedefi()
        if ad is None:
            return "Eve dönülüyor"
        return f"Eve dönüş: ev daha uzakta; otopilot en yakın güvenli iniş noktasına gidip inecek: {ad}"

    def acik_soru(self) -> AcikSoru | None:
        """Cevabı beklenen soru; 60 saniyeden eskiyse unutulur."""
        if self._acik_soru is None:
            return None
        if self.arac.durum.zaman_s - self._acik_soru_zamani_s > ACIK_SORU_OMRU_S:
            self._acik_soru = None
        return self._acik_soru

    def anlasilmis_metni_isle(
        self, metin: str, anlama: AnlamaSonucu, giris: dict[str, Any] | None = None,
        onceki: AcikSoru | None = None,
    ) -> YoneticiYaniti:
        """Önceden anlaşılmış cümleyi işler.

        Web arayüzü, modelin yavaş cevabını beklerken simülatörü kilitlememek için
        anlamayı ayrı yapar, sonucu buraya verir.

        giris: cümlenin nasıl geldiği, ör. {"tur": "ses", "guven": 0.91, "sure_s": 1.8}
        (deneyler için kayda yazılır; D1'de yazılı ve sesli komutlar ayrı ölçülür).
        """
        if anlama.komut is None:
            yanit = YoneticiYaniti(YanitTuru.ANLASILAMADI, anlama.mesaj or ANLASILAMADI)
        else:
            yanit = self._komutu_isle(anlama.komut)
            if anlama.varsayilan_kullanildi and yanit.tur == YanitTuru.UYGULANDI:
                yanit = dataclasses.replace(
                    yanit, mesaj=yanit.mesaj.rstrip(".") + " (yükseklik söylenmedi, varsayılan kullanıldı).")
        self._oneri_sakla(yanit)
        if yanit.tur == YanitTuru.SORU:
            # Soru üst üste sorulursa cümleler birikir: "kalk" + "hmm" -> "kalk hmm".
            cumle = f"{onceki.cumle} {metin}" if onceki is not None else metin
            self._acik_soru = AcikSoru(cumle=cumle, soru=yanit.mesaj)
            self._acik_soru_zamani_s = self.arac.durum.zaman_s
        else:
            self._acik_soru = None
        self._kaydet(yanit, metin=metin, model=anlama.model, sure_s=anlama.sure_s, ham=anlama.ham_cikti,
                     giris=giris or {"tur": "yazi"},
                     anlama_ek={"kanit_notu": anlama.kanit_notu, "duzeltme_notu": anlama.duzeltme_notu,
                                "yedege_gecildi": anlama.yedege_gecildi,
                                "yedek_nedeni": anlama.yedek_nedeni,
                                "varsayilan_kullanildi": anlama.varsayilan_kullanildi,
                                "hizli_yol": anlama.hizli_yol})
        return yanit

    def komut_isle(self, komut: Komut) -> YoneticiYaniti:
        """Hazır bir komutu işler (ör. haritaya tıklama, testler)."""
        yanit = self._komutu_isle(komut)
        self._oneri_sakla(yanit)
        self._kaydet(yanit)
        return yanit

    def otomatik_isle(
        self, komut: Komut, neden: str, kurallar: tuple[str, ...] = ("G3", "G4", "G8", "G10")
    ) -> YoneticiYaniti:
        """Sürekli izleyicinin (S1–S5) kendi başına verdiği komut.

        Otomatik eylemler acil durumda verilir; bu yüzden yalnızca verilen kurallar
        uygulanır. Örneğin pil zaten azken güvenli iniş noktasına giderken G5 (pil
        yetiyor mu) atlanır, ama yasak bölgeye girmeme (G3, G4) hâlâ geçerlidir.
        """
        yanit = self._komutu_isle(komut, kurallar=kurallar)
        self._kaydet(yanit, metin=neden, kaynak="izleyici")
        return yanit

    def adim(self, dt_s: float) -> None:
        """Zamanı ilerletir, görev olaylarını çıkarır ve biten görevi temizler."""
        self.arac.adim(dt_s)
        self._gorev_olaylarini_bul()
        self._gorev_bitti_mi()
        self._rotayi_ilerlet()

    def _rotayi_ilerlet(self) -> None:
        """Çok ayaklı rotada araç bir ayağı bitirip beklemeye geçtiyse sıradaki ayağı verir.
        Duraklatılmışsa (dur) beklenir; ayak reddedilirse rota bırakılır ve pilota bildirilir."""
        if not self.rota_kalan:
            return
        d = self.arac.durum
        if (d.mod != Mod.BEKLE or self.aktif_gorev is not None or self.bekleyen_gorev is not None
                or self.arac.bekleyen_gorev_var):
            return
        ayak = self.rota_kalan.pop(0)
        kalan = self.rota_kalan
        self.rota_kalan = []                      # _komutu_isle rotayı silmesin
        yanit = self._komutu_isle(ayak)
        self.rota_kalan = kalan if yanit.tur == YanitTuru.UYGULANDI else []
        self._kaydet(yanit, metin="Dolaşan rotanın sıradaki ayağı", kaynak="rota")
        if yanit.tur != YanitTuru.UYGULANDI:
            self._gorev_olayi("rota_durdu", f"Dolaşan rota durdu: {yanit.mesaj}")

    def gorev_olaylarini_al(self) -> list[dict[str, Any]]:
        """Son çağrıdan beri oluşan görev olayları (ör. "Hedefe varıldı"); listeyi boşaltır."""
        olaylar, self._gorev_olaylari = self._gorev_olaylari, []
        return olaylar

    def _gorev_olaylarini_bul(self) -> None:
        """Aracın kendi ilerleyişiyle oluşan mod değişimlerini pilota bildirilecek olaylara çevirir.

        Komutla olan değişimler (ör. "dur" ile GIT -> BEKLE) varış sayılmaz: her komuttan
        sonra önceki mod güncellenir (bkz. _kaydet).
        """
        d = self.arac.durum
        onceki, simdi = self._onceki_mod, d.mod
        self._onceki_mod = simdi
        gorev = self.aktif_gorev or self._son_gorev
        evde = math.hypot(d.x_m, d.y_m) < _EVDE_SAYILAN_M
        # Ev değil de güvenli iniş noktasına dönüldüyse (ArduPilot RTL) onun adı.
        donus_yeri = None
        if not evde and getattr(self.arac, "toplanma_noktalarina_doner", False):
            for n in self.guvenlik.baglam.guvenli_inis_noktalari:
                if math.hypot(d.x_m - n.x, d.y_m - n.y) < _EVDE_SAYILAN_M:
                    donus_yeri = self._nokta_adi(n)
        if onceki != simdi:
            if onceki == Mod.KALKIS and simdi == Mod.BEKLE:
                self._gorev_olayi("kalkis_tamam", f"Kalkış tamamlandı: {d.irtifa_m:.0f} m'de bekliyor.")
            elif onceki == Mod.GIT and simdi == Mod.BEKLE and not self.arac.bekleyen_gorev_var:
                yer = f": {gorev.nokta_adi}" if isinstance(gorev, Git) and gorev.nokta_adi else ""
                if self.rota_kalan and self.aktif_gorev is not None:
                    # Sırada yalnız iniş kaldıysa "dolaşan rotaya devam" yanıltır (16 Aralık).
                    devam = ("iniliyor" if all(isinstance(k, In) for k in self.rota_kalan)
                             else "dolaşan rotaya devam ediliyor")
                    self._gorev_olayi("ara_noktaya_varildi",
                                      f"Ara noktaya varıldı ({d.x_m:.0f}, {d.y_m:.0f}); {devam}.")
                else:
                    self._gorev_olayi("hedefe_varildi",
                                      f"Hedefe varıldı{yer} ({d.x_m:.0f}, {d.y_m:.0f}). Bekliyor.")
            elif onceki == Mod.EVE_DON and simdi == Mod.INIS and evde:
                self._gorev_olayi("eve_varildi", "Eve varıldı, iniliyor.")
            elif onceki == Mod.EVE_DON and simdi == Mod.INIS and donus_yeri is not None:
                self._gorev_olayi("inis_noktasina_varildi",
                                  f"Eve dönüş: güvenli iniş noktasına varıldı: {donus_yeri}. İniliyor.")
            elif onceki in (Mod.INIS, Mod.EVE_DON) and simdi == Mod.YERDE:
                donuste = onceki == Mod.EVE_DON or isinstance(gorev, EveDon)
                if donuste and evde:
                    mesaj = "Eve dönüş ve iniş tamamlandı, araç yerde."
                elif donuste and donus_yeri is not None:
                    mesaj = f"Güvenli iniş noktasına dönüş ve iniş tamamlandı: {donus_yeri}. Araç yerde."
                else:
                    mesaj = "İniş tamamlandı, araç yerde."
                self._gorev_olayi("inis_tamam", mesaj)
                self._irtifa_hedefi = None
            elif simdi == Mod.EVE_DON and onceki in (Mod.BEKLE, Mod.GIT, Mod.KALKIS):
                # Komut olmadan eve dönüşe geçti: otopilotun kendi kararı (ör. bağlantı koptu, O3).
                self._gorev_olayi("kendi_eve_donuyor", "Araç kendi başına eve dönüşe geçti.")
            elif simdi == Mod.INIS and onceki in (Mod.BEKLE, Mod.GIT, Mod.KALKIS, Mod.EVE_DON):
                # Komut olmadan inişe geçti (ör. bağlantı koptu: otopilot olduğu yere iner, O3).
                self._gorev_olayi("kendi_iniyor", "Araç kendi başına inişe geçti.")
        if self._irtifa_hedefi is not None and d.havada and abs(d.irtifa_m - self._irtifa_hedefi) < 0.5:
            self._gorev_olayi("irtifaya_ulasildi", f"{self._irtifa_hedefi:.0f} metreye ulaşıldı.")
            self._irtifa_hedefi = None
        if self.aktif_gorev is not None:
            self._son_gorev = self.aktif_gorev

    def _gorev_olayi(self, olay: str, mesaj: str) -> None:
        self._gorev_olaylari.append({"olay": olay, "mesaj": mesaj, "zaman_s": round(self.arac.durum.zaman_s, 2)})

    def calistir(self, sure_s: float, dt_s: float = 0.1) -> None:
        kalan = sure_s
        while kalan > 1e-9:
            adim = min(dt_s, kalan)
            self.adim(adim)
            kalan -= adim

    # ---------------------------------------------------------------- iç işler

    def _komutu_isle(self, komut: Komut, kurallar: tuple[str, ...] | None = None) -> YoneticiYaniti:
        match komut:
            case Netlestir():
                return YoneticiYaniti(YanitTuru.SORU, komut.soru, komut)
            case Reddet():
                return YoneticiYaniti(YanitTuru.MODEL_REDDI, komut.gerekce, komut)
            case Durum():
                # Seyir hızı da söylenir: "hızın kaç" sorusunu model durum sorusu sayabiliyor (15 Aralık).
                mesaj = f"{self.arac.durum_metni()} Seyir hızı {_sayi(self.guvenlik.seyir_hizi())} m/s."
                return YoneticiYaniti(YanitTuru.BILGI, mesaj, komut)
            case Bilgi():
                return self._bilgi(komut)
            case Devam():
                return self._devam(komut)
            case Iptal():
                return self._iptal(komut)

        if not isinstance(komut, (Dur, Hiz)):
            self.rota_kalan = []                  # yeni görev: önerilen rotanın kalanı geçersiz
        karar = self.guvenlik.denetle(komut, self.arac.durum)
        if kurallar is not None:
            karar = Karar(tuple(i for i in karar.ihlaller if i.kod in kurallar))
        if not karar.izin:
            return YoneticiYaniti(YanitTuru.REDDEDILDI, karar.mesaj, komut, karar)

        once = self.arac.durum
        once_mod, evin_ustunde = once.mod, math.hypot(once.x_m, once.y_m) < _EVIN_USTU_M
        sonuc = self.arac.uygula(self._araca_uygun(komut))
        if not sonuc.basarili:
            return YoneticiYaniti(YanitTuru.REDDEDILDI, sonuc.mesaj, komut, karar)

        if isinstance(komut, Hiz):
            # Hız görev değildir: yürüyen görev yeni hızla sürer. Pil, rüzgâr ve süre hesapları
            # (G5, S1, S2, ekran) bundan sonra bu hızla yapılır.
            self.guvenlik.baglam.seyir_hizi_m_s = komut.hiz_m_s
        elif isinstance(komut, Dur):
            if self.aktif_gorev is not None:
                self.bekleyen_gorev = self.aktif_gorev
            self.aktif_gorev = None
        elif isinstance(komut, _GOREVLER):
            self.aktif_gorev = komut
            self.bekleyen_gorev = None
        mesaj = sonuc.mesaj
        if isinstance(komut, EveDon) and self.donus_hedefi()[1] is not None:
            mesaj = self.donus_metni() + "."
        elif isinstance(komut, EveDon) and evin_ustunde:
            # 12 Aralık: araç evin üstündeyken "Eve dönülüyor; varınca inilecek" uzaktaymış gibi duruyordu.
            mesaj = ("Araç zaten iniyor, evin üstünde." if once_mod == Mod.INIS
                     else f"Araç zaten evin üstünde ({once.irtifa_m:.0f} m); iniş başlıyor.")
        return YoneticiYaniti(YanitTuru.UYGULANDI, mesaj, komut, karar)

    def oneri_birak(self, ilk: Komut, sonraki: tuple[Komut, ...], hedef: Komut | None) -> None:
        """İzleyicinin önerisi (S4: rotaya yeni bölge açıldı, dolaşan rota): pilot "evet" derse uygulanır.

        16 Aralık: uyarı "dolaşan rota öneriyorum" diyordu ama öneri saklanmıyordu; pilot "olur" deyince
        model "Ne yapmamı istiyorsunuz?" diye sordu. Ayaklar yine sırası gelince güvenlikten geçer."""
        self._bekleyen_oneri = ilk
        self._bekleyen_oneri_sonraki = tuple(sonraki)
        self._bekleyen_oneri_hedefi = hedef
        self._bekleyen_oneri_zamani_s = self.arac.durum.zaman_s

    def _oneri_sakla(self, yanit: YoneticiYaniti) -> None:
        # Öneri iki yerden gelir: güvenliğin reddettiği komutun düzeltilmiş hâli ya da bilgi cevabı
        # (güvenli iniş noktası: "oraya gidip ineyim mi?").
        oneri = (yanit.karar.oneri_komutu if (yanit.tur in (YanitTuru.REDDEDILDI, YanitTuru.BILGI) and yanit.karar)
                 else None)
        self._bekleyen_oneri = oneri
        self._bekleyen_oneri_sonraki = yanit.karar.oneri_sonraki if oneri is not None else ()
        self._bekleyen_oneri_hedefi = (yanit.komut if oneri is not None and yanit.tur == YanitTuru.REDDEDILDI
                                       else None)
        self._bekleyen_oneri_zamani_s = self.arac.durum.zaman_s

    # ------------------------------------------------ bilgi cevapları (C yolu, 12 Aralık)
    # Model yalnız konuyu seçti; cevap, sayılar ve "uygun mu" kararı burada gerçek veriden kurulur.

    def _bilgi(self, komut: Bilgi) -> YoneticiYaniti:
        a, b = self.guvenlik.ayarlar, self.guvenlik.baglam
        match komut.konu:
            case "hava":
                mesaj = self._hava_cevabi()
            case "hiz":
                # Sayısız hız isteği ("hızlan", "yavaşla") ya da hız sorusu: sayı uydurulmaz, sorulur.
                mesaj = (f"Seyir hızı şu an {_sayi(self.guvenlik.seyir_hizi())} m/s. "
                         f"{_sayi(a.asgari_hiz_m_s)} ile {_sayi(a.azami_hiz_m_s)} m/s arasında bir hız söyleyin, "
                         "örneğin 'hızını 8 m/s yap'. Durmak için 'dur' diyebilirsiniz.")
            case "goreli_yon":
                mesaj = ("Aracın önüne ya da sağına göre yön kullanamıyorum. Pusula yönü söyleyin, "
                         "örneğin '50 metre kuzeye git' ya da haritada bir yere tıklayın.")
            case "engel":
                mesaj = ("Bina, ağaç ve elektrik hattı verim yok; bu engelleri göremiyorum. Yalnız haritadaki "
                         "yasak bölgeleri ve kalabalık alanları biliyorum. Engellerin yakınında yüksekliği "
                         f"artırabilirsiniz (sınır {_sayi(a.azami_irtifa_m)} m).")
            case "kalabalik":
                adlar = [z.tanim() for z in b.yasak_bolgeler]
                liste = f" Haritada bilinen bölgeler: {', '.join(adlar)}." if adlar else ""
                mesaj = ("Bunu zaten her zaman yapıyorum: rota bir yasak bölgeden ya da kalabalık alandan geçerse "
                         "komutu uygulamam, etrafından dolaşan güvenli bir rota öneririm." + liste)
            case "hava_kosulu":
                mesaj = ("Bunu zaten kendiliğinden yapıyorum. Uçuşta rüzgâr "
                         f"{_sayi(a.ucus_azami_ruzgar_kt)} kt'yi, yağış saatte {_sayi(a.azami_yagis_mm_saat)} mm'yi "
                         f"geçerse ya da görüş {_sayi(a.asgari_gorus_m)} m'nin altına düşerse eve dönerim; rüzgâr "
                         f"{_sayi(a.firtina_ruzgar_kt)} kt'ye çıkarsa olduğum yere inerim. Hava bu sınırların "
                         "dışındayken kalkış da yapılmaz.")
            case "inis_noktasi":
                return self._inis_noktasi_onerisi(komut)
        return YoneticiYaniti(YanitTuru.BILGI, mesaj, komut)

    def _hava_cevabi(self) -> str:
        a, h = self.guvenlik.ayarlar, self.guvenlik.baglam.hava
        kaynak = "canlı ölçüm, Open-Meteo" if self.hava_canli else "elle girilen hava"
        yon = _ESTIGI_YON[round((h.ruzgar_yonu_derece % 360) / 45) % 8]
        gorus = "10 km'den fazla" if h.gorus_m >= 10_000 else f"{_sayi(h.gorus_m)} m"
        olcum = (f"Şu anki hava ({kaynak}): rüzgâr {h.ruzgar_kt:.0f} kt, {yon} esiyor; görüş {gorus}; "
                 f"yağış saatte {_sayi(h.yagis_mm_saat)} mm.")
        asilan = []
        if h.ruzgar_kt > a.ucus_azami_ruzgar_kt:
            asilan.append(f"rüzgâr sınırı {_sayi(a.ucus_azami_ruzgar_kt)} kt")
        if h.gorus_m < a.asgari_gorus_m:
            asilan.append(f"görüş en az {_sayi(a.asgari_gorus_m)} m olmalı")
        if h.yagis_mm_saat > a.azami_yagis_mm_saat:
            asilan.append(f"yağış sınırı saatte {_sayi(a.azami_yagis_mm_saat)} mm")
        karar = (f"Uçuşa uygun değil: {', '.join(asilan)}." if asilan
                 else "Uçuşa uygun: rüzgâr, görüş ve yağış sınırların içinde.")
        return f"{olcum} {karar} Hava tahmini yok, yalnız şu anki ölçümü biliyorum."

    def _inis_noktasi_onerisi(self, komut: Bilgi) -> YoneticiYaniti:
        b, d = self.guvenlik.baglam, self.arac.durum
        if not b.guvenli_inis_noktalari:
            return YoneticiYaniti(YanitTuru.BILGI, "Tanımlı bir güvenli iniş noktası yok. Eve dönebilir ('eve dön') "
                                  "ya da olduğum yere inebilirim ('in').", komut)
        if not d.havada:
            adlar = ", ".join(self._nokta_adi(n) for n in b.guvenli_inis_noktalari)
            return YoneticiYaniti(YanitTuru.BILGI, f"Araç yerde. Tanımlı güvenli iniş noktaları: {adlar}.", komut)
        konum = Nokta(x=d.x_m, y=d.y_m)
        n = self.guvenlik.ulasilabilir_inis_noktasi(konum, d.pil_yuzde)
        if n is None:
            return YoneticiYaniti(YanitTuru.BILGI, "Şu an ulaşabileceğim güvenli iniş noktası yok (rota yasak bölgeden "
                                  "geçiyor ya da pil yetmiyor). Eve dönebilir ya da olduğum yere inebilirim.", komut)
        uzak = math.hypot(n.x - konum.x, n.y - konum.y)
        if uzak < _EVIN_USTU_M:
            return YoneticiYaniti(YanitTuru.BILGI, f"Zaten güvenli iniş noktasının üstündeyim: {self._nokta_adi(n)}. "
                                  "İnmek için 'in' deyin.", komut)
        mesaj = (f"En yakın güvenli iniş noktası: {self._nokta_adi(n)}, {_sayi(uzak)} m uzakta. Rota yasak "
                 "bölgeden geçmiyor, pil yetiyor. Oraya gidip ineyim mi? (evet / hayır)")
        return YoneticiYaniti(YanitTuru.BILGI, mesaj, komut, Karar(oneri_komutu=Git(hedef=n), oneri_sonraki=(In(),)))

    def _devam(self, komut: Devam) -> YoneticiYaniti:
        g8 = self.guvenlik.denetle(komut, self.arac.durum)
        if not g8.izin:
            return YoneticiYaniti(YanitTuru.REDDEDILDI, g8.mesaj, komut, g8)
        if self.bekleyen_gorev is None:
            return YoneticiYaniti(YanitTuru.REDDEDILDI, "Devam edilecek bir görev yok.", komut)

        # Yarım kalan görevi şimdiki koşullarla yeniden denetle.
        karar = self.guvenlik.denetle(self._kalan_is(self.bekleyen_gorev), self.arac.durum)
        if not karar.izin:
            return YoneticiYaniti(
                YanitTuru.REDDEDILDI,
                f"Bekleyen görev artık güvenli değil: {karar.mesaj}",
                komut,
                karar,
            )
        sonuc = self.arac.uygula(Devam())
        if not sonuc.basarili:
            return YoneticiYaniti(YanitTuru.REDDEDILDI, sonuc.mesaj, komut, karar)
        self.aktif_gorev, self.bekleyen_gorev = self.bekleyen_gorev, None
        return YoneticiYaniti(YanitTuru.UYGULANDI, sonuc.mesaj, komut, karar)

    def _iptal(self, komut: Iptal) -> YoneticiYaniti:
        karar = self.guvenlik.denetle(komut, self.arac.durum)
        if not karar.izin:
            return YoneticiYaniti(YanitTuru.REDDEDILDI, karar.mesaj, komut, karar)
        sonuc = self.arac.uygula(komut)
        if not sonuc.basarili:
            return YoneticiYaniti(YanitTuru.REDDEDILDI, sonuc.mesaj, komut, karar)
        self.aktif_gorev = self.bekleyen_gorev = None
        self.rota_kalan = []
        return YoneticiYaniti(YanitTuru.UYGULANDI, sonuc.mesaj, komut, karar)

    def _kalan_is(self, gorev: Komut) -> Komut:
        """Bekleyen görevin 'kalan kısmı'nı denetlenebilir bir komut olarak verir.

        Yarıda kalan kalkış, araç zaten havada olduğu için 'o irtifaya yüksel' olarak
        denetlenir. Git, aracın ŞU ANKİ konumundan hedefe yeniden denetlenir.
        """
        if isinstance(gorev, Kalk):
            return Yuksel(hedef_irtifa_m=gorev.irtifa_m)
        return gorev

    def _araca_uygun(self, komut: Komut) -> Komut:
        """Adlı noktayı koordinata çevirir; noktaların tek kaynağı güvenlik bağlamıdır."""
        if isinstance(komut, Git) and komut.nokta_adi is not None:
            hedef = self.guvenlik.baglam.noktalar[komut.nokta_adi.strip()]
            return Git(hedef=hedef, irtifa_m=komut.irtifa_m)
        return komut

    def _gorev_bitti_mi(self) -> None:
        if self.aktif_gorev is None:
            return
        if self.arac.durum.mod in (Mod.BEKLE, Mod.YERDE) and not self.arac.bekleyen_gorev_var:
            self.aktif_gorev = None

    def _kaydet(
        self,
        yanit: YoneticiYaniti,
        metin: str | None = None,
        model: str | None = None,
        sure_s: float | None = None,
        ham: str | None = None,
        kaynak: str = "pilot",
        giris: dict[str, Any] | None = None,
        anlama_ek: dict[str, Any] | None = None,
    ) -> None:
        # Komutla olan mod değişimi bir "varış" değildir; görev olayı çıkarılırken karışmasın.
        self._onceki_mod = self.arac.durum.mod
        if yanit.tur == YanitTuru.UYGULANDI and yanit.komut is not None:
            if isinstance(yanit.komut, (Yuksel, Alcal)):
                self._irtifa_hedefi = self.arac.durum.hedef_irtifa_m
            elif isinstance(yanit.komut, (Kalk, Git, EveDon, In)):
                self._irtifa_hedefi = None  # kendi olayını ayrıca verir
        self.olaylar.append({
            **(anlama_ek or {}),
            "zaman_s": self.arac.durum.zaman_s,
            "kaynak": kaynak,
            "giris": giris,
            "metin": metin,
            "model": model,
            "model_sure_s": sure_s,
            "ham_cikti": ham,
            "komut": yanit.komut.model_dump() if yanit.komut else None,
            "tur": yanit.tur.value,
            "kurallar": list(yanit.karar.kodlar) if yanit.karar else [],
            "mesaj": yanit.mesaj,
        })
        if self.kaydedici is not None:
            satir = dict(self.olaylar[-1])
            satir["sonuc"] = satir.pop("tur")  # "tur" satır türü için ayrılmış
            satir["sim_zaman_s"] = round(satir.pop("zaman_s"), 2)
            self.kaydedici.yaz("komut", **satir)
