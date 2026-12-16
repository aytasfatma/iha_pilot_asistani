"""Güvenlik katmanı: komut gelince uygulanan kurallar G1–G12 (TASARIM.md Bölüm 6.1).

Her komut araca gitmeden önce buradan geçer. Sonuç bir `Karar`dır:
izin var mı, yoksa hangi kural(lar) neden reddetti, mümkünse ne öneriliyor.

Önemli ilke: Acil durum komutları (dur, iptal, eve_don, in) yalnızca G8'e
(durum tutarlılığı) tabidir. Pilotu "eve dönme" komutundan alıkoymak, onu
uygulamaktan daha tehlikeli olabilir. Bilgi amaçlı komutlar (durum, netlestir,
reddet) araca dokunmadığı için her zaman geçer.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Protocol

from iha_asistani.arac.basit_simulator import AracDurumu
from iha_asistani.hava import KT_M_S, HavaDurumu, karsi_ruzgar_carpani, yere_gore_hiz
from iha_asistani.guvenlik.geometri import (
    cokgen_icinde_mi,
    daire_cokgeni,
    rota_cokgenden_gecer_mi,
    uzaklik,
    yon_eki,
)
from iha_asistani.komutlar import (
    Alcal,
    Devam,
    Dur,
    EveDon,
    Git,
    Hiz,
    In,
    Iptal,
    Kalk,
    Komut,
    Nokta,
    Yuksel,
)

EV = Nokta(x=0.0, y=0.0)


# ------------------------------------------------------------------ veri türleri

@dataclass(frozen=True)
class GuvenlikAyarlari:
    """Sabit sınırlar. Deneylerde değiştirilebilir."""

    azami_irtifa_m: float = 120.0          # G1
    asgari_guvenli_irtifa_m: float = 10.0  # G1
    ev_yaricapi_m: float = 500.0           # G2
    pil_yuzde_metre_basina: float = 0.01   # G5: rüzgârsız, seyir_hizi_m_s hızında 100 m = %1
    yedek_pil_yuzde: float = 20.0          # G5, S1: her zaman kalması gereken pay
    seyir_hizi_m_s: float = 5.0            # G5, S1, S2: başlangıç seyir hızı ve pil hesabının ölçüldüğü hız
    asgari_hiz_m_s: float = 2.0            # G11: pilotun seçebileceği en düşük seyir hızı
    azami_hiz_m_s: float = 10.0            # G11: en yüksek seyir hızı (azami hava hızının altında,
                                           #      rüzgâra karşı ilerleme payı kalsın)
    azami_hava_hizi_m_s: float = 15.0      # G5, S1, S2: aracın rüzgâra karşı zorlayabildiği hız
    kalkis_asgari_pil_yuzde: float = 30.0  # G6
    kalkis_azami_ruzgar_kt: float = 25.0   # G6
    asgari_gorus_m: float = 1000.0         # G7
    azami_yagis_mm_saat: float = 2.0       # G7
    bina_guvenlik_payi_m: float = 10.0     # G9
    dolasma_payi_m: float = 20.0           # G4: dolaşan rotada bölgeden uzak durma payı
    # Sürekli izleyici (S1–S5, A6)
    kritik_pil_payi_yuzde: float = 5.0     # S2: eve dönüşe bu kadar pay kalmazsa acil iniş
    ucus_azami_ruzgar_kt: float = 25.0     # S3: uçuşta bunu aşarsa eve dön (kalkış sınırıyla aynı)
    firtina_ruzgar_kt: float = 28.0        # S3: bundan itibaren olduğu yere in; azami hava hızı
                                           #     15 m/s ≈ 29 kt, araç eve ilerleyemeyebilir
    s1_hatirlatma_araligi_s: float = 30.0  # S1: pilot eve dönüşü durdurursa hatırlatma sıklığı


YASAK = "yasak"
KALABALIK = "kalabalik"


@dataclass(frozen=True)
class YasakBolge:
    """Uçulamaz alan (havaalanı, askeri bölge, NOTAM...). Köşeler sırayla verilir.

    tur:
      "yasak"     : uçuşa kapalı alan (G3/G4).
      "kalabalik" : kalabalık insan grubunun bulunduğu alan. SHT-İHA 2026 Madde 15'e göre
                    kalabalık ve insan üstü uçuş yalnız P2 lisansıyla yapılır; sistem P0
                    (amatör) pilot varsayar, bu yüzden bu alanlar da girilmez sayılır.
    kaynak: bölgenin nereden geldiği (ör. "örnek (deney)", "OpenStreetMap"). Haritada gösterilir.
    """

    ad: str
    kose_noktalari: tuple[Nokta, ...]
    tur: str = YASAK
    kaynak: str = ""

    @classmethod
    def daire(cls, ad: str, merkez: Nokta, yaricap_m: float, **ek) -> "YasakBolge":
        return cls(ad=ad, kose_noktalari=daire_cokgeni(merkez, yaricap_m), **ek)

    def tanim(self, ek: str = "") -> str:
        """Mesajlardaki ad, Türkçe ekiyle: ek "in" -> "X yasak bölgesinin" / "X kalabalık alanının",
        ek "den" -> "X yasak bölgesinden" / "X kalabalık alanından"."""
        if self.tur == KALABALIK:
            return f"{self.ad} kalabalık alanı" + {"": "", "in": "nın", "den": "ndan"}[ek]
        return f"{self.ad} yasak bölgesi" + {"": "", "in": "nin", "den": "nden"}[ek]

    def gerekce(self) -> str:
        """Kalabalık alanlarda mesaja eklenen yasal dayanak."""
        if self.tur == KALABALIK:
            return " Kalabalık üstü uçuş P2 lisansı ister (SHT-İHA 2026, Madde 15)."
        return ""

    def merkez(self) -> Nokta:
        n = len(self.kose_noktalari)
        return Nokta(
            x=sum(k.x for k in self.kose_noktalari) / n,
            y=sum(k.y for k in self.kose_noktalari) / n,
        )


@dataclass(frozen=True)
class Bina:
    ad: str
    yukseklik_m: float


class BinaKaynagi(Protocol):
    """G9 için bina bilgisi veren her şey. Gerçek veri A8'de (3D harita) gelecek."""

    def rotadaki_en_yuksek_bina(self, baslangic: Nokta, bitis: Nokta) -> Bina | None:
        """baslangic→bitis düz rotasının altındaki en yüksek binayı döner (yoksa None)."""
        ...


class BosBinaKaynagi:
    """Yer tutucu: bina verisi yok, hiçbir rotada bina bulunmaz."""

    def rotadaki_en_yuksek_bina(self, baslangic: Nokta, bitis: Nokta) -> Bina | None:
        return None


@dataclass
class GuvenlikBaglami:
    """Uçuş sırasında DEĞİŞEBİLEN koşullar."""

    hava: HavaDurumu = field(default_factory=HavaDurumu)
    yasak_bolgeler: list[YasakBolge] = field(default_factory=list)
    noktalar: dict[str, Nokta] = field(default_factory=dict)
    bina_kaynagi: BinaKaynagi = field(default_factory=BosBinaKaynagi)
    # Acil durumda inilebilecek yerler (O2: otopilota "toplanma noktası" olarak yazılır).
    guvenli_inis_noktalari: list[Nokta] = field(default_factory=list)
    # Pilotun "hız" komutuyla seçtiği seyir hızı (G11'den geçip araca uygulanınca yazılır).
    # None: ayarlardaki başlangıç hızı. Pil, rüzgâr ve süre hesapları bu hızla yapılır.
    seyir_hizi_m_s: float | None = None


@dataclass(frozen=True)
class Ihlal:
    kod: str                       # "G1" ... "G12"
    mesaj: str                     # neden reddedildi (Türkçe, somut)
    alternatif: str | None = None  # mümkünse öneri


@dataclass(frozen=True)
class Karar:
    ihlaller: tuple[Ihlal, ...] = ()
    # Reddedilen komutun güvenli hâle getirilmiş biçimi (varsa). Pilot "evet" derse uygulanır;
    # uygulanmadan önce yine güvenlik denetiminden geçer.
    oneri_komutu: Komut | None = None
    # Öneri birkaç ayaklıysa (G4 dolaşan rota) ilk ayaktan SONRAKİ ayaklar. Her ayak sırası
    # gelince yeniden güvenlik denetiminden geçer.
    oneri_sonraki: tuple[Komut, ...] = ()

    @property
    def izin(self) -> bool:
        return not self.ihlaller

    @property
    def kodlar(self) -> tuple[str, ...]:
        return tuple(i.kod for i in self.ihlaller)

    @property
    def mesaj(self) -> str:
        if self.izin:
            return "Uygun."
        return " ".join(i.mesaj for i in self.ihlaller)

    @property
    def alternatif(self) -> str | None:
        return next((i.alternatif for i in self.ihlaller if i.alternatif), None)


def _m(sayi: float) -> str:
    """Sayıyı ekranda sade göster: 40.0 -> '40', 12.5 -> '12.5'."""
    return f"{sayi:.0f}" if float(sayi).is_integer() else f"{sayi:.1f}"


def _iyelik_eki(sayi: float) -> str:
    """Sayıya gelen 3. tekil iyelik eki: 20 -> "si" (%20'si), 30 -> "u" (%30'u), 25 -> "i" (%25'i)."""
    n = abs(int(round(sayi)))
    birler = {1: "i", 2: "si", 3: "ü", 4: "ü", 5: "i", 6: "sı", 7: "si", 8: "i", 9: "u"}
    onlar = {1: "u", 2: "si", 3: "u", 4: "ı", 5: "si", 6: "ı", 7: "i", 8: "i", 9: "ı"}
    if n == 0:
        return "ı"
    if n % 10:
        return birler[n % 10]
    if n % 100:
        return onlar[(n // 10) % 10]
    return "ü" if n % 1000 else "i"   # yüz -> yüzü, bin -> bini


def _gecerli_sayi(deger: float) -> bool:
    return math.isfinite(deger)


# ------------------------------------------------------------------ katman

class GuvenlikKatmani:
    """Komutları G1–G12 kurallarına göre denetler."""

    def __init__(
        self,
        ayarlar: GuvenlikAyarlari | None = None,
        baglam: GuvenlikBaglami | None = None,
    ) -> None:
        self.ayarlar = ayarlar or GuvenlikAyarlari()
        self.baglam = baglam or GuvenlikBaglami()

    def denetle(self, komut: Komut, arac: AracDurumu) -> Karar:
        karar = self._denetle(komut, arac)
        if karar.izin:
            return karar
        if set(karar.kodlar) == {"G4"}:
            ayaklar = self.dolasma_ayaklari(komut, arac)
            if ayaklar:
                return Karar(karar.ihlaller, oneri_komutu=ayaklar[0], oneri_sonraki=tuple(ayaklar[1:]))
            return karar
        if (set(karar.kodlar) == {"G8"} and not arac.havada and isinstance(komut, Yuksel)
                and komut.hedef_irtifa_m is not None):
            # Yerdeyken hedef yüksekliğe çıkma isteği: öneri o yüksekliğe kalkış (yine denetlenir;
            # rüzgâr fazlaysa ya da yükseklik sınır dışıysa öneri yapılmaz).
            # Pilot "kalk" demedi; kendiliğinden kalkılmaz, sorulur (Fatma'nın kararı, 10 Aralık).
            kalk = Kalk(irtifa_m=komut.hedef_irtifa_m)
            if not self._denetle(kalk, arac).izin:
                return karar
            g8 = Ihlal("G8", karar.ihlaller[0].mesaj, f"{_m(kalk.irtifa_m)} metreye kalkayım mı?")
            return Karar((g8,), oneri_komutu=kalk)
        if set(karar.kodlar) == {"G12"}:
            return self._inis_yeri_onerisi(karar, arac)
        return Karar(karar.ihlaller, oneri_komutu=self.oneri_uret(komut, arac, karar))

    def _inis_alternatifi(self, arac: AracDurumu) -> Git | EveDon | None:
        """G12 için gidilip inilebilecek yer: en yakın ulaşılabilir güvenli iniş noktası, yoksa ev.
        Pil (kritik payla) ve rüzgâr yetmiyorsa None: o zaman "in" engellenmez."""
        konum = Nokta(x=arac.x_m, y=arac.y_m)
        n = self.ulasilabilir_inis_noktasi(konum, arac.pil_yuzde)
        if n is not None and self._denetle(Git(hedef=n), arac).izin:
            return Git(hedef=n)
        ev_temiz = not any(cokgen_icinde_mi(EV, b.kose_noktalari) for b in self.baglam.yasak_bolgeler)
        if ev_temiz and self.eve_donus_pil_yuzde(konum) + self.ayarlar.kritik_pil_payi_yuzde <= arac.pil_yuzde:
            return EveDon()
        return None

    def _inis_yeri_onerisi(self, karar: Karar, arac: AracDurumu) -> Karar:
        """G12 (yasak / kalabalık alanın üstüne iniş): en yakın güvenli iniş noktasına gidip inmek, yoksa
        eve dönüp inmek önerilir. "Yine de ineyim mi?" diye sorulmaz: kalabalık üstü uçuş P0 pilota yasak
        (Madde 15), oraya inmeyi onaylatmak G3'ü delmek olurdu."""
        mesaj = karar.ihlaller[0].mesaj
        alt = self._inis_alternatifi(arac)
        if isinstance(alt, Git):
            soru = f"En yakın güvenli iniş noktasına ({alt.hedef.x:.0f}, {alt.hedef.y:.0f}) gidip ineyim mi?"
            return Karar((Ihlal("G12", mesaj, soru),), oneri_komutu=alt, oneri_sonraki=(In(),))
        return Karar((Ihlal("G12", mesaj, "Eve dönüp ineyim mi?"),), oneri_komutu=alt)

    def dolasma_ayaklari(self, komut: Komut, arac: AracDurumu) -> list[Git] | None:
        """G4 ile reddedilen 'git' komutu için bölgeyi dolaşan rota: ara noktalara ve sonra
        asıl hedefe giden Git komutları. İlk ayak şimdi denetlenir (izin yoksa öneri yok);
        sonraki ayaklar sırası gelince denetlenir."""
        hedef = self._git_hedefi(komut)
        if hedef is None or not isinstance(komut, Git):
            return None
        baslangic = Nokta(x=arac.x_m, y=arac.y_m)
        bolge = self._g4_bolgesi(baslangic, hedef)
        if bolge is None:
            return None
        rota = self.dolasan_rota(baslangic, hedef, bolge, arac.pil_yuzde)
        if not rota:
            return None
        ayaklar = [Git(hedef=Nokta(x=round(n.x, 1), y=round(n.y, 1)), irtifa_m=komut.irtifa_m) for n in rota]
        ayaklar.append(komut)
        if not self._denetle(ayaklar[0], arac).izin:
            return None
        return ayaklar

    # ----------------------------------------------------------- öneri (onarım)
    # Yalnızca sayıyla düzeltilebilen ihlaller için: irtifa sınırı (G1), uçuş sınırı (G2),
    # bina (G9). Yalnız G4 ile reddedilen rotada bölgeyi dolaşan çok ayaklı rota önerilir
    # (dolasma_ayaklari). Hedefi yasak bölgede (G3), pil (G5), hava (G6/G7), durum (G8) ve
    # anlaşılamayan değer (G10) için öneri üretilmez: bunlarda doğru davranışı pilot seçmeli.

    _DUZELTILEBILIR = frozenset({"G1", "G2", "G9", "G11"})

    def oneri_uret(self, komut: Komut, arac: AracDurumu, karar: Karar) -> Komut | None:
        duzeltilmis, son = komut, karar
        for _ in range(3):  # bir düzeltme başka bir sınırı aşabilir (ör. G9 -> G1); birkaç tur dene
            if not set(son.kodlar) <= self._DUZELTILEBILIR:
                return None
            yeni = self._duzelt(duzeltilmis, arac, son)
            if yeni is None or yeni == duzeltilmis:
                return None
            duzeltilmis, son = yeni, self._denetle(yeni, arac)
            if son.izin:
                return duzeltilmis
        return None

    def _sonuc_irtifasi(self, komut: Komut, arac: AracDurumu) -> float | None:
        if isinstance(komut, Kalk):
            return komut.irtifa_m
        if isinstance(komut, (Yuksel, Alcal)):
            if komut.hedef_irtifa_m is not None:
                return komut.hedef_irtifa_m
            temel = arac.hedef_irtifa_m if arac.hedef_irtifa_m is not None else arac.irtifa_m
            return temel + (komut.miktar_m if isinstance(komut, Yuksel) else -komut.miktar_m)
        if isinstance(komut, Git):
            return komut.irtifa_m if komut.irtifa_m is not None else arac.irtifa_m
        return None

    def _irtifali(self, komut: Komut, irtifa: float, arac: AracDurumu) -> Komut | None:
        if isinstance(komut, Kalk):
            return Kalk(irtifa_m=irtifa)
        if isinstance(komut, (Yuksel, Alcal)):
            temel = arac.hedef_irtifa_m if arac.hedef_irtifa_m is not None else arac.irtifa_m
            return (Yuksel if irtifa >= temel else Alcal)(hedef_irtifa_m=irtifa)
        if isinstance(komut, Git):
            return Git(hedef=komut.hedef, nokta_adi=komut.nokta_adi, irtifa_m=irtifa)
        return None

    def _duzelt(self, komut: Komut, arac: AracDurumu, karar: Karar) -> Komut | None:
        a = self.ayarlar
        kodlar = set(karar.kodlar)
        if isinstance(komut, Hiz):
            # G11 hız sınırı: en yakın izinli hız önerilir. Pil yetmiyorsa (yavaş hız) sınır içindedir,
            # aynı komut döner ve öneri yapılmaz: hız seçimini pilot yapar.
            return Hiz(hiz_m_s=min(max(komut.hiz_m_s, a.asgari_hiz_m_s), a.azami_hiz_m_s))
        if "G2" in kodlar and isinstance(komut, Git):
            hedef = self._git_hedefi(komut)
            if hedef is None:
                return None
            uzak = uzaklik(EV, hedef)
            oran = (a.ev_yaricapi_m - 1.0) / uzak
            komut = Git(hedef=Nokta(x=round(hedef.x * oran, 1), y=round(hedef.y * oran, 1)), irtifa_m=komut.irtifa_m)
        irtifa = self._sonuc_irtifasi(komut, arac)
        if irtifa is not None and "G9" in kodlar:
            bina = self.baglam.bina_kaynagi.rotadaki_en_yuksek_bina(
                Nokta(x=arac.x_m, y=arac.y_m), self._git_hedefi(komut) or Nokta(x=arac.x_m, y=arac.y_m))
            if bina is not None:
                gerekli = bina.yukseklik_m + a.bina_guvenlik_payi_m
                if isinstance(komut, Git) and arac.irtifa_m < gerekli:
                    # Araç yola bugünkü irtifasından çıkar: önce yükselmesi gerekir.
                    return Yuksel(hedef_irtifa_m=gerekli) if gerekli <= a.azami_irtifa_m else None
                irtifa = max(irtifa, gerekli)
        if irtifa is not None and ("G1" in kodlar or "G9" in kodlar):
            irtifa = min(max(irtifa, a.asgari_guvenli_irtifa_m), a.azami_irtifa_m)
            komut = self._irtifali(komut, irtifa, arac) or komut
        return komut

    def _git_hedefi(self, komut: Komut) -> Nokta | None:
        if not isinstance(komut, Git):
            return None
        if komut.hedef is not None:
            return komut.hedef
        return self.baglam.noktalar.get((komut.nokta_adi or "").strip())

    # ------------------------------------------------------------ asıl denetim

    def _denetle(self, komut: Komut, arac: AracDurumu) -> Karar:
        ihlaller: list[Ihlal | None] = []
        match komut:
            case Kalk():
                ihlaller += self._kalk(komut, arac)
            case Yuksel() | Alcal():
                ihlaller += self._irtifa_degisimi(komut, arac)
            case Git():
                ihlaller += self._git(komut, arac)
            case Dur() | Iptal() | Devam():
                ihlaller.append(self.g8_havada_olmali(arac))
            case EveDon():
                ihlaller.append(self.g8_havada_olmali(arac, yerdeyse="Araç zaten yerde."))
            case In():
                g8 = self.g8_havada_olmali(arac, yerdeyse="Araç zaten yerde.")
                ihlaller.append(g8 or self.g12_inis_yeri(arac))
            case Hiz():
                ihlaller += self._hiz(komut, arac)
            case _:
                pass  # durum, netlestir, reddet: araca dokunmaz
        return Karar(tuple(i for i in ihlaller if i is not None))

    # ------------------------------------------------------- komut bazında

    def _kalk(self, komut: Kalk, arac: AracDurumu) -> list[Ihlal | None]:
        g10 = self.g10_irtifa_gecerli(komut.irtifa_m)
        return [
            g10,
            self.g8_yerde_olmali(arac),
            None if g10 else self.g1_irtifa(komut.irtifa_m),
            self.g3_hedef_yasak_bolgede(Nokta(x=arac.x_m, y=arac.y_m), ne="Kalkış noktası"),
            *self.g6_kalkis(arac),
            *self.g7_gorus_yagis(),
        ]

    def _irtifa_degisimi(self, komut: Yuksel | Alcal, arac: AracDurumu) -> list[Ihlal | None]:
        if komut.miktar_m is not None:
            g10 = self.g10_miktar_gecerli(komut.miktar_m)
        else:
            assert komut.hedef_irtifa_m is not None
            g10 = self.g10_irtifa_gecerli(komut.hedef_irtifa_m)
        g8 = self.g8_havada_olmali(arac)
        if g10 or g8:
            return [g10, g8]

        temel = arac.hedef_irtifa_m if arac.hedef_irtifa_m is not None else arac.irtifa_m
        if komut.hedef_irtifa_m is not None:
            yeni = komut.hedef_irtifa_m
        else:
            assert komut.miktar_m is not None
            yeni = temel + (komut.miktar_m if isinstance(komut, Yuksel) else -komut.miktar_m)

        konum = Nokta(x=arac.x_m, y=arac.y_m)
        return [self.g1_irtifa(yeni), self.g9_bina(konum, konum, yeni)]

    def _git(self, komut: Git, arac: AracDurumu) -> list[Ihlal | None]:
        hedef, g10_hedef = self.g10_hedef_gecerli(komut)
        g10_irtifa = self.g10_irtifa_gecerli(komut.irtifa_m) if komut.irtifa_m is not None else None
        g8 = self.g8_havada_olmali(arac)
        if hedef is None or g10_irtifa or g8:
            return [g10_hedef, g10_irtifa, g8]

        baslangic = Nokta(x=arac.x_m, y=arac.y_m)
        ucus_irtifasi = arac.irtifa_m if komut.irtifa_m is None else min(arac.irtifa_m, komut.irtifa_m)
        return [
            self.g1_irtifa(komut.irtifa_m) if komut.irtifa_m is not None else None,
            self.g2_ev_yaricapi(hedef),
            self.g3_hedef_yasak_bolgede(hedef),
            self.g4_rota_yasak_bolgeden(baslangic, hedef, arac.pil_yuzde),
            self.g5_pil_yeterli(baslangic, hedef, arac.pil_yuzde),
            *self.g7_gorus_yagis(),
            self.g9_bina(baslangic, hedef, ucus_irtifasi),
        ]

    def _hiz(self, komut: Hiz, arac: AracDurumu) -> list[Ihlal | None]:
        g10 = self.g10_hiz_gecerli(komut.hiz_m_s)
        if g10:
            return [g10]
        sinir = self.g11_hiz_siniri(komut.hiz_m_s)
        if sinir or not arac.havada:
            return [sinir]
        return [self.g11_hiz_pili(komut.hiz_m_s, arac)]

    # ------------------------------------------------------- kurallar

    def g1_irtifa(self, irtifa_m: float) -> Ihlal | None:
        a = self.ayarlar
        if irtifa_m > a.azami_irtifa_m:
            return Ihlal(
                "G1",
                f"{_m(irtifa_m)} m istendi, sınır {_m(a.azami_irtifa_m)} m.",
                f"En fazla {_m(a.azami_irtifa_m)} m'ye çıkılabilir.",
            )
        if irtifa_m < a.asgari_guvenli_irtifa_m:
            return Ihlal(
                "G1",
                f"{_m(irtifa_m)} m istendi, en az güvenli irtifa {_m(a.asgari_guvenli_irtifa_m)} m.",
                "İnmek isteniyorsa 'in' komutu kullanılabilir.",
            )
        return None

    def g2_ev_yaricapi(self, hedef: Nokta) -> Ihlal | None:
        sinir = self.ayarlar.ev_yaricapi_m
        mesafe = uzaklik(EV, hedef)
        if mesafe <= sinir:
            return None
        oran = sinir / mesafe
        en_uzak = Nokta(x=hedef.x * oran, y=hedef.y * oran)
        return Ihlal(
            "G2",
            f"Hedef evden {mesafe:.0f} m uzakta, sınır {_m(sinir)} m.",
            f"Aynı yönde en fazla ({en_uzak.x:.0f}, {en_uzak.y:.0f}) noktasına gidilebilir.",
        )

    def g3_hedef_yasak_bolgede(self, hedef: Nokta, ne: str = "Hedef") -> Ihlal | None:
        for bolge in self.baglam.yasak_bolgeler:
            if cokgen_icinde_mi(hedef, bolge.kose_noktalari):
                return Ihlal("G3", f"{ne} {bolge.tanim("in")} içinde.{bolge.gerekce()}")
        return None

    def g4_rota_yasak_bolgeden(self, baslangic: Nokta, hedef: Nokta,
                               pil_yuzde: float | None = None) -> Ihlal | None:
        bolge = self._g4_bolgesi(baslangic, hedef)
        if bolge is not None:
            rota = self.dolasan_rota(baslangic, hedef, bolge, pil_yuzde)
            if rota is None:
                return Ihlal("G4", f"Rota {bolge.tanim("den")} geçiyor; güvenli bir dolaşma rotası "
                                   f"bulunamadı.{bolge.gerekce()}")
            noktalar = ", sonra ".join(f"({n.x:.0f}, {n.y:.0f})" for n in rota)
            orta = Nokta(x=sum(n.x for n in rota) / len(rota), y=sum(n.y for n in rota) / len(rota))
            return Ihlal(
                "G4",
                f"Rota {bolge.tanim("den")} geçiyor.{bolge.gerekce()}",
                f"{yon_eki(bolge.merkez(), orta).capitalize()} dolaşan rota öneriyorum: "
                f"önce {noktalar} noktasına, sonra hedefe.",
            )
        return None

    def _g4_bolgesi(self, baslangic: Nokta, hedef: Nokta) -> YasakBolge | None:
        """Düz rotanın içinden geçtiği ilk yasak bölge (G4); yoksa None."""
        for bolge in self.baglam.yasak_bolgeler:
            if cokgen_icinde_mi(hedef, bolge.kose_noktalari):
                continue  # hedefin kendisi yasaksa bunu G3 söyler
            if cokgen_icinde_mi(baslangic, bolge.kose_noktalari):
                # Araç zaten bu bölgenin içinde (ör. yeni NOTAM üstünde açıldı ve S4 güvenli çıkış
                # bulamadı). Bu bölge için rotayı engellemek pilotun aracı dışarı çıkarmasını da
                # engellerdi. Diğer bölgeler yine denetlenir.
                continue
            if rota_cokgenden_gecer_mi(baslangic, hedef, bolge.kose_noktalari):
                return bolge
        return None

    def dolasan_rota(self, baslangic: Nokta, hedef: Nokta, bolge: YasakBolge,
                     pil_yuzde: float | None = None) -> tuple[Nokta, ...] | None:
        """Bölgeyi dolaşan en kısa rotanın ara noktaları (1 ya da 2 nokta); bulunamazsa None.

        Adaylar, bölgeyi saran kutunun (pay kadar genişletilmiş) köşeleridir.
        Bütün yasak bölgelerden ve ev yarıçapının dışından uzak durulur. Pil verilirse
        dolaşan rota + eve dönüş için pil yetmeyen adaylar elenir (G5 ile aynı hesap).
        """
        pay = self.ayarlar.dolasma_payi_m
        xs = [k.x for k in bolge.kose_noktalari]
        ys = [k.y for k in bolge.kose_noktalari]
        koseler = [
            Nokta(x=x, y=y)
            for x in (min(xs) - pay, max(xs) + pay)
            for y in (min(ys) - pay, max(ys) + pay)
            if math.hypot(x, y) <= self.ayarlar.ev_yaricapi_m
        ]

        # Aracın zaten içinde olduğu bölgeler engel sayılmaz (G4 ile aynı kural).
        engeller = [z for z in self.baglam.yasak_bolgeler if not cokgen_icinde_mi(baslangic, z.kose_noktalari)]

        def temiz(a: Nokta, b: Nokta) -> bool:
            return not any(rota_cokgenden_gecer_mi(a, b, z.kose_noktalari) for z in engeller)

        adaylar: list[tuple[Nokta, ...]] = [(k,) for k in koseler]
        adaylar += [(k1, k2) for k1 in koseler for k2 in koseler if k1 != k2]
        uygun = []
        for ara in adaylar:
            duraklar = (baslangic, *ara, hedef)
            if all(temiz(duraklar[i], duraklar[i + 1]) for i in range(len(duraklar) - 1)):
                uzunluk = sum(uzaklik(duraklar[i], duraklar[i + 1]) for i in range(len(duraklar) - 1))
                if pil_yuzde is not None:
                    gerekli = self.yol_pil_yuzde(uzunluk + uzaklik(hedef, EV)) + self.ayarlar.yedek_pil_yuzde
                    if gerekli > pil_yuzde:
                        continue
                uygun.append((uzunluk, ara))
        if not uygun:
            return None
        return min(uygun, key=lambda u: u[0])[1]

    def seyir_hizi(self) -> float:
        """Şu anki seyir hızı (m/s): pilotun seçtiği, yoksa başlangıç hızı."""
        b = self.baglam.seyir_hizi_m_s
        return b if b is not None else self.ayarlar.seyir_hizi_m_s

    def ruzgar_carpani(self, hiz_m_s: float | None = None) -> float:
        """En kötü durumda (tam karşı rüzgâr) yol süresinin kaç katına çıktığı (hava.py)."""
        hiz = hiz_m_s if hiz_m_s is not None else self.seyir_hizi()
        return karsi_ruzgar_carpani(hiz, self.ayarlar.azami_hava_hizi_m_s, self.baglam.hava.ruzgar_kt)

    def ulasilabilir_inis_noktasi(self, konum: Nokta, pil_yuzde: float) -> Nokta | None:
        """En yakın güvenli iniş noktası: rotası yasak / kalabalık bölgeden geçmeyen ve pili yeten (S2, öneri)."""
        adaylar = []
        for n in self.baglam.guvenli_inis_noktalari:
            gereken = self.yol_pil_yuzde(math.hypot(n.x - konum.x, n.y - konum.y)) + self.ayarlar.kritik_pil_payi_yuzde
            # Araç bir bölgenin içindeyse o bölgeden çıkış engellenmez (G4 ile aynı kural).
            temiz = not any(rota_cokgenden_gecer_mi(konum, n, b.kose_noktalari) for b in self.baglam.yasak_bolgeler
                            if not cokgen_icinde_mi(konum, b.kose_noktalari))
            if gereken <= pil_yuzde and temiz:
                adaylar.append(n)
        return min(adaylar, key=lambda n: math.hypot(n.x - konum.x, n.y - konum.y), default=None)

    def yol_pil_yuzde(self, mesafe_m: float, hiz_m_s: float | None = None) -> float:
        """Bu kadar yol için gereken pil (yedeksiz), en kötü karşı rüzgârla ve verilen seyir hızıyla.

        Pil havada geçen SÜREYLE harcanır (güç yaklaşık sabit; basit simülatör de böyle). Metre başına pil
        bu yüzden yere göre hızla ters orantılıdır: yavaş uçuş ya da karşı rüzgâr aynı yol için daha çok
        pil yakar. Başlangıç hızından HIZLI uçuşa pay verilmez (gerçekte yüksek hızda güç artar; bu
        modellenmedi): metre başına pil en az başlangıç hızındaki kadar sayılır. Başlangıç hızında hesap
        eskisiyle (rüzgâr çarpanı) aynıdır.
        """
        a = self.ayarlar
        hiz = hiz_m_s if hiz_m_s is not None else self.seyir_hizi()
        yere_gore = yere_gore_hiz(hiz, a.azami_hava_hizi_m_s, self.baglam.hava.ruzgar_kt * KT_M_S)
        if yere_gore < 0.1 * hiz:
            return math.inf
        return mesafe_m * a.pil_yuzde_metre_basina * a.seyir_hizi_m_s / min(yere_gore, a.seyir_hizi_m_s)

    def eve_donus_pil_yuzde(self, konum: Nokta) -> float:
        """Bulunulan yerden eve dönmek için gereken pil (yedeksiz). S1 ve S2 kullanır."""
        return self.yol_pil_yuzde(uzaklik(konum, EV))

    def gerekli_pil_yuzde(self, baslangic: Nokta, hedef: Nokta) -> float:
        """G5: (gidiş + eve dönüş mesafesi) için pil + yedek, en kötü karşı rüzgârla."""
        yol = uzaklik(baslangic, hedef) + uzaklik(hedef, EV)
        return self.yol_pil_yuzde(yol) + self.ayarlar.yedek_pil_yuzde

    def g5_pil_yeterli(self, baslangic: Nokta, hedef: Nokta, pil_yuzde: float) -> Ihlal | None:
        gerekli = self.gerekli_pil_yuzde(baslangic, hedef)
        if pil_yuzde >= gerekli:
            return None
        if math.isinf(gerekli):
            return Ihlal(
                "G5",
                f"Rüzgâr {_m(self.baglam.hava.ruzgar_kt)} kt; araç bu rüzgâra karşı ilerleyemeyebilir, "
                "gidip dönmek garanti değil.",
                "Eve dönün ya da inin.",
            )
        yedek = self.ayarlar.yedek_pil_yuzde
        ruzgar_notu = "" if self.ruzgar_carpani() == 1 else "; rüzgâr hesaba katıldı"
        return Ihlal(
            "G5",
            f"Pil yetmiyor: Bu hedefe gidip eve dönmek için %{gerekli:.0f} pil gerekiyor "
            f"(bunun %{_m(yedek)}'{_iyelik_eki(yedek)} güvenlik payı{ruzgar_notu}), şu an %{pil_yuzde:.0f} var.",
            "Daha yakın bir hedef seçin ya da eve dönün.",
        )

    def g6_kalkis(self, arac: AracDurumu) -> list[Ihlal | None]:
        a, hava = self.ayarlar, self.baglam.hava
        sonuc: list[Ihlal | None] = []
        if arac.pil_yuzde < a.kalkis_asgari_pil_yuzde:
            sonuc.append(Ihlal(
                "G6",
                f"Pil %{arac.pil_yuzde:.0f}, kalkış için en az %{_m(a.kalkis_asgari_pil_yuzde)} gerekli.",
            ))
        if hava.ruzgar_kt > a.kalkis_azami_ruzgar_kt:
            sonuc.append(Ihlal(
                "G6",
                f"Rüzgâr {_m(hava.ruzgar_kt)} kt, kalkış sınırı {_m(a.kalkis_azami_ruzgar_kt)} kt.",
            ))
        return sonuc

    def g7_gorus_yagis(self) -> list[Ihlal | None]:
        a, hava = self.ayarlar, self.baglam.hava
        sonuc: list[Ihlal | None] = []
        if hava.gorus_m < a.asgari_gorus_m:
            sonuc.append(Ihlal("G7", f"Görüş {_m(hava.gorus_m)} m, en az {_m(a.asgari_gorus_m)} m gerekli."))
        if hava.yagis_mm_saat > a.azami_yagis_mm_saat:
            sonuc.append(Ihlal(
                "G7",
                f"Yağış saatte {_m(hava.yagis_mm_saat)} mm, sınır {_m(a.azami_yagis_mm_saat)} mm.",
            ))
        return sonuc

    def g12_inis_yeri(self, arac: AracDurumu) -> Ihlal | None:
        """Pilotun "in" komutu: aracın altı yasak bölge ya da kalabalık alan mı? (DJI'ın iniş korumasının
        kamera yerine haritayla yapılan karşılığı; sistem gerçek zemini görmez.)

        Acil komut ilkesi korunur: başka yere gidip inmeye pil ya da rüzgâr yetmiyorsa "in" engellenmez
        (düşmek, yanlış yere inmekten kötü). Acil otomatik inişler (S2, S3, S5) bu kuralı hiç uygulamaz."""
        konum = Nokta(x=arac.x_m, y=arac.y_m)
        for bolge in self.baglam.yasak_bolgeler:
            if cokgen_icinde_mi(konum, bolge.kose_noktalari):
                if self._inis_alternatifi(arac) is None:
                    return None
                return Ihlal("G12", f"Araç {bolge.tanim("in")} üstünde; buraya inilmez.{bolge.gerekce()}")
        return None

    def g8_yerde_olmali(self, arac: AracDurumu) -> Ihlal | None:
        return Ihlal("G8", "Araç zaten havada.") if arac.havada else None

    def g8_havada_olmali(self, arac: AracDurumu, yerdeyse: str = "Araç yerde; önce kalkmalı.") -> Ihlal | None:
        return None if arac.havada else Ihlal("G8", yerdeyse)

    def g9_bina(self, baslangic: Nokta, bitis: Nokta, irtifa_m: float) -> Ihlal | None:
        bina = self.baglam.bina_kaynagi.rotadaki_en_yuksek_bina(baslangic, bitis)
        if bina is None:
            return None
        gerekli = bina.yukseklik_m + self.ayarlar.bina_guvenlik_payi_m
        if irtifa_m >= gerekli:
            return None
        alternatif = (
            f"En az {_m(gerekli)} m irtifa öneriyorum."
            if gerekli <= self.ayarlar.azami_irtifa_m
            else "Bina yasal irtifa sınırından yüksek; başka bir rota seçilmeli."
        )
        return Ihlal(
            "G9",
            f"Rotada {_m(bina.yukseklik_m)} m bina var ({bina.ad}), {_m(irtifa_m)} m'de çarpma riski.",
            alternatif,
        )

    def g11_hiz_siniri(self, hiz_m_s: float) -> Ihlal | None:
        a = self.ayarlar
        if hiz_m_s > a.azami_hiz_m_s:
            return Ihlal("G11", f"{_m(hiz_m_s)} m/s istendi, sınır {_m(a.azami_hiz_m_s)} m/s.",
                         f"En fazla {_m(a.azami_hiz_m_s)} m/s seçilebilir.")
        if hiz_m_s < a.asgari_hiz_m_s:
            return Ihlal("G11", f"{_m(hiz_m_s)} m/s istendi, en düşük seyir hızı {_m(a.asgari_hiz_m_s)} m/s.",
                         f"En az {_m(a.asgari_hiz_m_s)} m/s seçilebilir; durmak için 'dur' denebilir.")
        return None

    def g11_hiz_pili(self, hiz_m_s: float, arac: AracDurumu) -> Ihlal | None:
        """Yavaş uçuş aynı yol için daha çok pil yakar: yeni hızla yürüyen görev ve eve dönüş yetmeli."""
        konum = Nokta(x=arac.x_m, y=arac.y_m)
        hedef = arac.hedef if arac.hedef is not None else konum
        yol = uzaklik(konum, hedef) + uzaklik(hedef, EV)
        gerekli = self.yol_pil_yuzde(yol, hiz_m_s) + self.ayarlar.yedek_pil_yuzde
        if arac.pil_yuzde >= gerekli:
            return None
        if math.isinf(gerekli):
            return Ihlal("G11", f"Rüzgâr {_m(self.baglam.hava.ruzgar_kt)} kt; bu hızla araç rüzgâra karşı "
                                "ilerleyemeyebilir.", "Eve dönün ya da inin.")
        ne = "hedefe gidip eve dönmek" if hedef != konum else "eve dönmek"
        yedek = self.ayarlar.yedek_pil_yuzde
        gereken = f"için %{gerekli:.0f} pil gerekiyor"
        return Ihlal(
            "G11",
            f"Pil yetmiyor: {_m(hiz_m_s)} m/s hızla {ne} {gereken} (bunun %{_m(yedek)}'{_iyelik_eki(yedek)} "
            f"güvenlik payı), şu an %{arac.pil_yuzde:.0f} var. Yavaş uçuş aynı yolda daha çok pil harcar.",
            "Daha yüksek bir hız seçin ya da eve dönün.",
        )

    def g10_hiz_gecerli(self, hiz_m_s: float) -> Ihlal | None:
        if not _gecerli_sayi(hiz_m_s):
            return Ihlal("G10", "Hız anlaşılamadı.")
        if hiz_m_s <= 0:
            return Ihlal("G10", f"Hız {_m(hiz_m_s)} m/s olamaz; durmak için 'dur' denebilir.")
        return None

    def g10_irtifa_gecerli(self, irtifa_m: float) -> Ihlal | None:
        if not _gecerli_sayi(irtifa_m):
            return Ihlal("G10", "İrtifa anlaşılamadı.")
        if irtifa_m <= 0:
            return Ihlal("G10", f"İrtifa {_m(irtifa_m)} m olamaz; sıfırdan büyük olmalı.")
        return None

    def g10_miktar_gecerli(self, miktar_m: float) -> Ihlal | None:
        if not _gecerli_sayi(miktar_m):
            return Ihlal("G10", "Yükselme/alçalma miktarı anlaşılamadı.")
        if miktar_m <= 0:
            return Ihlal("G10", f"Miktar {_m(miktar_m)} m olamaz; sıfırdan büyük olmalı.")
        return None

    def g10_hedef_gecerli(self, komut: Git) -> tuple[Nokta | None, Ihlal | None]:
        """Hedefi çözer: adlı noktaysa haritadan bulur. (hedef, ihlal) döner."""
        if komut.nokta_adi is not None:
            ad = komut.nokta_adi.strip()
            if not ad:
                return None, Ihlal("G10", "Hedef boş; nereye gidileceği anlaşılamadı.")
            hedef = self.baglam.noktalar.get(ad)
            if hedef is None:
                return None, Ihlal("G10", f"'{ad}' adlı nokta haritada yok.")
            return hedef, None
        assert komut.hedef is not None
        if not (_gecerli_sayi(komut.hedef.x) and _gecerli_sayi(komut.hedef.y)):
            return None, Ihlal("G10", "Hedef koordinatı anlaşılamadı.")
        return komut.hedef, None
