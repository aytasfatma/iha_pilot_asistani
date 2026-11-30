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
import contextlib
import threading
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError

from iha_asistani.anlama import KomutAnlayici, OllamaIstemcisi
from iha_asistani.arac import BasitSimulator
from iha_asistani.arac.arayuz import Arac
from iha_asistani.guvenlik import GuvenlikBaglami, GuvenlikKatmani, YasakBolge
from iha_asistani.komutlar import Nokta, komutu_coz
from iha_asistani.yonetici import UcusYoneticisi, YoneticiYaniti

STATIK_KLASOR = Path(__file__).parent / "statik"


def ornek_baglam() -> GuvenlikBaglami:
    """Deneme haritası. Adlar ve konumlar ÖRNEKTİR, gerçek yerler değildir.

    Gerçek Manisa koordinatı ve gerçek yasak bölgeler doğrulandıktan sonra eklenecek.
    """
    return GuvenlikBaglami(
        yasak_bolgeler=[
            YasakBolge(
                "Örnek NOTAM",
                (Nokta(x=-50, y=150), Nokta(x=50, y=150), Nokta(x=50, y=250), Nokta(x=-50, y=250)),
            ),
            YasakBolge.daire("Örnek havaalanı", Nokta(x=380, y=-280), 140),
        ],
        noktalar={
            "kule": Nokta(x=-180, y=120),
            "otopark": Nokta(x=220, y=60),
            "bahçe": Nokta(x=-120, y=-200),
        },
        guvenli_inis_noktalari=[Nokta(x=-120, y=-200), Nokta(x=220, y=60)],
    )


class MetinIstegi(BaseModel):
    metin: str = Field(min_length=1, max_length=500)


class Sunucu:
    """Uygulamanın durumunu (yönetici, kilit, bağlı tarayıcılar) bir arada tutar."""

    def __init__(
        self,
        yonetici: UcusYoneticisi,
        arac_turu: str = "basit",
        adim_s: float = 0.1,
        yayin_her_adim: int = 2,
        zamani_otomatik_ilerlet: bool = True,
    ) -> None:
        self.yonetici = yonetici
        self.arac_turu = arac_turu
        self.adim_s = adim_s
        self.yayin_her_adim = yayin_her_adim
        self.zamani_otomatik_ilerlet = zamani_otomatik_ilerlet
        self.kilit = threading.Lock()
        self.baglantilar: set[WebSocket] = set()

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
        }

    def harita(self) -> dict[str, Any]:
        baglam = self.yonetici.guvenlik.baglam
        ayar = self.yonetici.guvenlik.ayarlar
        return {
            "ev": [0.0, 0.0],
            "ev_yaricapi_m": ayar.ev_yaricapi_m,
            "azami_irtifa_m": ayar.azami_irtifa_m,
            "asgari_guvenli_irtifa_m": ayar.asgari_guvenli_irtifa_m,
            "yasak_bolgeler": [
                {"ad": b.ad, "koseler": [[k.x, k.y] for k in b.kose_noktalari]}
                for b in baglam.yasak_bolgeler
            ],
            "noktalar": {ad: [n.x, n.y] for ad, n in baglam.noktalar.items()},
            "guvenli_inis_noktalari": [[n.x, n.y] for n in baglam.guvenli_inis_noktalari],
            "arac": self.arac_turu,
            "model": self.yonetici.anlayici.model if self.yonetici.anlayici else None,
        }

    @staticmethod
    def yanit_json(yanit: YoneticiYaniti) -> dict[str, Any]:
        return {
            "tur": yanit.tur.value,
            "basarili": yanit.basarili,
            "mesaj": yanit.mesaj,
            "alternatif": yanit.alternatif,
            "kurallar": list(yanit.karar.kodlar) if yanit.karar else [],
            "komut": yanit.komut.model_dump() if yanit.komut else None,
        }

    # ---------------------------------------------------------------- işlemler

    def metin_isle(self, metin: str) -> dict[str, Any]:
        anlayici = self.yonetici.anlayici
        if anlayici is None:
            raise HTTPException(503, "Dil modeli ayarlanmadı.")
        with self.kilit:
            durum = self.yonetici.arac.durum
        anlama = anlayici.anla(metin, durum)  # yavaş olabilir: kilitsiz
        with self.kilit:
            yanit = self.yonetici.anlasilmis_metni_isle(metin, anlama)
        sonuc = self.yanit_json(yanit)
        sonuc["model_sure_s"] = round(anlama.sure_s, 2)
        return sonuc

    def dogrudan_isle(self, veri: dict[str, Any]) -> dict[str, Any]:
        try:
            komut = komutu_coz(veri)
        except ValidationError as hata:
            raise HTTPException(422, "Komut biçimi hatalı.") from hata
        with self.kilit:
            return self.yanit_json(self.yonetici.komut_isle(komut))

    async def yayinla(self, mesaj: dict[str, Any]) -> None:
        for ws in list(self.baglantilar):
            try:
                await ws.send_json(mesaj)
            except Exception:  # kopmuş tarayıcı
                self.baglantilar.discard(ws)

    async def zaman_dongusu(self) -> None:
        sayac = 0
        while True:
            await asyncio.sleep(self.adim_s)
            with self.kilit:
                self.yonetici.adim(self.adim_s)
                sayac += 1
                mesaj = self.telemetri() if sayac % self.yayin_her_adim == 0 else None
            if mesaj and self.baglantilar:
                await self.yayinla(mesaj)


def uygulama_olustur(sunucu: Sunucu) -> FastAPI:
    @contextlib.asynccontextmanager
    async def omur(_: FastAPI):
        gorev = asyncio.create_task(sunucu.zaman_dongusu()) if sunucu.zamani_otomatik_ilerlet else None
        yield
        if gorev:
            gorev.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await gorev

    app = FastAPI(title="İHA Pilot Asistanı", lifespan=omur)
    app.state.sunucu = sunucu
    app.mount("/statik", StaticFiles(directory=STATIK_KLASOR), name="statik")

    @app.get("/", include_in_schema=False)
    def ana_sayfa() -> FileResponse:
        return FileResponse(STATIK_KLASOR / "index.html")

    @app.get("/api/harita")
    def harita() -> dict[str, Any]:
        return sunucu.harita()

    @app.get("/api/durum")
    def durum() -> dict[str, Any]:
        with sunucu.kilit:
            return sunucu.telemetri()

    @app.post("/api/komut")
    def metin_komutu(istek: MetinIstegi) -> dict[str, Any]:
        """Yazılı (ileride sesli) komut: dil modelinden geçer."""
        return sunucu.metin_isle(istek.metin)

    @app.post("/api/dogrudan")
    def dogrudan_komut(veri: dict[str, Any]) -> dict[str, Any]:
        """Düğme / harita tıklaması: dil modelini atlar, yine güvenlikten geçer."""
        return sunucu.dogrudan_isle(veri)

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


def varsayilan_sunucu(model: str, arac_turu: str = "basit", sitl_adresi: str = "tcp:127.0.0.1:5760") -> Sunucu:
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
        arac = SitlAraci(baglanti, VARSAYILAN_EV)
    else:
        arac = BasitSimulator()
    anlayici = KomutAnlayici(OllamaIstemcisi(), model=model, nokta_adlari=list(baglam.noktalar))
    return Sunucu(UcusYoneticisi(arac, guvenlik, anlayici), arac_turu=arac_turu)
