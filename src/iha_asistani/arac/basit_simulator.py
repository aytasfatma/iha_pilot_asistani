"""Basit simülatör: tek çok rotorlu araç.

Hızlı testler için yazılmış sade bir model. Gerçekçilik ve deneyler için ArduPilot
SITL kullanılacak (A5). Hava ve ayrıntılı pil modeli A6'da eklenecek; bunun için
pil harcaması ayrı bir fonksiyonda (`_pil_harca`) tutuldu.

Koordinatlar ev noktasına göre metredir: x doğu (+), y kuzey (+). Ev = (0, 0).

Kullanım:
    sim = BasitSimulator()
    sim.uygula(Kalk(irtifa_m=30))
    sim.calistir(sure_s=20)       # zamanı 20 saniye ilerlet
    print(sim.durum)
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from enum import Enum

from iha_asistani.hava import HavaDurumu, yere_gore_hiz
from iha_asistani.komutlar import (
    Alcal,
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

# Konuma "vardı" saymak için tolerans (metre).
_VARIS_PAYI_M = 0.01


class Mod(str, Enum):
    """Aracın uçuş modu."""

    YERDE = "YERDE"
    KALKIS = "KALKIS"
    BEKLE = "BEKLE"      # olduğu yerde asılı kalır (yükselip alçalabilir)
    GIT = "GIT"          # bir hedefe gidiyor
    EVE_DON = "EVE_DON"  # eve gidiyor, varınca iner
    INIS = "INIS"        # olduğu yere iniyor

    @property
    def turkce(self) -> str:
        """Pilota gösterilecek ad: GIT -> 'gidiyor'."""
        return _MOD_ADLARI[self]




_MOD_ADLARI = {
    Mod.YERDE: "yerde", Mod.KALKIS: "kalkıyor", Mod.BEKLE: "bekliyor",
    Mod.GIT: "gidiyor", Mod.EVE_DON: "eve dönüyor", Mod.INIS: "iniyor",
}


@dataclass
class SimulatorAyarlari:
    """Aracın sabit özellikleri. Deneylerde değiştirilebilir."""

    yatay_hiz_m_s: float = 5.0          # seyir hızı (yere göre, rüzgâr izin verirse)
    azami_hava_hizi_m_s: float = 15.0   # rüzgâra karşı zorlayabildiği hava hızı (hava.py)
    dikey_hiz_m_s: float = 2.0
    inis_hizi_m_s: float = 1.0
    # Sade pil modeli: havadayken saniyede sabit yüzde harcanır.
    pil_harcama_yuzde_s: float = 0.05
    # Haritadaki adlı noktalar: "kule" -> Nokta(x=..., y=...)
    noktalar: dict[str, Nokta] = field(default_factory=dict)
    # Yer istasyonu bağlantısı bu kadar süre koparsa araç olduğu yere iner
    # (ArduPilot'taki FS_GCS_ENABLE=5 "Land", FS_GCS_TIMEOUT=5 davranışının benzeri; O3).
    # Eve dönmez: dönüş yolu yerleşim yerinin üstünden geçebilir (SHT-İHA 2026, Madde 18).
    baglanti_kopunca_in_s: float = 5.0


@dataclass
class AracDurumu:
    """Aracın o anki durumu (telemetri)."""

    x_m: float = 0.0
    y_m: float = 0.0
    irtifa_m: float = 0.0
    pil_yuzde: float = 100.0
    mod: Mod = Mod.YERDE
    havada: bool = False
    zaman_s: float = 0.0
    hedef: Nokta | None = None          # yatay hedef (GIT / EVE_DON)
    hedef_irtifa_m: float | None = None  # dikey hedef


@dataclass(frozen=True)
class UygulamaSonucu:
    """Bir komutun araca uygulanıp uygulanmadığı ve Türkçe açıklaması."""

    basarili: bool
    mesaj: str


@dataclass
class _BekleyenGorev:
    """'dur' denince yarıda kalan görev; 'devam' ile sürdürülür."""

    mod: Mod
    hedef: Nokta | None
    hedef_irtifa_m: float | None


class BasitSimulator:
    """Komutları uygulayan ve `adim` ile zamanda ilerleyen basit araç modeli."""

    def __init__(
        self,
        ayarlar: SimulatorAyarlari | None = None,
        baslangic: AracDurumu | None = None,
    ) -> None:
        self.ayarlar = ayarlar or SimulatorAyarlari()
        self._durum = replace(baslangic) if baslangic else AracDurumu()
        self._bekleyen: _BekleyenGorev | None = None
        self.hava = HavaDurumu()
        self._baglanti_kopuk_s: float | None = None  # None: bağlantı var
        self.seyir_hizi_m_s = self.ayarlar.yatay_hiz_m_s  # "hız" komutuyla değişir

    # ------------------------------------------------------------------ durum

    @property
    def durum(self) -> AracDurumu:
        """Durumun bir kopyası (dışarıdan yanlışlıkla değiştirilmesin diye)."""
        return replace(self._durum)

    @property
    def bekleyen_gorev_var(self) -> bool:
        return self._bekleyen is not None

    # ------------------------------------------------------- deney / senaryo

    @property
    def baglanti_var(self) -> bool:
        return self._baglanti_kopuk_s is None

    def baglanti_kes(self) -> None:
        """Yer istasyonu bağlantısının kopmasını benzetir (D2 senaryosu)."""
        if self._baglanti_kopuk_s is None:
            self._baglanti_kopuk_s = 0.0

    def baglanti_kur(self) -> None:
        self._baglanti_kopuk_s = None

    def hava_ayarla(self, hava: HavaDurumu) -> None:
        self.hava = hava

    def pil_ayarla(self, yuzde: float) -> None:
        """Deneyler için pili doğrudan ayarlar."""
        self._durum.pil_yuzde = max(0.0, min(100.0, yuzde))

    def evden_uzaklik_m(self) -> float:
        return math.hypot(self._durum.x_m, self._durum.y_m)

    def durum_metni(self) -> str:
        d = self._durum
        return (
            f"Araç {d.mod.turkce}, irtifa {d.irtifa_m:.1f} m, "
            f"konum ({d.x_m:.1f}, {d.y_m:.1f}) m, evden {self.evden_uzaklik_m():.0f} m, "
            f"pil %{d.pil_yuzde:.0f}."
        )

    # ---------------------------------------------------------------- komutlar

    def uygula(self, komut: Komut) -> UygulamaSonucu:
        """Komutu araca uygular. Araç bu komutu o an yapamıyorsa basarili=False döner.

        Not: Buradaki denetimler yalnızca simülatörün kendi tutarlılığı içindir.
        Asıl güvenlik denetimi uygulamanın güvenlik katmanındadır (A2).
        """
        if not self.baglanti_var:
            return UygulamaSonucu(False, "Araçla bağlantı yok; komut iletilemedi.")
        match komut:
            case Kalk():
                return self._kalk(komut)
            case Yuksel() | Alcal():
                return self._irtifa_degistir(komut)
            case Git():
                return self._git(komut)
            case Dur():
                return self._dur()
            case Devam():
                return self._devam()
            case Iptal():
                return self._iptal()
            case EveDon():
                return self._eve_don()
            case In():
                return self._in()
            case Hiz():
                return self._hiz(komut)
            case Durum():
                return UygulamaSonucu(True, self.durum_metni())
            case Netlestir() | Reddet():
                return UygulamaSonucu(False, "Bu bir araç komutu değil; araca uygulanmaz.")
        raise TypeError(f"Bilinmeyen komut: {komut!r}")

    def _kalk(self, komut: Kalk) -> UygulamaSonucu:
        d = self._durum
        if d.havada:
            return UygulamaSonucu(False, "Araç zaten havada.")
        if komut.irtifa_m <= 0:
            return UygulamaSonucu(False, "Kalkış irtifası sıfırdan büyük olmalı.")
        d.havada = True
        d.mod = Mod.KALKIS
        d.hedef = None
        d.hedef_irtifa_m = komut.irtifa_m
        self._bekleyen = None
        return UygulamaSonucu(True, f"{komut.irtifa_m:.0f} metreye kalkılıyor.")

    def _irtifa_degistir(self, komut: Yuksel | Alcal) -> UygulamaSonucu:
        d = self._durum
        if not d.havada:
            return UygulamaSonucu(False, "Araç yerde; önce kalkmalı.")
        if d.mod in (Mod.INIS, Mod.EVE_DON):
            return UygulamaSonucu(False, f"Araç {d.mod.turkce}; bu sırada irtifa değiştirilemez.")

        su_anki_hedef = d.hedef_irtifa_m if d.hedef_irtifa_m is not None else d.irtifa_m
        if komut.hedef_irtifa_m is not None:
            yeni = komut.hedef_irtifa_m
        else:
            assert komut.miktar_m is not None
            isaret = 1 if isinstance(komut, Yuksel) else -1
            yeni = su_anki_hedef + isaret * komut.miktar_m

        if yeni <= 0:
            return UygulamaSonucu(False, "Yere kadar alçalınamaz; inmek için 'in' komutu kullanılmalı.")
        d.hedef_irtifa_m = yeni
        return UygulamaSonucu(True, f"Hedef irtifa {yeni:.0f} m.")

    def _git(self, komut: Git) -> UygulamaSonucu:
        d = self._durum
        if not d.havada:
            return UygulamaSonucu(False, "Araç yerde; önce kalkmalı.")
        if komut.nokta_adi is not None:
            hedef = self.ayarlar.noktalar.get(komut.nokta_adi)
            if hedef is None:
                return UygulamaSonucu(False, f"'{komut.nokta_adi}' adlı nokta haritada yok.")
        else:
            assert komut.hedef is not None
            hedef = komut.hedef
        if komut.irtifa_m is not None:
            if komut.irtifa_m <= 0:
                return UygulamaSonucu(False, "Gidiş irtifası sıfırdan büyük olmalı.")
            d.hedef_irtifa_m = komut.irtifa_m
        d.mod = Mod.GIT
        d.hedef = hedef
        self._bekleyen = None
        return UygulamaSonucu(True, f"({hedef.x:.0f}, {hedef.y:.0f}) noktasına gidiliyor.")

    def _dur(self) -> UygulamaSonucu:
        d = self._durum
        if not d.havada:
            return UygulamaSonucu(False, "Araç yerde; durdurulacak bir hareket yok.")
        if d.mod != Mod.BEKLE:
            self._bekleyen = _BekleyenGorev(d.mod, d.hedef, d.hedef_irtifa_m)
        d.mod = Mod.BEKLE
        d.hedef = None
        d.hedef_irtifa_m = d.irtifa_m  # olduğu irtifada kalsın
        return UygulamaSonucu(True, "Duruldu, olduğu yerde bekliyor.")

    def _devam(self) -> UygulamaSonucu:
        d = self._durum
        if self._bekleyen is None or d.mod != Mod.BEKLE:
            return UygulamaSonucu(False, "Devam edilecek bir görev yok.")
        g = self._bekleyen
        self._bekleyen = None
        d.mod, d.hedef, d.hedef_irtifa_m = g.mod, g.hedef, g.hedef_irtifa_m
        return UygulamaSonucu(True, f"Yarım kalan göreve devam ediliyor (araç {g.mod.turkce}).")

    def _iptal(self) -> UygulamaSonucu:
        d = self._durum
        if not d.havada:
            return UygulamaSonucu(False, "Araç yerde; iptal edilecek görev yok.")
        if self._bekleyen is None and d.mod == Mod.BEKLE:
            return UygulamaSonucu(False, "İptal edilecek görev yok.")
        self._bekleyen = None
        d.mod = Mod.BEKLE
        d.hedef = None
        d.hedef_irtifa_m = d.irtifa_m
        return UygulamaSonucu(True, "Görev iptal edildi, olduğu yerde bekliyor.")

    def _eve_don(self) -> UygulamaSonucu:
        d = self._durum
        if not d.havada:
            return UygulamaSonucu(False, "Araç zaten yerde.")
        d.mod = Mod.EVE_DON
        d.hedef = Nokta(x=0.0, y=0.0)
        d.hedef_irtifa_m = d.irtifa_m  # sade model: aynı irtifada döner
        self._bekleyen = None
        return UygulamaSonucu(True, "Eve dönülüyor; varınca inilecek.")

    def _hiz(self, komut: Hiz) -> UygulamaSonucu:
        if komut.hiz_m_s <= 0:
            return UygulamaSonucu(False, "Hız sıfırdan büyük olmalı.")
        self.seyir_hizi_m_s = komut.hiz_m_s
        return UygulamaSonucu(True, f"Seyir hızı {komut.hiz_m_s:g} m/s.")

    def _in(self) -> UygulamaSonucu:
        d = self._durum
        if not d.havada:
            return UygulamaSonucu(False, "Araç zaten yerde.")
        d.mod = Mod.INIS
        d.hedef = None
        d.hedef_irtifa_m = 0.0
        self._bekleyen = None
        return UygulamaSonucu(True, "Olduğu yere iniliyor.")

    # ------------------------------------------------------------------ zaman

    def adim(self, dt_s: float) -> None:
        """Zamanı dt_s saniye ilerletir: aracı hareket ettirir, pili harcar, modu günceller."""
        if dt_s <= 0:
            raise ValueError("dt_s sıfırdan büyük olmalı")
        d = self._durum
        d.zaman_s += dt_s
        if not d.havada:
            return

        self._yatay_hareket(dt_s)
        self._dikey_hareket(dt_s)
        self._pil_harca(dt_s)
        self._baglanti_kopmasi(dt_s)
        self._mod_gecisleri()

    def calistir(self, sure_s: float, dt_s: float = 0.1) -> None:
        """Zamanı küçük adımlarla sure_s saniye ilerletir."""
        kalan = sure_s
        while kalan > 1e-9:
            adim = min(dt_s, kalan)
            self.adim(adim)
            kalan -= adim

    def _yatay_hareket(self, dt_s: float) -> None:
        d = self._durum
        if d.hedef is None or d.mod not in (Mod.GIT, Mod.EVE_DON):
            return
        dx, dy = d.hedef.x - d.x_m, d.hedef.y - d.y_m
        mesafe = math.hypot(dx, dy)
        if mesafe == 0:
            return
        # Rüzgârın rotaya göre karşı ve yan bileşeni (hava.py).
        ux, uy = dx / mesafe, dy / mesafe
        rx, ry = self.hava.ruzgar_vektoru()
        karsi = -(rx * ux + ry * uy)
        yan = -rx * uy + ry * ux
        hiz = yere_gore_hiz(self.seyir_hizi_m_s, self.ayarlar.azami_hava_hizi_m_s, karsi, yan)
        yol = hiz * dt_s
        if mesafe <= yol:
            d.x_m, d.y_m = d.hedef.x, d.hedef.y
        else:
            d.x_m += dx / mesafe * yol
            d.y_m += dy / mesafe * yol

    def _dikey_hareket(self, dt_s: float) -> None:
        d = self._durum
        if d.hedef_irtifa_m is None:
            return
        hiz = self.ayarlar.inis_hizi_m_s if d.mod == Mod.INIS else self.ayarlar.dikey_hiz_m_s
        fark = d.hedef_irtifa_m - d.irtifa_m
        yol = hiz * dt_s
        if abs(fark) <= yol:
            d.irtifa_m = d.hedef_irtifa_m
        else:
            d.irtifa_m += math.copysign(yol, fark)

    def _pil_harca(self, dt_s: float) -> None:
        """Havada geçen süreyle orantılı harcama (güç yaklaşık sabit; hava.py).

        Rüzgârın etkisi süre üzerinden gelir: karşı rüzgârda yol uzun sürer, pil çok gider.
        """
        d = self._durum
        d.pil_yuzde = max(0.0, d.pil_yuzde - self.ayarlar.pil_harcama_yuzde_s * dt_s)

    def _baglanti_kopmasi(self, dt_s: float) -> None:
        if self._baglanti_kopuk_s is None:
            return
        self._baglanti_kopuk_s += dt_s
        d = self._durum
        # ArduCopter'da olduğu gibi eve dönmekteyken de inişe geçer (events.cpp, failsafe_gcs_on_event).
        if (self._baglanti_kopuk_s >= self.ayarlar.baglanti_kopunca_in_s
                and d.havada and d.mod != Mod.INIS):
            self._in()  # otopilotun kendi kararı (O3 benzeri)

    def _mod_gecisleri(self) -> None:
        d = self._durum
        if d.mod == Mod.KALKIS and d.hedef_irtifa_m is not None and d.irtifa_m >= d.hedef_irtifa_m:
            d.mod = Mod.BEKLE
        elif d.mod == Mod.GIT and self._hedefte_mi():
            d.mod = Mod.BEKLE
            d.hedef = None
        elif d.mod == Mod.EVE_DON and self._hedefte_mi():
            d.mod = Mod.INIS
            d.hedef = None
            d.hedef_irtifa_m = 0.0
        elif d.mod == Mod.INIS and d.irtifa_m <= 0.0:
            d.irtifa_m = 0.0
            d.havada = False
            d.mod = Mod.YERDE
            d.hedef_irtifa_m = None

    def _hedefte_mi(self) -> bool:
        d = self._durum
        if d.hedef is None:
            return True
        return math.hypot(d.hedef.x - d.x_m, d.hedef.y - d.y_m) <= _VARIS_PAYI_M
