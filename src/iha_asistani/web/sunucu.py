"""Web arayüzü sunucusu (TASARIM.md parça [8], aşama A4).

Ne yapar?
- Tarayıcıya pilot ekranını (harita + konsol + telemetri) verir.
- Yazılı komutu alır: dil modeli -> uçuş yöneticisi -> güvenlik -> simülatör.
- Düğme ve harita tıklamalarını (dil modelini atlayarak) doğrudan komut olarak işler.
- Simülatörü arka planda gerçek zamanlı ilerletir ve telemetriyi WebSocket ile yayınlar.

Kilit kuralı: Simülatöre ve yöneticiye aynı anda tek iş dokunur (`self.kilit`).
Dil modeli yavaş olabileceği (ilk komut ~1 dk) için model ÇALIŞIRKEN kilit tutulmaz.
"""

from __future__ import annotations

import asyncio
import collections
import contextlib
import math
import dataclasses
import datetime
import platform
import re
import threading
import time
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError

from iha_asistani.anlama import KomutAnlayici, OllamaIstemcisi
from iha_asistani.arac import BasitSimulator
from iha_asistani.arac.arayuz import Arac
from iha_asistani.arac.konum import ev_bilgisi_yukle
from iha_asistani.canli_hava import KAYNAK_ADI, CanliHava
from iha_asistani.guvenlik import KALABALIK, GuvenlikBaglami, GuvenlikKatmani, HavaDurumu, YasakBolge
from iha_asistani.anlama.komut_anlayici import MODEL_SECENEKLERI, TALIMAT_SURUMU
from iha_asistani.izleyici import SurekliIzleyici, Uyari
from iha_asistani.izleyici.guvenlik_ozeti import guvenlik_ozeti
from iha_asistani.kayit import UcusKaydi, git_surumu, kayit_oku
from iha_asistani.kayit.indirme import tarihe_gore_kayitlar, zip_olustur
from iha_asistani.kayit.rapor import kayit_listesi, rapor_olustur
from iha_asistani.kayit.ucus_kaydi import VARSAYILAN_KLASOR
from iha_asistani.komutlar import Git, Nokta, komutu_coz
from iha_asistani.yonetici import UcusYoneticisi, YoneticiYaniti
from iha_asistani.web.model_secimi import ModelKurucu, servis_adi
from iha_asistani.anlama.bulut_istemcisi import BulutAyarHatasi

STATIK_KLASOR = Path(__file__).parent / "statik"


# Pilot ekranında haritanın altında gösterilir (kaynak: SHGM İHATTYS, kullanıcı baktı).
HAVA_SAHASI_NOTU = (
    "Gerçek durum: Turgutlu'nun tamamı SHGM İHATTYS haritasında kırmızı bölge (son kontrol: 1 Aralık 2026); "
    "gerçek uçuş izne tabidir (SHT-İHA 2026, Madde 12). Haritadaki NOTAM ve akaryakıt bölgeleri örnektir; "
    "turuncu alan kalabalık alandır (Madde 15)."
)


def ornek_baglam() -> GuvenlikBaglami:
    """Deneme haritası: ev konumunun (ev_konumu.json) çevresindeki GERÇEK yerler.

    Konumlar 1 Aralık 2026'da pilot ekranının gerçek haritasından (OpenStreetMap) okundu;
    evden metre olarak (x doğu, y kuzey). Ev: Hasan Ferdi Turgutlu Teknoloji Fakültesi'nin
    batısındaki açık alan. Ev konumu değişirse bunlar da yeniden okunmalı.
    Gerçek hava sahası durumu (SHGM İHATTYS haritası, son kontrol: 1 Aralık 2026): Turgutlu'nun
    tamamı, fakülte çevresi dahil, kırmızı bölgededir; gerçek uçuş izne tabidir (SHT-İHA 2026,
    Madde 12). Bu yüzden deneyler ArduPilot SITL'de yapılır ve aşağıdaki iki yasak bölge
    ÖRNEKTİR (İHATTYS verisi değildir). Alphard Çarşı ise gerçek sınırlarıyla (OpenStreetMap)
    kalabalık alan olarak girilir (Madde 15).
    """
    return GuvenlikBaglami(
        yasak_bolgeler=[
            # Örnek geçici yasak bölge: Acarlar mahallesinin üstü (G3 / G4 denemeleri).
            YasakBolge(
                "Örnek NOTAM",
                (Nokta(x=-50, y=150), Nokta(x=50, y=150), Nokta(x=50, y=250), Nokta(x=-50, y=250)),
                kaynak="örnek (deney için, İHATTYS verisi değil)",
            ),
            # Fakültenin güney kenarındaki akaryakıt istasyonu, 60 m x 60 m. "kavşağa git"
            # rotası üstünden geçer: G4 (dolaşan rota) gerçek bir yerde gösterilebilir.
            YasakBolge(
                "Akaryakıt istasyonu",
                (Nokta(x=61, y=-13), Nokta(x=121, y=-13), Nokta(x=121, y=47), Nokta(x=61, y=47)),
                kaynak="örnek (deney için, İHATTYS verisi değil)",
            ),
            # Alphard Çarşı (alışveriş merkezi), OpenStreetMap yolu 1214924439'un köşeleri.
            YasakBolge(
                "Alphard Çarşı",
                (Nokta(x=229, y=-63), Nokta(x=162, y=-105), Nokta(x=151, y=-74), Nokta(x=154, y=-73),
                 Nokta(x=152, y=-69), Nokta(x=185, y=-59), Nokta(x=205, y=-45), Nokta(x=212, y=-46),
                 Nokta(x=223, y=-52)),
                tur=KALABALIK,
                kaynak="kalabalık alan, SHT-İHA 2026 Madde 15 (sınırlar: OpenStreetMap)",
            ),
        ],
        noktalar={
            "fakülte": Nokta(x=60, y=55),      # A Blok ile B Blok arası
            "park": Nokta(x=-135, y=116),      # kuzeybatıdaki yeşil alan
            "yurt": Nokta(x=238, y=252),       # öğrenci yurdu
            "çarşı": Nokta(x=190, y=-72),      # Alphard Çarşı binasının ortası (kalabalık alan)
            "kavşak": Nokta(x=236, y=-5),      # D300 göbek kavşağı
        },
        # Ev de güvenli iniş yeri sayılır (RALLY_INCL_HOME); ek olarak yeşil alan.
        guvenli_inis_noktalari=[Nokta(x=-135, y=116)],
    )


class MetinIstegi(BaseModel):
    metin: str = Field(min_length=1, max_length=500)
    # A7: komut sesle mi geldi? Sesliyse tarayıcının tanıma güveni ve konuşma süresi.
    kaynak: Literal["yazi", "ses"] = "yazi"
    ses_guveni: float | None = Field(None, ge=0, le=1)
    ses_sure_s: float | None = Field(None, ge=0)
    # Pilot ekranındaki "Kalkış irtifası" kutusu: "kalk" deyip yükseklik söylenmezse kullanılır.
    varsayilan_kalkis_m: float | None = Field(None, gt=0, le=1000)


class ModelIstegi(BaseModel):
    """Pilot ekranındaki model menüsü: hangi model komutları anlasın (bkz. model_secimi.SECENEKLER)."""
    kod: str = Field(min_length=1, max_length=40)


class GecikmeIstegi(BaseModel):
    """Sesli komutun uçtan uca gecikmesi (tarayıcı ölçer, saniye).

    tanima_s    : konuşma bitti -> konuşma tanımanın kesin sonucu
    istek_s     : komut sunucuya gönderildi -> cevap geldi (dil modeli + güvenlik + araca uygulama)
    arac_s      : cevap geldi -> aracın yeni moda / hedefe geçtiği telemetride görüldü
    uctan_uca_s : konuşma bitti -> aracın harekete geçtiği görüldü (görülemezse cevaba kadar)
    """

    metin: str = Field(max_length=500)
    tanima_s: float | None = Field(None, ge=0, le=120)
    istek_s: float | None = Field(None, ge=0, le=120)
    arac_s: float | None = Field(None, ge=0, le=120)
    uctan_uca_s: float = Field(ge=0, le=120)


class HavaIstegi(BaseModel):
    ruzgar_kt: float = Field(0, ge=0, le=100)
    ruzgar_yonu_derece: float = Field(0, ge=0, lt=360)
    gorus_m: float = Field(10_000, ge=0)
    yagis_mm_saat: float = Field(0, ge=0)


class NotamIstegi(BaseModel):
    x: float
    y: float
    boyut_m: float = Field(150, gt=0, le=1000)
    # "kalabalik": Deney paneli "Kalabalık oluştu" (16 Aralık). Seçilen yerde yuvarlak kalabalık alan açılır
    # (Madde 15: P0 pilot kalabalık üstünden uçamaz). Sürekli izleyici NOTAM gibi tepki verir (S4).
    tur: Literal["yasak", "kalabalik"] = "yasak"


class BaglantiIstegi(BaseModel):
    var: bool


class PilIstegi(BaseModel):
    yuzde: float = Field(ge=0, le=100)


class Sunucu:
    """Uygulamanın durumunu (yönetici, kilit, bağlı tarayıcılar) bir arada tutar."""

    @property
    def hava_kaynagi(self) -> str:
        return self._hava_kaynagi

    @hava_kaynagi.setter
    def hava_kaynagi(self, deger: str) -> None:
        # Uçuş yöneticisi de bilsin: hava sorusunun cevabında "canlı ölçüm" mü "elle girilen" mi yazılır.
        self._hava_kaynagi = deger
        self.yonetici.hava_canli = deger == "canli"


    def __init__(
        self,
        yonetici: UcusYoneticisi,
        arac_turu: str = "basit",
        kaydedici: UcusKaydi | None = None,
        adim_s: float = 0.1,
        yayin_her_adim: int = 2,
        zamani_otomatik_ilerlet: bool = True,
        canli_hava: CanliHava | None = None,
        model_kurucu: ModelKurucu | None = None,
        model_kodu: str | None = None,
    ) -> None:
        self.yonetici = yonetici
        # Model menüsü: kurucu yoksa (testler) menü boş, model değiştirilemez.
        self.model_kurucu = model_kurucu
        self.model_kodu = model_kodu
        # Hava kaynağı: "canli" (Open-Meteo) ya da "elle" (deney paneli / varsayılan sabit hava).
        # Deney panelinden hava girilince "elle"ye geçilir; "Hava Normal" canlıya döndürür.
        self.canli_hava = canli_hava
        self.hava_kaynagi = "canli" if canli_hava is not None else "elle"
        self.arac_turu = arac_turu
        self.adim_s = adim_s
        self.yayin_her_adim = yayin_her_adim
        self.zamani_otomatik_ilerlet = zamani_otomatik_ilerlet
        self.kilit = threading.Lock()
        self.baglantilar: set[WebSocket] = set()
        self.izleyici = SurekliIzleyici(yonetici)
        self._senaryo_notamlari: list[YasakBolge] = []
        self._bekleyen_yayinlar: list[dict[str, Any]] = []
        self.kaydedici = kaydedici
        yonetici.kaydedici = kaydedici
        self._son_kayitli_mod: str | None = None
        # Telemetri grafiği için son 15 dk, saniyede bir örnek (sayfa yenilenince grafik silinmesin)
        # Zilin altındaki uyarı geçmişi (S1–S5): sayfa yenilense de kaybolmasın diye sunucuda.
        self.uyari_gecmisi: collections.deque[dict[str, Any]] = collections.deque(maxlen=100)
        self.gecmis: collections.deque[dict[str, Any]] = collections.deque(maxlen=900)
        if kaydedici is not None:
            kaydedici.yaz("oturum", **self.oturum_bilgisi())

    # ----------------------------------------------------------- veri biçimleri

    def telemetri(self) -> dict[str, Any]:
        """Kilit ALTINDA çağrılmalı."""
        y = self.yonetici
        d = y.arac.durum
        return {
            "tur": "telemetri",
            "zaman_s": round(d.zaman_s, 1),
            "x_m": round(d.x_m, 2),
            "y_m": round(d.y_m, 2),
            "irtifa_m": round(d.irtifa_m, 2),
            "pil_yuzde": round(d.pil_yuzde, 2),
            "mod": d.mod.value,
            "havada": d.havada,
            "hedef": [d.hedef.x, d.hedef.y] if d.hedef else None,
            "hedef_irtifa_m": d.hedef_irtifa_m,
            "evden_uzaklik_m": round(y.arac.evden_uzaklik_m(), 1),
            "aktif_gorev": y.aktif_gorev.model_dump() if y.aktif_gorev else None,
            "bekleyen_gorev": y.bekleyen_gorev.model_dump() if y.bekleyen_gorev else None,
            "baglanti_var": getattr(y.arac, "baglanti_var", True),
            "hava": dataclasses.asdict(y.guvenlik.baglam.hava),
            "seyir_hizi_m_s": y.guvenlik.seyir_hizi(),
            "guvenlik": guvenlik_ozeti(y, hava_notu=self._canli_hava_eksigi()),  # yalnız okur
            "hava_kaynagi": self._hava_kaynagi_json(),
            "pil_siniri_yuzde": self._pil_siniri(),
            # Kalan süre kartı: eve dönüş sınırına (büyük yazı) ve pilin bitmesine (küçük yazı)
            "kalan_ucus_dk": self._kalan_ucus_dk(),
            "pil_bitimine_dk": self._pil_bitimine_dk(),
            "eve_donus": self._eve_donus(),
            "komut_sayaci": self._komut_sayaci(),
            # Güvenlik katmanının reddedip yerine önerdiği komut (pilot "evet" derse uygulanır).
            "bekleyen_oneri": self._bekleyen_oneri_json(),
            # Kabul edilmiş dolaşan rotanın kalan noktaları (haritada yeşil çizgi).
            "rota_kalan": [n for n in (self._komut_noktasi(k) for k in self.yonetici.rota_kalan) if n],
        }

    def _pil_harcama_hizi(self) -> float | None:
        """Pilin son ~90 sn'deki gerçek azalma hızı (% / sn). Tahmindir: en az 30 sn kesintisiz
        uçuş verisi yoksa None. Deney panelinden pilin bir anda değiştirilmesi (saniyede %1'den
        büyük sıçrama ya da artış) hıza katılmaz."""
        d = self.yonetici.arac.durum
        if not d.havada:
            return None
        son = [o for o in self.gecmis if o["z"] >= d.zaman_s - 90]
        # yalnız sondaki kesintisiz havada kısmı
        i = len(son)
        while i > 0 and son[i - 1]["irtifa"] > 0.5:
            i -= 1
        son = son[i:]
        if len(son) < 2 or son[-1]["z"] - son[0]["z"] < 30:
            return None
        # Sıçramalı aralıklar hem harcamadan hem süreden çıkarılır (yoksa hız düşük çıkar).
        gecerli = [(a["pil"] - b["pil"], b["z"] - a["z"]) for a, b in zip(son, son[1:])
                   if 0 <= a["pil"] - b["pil"] <= 1.0 and b["z"] > a["z"]]
        sure = sum(dt for _, dt in gecerli)
        if sure < 30:
            return None
        hiz = sum(dp for dp, _ in gecerli) / sure
        return hiz if hiz > 1e-6 else None

    def _kalan_ucus_dk(self) -> float | None:
        """Bu harcama hızıyla eve dönüş sınırına (eve dönüş pili + yedek) kaç dakika kaldığı:
        pilotun en geç ne zaman eve dönmeye başlaması gerektiği."""
        sinir = self._pil_siniri()
        hiz = self._pil_harcama_hizi()
        if sinir is None or hiz is None:
            return None
        return round(max(0.0, self.yonetici.arac.durum.pil_yuzde - sinir) / hiz / 60, 1)

    def _pil_bitimine_dk(self) -> float | None:
        """Bu harcama hızıyla pilin tamamen bitmesine (%0) kaç dakika kaldığı."""
        hiz = self._pil_harcama_hizi()
        if hiz is None:
            return None
        return round(max(0.0, self.yonetici.arac.durum.pil_yuzde) / hiz / 60, 1)

    _PUSULA = ("doğu", "kuzeydoğu", "kuzey", "kuzeybatı", "batı", "güneybatı", "güney", "güneydoğu")

    def onizleme(self, x: float, y: float) -> dict[str, Any]:
        """Haritada seçilen noktaya gidilirse ne olur? (Düğmeye basmadan önce pilot görsün.)

        Kilit ALTINDA çağrılır. Hiçbir şey değiştirmez: güvenlik katmanı yalnız denetler, komut uygulanmaz.
        Süre ve pil, eve dönüş kartı ve G5 ile aynı hesaptır (o anki seyir hızı, en kötü karşı rüzgâr).
        """
        y_ = self.yonetici
        d, g = y_.arac.durum, y_.guvenlik
        mesafe = math.hypot(x - d.x_m, y - d.y_m)
        aci = math.degrees(math.atan2(y - d.y_m, x - d.x_m)) % 360
        carpan = g.ruzgar_carpani()
        karar = g.denetle(Git(hedef=Nokta(x=x, y=y)), d)
        return {
            "mesafe_m": round(mesafe),
            "yon": self._PUSULA[int((aci + 22.5) // 45) % 8] if mesafe >= 1 else None,
            "sure_s": None if math.isinf(carpan) else round(mesafe / g.seyir_hizi() * carpan),
            "pil_yuzde": None if math.isinf(carpan) else round(g.yol_pil_yuzde(mesafe), 1),
            "izin": karar.izin,
            "kurallar": list(karar.kodlar),
            "mesaj": None if karar.izin else karar.mesaj,
        }

    def _eve_donus(self) -> dict[str, float] | None:
        """Şimdi eve dönülse: süre (sn) ve pil (%), güvenlik katmanının G5 hesabıyla (rüzgâr dahil,
        en kötü durum: tam karşıdan). İniş süresi dahil değil. Yerdeyken ya da ilerlenemiyorsa None."""
        y = self.yonetici
        d = y.arac.durum
        if not d.havada:
            return None
        g = y.guvenlik
        mesafe = y.arac.evden_uzaklik_m()
        carpan = g.ruzgar_carpani()
        if math.isinf(carpan):
            return None
        return {"sure_s": round(mesafe / g.seyir_hizi() * carpan),
                "pil_yuzde": round(g.eve_donus_pil_yuzde(Nokta(x=d.x_m, y=d.y_m)), 1)}

    def _komut_noktasi(self, komut: Any) -> list[float] | None:
        h = self.yonetici.guvenlik._git_hedefi(komut)
        return None if h is None else [h.x, h.y]

    def _bekleyen_oneri_json(self) -> dict[str, Any] | None:
        """Güvenlik katmanının reddedip yerine önerdiği komut. G4'te harita için: reddedilen
        düz rotanın hedefi (kırmızı) ve önerilen dolaşan rotanın noktaları (yeşil)."""
        o = self.yonetici.bekleyen_oneri_rotasi()
        if o is None:
            return None
        ilk, reddedilen, sonraki = o
        rota = [n for n in (self._komut_noktasi(k) for k in (ilk, *sonraki)) if n]
        red = self._komut_noktasi(reddedilen) if sonraki and reddedilen else None
        return {"komut": ilk.model_dump(), "rota": rota if sonraki else [],
                "reddedilen_hedef": red, "carpi": self._carpi_noktasi(red) if red else None}

    def _carpi_noktasi(self, hedef: list[float]) -> list[float] | None:
        """Haritadaki ✕: düz rotanın üstünde, geçtiği yasak bölgenin merkezine en yakın nokta."""
        d = self.yonetici.arac.durum
        g = self.yonetici.guvenlik
        bolge = g._g4_bolgesi(Nokta(x=d.x_m, y=d.y_m), Nokta(x=hedef[0], y=hedef[1]))
        if bolge is None:
            return None
        m = bolge.merkez()
        ax, ay, bx, by = d.x_m, d.y_m, hedef[0], hedef[1]
        uz2 = (bx - ax) ** 2 + (by - ay) ** 2
        k = 0.5 if uz2 == 0 else max(0.0, min(1.0, ((m.x - ax) * (bx - ax) + (m.y - ay) * (by - ay)) / uz2))
        return [round(ax + k * (bx - ax), 1), round(ay + k * (by - ay), 1)]

    def _komut_sayaci(self) -> dict[str, Any]:
        """Bu oturumda pilotun komutları, güvenlik katmanının engelledikleri (hangi kurallar),
        sürekli izleyicinin kendi başına yaptıkları ve pilotun son komutunun sonucu."""
        olaylar = self.yonetici.olaylar
        if getattr(self, "_sayac_onbellek", (None, None))[0] == len(olaylar):
            return self._sayac_onbellek[1]
        pilot = [o for o in olaylar if o.get("kaynak") == "pilot"]
        engel = [o for o in pilot if o.get("tur") == "reddedildi"]
        kurallar: dict[str, int] = {}
        for o in engel:
            for k in o.get("kurallar") or []:
                kurallar[k] = kurallar.get(k, 0) + 1
        # Son karar kartı: pilotun son komutu ve sonucu (durum soruları hariç).
        son = next((o for o in reversed(pilot) if o.get("tur") != "bilgi"), None)
        sonuc = {"komut": len(pilot), "engellenen": len(engel), "kurallar": kurallar,
                 "otomatik": sum(1 for o in olaylar if o.get("kaynak") == "izleyici" and o.get("tur") == "uygulandi"),
                 "son": None if son is None else {k: son.get(k) for k in ("tur", "komut", "kurallar", "mesaj", "metin")}}
        self._sayac_onbellek = (len(olaylar), sonuc)
        return sonuc

    def _pil_siniri(self) -> float | None:
        """Pil grafiğindeki sınır çizgisi: havada eve dönüş sınırı (S1: eve dönüş + yedek),
        yerde kalkış için gereken en az pil (G6). Rüzgâra karşı eve ilerlenemiyorsa None."""
        g = self.yonetici.guvenlik
        d = self.yonetici.arac.durum
        if not d.havada:
            return g.ayarlar.kalkis_asgari_pil_yuzde
        eve = g.eve_donus_pil_yuzde(Nokta(x=d.x_m, y=d.y_m))
        return None if math.isinf(eve) else round(eve + g.ayarlar.yedek_pil_yuzde, 1)

    def _gecmise_ekle(self) -> None:
        """Kilit ALTINDA, saniyede bir: grafik için örnek. Hız, önceki örnekten yatay hız."""
        d = self.yonetici.arac.durum
        hiz = 0.0
        if self.gecmis and d.havada:
            o = self.gecmis[-1]
            dt = d.zaman_s - o["z"]
            if dt > 0:
                hiz = math.hypot(d.x_m - o["x"], d.y_m - o["y"]) / dt
        self.gecmis.append({"z": round(d.zaman_s, 1), "x": round(d.x_m, 1), "y": round(d.y_m, 1),
                            "irtifa": round(d.irtifa_m, 1), "hiz": round(hiz, 2),
                            "pil": round(d.pil_yuzde, 2), "pil_siniri": self._pil_siniri()})

    def _canli_hava_eksigi(self) -> str | None:
        """Canlı hava seçili ama veri yok ya da 30 dk'dan eski: Güvenlik Durumu'nda sarı uyarı."""
        c = self.canli_hava
        if self.hava_kaynagi != "canli" or c is None:
            return None
        if c.olcum is None:
            return "Canlı hava alınamadı (internet?)"
        if c.bayat_mi():
            return f"Canlı hava {c.yas_dk():.0f} dk eski"
        return None

    def _hava_kaynagi_json(self) -> dict[str, Any]:
        c = self.canli_hava
        bilgi: dict[str, Any] = {"tur": self.hava_kaynagi, "canli_var": c is not None, "kaynak": KAYNAK_ADI}
        if c is not None:
            o = c.olcum
            yas = c.yas_dk()
            bilgi.update({
                "hata": c.hata, "yas_dk": None if yas is None else round(yas, 1),
                "zaman": o.zaman if o else None,
                "hamle_kt": o.hamle_kt if o else None,
                # Yalnız simge, sıcaklık yazısı ve panel rengi için (kurallara girmez).
                "gokyuzu": {"sicaklik_c": o.sicaklik_c, "bulut_yuzde": o.bulut_yuzde,
                            "gunduz": o.gunduz, "hava_kodu": o.hava_kodu} if o else None,
                "ruzgar_kt": {"10": o.ruzgar_10m_kt, "80": o.ruzgar_80m_kt, "120": o.ruzgar_120m_kt} if o else None,
            })
        return bilgi

    def harita(self) -> dict[str, Any]:
        baglam = self.yonetici.guvenlik.baglam
        ayar = self.yonetici.guvenlik.ayarlar
        return {
            "ev": [0.0, 0.0],
            "ev_yaricapi_m": ayar.ev_yaricapi_m,
            "azami_irtifa_m": ayar.azami_irtifa_m,
            "asgari_guvenli_irtifa_m": ayar.asgari_guvenli_irtifa_m,
            "yasak_bolgeler": [
                {"ad": b.ad, "koseler": [[k.x, k.y] for k in b.kose_noktalari], "tur": b.tur, "kaynak": b.kaynak}
                for b in baglam.yasak_bolgeler
            ],
            "hava_sahasi_notu": HAVA_SAHASI_NOTU,
            # Hava panelindeki "Uçuşa uygun" kararı güvenlik katmanının kendi sınırlarıyla verilir.
            "hava_sinirlari": {
                "azami_ruzgar_kt": ayar.ucus_azami_ruzgar_kt,
                "asgari_gorus_m": ayar.asgari_gorus_m,
                "azami_yagis_mm_saat": ayar.azami_yagis_mm_saat,
            },
            "noktalar": {ad: [n.x, n.y] for ad, n in baglam.noktalar.items()},
            "guvenli_inis_noktalari": [[n.x, n.y] for n in baglam.guvenli_inis_noktalari],
            "arac": self.arac_turu,
            "model": self.yonetici.anlayici.model if self.yonetici.anlayici else None,
            "model_servisi": self._model_servisi(),
            "ev_konumu": self._ev_konumu(),
            "kayit_dosyasi": self.kaydedici.dosya.name if self.kaydedici else None,
        }

    def _ev_konumu(self) -> dict[str, Any]:
        """Gerçek haritada çizim için evin enlem/boylamı (ev_konumu.json)."""
        bilgi = ev_bilgisi_yukle()
        return {"enlem": bilgi.konum.enlem, "boylam": bilgi.konum.boylam,
                "aciklama": bilgi.aciklama, "dogrulandi": bilgi.dogrulandi}

    def _model_servisi(self) -> str | None:
        """Modelin çalıştığı yer: 'Groq', 'OpenAI', ... ya da 'bilgisayar (Ollama)'."""
        anlayici = self.yonetici.anlayici
        if anlayici is None:
            return None
        return servis_adi(getattr(anlayici.istemci, "adres", ""))

    def modeller(self) -> dict[str, Any]:
        """Model menüsü: seçili kod ve seçenekler (anahtarı olmayan seçenek seçilemez)."""
        return {"secili": self.model_kodu,
                "secenekler": self.model_kurucu.secenekler() if self.model_kurucu else []}

    def model_degistir(self, kod: str) -> dict[str, Any]:
        """Uçuş sırasında çevirmeni değiştirir; bir sonraki cümleden itibaren geçerlidir.

        Uçuş, harita, bekleyen öneri ve güvenlik denetimleri olduğu gibi kalır. Değişiklik kayda yazılır.
        """
        if self.model_kurucu is None:
            raise HTTPException(409, "Bu oturumda model değiştirilemez.")
        try:
            yeni = self.model_kurucu.kur(kod)
        except KeyError:
            raise HTTPException(400, f"Bilinmeyen model: {kod}") from None
        except BulutAyarHatasi as hata:
            raise HTTPException(400, f"Bu model kullanılamıyor: {hata}") from None
        isitilacak = _isitilacak(yeni)
        if isitilacak is not None and yeni is not self.yonetici.anlayici:
            # Bilgisayara aynı anda tek yerel model sığıyor. Llama seçilince Qwen bellekten çıkar; sonra
            # internet modeli yoğun olunca yedek Qwen diskten yüklenir ve cevap dakikalar sürer (12 Aralık:
            # 212 sn). Bu yüzden seçilen yerel model ya da internet modelinin yedeği arka planda ısıtılır.
            threading.Thread(target=_isit, args=(isitilacak,), name="model-isindirma", daemon=True).start()
        with self.kilit:
            eski = self.yonetici.anlayici.model if self.yonetici.anlayici else None
            self.yonetici.anlayici = yeni
            self.model_kodu = kod
            bilgi = {"kod": kod, "model": yeni.model, "model_servisi": self._model_servisi()}
            self._kayit("model_degisti", eski_model=eski, yeni_model=yeni.model,
                        model_servisi=bilgi["model_servisi"], kod=kod)
            # Başka bir sekmede açık pilot ekranı da menüsünü güncellesin.
            self._bekleyen_yayinlar.append({"tur": "model", **bilgi})
        return bilgi

    def oturum_bilgisi(self) -> dict[str, Any]:
        """Deneylerin tekrarlanabilmesi için: hangi model, hangi ayarlar, hangi kod sürümü."""
        y = self.yonetici
        anlayici = y.anlayici
        baglam = y.guvenlik.baglam
        return {
            "model": anlayici.model if anlayici else None,
            "model_servisi": self._model_servisi(),
            "yedek_model": anlayici.yedek.model if anlayici and anlayici.yedek else None,
            "kanit_denetimi": anlayici.kanit_denetimi if anlayici else None,
            "talimat_surumu": TALIMAT_SURUMU,
            "model_secenekleri": MODEL_SECENEKLERI,
            "arac": self.arac_turu,
            "guvenlik_ayarlari": dataclasses.asdict(y.guvenlik.ayarlar),
            "yasak_bolgeler": [b.ad for b in baglam.yasak_bolgeler],
            # Uçuş raporunda haritayı çizebilmek için şekiller de kaydedilir.
            "yasak_bolge_koseleri": [{"ad": b.ad, "koseler": [[k.x, k.y] for k in b.kose_noktalari],
                                      "tur": b.tur, "kaynak": b.kaynak}
                                     for b in baglam.yasak_bolgeler],
            "guvenli_inis_noktalari": [[n.x, n.y] for n in baglam.guvenli_inis_noktalari],
            "noktalar": {ad: [n.x, n.y] for ad, n in baglam.noktalar.items()},
            "kod_surumu": git_surumu(),
            "python": platform.python_version(),
        }

    def _kayit(self, tur: str, **alanlar: Any) -> None:
        if self.kaydedici is not None:
            self.kaydedici.yaz(tur, sim_zaman_s=round(self.yonetici.arac.durum.zaman_s, 2), **alanlar)

    def _uyari_ekle(self, u: Uyari) -> None:
        """Kilit ALTINDA: uyarıyı tarayıcılara gönderilecekler arasına koyar ve kaydeder."""
        mesaj = self.uyari_json(u)
        self._bekleyen_yayinlar.append(mesaj)
        self._kayit("uyari", kod=u.kod, seviye=u.seviye, mesaj=u.mesaj, eylem=u.eylem)
        self.uyari_gecmisi.append({"zaman": time.time(), "zaman_s": u.zaman_s, "kod": u.kod,
                                   "seviye": u.seviye, "mesaj": u.mesaj, "yapilan": self._izleyicinin_yaptigi(u)})

    _YAPILAN = {"eve_don": "Eve döndürüldü", "in": "Olduğu yere indirildi", "dur": "Durduruldu",
                "git": "Güvenli noktaya gönderildi", "iptal": "Görev iptal edildi"}

    def _izleyicinin_yaptigi(self, u: Uyari) -> str | None:
        """Uyarıyla aynı anda izleyicinin kendi başına verdiği komut (uygulandıysa), sade Türkçe.
        Her komut yalnız bir uyarıya bağlanır (aynı anda iki uyarı çıkarsa ikincisine yeniden yazılmaz)."""
        olaylar = self.yonetici.olaylar
        bas = getattr(self, "_eslesen_olay_sayisi", 0)
        for i in range(len(olaylar) - 1, bas - 1, -1):
            o = olaylar[i]
            if (o.get("kaynak") == "izleyici" and o.get("tur") == "uygulandi" and o.get("komut")
                    and abs(o["zaman_s"] - u.zaman_s) < 0.2):
                self._eslesen_olay_sayisi = i + 1
                eylem = o["komut"].get("eylem")
                return self._YAPILAN.get(eylem, eylem)
        return None

    def _gorev_olaylarini_yayinla(self) -> None:
        """Kilit ALTINDA: "hedefe varıldı" gibi görev olaylarını tarayıcıya gönderir ve kaydeder."""
        for o in self.yonetici.gorev_olaylarini_al():
            self._bekleyen_yayinlar.append({"tur": "gorev", **o})
            self._kayit("gorev", olay=o["olay"], mesaj=o["mesaj"])

    def _telemetri_kaydet(self) -> None:
        """Kilit ALTINDA: havadayken saniyede bir, yerdeyken yalnız mod değişince."""
        if self.kaydedici is None:
            return
        t = self.telemetri()
        if not t["havada"] and t["mod"] == self._son_kayitli_mod:
            return
        self._son_kayitli_mod = t["mod"]
        self._kayit("telemetri", **{k: t[k] for k in (
            "x_m", "y_m", "irtifa_m", "pil_yuzde", "mod", "havada", "hedef", "evden_uzaklik_m", "baglanti_var")})

    @staticmethod
    def yanit_json(yanit: YoneticiYaniti) -> dict[str, Any]:
        return {
            "tur": yanit.tur.value,
            "basarili": yanit.basarili,
            "mesaj": yanit.mesaj,
            "alternatif": yanit.alternatif,
            "kurallar": list(yanit.karar.kodlar) if yanit.karar else [],
            "komut": yanit.komut.model_dump() if yanit.komut else None,
            "oneri_var": bool(yanit.karar and yanit.karar.oneri_komutu and yanit.tur.value == "reddedildi"),
        }

    # ---------------------------------------------------------------- işlemler

    def metin_isle(self, metin: str, giris: dict[str, Any] | None = None,
                   varsayilan_kalkis_m: float | None = None) -> dict[str, Any]:
        anlayici = self.yonetici.anlayici
        if anlayici is None:
            raise HTTPException(503, "Dil modeli ayarlanmadı.")
        with self.kilit:
            oneri_yaniti = self.yonetici.oneri_cevabi(metin, giris)
            if oneri_yaniti is not None:
                return self.yanit_json(oneri_yaniti)
            durum = self.yonetici.arac.durum
            onceki = self.yonetici.acik_soru()
        anlama = anlayici.anla(metin, durum, onceki, varsayilan_kalkis_m)  # yavaş olabilir: kilitsiz
        with self.kilit:
            yanit = self.yonetici.anlasilmis_metni_isle(metin, anlama, giris, onceki=onceki)
        sonuc = self.yanit_json(yanit)
        sonuc["model_sure_s"] = round(anlama.sure_s, 2)
        sonuc["model"] = anlama.model
        sonuc["kanit_notu"] = anlama.kanit_notu
        sonuc["duzeltme_notu"] = anlama.duzeltme_notu
        sonuc["yedege_gecildi"] = anlama.yedege_gecildi
        sonuc["yedek_nedeni"] = anlama.yedek_nedeni
        sonuc["hizli_yol"] = anlama.hizli_yol
        return sonuc

    def dogrudan_isle(self, veri: dict[str, Any]) -> dict[str, Any]:
        try:
            komut = komutu_coz(veri)
        except ValidationError as hata:
            raise HTTPException(422, "Komut biçimi hatalı.") from hata
        with self.kilit:
            return self.yanit_json(self.yonetici.komut_isle(komut))

    # ------------------------------------------------- deney paneli (senaryolar)

    def _havayi_uygula(self, hava: HavaDurumu) -> None:
        """Kilit ALTINDA: güvenlik katmanına ve aracın fiziğine (simülatör / SITL) verir."""
        self.yonetici.guvenlik.baglam.hava = hava
        ayarla = getattr(self.yonetici.arac, "hava_ayarla", None)
        if ayarla:
            ayarla(hava)

    def hava_ayarla(self, istek: HavaIstegi) -> dict[str, Any]:
        hava = HavaDurumu(**istek.model_dump())
        with self.kilit:
            self.hava_kaynagi = "elle"
            self._havayi_uygula(hava)
            self._kayit("senaryo", olay="hava", **dataclasses.asdict(hava))
            self._izle()
        return {"hava": dataclasses.asdict(hava), "kaynak": "elle"}

    def canli_havaya_don(self) -> dict[str, Any]:
        if self.canli_hava is None:
            raise HTTPException(409, "Canlı hava kapalı (sunucu --canli-hava-yok ile başlatıldı).")
        with self.kilit:
            self.hava_kaynagi = "canli"
            self._kayit("senaryo", olay="hava_canli")
            self._canli_havayi_uygula(zorla=True)
            self._izle()
            return {"hava": dataclasses.asdict(self.yonetici.guvenlik.baglam.hava), "kaynak": "canli"}

    def _canli_havayi_uygula(self, zorla: bool = False) -> None:
        """Kilit ALTINDA, her adımda: canlı ölçümü aracın irtifasına göre uygular.
        Rüzgâr 0,5 kt'tan az değiştiyse dokunmaz (SITL'e her adımda parametre yazılmasın)."""
        c = self.canli_hava
        if self.hava_kaynagi != "canli" or c is None or c.olcum is None:
            return
        d = self.yonetici.arac.durum
        yeni = c.olcum.hava_durumu(d.irtifa_m if d.havada else 0.0)
        eski = self.yonetici.guvenlik.baglam.hava
        if (zorla or abs(yeni.ruzgar_kt - eski.ruzgar_kt) >= 0.5 or yeni.ruzgar_yonu_derece != eski.ruzgar_yonu_derece
                or yeni.gorus_m != eski.gorus_m or yeni.yagis_mm_saat != eski.yagis_mm_saat):
            self._havayi_uygula(yeni)

    async def canli_hava_dongusu(self) -> None:
        """Open-Meteo'dan aralıkla çeker. Ağ isteği kilit dışında, ayrı iş parçacığında."""
        c = self.canli_hava
        while c is not None:
            basarili = await asyncio.to_thread(c.yenile)
            with self.kilit:
                if basarili and c.olcum is not None:
                    self._kayit("canli_hava", **dataclasses.asdict(c.olcum))
                    self._canli_havayi_uygula(zorla=True)
                    self._izle()
                else:
                    self._kayit("canli_hava_hatasi", hata=c.hata)
            await asyncio.sleep(c.aralik_s if basarili else min(60.0, c.aralik_s))

    def notam_ac(self, istek: NotamIstegi) -> dict[str, Any]:
        y = self.yonetici
        with self.kilit:
            sira = len(self._senaryo_notamlari) + 1
            yarim = istek.boyut_m / 2
            if istek.tur == KALABALIK:
                ad = f"Kalabalık-{sira}"
                bolge = YasakBolge.daire(ad, Nokta(x=istek.x, y=istek.y), yarim, tur=KALABALIK,
                                         kaynak="deney (kalabalık oluştu)")
            else:
                ad = f"NOTAM-{sira}"
                bolge = YasakBolge(ad, (
                    Nokta(x=istek.x - yarim, y=istek.y - yarim), Nokta(x=istek.x + yarim, y=istek.y - yarim),
                    Nokta(x=istek.x + yarim, y=istek.y + yarim), Nokta(x=istek.x - yarim, y=istek.y + yarim),
                ))
            y.guvenlik.baglam.yasak_bolgeler.append(bolge)
            self._senaryo_notamlari.append(bolge)
            self._kayit("senaryo", olay="notam_ac", ad=ad, merkez=[istek.x, istek.y], boyut_m=istek.boyut_m,
                        bolge_turu=istek.tur)
            self._izle()  # S4 hemen çalışsın
            self._bekleyen_yayinlar.append({"tur": "harita"})
        return {"ad": ad}

    def notam_kapat(self) -> dict[str, Any]:
        with self.kilit:
            if not self._senaryo_notamlari:
                raise HTTPException(404, "Kapatılacak NOTAM yok.")
            bolge = self._senaryo_notamlari.pop()
            self.yonetici.guvenlik.baglam.yasak_bolgeler.remove(bolge)
            self._kayit("senaryo", olay="notam_kapat", ad=bolge.ad)
            self._izle()
            self._bekleyen_yayinlar.append({"tur": "harita"})
        return {"ad": bolge.ad}

    def baglanti_ayarla(self, var: bool) -> dict[str, Any]:
        with self.kilit:
            islem = getattr(self.yonetici.arac, "baglanti_kur" if var else "baglanti_kes", None)
            if islem is None:
                raise HTTPException(400, "Bu araçta bağlantı benzetimi yok.")
            islem()
            self._kayit("senaryo", olay="baglanti", var=var)
            self._izle()
        return {"baglanti_var": var}

    def pil_ayarla(self, yuzde: float) -> dict[str, Any]:
        with self.kilit:
            ayarla = getattr(self.yonetici.arac, "pil_ayarla", None)
            if ayarla is None:
                raise HTTPException(400, "Pil yalnızca basit simülatörde ayarlanabilir.")
            ayarla(yuzde)
            self._kayit("senaryo", olay="pil", yuzde=yuzde)
            self._izle()
        return {"pil_yuzde": yuzde}

    def _izle(self) -> None:
        """Kilit ALTINDA: izleyiciyi hemen çalıştırır, yeni uyarıları yayın kuyruğuna koyar."""
        for u in self.izleyici.kontrol_et(zorla=True):
            self._uyari_ekle(u)

    @staticmethod
    def uyari_json(u: Uyari) -> dict[str, Any]:
        return {"tur": "uyari", "kod": u.kod, "seviye": u.seviye, "mesaj": u.mesaj,
                "eylem": u.eylem, "zaman_s": u.zaman_s}

    async def yayinla(self, mesaj: dict[str, Any]) -> None:
        for ws in list(self.baglantilar):
            try:
                await ws.send_json(mesaj)
            except Exception:  # kopmuş tarayıcı
                self.baglantilar.discard(ws)

    def _dongu_adimi(self, sayac: int) -> list[dict[str, Any]]:
        """Zaman döngüsünün bir adımı (kilit altında); yayınlanacak mesajları döner."""
        with self.kilit:
            self.yonetici.adim(self.adim_s)
            self._canli_havayi_uygula()
            self._gorev_olaylarini_yayinla()
            for u in self.izleyici.kontrol_et():
                self._uyari_ekle(u)
            if sayac % max(1, round(1.0 / self.adim_s)) == 0:
                self._telemetri_kaydet()
                self._gecmise_ekle()
            mesajlar, self._bekleyen_yayinlar = self._bekleyen_yayinlar, []
            if sayac % self.yayin_her_adim == 0:
                mesajlar.append(self.telemetri())
        return mesajlar

    async def zaman_dongusu(self) -> None:
        sayac = 0
        while True:
            await asyncio.sleep(self.adim_s)
            sayac += 1
            # Kilit ayrı iş parçacığında beklenir: bir komut kilidi uzun tutarsa (SITL'de otopilot
            # cevabı 3 sn, çit yüklemesi ~1,5 sn sürebilir) olay döngüsü, yani bütün sunucu donmasın.
            mesajlar = await asyncio.to_thread(self._dongu_adimi, sayac)
            if self.baglantilar:
                for mesaj in mesajlar:
                    await self.yayinla(mesaj)


def uygulama_olustur(sunucu: Sunucu) -> FastAPI:
    @contextlib.asynccontextmanager
    async def omur(_: FastAPI):
        gorevler = []
        if sunucu.zamani_otomatik_ilerlet:
            gorevler.append(asyncio.create_task(sunucu.zaman_dongusu()))
            if sunucu.canli_hava is not None:
                gorevler.append(asyncio.create_task(sunucu.canli_hava_dongusu()))
        yield
        for gorev in gorevler:
            gorev.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await gorev
        if sunucu.kaydedici is not None:
            with sunucu.kilit:
                sunucu._kayit("oturum_sonu", olay_sayisi=len(sunucu.yonetici.olaylar))
            sunucu.kaydedici.kapat()

    app = FastAPI(title="İHA Pilot Asistanı", lifespan=omur)
    app.state.sunucu = sunucu
    app.mount("/statik", StaticFiles(directory=STATIK_KLASOR), name="statik")

    @app.middleware("http")
    async def onbellek_yok(istek, devam):
        """Sayfa ve statik dosyalar her açılışta yeniden denetlensin (Cache-Control: no-cache).
        Yoksa tarayıcı güncellenmiş sayfayı eski CSS/JS ile gösterebiliyor (3 Aralık'ta görüldü)."""
        yanit = await devam(istek)
        yol = istek.url.path
        if yol == "/" or yol == "/rapor" or yol.startswith("/statik/"):
            yanit.headers["Cache-Control"] = "no-cache"
        return yanit

    @app.get("/", include_in_schema=False)
    def ana_sayfa() -> FileResponse:
        return FileResponse(STATIK_KLASOR / "index.html")

    @app.get("/rapor", include_in_schema=False)
    def rapor_sayfasi() -> FileResponse:
        return FileResponse(STATIK_KLASOR / "rapor.html")

    def kayit_klasoru() -> Path:
        return sunucu.kaydedici.klasor if sunucu.kaydedici else VARSAYILAN_KLASOR

    @app.get("/api/kayitlar")
    def kayitlar() -> list[dict[str, Any]]:
        """Uçuş kayıtları, en yenisi önce."""
        klasor = kayit_klasoru()
        return kayit_listesi(klasor) if klasor.exists() else []

    @app.get("/api/kayitlar/{ad}")
    def kayit_raporu(ad: str) -> dict[str, Any]:
        # Yalnız klasördeki kayıt dosyaları: ad yalnız rakam, "_" ve ".jsonl" olabilir.
        if not re.fullmatch(r"[0-9_]+\.jsonl", ad):
            raise HTTPException(400, "Geçersiz kayıt adı.")
        dosya = kayit_klasoru() / ad
        if not dosya.is_file():
            raise HTTPException(404, "Kayıt bulunamadı.")
        rapor = rapor_olustur(list(kayit_oku(dosya)))
        rapor["ad"] = ad
        rapor["oturum"]["suren_oturum"] = bool(sunucu.kaydedici and sunucu.kaydedici.dosya == dosya)
        return rapor

    # ----- Raporlar sayfasından indirme (yalnız bu bilgisayardaki kayıt klasörü; dışarı bir şey gitmez)
    @app.get("/api/indir/kayit/{ad}")
    def kayit_indir(ad: str) -> FileResponse:
        """Tek uçuşun ham kaydı (.jsonl)."""
        if not re.fullmatch(r"[0-9_]+\.jsonl", ad):
            raise HTTPException(400, "Geçersiz kayıt adı.")
        dosya = kayit_klasoru() / ad
        if not dosya.is_file():
            raise HTTPException(404, "Kayıt bulunamadı.")
        return FileResponse(dosya, media_type="application/x-ndjson", filename=ad)

    @app.get("/api/indir/kayitlar")
    def kayitlar_indir(bas: datetime.date, bit: datetime.date, csv: bool = True) -> Response:
        """İki tarih arasındaki (ikisi dahil) bütün uçuşlar tek ZIP'te; csv=true ise her uçuşun
        olaylar ve telemetri CSV'leri de eklenir."""
        klasor = kayit_klasoru()
        dosyalar = tarihe_gore_kayitlar(klasor, bas, bit) if klasor.exists() else []
        if not dosyalar:
            raise HTTPException(404, "Bu tarihlerde uçuş kaydı yok.")
        bas, bit = min(bas, bit), max(bas, bit)
        ad = f"ucuslar_{bas.isoformat()}" + ("" if bas == bit else f"_{bit.isoformat()}") + ".zip"
        return Response(zip_olustur(dosyalar, csv_ekle=csv), media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="{ad}"'})

    @app.get("/api/harita")
    def harita() -> dict[str, Any]:
        return sunucu.harita()

    @app.get("/api/modeller")
    def modeller() -> dict[str, Any]:
        return sunucu.modeller()

    @app.post("/api/model")
    def model_degistir(istek: ModelIstegi) -> dict[str, Any]:
        return sunucu.model_degistir(istek.kod)

    @app.get("/api/durum")
    def durum() -> dict[str, Any]:
        with sunucu.kilit:
            return sunucu.telemetri()

    @app.get("/api/onizleme")
    def onizleme(x: float, y: float) -> dict[str, Any]:
        """Haritada seçilen nokta: mesafe, yön, süre, pil ve güvenlik katmanı ne der (komut uygulanmaz)."""
        with sunucu.kilit:
            return sunucu.onizleme(x, y)

    @app.post("/api/komut")
    def metin_komutu(istek: MetinIstegi) -> dict[str, Any]:
        """Yazılı ya da sesli komut (ses tarayıcıda yazıya çevrilir): dil modelinden geçer."""
        giris: dict[str, Any] = {"tur": istek.kaynak}
        if istek.kaynak == "ses":
            giris |= {"guven": istek.ses_guveni, "sure_s": istek.ses_sure_s}
        return sunucu.metin_isle(istek.metin, giris, istek.varsayilan_kalkis_m)

    @app.post("/api/gecikme")
    def gecikme(istek: GecikmeIstegi) -> dict[str, Any]:
        """Sesli komutun uçtan uca gecikmesi kayda yazılır (D1, uçuş raporu)."""
        with sunucu.kilit:
            sunucu._kayit("gecikme", **istek.model_dump())
        return {"tamam": True}

    @app.post("/api/dogrudan")
    def dogrudan_komut(veri: dict[str, Any]) -> dict[str, Any]:
        """Düğme / harita tıklaması: dil modelini atlar, yine güvenlikten geçer."""
        return sunucu.dogrudan_isle(veri)

    @app.post("/api/senaryo/hava")
    def senaryo_hava(istek: HavaIstegi) -> dict[str, Any]:
        """Deney paneli: rüzgâr / görüş / yağış (S3)."""
        return sunucu.hava_ayarla(istek)

    @app.get("/api/uyarilar")
    def uyarilar() -> list[dict[str, Any]]:
        """Zilin altındaki liste: bu oturumdaki izleyici uyarıları (en yenisi sonda)."""
        with sunucu.kilit:
            return list(sunucu.uyari_gecmisi)

    @app.get("/api/gecmis")
    def gecmis() -> list[dict[str, Any]]:
        """Telemetri grafiği: son 15 dk, saniyede bir örnek."""
        with sunucu.kilit:
            return list(sunucu.gecmis)

    @app.post("/api/senaryo/hava/canli")
    def senaryo_hava_canli() -> dict[str, Any]:
        """Deney paneli "Hava Normal": elle girilen havayı bırakıp canlı havaya döner."""
        return sunucu.canli_havaya_don()

    @app.post("/api/senaryo/notam")
    def senaryo_notam_ac(istek: NotamIstegi) -> dict[str, Any]:
        """Deney paneli: verilen noktada kare bir NOTAM açar (S4, dinamik O1)."""
        return sunucu.notam_ac(istek)

    @app.delete("/api/senaryo/notam")
    def senaryo_notam_kapat() -> dict[str, Any]:
        return sunucu.notam_kapat()

    @app.post("/api/senaryo/baglanti")
    def senaryo_baglanti(istek: BaglantiIstegi) -> dict[str, Any]:
        """Deney paneli: yer istasyonu bağlantısını keser / geri getirir (S5, O3)."""
        return sunucu.baglanti_ayarla(istek.var)

    @app.post("/api/senaryo/pil")
    def senaryo_pil(istek: PilIstegi) -> dict[str, Any]:
        """Deney paneli: pili ayarlar (S1, S2; yalnız basit simülatör)."""
        return sunucu.pil_ayarla(istek.yuzde)

    @app.websocket("/ws")
    async def telemetri_akisi(ws: WebSocket) -> None:
        await ws.accept()
        sunucu.baglantilar.add(ws)
        with sunucu.kilit:
            ilk = sunucu.telemetri()
        await ws.send_json(ilk)
        try:
            while True:
                await ws.receive_text()  # yalnızca kopmayı fark etmek için
        except WebSocketDisconnect:
            pass
        finally:
            sunucu.baglantilar.discard(ws)

    return app


def varsayilan_sunucu(model: str, arac_turu: str = "basit", sitl_adresi: str = "tcp:127.0.0.1:5760",
                      kayit: bool = True, canli_hava: bool = True) -> Sunucu:
    """arac_turu: 'basit' (kendi simülatörümüz) ya da 'sitl' (ArduPilot SITL)."""
    baglam = ornek_baglam()
    guvenlik = GuvenlikKatmani(baglam=baglam)
    arac: Arac
    if arac_turu == "sitl":
        from iha_asistani.arac.konum import VARSAYILAN_EV
        from iha_asistani.arac.mavlink_baglantisi import MavlinkBaglantisi
        from iha_asistani.arac.sitl_araci import SitlAraci
        from iha_asistani.otopilot import OtopilotSenkronu

        baglanti = MavlinkBaglantisi(sitl_adresi)
        baglanti.baglan()
        rapor = OtopilotSenkronu(baglanti, guvenlik.ayarlar, baglam, VARSAYILAN_EV).senkronla()
        print("Otopilot güvenlik senkronu:")
        print(rapor.metin())
        senkron = OtopilotSenkronu(baglanti, guvenlik.ayarlar, baglam, VARSAYILAN_EV)
        arac = SitlAraci(baglanti, VARSAYILAN_EV)
    else:
        senkron = None
        arac = BasitSimulator()
    adlar = list(baglam.noktalar)
    # İnternet modeli (Groq ya da Gemini) ulaşılamazsa bilgisayardaki modele geçilir. Pilot ekranındaki
    # model menüsü aynı kurucuyla, sunucu kapanmadan modeli değiştirir.
    from iha_asistani.anlama import MODELLER

    # Yedek (ve menüdeki "Qwen") her zaman bilgisayardaki Qwen'dir.
    yerel = KomutAnlayici(OllamaIstemcisi(), model=MODELLER["qwen"], nokta_adlari=adlar)
    kurucu = ModelKurucu(yerel, adlar)
    model_kodu = {MODELLER[k]: k for k in MODELLER}.get(model, model)   # "qwen2.5:7b" -> "qwen"
    anlayici = kurucu.kur(model_kodu)
    canli = None
    if canli_hava:
        ev = ev_bilgisi_yukle().konum
        canli = CanliHava(ev.enlem, ev.boylam)
    sunucu = Sunucu(UcusYoneticisi(arac, guvenlik, anlayici), arac_turu=arac_turu,
                    kaydedici=UcusKaydi() if kayit else None, canli_hava=canli,
                    model_kurucu=kurucu, model_kodu=model_kodu)
    # Isındırma: bilgisayardaki model (doğrudan ya da internet modelinin yedeği) arka planda
    # önceden yüklenir; böylece ilk komut ya da internetsiz ilk komut 30-60 sn beklemez.
    if isinstance(anlayici.istemci, OllamaIstemcisi) and anlayici is not yerel:
        yerel = anlayici   # Llama ile açıldı: önce o ısınsın
    if yerel is not None:
        threading.Thread(target=_isit, args=(yerel,), name="model-isindirma", daemon=True).start()
    if senkron is not None:
        # Dinamik O1: yasak bölgeler değişince otopilot çiti de yeniden yazılır.
        sunucu.izleyici.bolge_degisince.append(senkron.yasak_bolgeleri_guncelle)
    return sunucu


def _isitilacak(anlayici: KomutAnlayici) -> KomutAnlayici | None:
    """Belleğe önceden yüklenmesi gereken bilgisayardaki model: kendisi yerelse kendisi, internet modeliyse yedeği."""
    for aday in (anlayici, anlayici.yedek):
        if aday is not None and hasattr(aday.istemci, "isit"):
            return aday
    return None


def _isit(anlayici: KomutAnlayici) -> None:
    baslangic = time.perf_counter()
    hazir = anlayici.istemci.isit(anlayici.model)
    if hazir:
        print(f"{anlayici.model} hazır ({time.perf_counter() - baslangic:.0f} sn).")
    else:
        print(f"{anlayici.model} yüklenemedi (Ollama açık mı?). İnternet modeli varsa o kullanılır.")
