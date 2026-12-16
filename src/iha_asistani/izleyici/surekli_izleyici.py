"""Sürekli izleyici (TASARIM.md Bölüm 6.2, parça [7], aşama A6).

Uçuş boyunca (varsayılan: saniyede beş kez) koşulları izler; gerekirse pilotu uyarır
ya da kendisi güvenli bir eyleme geçer:

    S1  Pil, eve dönüş eşiğine indi (mesafe + rüzgâr)   -> bildir, eve dön
    S2  Pil, eve dönmeye bile yetmiyor                   -> en yakın güvenli iniş noktasına git ve in
                                                            (ulaşılabilir nokta yoksa olduğu yere in)
    S3  Rüzgâr / yağış / görüş sınırı aşıldı             -> eve dön; fırtınada olduğu yere in
    S4  Yeni NOTAM açıldı, araç içinde ya da rotası üstünde
                                                         -> içindeyse en kısa yoldan çık;
                                                            rotası üstündeyse dur ve pilota sor
    S5  Bağlantı koptu                                   -> pilotu bilgilendir; otopilot kendi
                                                            başına olduğu yere iner (O3, Madde 18)

Otomatik komutlar uçuş yöneticisinin `otomatik_isle` girişinden geçer ve kayda
"izleyici" kaynağıyla yazılır.

Pilotun yetkisi: S1'de araç bir kez eve döndürülür; pilot bunu durdurursa izleyici
zorlamaz, belirli aralıklarla hatırlatır. S2 (kritik pil) ve S3 her seviyede bir kez uygulanır.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field

from iha_asistani.arac.basit_simulator import AracDurumu, Mod
from iha_asistani.guvenlik.geometri import cokgen_icinde_mi, rota_cokgenden_gecer_mi, uzaklik
from iha_asistani.guvenlik.kurallar import EV, KALABALIK, YasakBolge
from iha_asistani.komutlar import Dur, EveDon, Git, In, Nokta
from iha_asistani.yonetici.ucus_yoneticisi import UcusYoneticisi

_VARIS_PAYI_M = 2.0
_CIKIS_PAYI_M = 20.0


def _yeni(b) -> str:
    """Uyarı başı: "Yeni yasak bölge" ya da (kalabalık senaryosu) "Yeni kalabalık alan"."""
    return "Yeni kalabalık alan" if b.tur == KALABALIK else "Yeni yasak bölge"


@dataclass(frozen=True)
class Uyari:
    kod: str            # "S1" ... "S5"
    seviye: str         # "bilgi" | "uyari" | "kritik"
    mesaj: str          # pilota gösterilecek Türkçe mesaj
    zaman_s: float
    eylem: str | None = None  # izleyicinin kendi başına yaptığı (ör. "eve_don")


def _p(yuzde: float) -> str:
    return "∞" if math.isinf(yuzde) else f"%{yuzde:.0f}"


def cikis_adaylari(p: Nokta, bolge: YasakBolge, pay_m: float = _CIKIS_PAYI_M) -> list[Nokta]:
    """Bölgenin içindeki p'den dışarı çıkış noktaları, yakından uzağa.

    Her kenar için: p'nin kenara dik izdüşümü ve kenar boyunca birkaç nokta; hepsi kenardan
    dışarı doğru pay kadar ötede. En yakın çıkış başka bir yasak bölgeye düşerse ya da yolu
    başka bir bölgeden geçerse izleyici sıradaki adayı dener (D2'de bulunan sorun).
    """
    k = bolge.kose_noktalari
    m = bolge.merkez()
    adaylar: list[tuple[float, Nokta]] = []
    for i in range(len(k)):
        a, b = k[i], k[(i + 1) % len(k)]
        ex, ey = b.x - a.x, b.y - a.y
        boy = math.hypot(ex, ey) or 1e-9
        nx, ny = ey / boy, -ex / boy                       # kenara dik birim yön
        orta = Nokta(x=(a.x + b.x) / 2, y=(a.y + b.y) / 2)
        if (orta.x - m.x) * nx + (orta.y - m.y) * ny < 0:  # dışarıyı göstersin
            nx, ny = -nx, -ny
        t_dik = max(0.0, min(1.0, ((p.x - a.x) * ex + (p.y - a.y) * ey) / (boy * boy)))
        for t in (t_dik, 0.1, 0.3, 0.5, 0.7, 0.9):
            kenar = Nokta(x=a.x + t * ex, y=a.y + t * ey)
            nokta = Nokta(x=kenar.x + nx * pay_m, y=kenar.y + ny * pay_m)
            adaylar.append((uzaklik(p, nokta), nokta))
    adaylar.sort(key=lambda x: x[0])
    return [n for _, n in adaylar]


def en_yakin_cikis_noktasi(p: Nokta, bolge: YasakBolge, pay_m: float = _CIKIS_PAYI_M) -> Nokta:
    """Çokgenin içindeki p noktasından bölgenin dışına en kısa yol (kenara dik), + pay."""
    en_iyi: tuple[float, Nokta] | None = None
    k = bolge.kose_noktalari
    for i in range(len(k)):
        a, b = k[i], k[(i + 1) % len(k)]
        ex, ey = b.x - a.x, b.y - a.y
        boy2 = ex * ex + ey * ey or 1e-9
        t = max(0.0, min(1.0, ((p.x - a.x) * ex + (p.y - a.y) * ey) / boy2))
        izdusum = Nokta(x=a.x + t * ex, y=a.y + t * ey)
        mesafe = uzaklik(p, izdusum)
        if en_iyi is None or mesafe < en_iyi[0]:
            en_iyi = (mesafe, izdusum)
    assert en_iyi is not None
    mesafe, kenar = en_iyi
    if mesafe < 1e-6:  # tam kenardaysa merkezden uzaklaşan yönde çık
        m = bolge.merkez()
        dx, dy = kenar.x - m.x, kenar.y - m.y
    else:
        dx, dy = kenar.x - p.x, kenar.y - p.y
    boy = math.hypot(dx, dy) or 1.0
    return Nokta(x=kenar.x + dx / boy * pay_m, y=kenar.y + dy / boy * pay_m)


@dataclass
class _UcusBayraklari:
    """Bir uçuş boyunca "bunu zaten yaptım" bilgileri. İnince sıfırlanır."""

    s1_yapildi: bool = False
    s1_son_hatirlatma_s: float = -math.inf
    s2_hedef: Nokta | None = None
    s2_yapildi: bool = False
    s3_seviye: str | None = None  # None | "eve_don" | "in"


@dataclass
class SurekliIzleyici:
    yonetici: UcusYoneticisi
    # 0,2 sn: SITL D2 ölçümünde 1 sn'lik aralıkla, rotadaki yeni NOTAM'da araç frenlerken
    # bölgeye girebildi (docs/d2_kriz_sonuclari.md).
    kontrol_araligi_s: float = 0.2
    # Yasak bölgeler değişince çağrılır (ör. SITL'de otopilot çitini yeniden yazmak, dinamik O1).
    bolge_degisince: list[Callable[[], object]] = field(default_factory=list)
    uyarilar: list[Uyari] = field(default_factory=list)

    def __post_init__(self) -> None:
        self._son_kontrol_s = -math.inf
        self._bilinen_bolgeler: set[YasakBolge] = set(self.yonetici.guvenlik.baglam.yasak_bolgeler)
        self._baglanti_vardi = True
        self._b = _UcusBayraklari()

    @property
    def _guvenlik(self):
        return self.yonetici.guvenlik

    def _arac_baglantisi_var(self) -> bool:
        return getattr(self.yonetici.arac, "baglanti_var", True)

    # ------------------------------------------------------------------ giriş

    def kontrol_et(self, zorla: bool = False) -> list[Uyari]:
        """Koşulları denetler; yeni uyarıları döner. Sık çağrılabilir, aralığı kendisi tutar."""
        d = self.yonetici.arac.durum
        if not zorla and d.zaman_s - self._son_kontrol_s < self.kontrol_araligi_s:
            return []
        self._son_kontrol_s = d.zaman_s

        yeni: list[Uyari] = []
        yeni += self._s5_baglanti(d)
        if self._arac_baglantisi_var():
            yeni += self._s4_yasak_bolgeler(d)
            if d.havada:
                d = self.yonetici.arac.durum  # S4 bir şey yaptıysa güncel durum
                yeni += self._s1_s2_pil(d)
                yeni += self._s3_hava(self.yonetici.arac.durum)
                self._s2_varis(self.yonetici.arac.durum)
        if not d.havada and d.mod == Mod.YERDE:
            self._b = _UcusBayraklari()
        self.uyarilar += yeni
        return yeni

    # ------------------------------------------------------------- yardımcı

    def _uyari(self, kod: str, seviye: str, mesaj: str, d: AracDurumu, eylem: str | None = None) -> Uyari:
        return Uyari(kod=kod, seviye=seviye, mesaj=mesaj, zaman_s=round(d.zaman_s, 1), eylem=eylem)

    def _otomatik(self, komut, neden: str, kurallar: tuple[str, ...] = ("G3", "G4", "G8", "G10")) -> bool:
        return self.yonetici.otomatik_isle(komut, neden, kurallar).basarili

    # ------------------------------------------------------------------ S1/S2

    def _s1_s2_pil(self, d: AracDurumu) -> list[Uyari]:
        a = self._guvenlik.ayarlar
        konum = Nokta(x=d.x_m, y=d.y_m)
        eve = self._guvenlik.eve_donus_pil_yuzde(konum)
        if math.isinf(eve):
            return []  # rüzgâra karşı ilerlenemiyor: sorun pil değil hava, S3 ilgilenir

        # S2: eve dönmeye bile yetmiyor.
        if d.pil_yuzde <= eve + a.kritik_pil_payi_yuzde:
            if self._b.s2_yapildi or d.mod == Mod.INIS:
                return []
            self._b.s2_yapildi = True
            hedef = self._ulasilabilir_inis_noktasi(konum, d.pil_yuzde)
            # Pil aşağı, gereken yukarı yuvarlanır: "%21, gereken %21" gibi çelişkili görünmesin.
            on = (f"Pil %{math.floor(d.pil_yuzde)}, eve dönmeye yetmiyor "
                  f"(gereken %{math.ceil(eve + a.kritik_pil_payi_yuzde)}).")
            if hedef is not None and uzaklik(konum, hedef) > _VARIS_PAYI_M:
                if self._otomatik(Git(hedef=hedef), "S2: kritik pil, güvenli iniş noktasına"):
                    self._b.s2_hedef = hedef
                    return [self._uyari("S2", "kritik",
                                        f"{on} En yakın güvenli iniş noktasına ({hedef.x:.0f}, {hedef.y:.0f}) "
                                        "gidilip inilecek.", d, "git")]
            self._otomatik(In(), "S2: kritik pil, olduğu yere iniş", kurallar=("G8",))
            return [self._uyari("S2", "kritik", f"{on} Ulaşılabilir güvenli iniş noktası yok; olduğu yere iniliyor.",
                                d, "in")]

        # S1: eve dönüş eşiği.
        esik = eve + a.yedek_pil_yuzde
        if d.pil_yuzde > esik:
            return []
        if d.mod in (Mod.EVE_DON, Mod.INIS) or self._b.s2_hedef is not None:
            return []
        if not self._b.s1_yapildi:
            self._b.s1_yapildi = True
            self._b.s1_son_hatirlatma_s = d.zaman_s
            self._otomatik(EveDon(), "S1: pil eve dönüş eşiğinde", kurallar=("G8",))
            return [self._uyari("S1", "uyari",
                                f"Pil %{math.floor(d.pil_yuzde)}; eve dönüş için %{math.ceil(esik)} gerekiyor "
                                f"(%{a.yedek_pil_yuzde:.0f} yedek dahil). {self.yonetici.donus_metni()}.",
                                d, "eve_don")]
        # Pilot eve dönüşü durdurdu: zorlamadan hatırlat.
        if d.zaman_s - self._b.s1_son_hatirlatma_s >= a.s1_hatirlatma_araligi_s:
            self._b.s1_son_hatirlatma_s = d.zaman_s
            return [self._uyari("S1", "uyari",
                                f"Pil {_p(d.pil_yuzde)}, eve dönüş sınırının altında. Eve dönmeniz önerilir.", d)]
        return []

    def _ulasilabilir_inis_noktasi(self, konum: Nokta, pil: float) -> Nokta | None:
        return self._guvenlik.ulasilabilir_inis_noktasi(konum, pil)

    def _s2_varis(self, d: AracDurumu) -> None:
        h = self._b.s2_hedef
        if h is None or d.mod == Mod.INIS:
            return
        if d.mod == Mod.BEKLE and uzaklik(Nokta(x=d.x_m, y=d.y_m), h) <= _VARIS_PAYI_M:
            self._b.s2_hedef = None
            self._otomatik(In(), "S2: güvenli iniş noktasına varıldı, iniş", kurallar=("G8",))

    # --------------------------------------------------------------------- S3

    def _s3_hava(self, d: AracDurumu) -> list[Uyari]:
        a, h = self._guvenlik.ayarlar, self._guvenlik.baglam.hava
        nedenler = []
        if h.ruzgar_kt > a.ucus_azami_ruzgar_kt:
            nedenler.append(f"rüzgâr {h.ruzgar_kt:.0f} kt (sınır {a.ucus_azami_ruzgar_kt:.0f} kt)")
        if h.yagis_mm_saat > a.azami_yagis_mm_saat:
            nedenler.append(f"yağış saatte {h.yagis_mm_saat:.0f} mm (sınır {a.azami_yagis_mm_saat:.0f} mm)")
        if h.gorus_m < a.asgari_gorus_m:
            nedenler.append(f"görüş {h.gorus_m:.0f} m (en az {a.asgari_gorus_m:.0f} m)")

        if not nedenler:
            if self._b.s3_seviye is not None:
                self._b.s3_seviye = None
                return [self._uyari("S3", "bilgi", "Hava yeniden sınırların içinde.", d)]
            return []

        seviye = "in" if h.ruzgar_kt >= a.firtina_ruzgar_kt else "eve_don"
        if self._b.s3_seviye == seviye or (self._b.s3_seviye == "in"):
            return []
        self._b.s3_seviye = seviye
        neden = ", ".join(nedenler)
        if seviye == "in":
            if d.mod != Mod.INIS:
                self._otomatik(In(), "S3: fırtına, olduğu yere iniş", kurallar=("G8",))
            return [self._uyari("S3", "kritik",
                                f"Fırtına: {neden}. Araç eve ilerleyemeyebilir; olduğu yere iniliyor.", d, "in")]
        if d.mod not in (Mod.EVE_DON, Mod.INIS):
            self._otomatik(EveDon(), "S3: hava sınırı aşıldı, eve dönüş", kurallar=("G8",))
        return [self._uyari("S3", "uyari", f"Hava sınırı aşıldı: {neden}. {self.yonetici.donus_metni()}.",
                            d, "eve_don")]

    # --------------------------------------------------------------------- S4

    def _s4_yasak_bolgeler(self, d: AracDurumu) -> list[Uyari]:
        simdiki = set(self._guvenlik.baglam.yasak_bolgeler)
        yeni_bolgeler = [b for b in self._guvenlik.baglam.yasak_bolgeler if b not in self._bilinen_bolgeler]
        kalkan = [b for b in self._bilinen_bolgeler if b not in simdiki]
        if not yeni_bolgeler and not kalkan:
            return []
        self._bilinen_bolgeler = simdiki

        # Otopilot çitini yazmak (kanca) SITL'de ~1,5 sn sürer (D2 ölçümü). Sıra duruma göre:
        # - Araç yeni bölgenin İÇİNDEYSE önce çit yazılır: otopilot "çit ihlali" deyip RTL'e geçer,
        #   ardından bizim çıkış komutumuz bunu geçersiz kılar. Ters sırada RTL çıkış komutunu
        #   ezer ve araç (ev de bölgedeyse) bölgenin içine iner (D2 SITL'de 5/5 böyle oldu).
        # - Değilse önce araç durdurulur, SONRA çit yazılır: araç o 1,5 sn'de ilerlemesin.
        konum = Nokta(x=d.x_m, y=d.y_m)
        icinde = d.havada and any(cokgen_icinde_mi(konum, b.kose_noktalari) for b in yeni_bolgeler)
        cit_uyarilari = self._kancalari_cagir(d) if icinde else []
        uyarilar = [self._uyari("S4", "bilgi", f"{b.tanim()} kaldırıldı.", d) for b in kalkan]
        for b in yeni_bolgeler:
            uyarilar.append(self._yeni_bolge(b, d))
            d = self.yonetici.arac.durum
        if not icinde:
            cit_uyarilari = self._kancalari_cagir(d)
        return uyarilar + cit_uyarilari

    def _kancalari_cagir(self, d: AracDurumu) -> list[Uyari]:
        """Kancaları çağırır. Biri başarısız olursa (hata ya da `basarili=False` rapor) pilot uyarılır:
        otopilot çiti (ikinci katman) yeni bölgeyi bilmiyor olabilir."""
        basarisiz = False
        for kanca in self.bolge_degisince:
            try:
                sonuc = kanca()
            except Exception:  # otopilot senkronu başarısız olsa da izleme sürmeli
                basarisiz = True
                continue
            if getattr(sonuc, "basarili", True) is False:
                basarisiz = True
        if not basarisiz:
            return []
        return [self._uyari("S4", "uyari", "Otopilot çiti güncellenemedi; otopilotun kendi çiti yeni yasak "
                                           "bölgeyi bilmiyor olabilir. Bölgeden uzak durun.", d)]

    def _yeni_bolge(self, b: YasakBolge, d: AracDurumu) -> Uyari:
        konum = Nokta(x=d.x_m, y=d.y_m)
        if cokgen_icinde_mi(konum, b.kose_noktalari):
            if not d.havada:
                return self._uyari("S4", "uyari", f"{_yeni(b)} açıldı: {b.ad}. Araç bölgenin içinde, "
                                                  "kalkış yapılamaz.", d)
            cikis = self._guvenli_cikis(konum, b)
            if cikis is None or not self._otomatik(
                Git(hedef=cikis), f"S4: {b.ad} içinden çıkış", kurallar=("G8", "G10")
            ):
                self._otomatik(Dur(), f"S4: {b.ad} içinde, çıkış yolu yok", kurallar=("G8",))
                return self._uyari("S4", "kritik", f"Araç yeni açılan {b.ad} bölgesinin içinde ve güvenli çıkış "
                                                   "bulunamadı; araç durduruldu. Lütfen talimat verin.", d, "dur")
            return self._uyari("S4", "kritik", f"Araç yeni açılan {b.ad} bölgesinin içinde; en kısa yoldan "
                                               f"({cikis.x:.0f}, {cikis.y:.0f}) noktasına çıkılıyor.", d, "git")

        hedef = self._yol_hedefi(d)
        if hedef is not None and (rota_cokgenden_gecer_mi(konum, hedef, b.kose_noktalari)
                                  or cokgen_icinde_mi(hedef, b.kose_noktalari)):
            otomatik = self._otomatik_donus_kesildi(b, konum, d)
            if otomatik is not None:
                return otomatik
            self._otomatik(Dur(), f"S4: {b.ad} rota üstünde", kurallar=("G8",))
            oneri = self._guvenlik.g4_rota_yasak_bolgeden(konum, hedef, d.pil_yuzde)
            ek = f" {oneri.alternatif}" if oneri and oneri.alternatif else ""
            # Önerilen dolaşan rota onaylanabilir olsun ("evet" / "olur" / düğme).
            asil = Git(hedef=hedef)
            ayaklar = self._guvenlik.dolasma_ayaklari(asil, self.yonetici.arac.durum) if oneri else None
            if ayaklar:
                self.yonetici.oneri_birak(ayaklar[0], tuple(ayaklar[1:]), asil)
                ek += " Uygulamak için 'evet' deyin."
            return self._uyari("S4", "uyari", f"{_yeni(b)} {b.ad} rotanın üstünde; araç durduruldu. "
                                              f"Yeni hedef verin ya da 'iptal' deyin.{ek}", d, "dur")
        return self._uyari("S4", "bilgi", f"{_yeni(b)} açıldı: {b.ad}. Araç ve rotası etkilenmiyor.", d)

    def _otomatik_donus_kesildi(self, b: YasakBolge, konum: Nokta, d: AracDurumu) -> Uyari | None:
        """Yeni bölge izleyicinin KENDİ başlattığı acil dönüşün yolunu kesti mi?

        Durup pilota sormak burada yetmez: S2'de pil kritik, S3'te hava sınırı aşılmış. Bu kurallar
        bir kez çalıştığı için kendiliğinden yeniden devreye girmez; pilotun "devam" demesi de
        G5'e (pil) takılır. Araç havada asılı kalırdı. Bu yüzden:
          S2 -> yolu temiz başka bir güvenli iniş noktası, yoksa olduğu yere iniş
          S3 (eve dönüş) -> olduğu yere iniş
        Pilotun kendi verdiği görevlerde ve S1'de (pilot durdurabilir) eskisi gibi durulup sorulur.
        """
        if self._b.s2_hedef is not None and d.mod == Mod.GIT:
            self._b.s2_hedef = None
            yeni = self._ulasilabilir_inis_noktasi(konum, d.pil_yuzde)   # yeni bölge de denetlenir
            if (yeni is not None and uzaklik(konum, yeni) > _VARIS_PAYI_M
                    and self._otomatik(Git(hedef=yeni), f"S2: {b.ad} yolu kapattı, başka güvenli iniş noktasına")):
                self._b.s2_hedef = yeni
                return self._uyari("S4", "kritik", f"{_yeni(b)} {b.ad} güvenli iniş noktasının yolunu "
                                                   f"kapattı; pil kritik, başka bir güvenli iniş noktasına "
                                                   f"({yeni.x:.0f}, {yeni.y:.0f}) gidilip inilecek.", d, "git")
            self._otomatik(In(), f"S2: {b.ad} yolu kapattı, olduğu yere iniş", kurallar=("G8",))
            return self._uyari("S4", "kritik", f"{_yeni(b)} {b.ad} güvenli iniş noktasının yolunu kapattı; "
                                               "pil kritik ve ulaşılabilir başka nokta yok, olduğu yere iniliyor.",
                               d, "in")
        if self._b.s3_seviye == "eve_don" and d.mod == Mod.EVE_DON:
            self._otomatik(In(), f"S3: {b.ad} eve dönüş yolunu kapattı, olduğu yere iniş", kurallar=("G8",))
            return self._uyari("S4", "kritik", f"{_yeni(b)} {b.ad} eve dönüş yolunu kapattı; hava sınırı "
                                               "aşıldığı için beklenmiyor, olduğu yere iniliyor.", d, "in")
        return None

    def _guvenli_cikis(self, konum: Nokta, b: YasakBolge) -> Nokta | None:
        """En yakın güvenli çıkış: nokta ve yol başka hiçbir yasak bölgeye değmez, ev
        yarıçapının içindedir. Çıkış komutu G3/G4'ü atladığı için (araç zaten bir bölgenin
        içinde) bu denetim burada yapılır. Hiçbiri uygun değilse None (araç durup sorar)."""
        baska = [z for z in self._guvenlik.baglam.yasak_bolgeler if z is not b]
        sinir = self._guvenlik.ayarlar.ev_yaricapi_m
        for c in cikis_adaylari(konum, b):
            if math.hypot(c.x, c.y) > sinir:
                continue
            if cokgen_icinde_mi(c, b.kose_noktalari):
                continue  # girintili bölgede "dışarı" yönü yanlış bulunabilir; aday yine içeride
            if any(cokgen_icinde_mi(c, z.kose_noktalari) or rota_cokgenden_gecer_mi(konum, c, z.kose_noktalari)
                   for z in baska):
                continue
            return c
        return None

    def _yol_hedefi(self, d: AracDurumu) -> Nokta | None:
        if d.mod == Mod.EVE_DON:
            return self.yonetici.donus_hedefi()[0]   # SITL'de en yakın güvenli iniş noktası olabilir
        if d.mod == Mod.GIT and d.hedef is not None:
            return d.hedef
        return None

    # --------------------------------------------------------------------- S5

    def _s5_baglanti(self, d: AracDurumu) -> list[Uyari]:
        var = self._arac_baglantisi_var()
        if var == self._baglanti_vardi:
            return []
        self._baglanti_vardi = var
        if not var:
            if not d.havada:
                return [self._uyari("S5", "uyari", "Araçla bağlantı koptu.", d)]
            return [self._uyari("S5", "kritik", "Araçla bağlantı koptu. Bağlantı birkaç saniye içinde gelmezse "
                                                "otopilot olduğu yere inecek (eve dönüş yolu evlerin üstünden geçebilir).", d)]
        # Bağlantı geldi: otopilot bu arada kendi başına inişe geçmiş olabilir.
        y = self.yonetici
        if d.mod == Mod.INIS and not isinstance(y.aktif_gorev, In):
            y.aktif_gorev, y.bekleyen_gorev = In(), None
            return [self._uyari("S5", "bilgi", "Bağlantı geri geldi. Otopilot bağlantı kopukken olduğu yere "
                                               "inişe geçmiş; iniş sürüyor. Pilot isterse yeniden komut verebilir.", d)]
        return [self._uyari("S5", "bilgi", "Bağlantı geri geldi.", d)]
