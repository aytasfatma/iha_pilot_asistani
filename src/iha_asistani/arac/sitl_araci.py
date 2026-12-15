"""ArduPilot SITL (ya da gerçek ArduCopter) aracı.

Basit simülatörle aynı arayüzü sağlar (`arac/arayuz.py`), böylece uçuş yöneticisi
ve web arayüzü değişmeden ArduPilot ile çalışır.

Komutların ArduPilot karşılıkları:
    kalk     -> GUIDED mod + motorları kur (ARM) + MAV_CMD_NAV_TAKEOFF
    git      -> GUIDED mod + SET_POSITION_TARGET_GLOBAL_INT (konum hedefi)
    yuksel / alcal -> aynı konum hedefi, yeni irtifa
    dur      -> BRAKE mod: hemen fren yap ve olduğu yerde kal (görev saklanır)
    devam    -> saklanan görevi yeniden gönder
    iptal    -> BRAKE mod (görev silinir)
    eve_don  -> RTL mod (eve dön ve in)
    in       -> LAND mod (olduğu yere in)
    hiz      -> WPNAV_SPEED parametresi (sonraki git ve RTL de bu hızla) + havadaysa
                MAV_CMD_DO_CHANGE_SPEED (yürüyen görev hemen yeni hızla)
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass

from iha_asistani.arac.basit_simulator import AracDurumu, Mod, UygulamaSonucu
from iha_asistani.arac.konum import VARSAYILAN_EV, EvKonumu
from iha_asistani.arac.mavlink_baglantisi import M, MavlinkBaglantisi
from iha_asistani.hava import HavaDurumu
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

_VARIS_PAYI_M = 1.5
_IRTIFA_PAYI_M = 0.5
_TELEMETRI_ZAMAN_ASIMI_S = 3.0
_KALKIS_BASLAMA_SURESI_S = 10.0  # kalkış komutundan sonra motorların kurulup aracın yerden kesilmesi için
_HAVADA_DURUMLARI = (M.MAV_LANDED_STATE_IN_AIR, M.MAV_LANDED_STATE_TAKEOFF, M.MAV_LANDED_STATE_LANDING)


def modu_belirle(havada: bool, silahli: bool, ap_modu: str, ic_mod: Mod) -> Mod:
    """ArduPilot modu + bizim iç durumumuz -> uygulamanın Mod değeri."""
    if not havada:
        return Mod.KALKIS if (silahli and ic_mod == Mod.KALKIS) else Mod.YERDE
    if ap_modu == "RTL":
        return Mod.EVE_DON
    if ap_modu == "LAND":
        return Mod.INIS
    if ap_modu == "GUIDED" and ic_mod in (Mod.KALKIS, Mod.GIT):
        return ic_mod
    return Mod.BEKLE


@dataclass
class _Bekleyen:
    mod: Mod
    hedef: Nokta | None
    hedef_irtifa_m: float | None


class SitlAraci:
    # "Eve dön" (RTL) eve DEĞİL, evle güvenli iniş (toplanma) noktalarının en yakınına gider:
    # O2 bu noktaları otopilota yazar, RALLY_INCL_HOME = 1 (AP_Rally.cpp,
    # calc_best_rally_or_home_location). D2'de (SITL) 10 RTL'nin 6'sı parka indi.
    toplanma_noktalarina_doner = True

    def __init__(self, baglanti: MavlinkBaglantisi, ev: EvKonumu = VARSAYILAN_EV) -> None:
        self.baglanti = baglanti
        self.ev = ev
        self._baslangic = time.monotonic()
        self._kalkis_komut_zamani = -math.inf
        self._ic_mod = Mod.YERDE
        self._hedef: Nokta | None = None
        self._hedef_irtifa_m: float | None = None
        self._bekleyen: _Bekleyen | None = None
        self._baglanti_kesik = False  # deney: yer istasyonu "sustu"
        self.hava = HavaDurumu()

    # ------------------------------------------------------------- telemetri

    def _konum(self) -> tuple[float, float, float]:
        p = self.baglanti.son("GLOBAL_POSITION_INT")
        if p is None:
            return 0.0, 0.0, 0.0
        x, y = self.ev.yerele(p.lat / 1e7, p.lon / 1e7)
        return x, y, p.relative_alt / 1000.0

    def _havada_mi(self) -> bool:
        e = self.baglanti.son("EXTENDED_SYS_STATE")
        if e is not None and e.landed_state != M.MAV_LANDED_STATE_UNDEFINED:
            return e.landed_state in _HAVADA_DURUMLARI
        return self.baglanti.silahli_mi() and self._konum()[2] > 0.3

    def _pil(self) -> float:
        s = self.baglanti.son("SYS_STATUS")
        return float(s.battery_remaining) if s is not None and s.battery_remaining >= 0 else 100.0

    @property
    def durum(self) -> AracDurumu:
        x, y, irtifa = self._konum()
        havada = self._havada_mi()
        return AracDurumu(
            x_m=x,
            y_m=y,
            irtifa_m=irtifa,
            pil_yuzde=self._pil(),
            mod=modu_belirle(havada, self.baglanti.silahli_mi(), self.baglanti.mod_adi(), self._ic_mod),
            havada=havada,
            zaman_s=time.monotonic() - self._baslangic,
            hedef=self._hedef,
            hedef_irtifa_m=self._hedef_irtifa_m,
        )

    @property
    def bekleyen_gorev_var(self) -> bool:
        return self._bekleyen is not None

    # ------------------------------------------------------- deney / senaryo

    @property
    def baglanti_var(self) -> bool:
        """Telemetri akıyor ve yer istasyonu kalp atışı gönderiyor mu?"""
        return (not self._baglanti_kesik
                and self.baglanti.mesaj_yasi_s("GLOBAL_POSITION_INT") < _TELEMETRI_ZAMAN_ASIMI_S)

    def baglanti_kes(self) -> None:
        """Bağlantı kopmasını benzetir: kalp atışı durur, komut gönderilmez (O3 tetiklenir)."""
        self._baglanti_kesik = True
        self.baglanti.kalp_atisi_acik = False

    def baglanti_kur(self) -> None:
        self._baglanti_kesik = False
        self.baglanti.kalp_atisi_acik = True

    def hava_ayarla(self, hava: HavaDurumu) -> None:
        """Rüzgârı SITL'in fizik modeline de verir (SIM_WIND_SPD m/s, SIM_WIND_DIR derece)."""
        self.hava = hava
        self.baglanti.parametre_ayarla("SIM_WIND_SPD", round(hava.ruzgar_m_s, 2))
        self.baglanti.parametre_ayarla("SIM_WIND_DIR", hava.ruzgar_yonu_derece)

    def evden_uzaklik_m(self) -> float:
        x, y, _ = self._konum()
        return math.hypot(x, y)

    def durum_metni(self) -> str:
        d = self.durum
        return (
            f"Araç {d.mod.turkce} (ArduPilot modu: {self.baglanti.mod_adi()}), irtifa {d.irtifa_m:.1f} m, "
            f"konum ({d.x_m:.1f}, {d.y_m:.1f}) m, evden {self.evden_uzaklik_m():.0f} m, "
            f"pil %{d.pil_yuzde:.0f}."
        )

    def adim(self, dt_s: float) -> None:
        """Zaman ArduPilot'ta akar; burada yalnızca iç görev durumu güncellenir."""
        x, y, irtifa = self._konum()
        if not self._havada_mi() and not self.baglanti.silahli_mi():
            # Kalkış komutundan hemen sonra otopilotun "motorlar kuruldu" bilgisi (HEARTBEAT)
            # birkaç yüz ms gecikebilir. O arada kalkış görevini silersek araç havalanınca
            # iç mod YERDE kalır ve 0,2 m'de "kalkış tamamlandı / bekliyor" sanılırdı
            # (D2 SITL incelemesinde bulundu). Kalkış bu süre içinde başlamazsa görev silinir.
            if (self._ic_mod == Mod.KALKIS
                    and time.monotonic() - self._kalkis_komut_zamani < _KALKIS_BASLAMA_SURESI_S):
                return
            if self._ic_mod != Mod.YERDE:
                self._ic_mod, self._hedef, self._hedef_irtifa_m, self._bekleyen = Mod.YERDE, None, None, None
            return
        if self._ic_mod == Mod.KALKIS and self._hedef_irtifa_m is not None:
            if irtifa >= self._hedef_irtifa_m - _IRTIFA_PAYI_M:
                self._ic_mod = Mod.BEKLE
        elif self._ic_mod == Mod.GIT and self._hedef is not None:
            if math.hypot(self._hedef.x - x, self._hedef.y - y) <= _VARIS_PAYI_M:
                self._ic_mod, self._hedef = Mod.BEKLE, None

    # -------------------------------------------------------------- komutlar

    def uygula(self, komut: Komut) -> UygulamaSonucu:
        if self._baglanti_kesik:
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
                return self._mod_komutu("RTL", Mod.EVE_DON, "Eve dönülüyor; varınca inilecek.")
            case In():
                return self._mod_komutu("LAND", Mod.INIS, "Olduğu yere iniliyor.")
            case Hiz():
                return self._hiz(komut)
            case Durum():
                return UygulamaSonucu(True, self.durum_metni())
            case Netlestir() | Reddet():
                return UygulamaSonucu(False, "Bu bir araç komutu değil; araca uygulanmaz.")
        raise TypeError(f"Bilinmeyen komut: {komut!r}")

    def _otopilot_reddi(self, ne: str) -> UygulamaSonucu:
        son = list(self.baglanti.durum_mesajlari)[-3:]
        ayrinti = f" Otopilot: {' / '.join(son)}" if son else ""
        return UygulamaSonucu(False, f"Otopilot {ne} reddetti.{ayrinti}")

    def _konum_hedefi_gonder(self, hedef: Nokta, irtifa_m: float) -> bool:
        """Konum hedefini MAV_CMD_DO_REPOSITION ile gönderir; otopilot kabul ederse True.

        SET_POSITION_TARGET mesajına ArduPilot cevap vermez: hedef çitin içindeyse
        sessizce yok sayar. DO_REPOSITION aynı çit denetimini yapar ve sonucu bildirir
        (ArduCopter/GCS_Mavlink.cpp, handle_command_int_do_reposition).
        """
        enlem, boylam = self.ev.kuresele(hedef.x, hedef.y)
        sonuc = self.baglanti.konum_komutu_gonder(
            M.MAV_CMD_DO_REPOSITION, enlem, boylam, irtifa_m,
            p1=-1, p2=M.MAV_DO_REPOSITION_FLAGS_CHANGE_MODE,
        )
        return sonuc == M.MAV_RESULT_ACCEPTED

    _CIT_REDDI = UygulamaSonucu(
        False, "Otopilot hedefi reddetti: hedef otopilot çitinin dışında (yasak bölge, uçuş sınırı ya da irtifa sınırı)."
    )

    def _guided_ol(self) -> bool:
        return self.baglanti.mod_adi() == "GUIDED" or self.baglanti.mod_ayarla("GUIDED")

    def _hiz(self, komut: Hiz) -> UygulamaSonucu:
        """Seyir hızı. WPNAV_SPEED kalıcıdır: GUIDED'da yeni hedefler ve RTL (RTL_SPEED=0) bu hızı kullanır.
        DO_CHANGE_SPEED yürüyen hareketi hemen yeni hıza geçirir (yalnız havada anlamlı)."""
        if komut.hiz_m_s <= 0:
            return UygulamaSonucu(False, "Hız sıfırdan büyük olmalı.")
        if not self.baglanti.parametre_ayarla("WPNAV_SPEED", round(komut.hiz_m_s * 100)):
            return self._otopilot_reddi("hız ayarını (WPNAV_SPEED)")
        if self._havada_mi():
            # param1 = 1: yere göre hız; param2: m/s; param3 = -1: gaz değişmesin.
            sonuc = self.baglanti.komut_gonder(M.MAV_CMD_DO_CHANGE_SPEED, 1, komut.hiz_m_s, -1)
            if sonuc != M.MAV_RESULT_ACCEPTED:
                return self._otopilot_reddi("hız değişimini")
        return UygulamaSonucu(True, f"Seyir hızı {komut.hiz_m_s:g} m/s.")

    def _kalk(self, komut: Kalk) -> UygulamaSonucu:
        if self._havada_mi():
            return UygulamaSonucu(False, "Araç zaten havada.")
        if not self._guided_ol():
            return self._otopilot_reddi("GUIDED moda geçişi")
        self.baglanti.durum_mesajlari.clear()
        if self.baglanti.komut_gonder(M.MAV_CMD_COMPONENT_ARM_DISARM, 1) != M.MAV_RESULT_ACCEPTED:
            return self._otopilot_reddi("motorları kurmayı (ARM)")
        sonuc = self.baglanti.komut_gonder(M.MAV_CMD_NAV_TAKEOFF, 0, 0, 0, 0, 0, 0, komut.irtifa_m)
        if sonuc != M.MAV_RESULT_ACCEPTED:
            return self._otopilot_reddi("kalkışı")
        self._ic_mod, self._hedef, self._hedef_irtifa_m, self._bekleyen = Mod.KALKIS, None, komut.irtifa_m, None
        self._kalkis_komut_zamani = time.monotonic()
        return UygulamaSonucu(True, f"{komut.irtifa_m:.0f} metreye kalkılıyor.")

    def _irtifa_degistir(self, komut: Yuksel | Alcal) -> UygulamaSonucu:
        if not self._havada_mi():
            return UygulamaSonucu(False, "Araç yerde; önce kalkmalı.")
        if self.baglanti.mod_adi() in ("RTL", "LAND"):
            return UygulamaSonucu(False, f"Araç {self.baglanti.mod_adi()} modunda; irtifa değiştirilemez.")
        x, y, irtifa = self._konum()
        temel = self._hedef_irtifa_m if self._hedef_irtifa_m is not None else irtifa
        if komut.hedef_irtifa_m is not None:
            yeni = komut.hedef_irtifa_m
        else:
            assert komut.miktar_m is not None
            yeni = temel + (komut.miktar_m if isinstance(komut, Yuksel) else -komut.miktar_m)
        if yeni <= 0:
            return UygulamaSonucu(False, "Yere kadar alçalınamaz; inmek için 'in' komutu kullanılmalı.")
        hedef = self._hedef if (self._ic_mod == Mod.GIT and self._hedef) else Nokta(x=x, y=y)
        if not self._konum_hedefi_gonder(hedef, yeni):
            return self._CIT_REDDI
        self._hedef_irtifa_m = yeni
        return UygulamaSonucu(True, f"Hedef irtifa {yeni:.0f} m.")

    def _git(self, komut: Git) -> UygulamaSonucu:
        if not self._havada_mi():
            return UygulamaSonucu(False, "Araç yerde; önce kalkmalı.")
        if komut.hedef is None:
            return UygulamaSonucu(False, "Adlı nokta koordinata çevrilmeden araca gönderilemez.")
        irtifa = komut.irtifa_m if komut.irtifa_m is not None else (self._hedef_irtifa_m or self._konum()[2])
        if not self._konum_hedefi_gonder(komut.hedef, irtifa):
            return self._CIT_REDDI
        self._ic_mod, self._hedef, self._hedef_irtifa_m, self._bekleyen = Mod.GIT, komut.hedef, irtifa, None
        return UygulamaSonucu(True, f"({komut.hedef.x:.0f}, {komut.hedef.y:.0f}) noktasına gidiliyor.")

    def _yerinde_bekle(self) -> bool:
        """BRAKE modu: araç olabildiğince çabuk durur ve durduğu yerde kalır.

        O anki konumu hedef vermek yetmez: araç hızlıysa (WPNAV_SPEED) frenlerken o
        noktayı geçer ve GERİ döner. SITL'de 10 m/s'de ~20 m ileri kayıp geri döndüğü
        görüldü. Sonraki git / yuksel / devam komutları DO_REPOSITION ile GUIDED'a döner.
        """
        x, y, irtifa = self._konum()
        if not self.baglanti.mod_ayarla("BRAKE"):
            if not self._konum_hedefi_gonder(Nokta(x=x, y=y), irtifa):
                return False
        self._ic_mod, self._hedef, self._hedef_irtifa_m = Mod.BEKLE, None, irtifa
        return True

    def _dur(self) -> UygulamaSonucu:
        if not self._havada_mi():
            return UygulamaSonucu(False, "Araç yerde; durdurulacak bir hareket yok.")
        su_an = self.durum.mod
        if su_an != Mod.BEKLE:
            self._bekleyen = _Bekleyen(su_an, self._hedef, self._hedef_irtifa_m)
        if not self._yerinde_bekle():
            return self._otopilot_reddi("durmayı (BRAKE)")
        return UygulamaSonucu(True, "Duruldu, olduğu yerde bekliyor.")

    def _devam(self) -> UygulamaSonucu:
        g = self._bekleyen
        if g is None or self.durum.mod != Mod.BEKLE:
            return UygulamaSonucu(False, "Devam edilecek bir görev yok.")
        self._bekleyen = None
        if g.mod == Mod.EVE_DON:
            return self._mod_komutu("RTL", Mod.EVE_DON, "Yarım kalan eve dönüşe devam ediliyor.")
        if g.mod == Mod.INIS:
            return self._mod_komutu("LAND", Mod.INIS, "Yarım kalan inişe devam ediliyor.")
        x, y, _ = self._konum()
        hedef = g.hedef or Nokta(x=x, y=y)
        if not self._konum_hedefi_gonder(hedef, g.hedef_irtifa_m or self._konum()[2]):
            self._bekleyen = g
            return self._CIT_REDDI
        self._ic_mod, self._hedef, self._hedef_irtifa_m = g.mod, g.hedef, g.hedef_irtifa_m
        return UygulamaSonucu(True, f"Yarım kalan göreve devam ediliyor (araç {g.mod.turkce}).")

    def _iptal(self) -> UygulamaSonucu:
        if not self._havada_mi():
            return UygulamaSonucu(False, "Araç yerde; iptal edilecek görev yok.")
        if self._bekleyen is None and self.durum.mod == Mod.BEKLE:
            return UygulamaSonucu(False, "İptal edilecek görev yok.")
        self._bekleyen = None
        if not self._yerinde_bekle():
            return self._otopilot_reddi("durmayı (BRAKE)")
        return UygulamaSonucu(True, "Görev iptal edildi, olduğu yerde bekliyor.")

    def _mod_komutu(self, ap_modu: str, ic_mod: Mod, mesaj: str) -> UygulamaSonucu:
        if not self._havada_mi():
            return UygulamaSonucu(False, "Araç zaten yerde.")
        if not self.baglanti.mod_ayarla(ap_modu):
            return self._otopilot_reddi(f"{ap_modu} moduna geçişi")
        self._ic_mod, self._hedef, self._bekleyen = ic_mod, None, None
        self._hedef_irtifa_m = 0.0 if ic_mod == Mod.INIS else self._hedef_irtifa_m
        return UygulamaSonucu(True, mesaj)
