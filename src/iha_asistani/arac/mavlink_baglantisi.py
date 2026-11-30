"""ArduPilot ile MAVLink üzerinden konuşan bağlantı ("telsiz").

- Arka planda bir okuyucu iş parçacığı gelen mesajları toplar.
- Bir kalp atışı iş parçacığı saniyede bir "yer istasyonu buradayım" der.
  Bu kalp atışı durursa ArduPilot bağlantının koptuğunu anlar (O3 / FS_GCS_ENABLE).
- Komut, mod, parametre ve liste (çit / toplanma noktası) yükleme yardımcıları vardır.

Kullanılan MAVLink mesajları ve protokolleri:
https://mavlink.io/en/services/mission.html  (liste yükleme)
https://mavlink.io/en/services/parameter.html (parametre)
"""

from __future__ import annotations

import queue
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Any, Callable

from pymavlink import mavutil

M = mavutil.mavlink

# Cevabı beklenen mesaj türleri ayrı kuyruklarda tutulur.
_KUYRUKLU_TURLER = (
    "COMMAND_ACK",
    "MISSION_REQUEST",
    "MISSION_REQUEST_INT",
    "MISSION_ACK",
    "MISSION_COUNT",
    "PARAM_VALUE",
)


class BaglantiHatasi(Exception):
    pass


@dataclass(frozen=True)
class ListeOgesi:
    """Çit köşesi ya da toplanma noktası gibi bir liste öğesi (MISSION_ITEM_INT)."""

    komut: int
    enlem: float
    boylam: float
    irtifa_m: float = 0.0
    param1: float = 0.0
    cerceve: int = M.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT


class MavlinkBaglantisi:
    def __init__(self, adres: str = "tcp:127.0.0.1:5760", kaynak_sistem: int = 255) -> None:
        self.adres = adres
        self.kaynak_sistem = kaynak_sistem  # 255: ArduPilot'un varsayılan yer istasyonu (SYSID_MYGCS)
        self._m: Any = None
        self._son: dict[str, Any] = {}
        self._son_zaman: dict[str, float] = {}
        self._kuyruklar: dict[str, queue.Queue] = {t: queue.Queue() for t in _KUYRUKLU_TURLER}
        self.durum_mesajlari: deque[str] = deque(maxlen=30)
        self._kilit = threading.Lock()
        self._gonderme_kilidi = threading.Lock()
        self._calisiyor = False
        self.kalp_atisi_acik = True

    # --------------------------------------------------------- bağlanma

    def baglan(self, zaman_asimi_s: float = 30.0) -> None:
        try:
            self._m = mavutil.mavlink_connection(
                self.adres, source_system=self.kaynak_sistem, source_component=M.MAV_COMP_ID_MISSIONPLANNER
            )
            kalp = self._m.wait_heartbeat(timeout=zaman_asimi_s)
        except OSError as hata:
            raise BaglantiHatasi(f"ArduPilot'a bağlanılamadı ({self.adres}).") from hata
        if kalp is None:
            raise BaglantiHatasi(f"ArduPilot'tan kalp atışı gelmedi ({self.adres}).")
        self._son["HEARTBEAT"] = kalp
        self._calisiyor = True
        threading.Thread(target=self._okuyucu, name="mavlink-okuyucu", daemon=True).start()
        threading.Thread(target=self._kalp_atisi, name="mavlink-kalp", daemon=True).start()
        for mesaj, hz in (
            (M.MAVLINK_MSG_ID_GLOBAL_POSITION_INT, 5),
            (M.MAVLINK_MSG_ID_SYS_STATUS, 1),
            (M.MAVLINK_MSG_ID_EXTENDED_SYS_STATE, 2),
            (M.MAVLINK_MSG_ID_HOME_POSITION, 0.5),
        ):
            self.komut_gonder(M.MAV_CMD_SET_MESSAGE_INTERVAL, mesaj, 1e6 / hz, ack_bekle=False)

    def kapat(self) -> None:
        self._calisiyor = False
        if self._m is not None:
            self._m.close()

    # ------------------------------------------------------ iş parçacıkları

    def _okuyucu(self) -> None:
        while self._calisiyor:
            try:
                mesaj = self._m.recv_match(blocking=True, timeout=0.5)
            except Exception:  # bağlantı kapandı
                if not self._calisiyor:
                    return
                continue
            if mesaj is None:
                continue
            tur = mesaj.get_type()
            if tur == "BAD_DATA":
                continue
            if tur == "HEARTBEAT" and mesaj.get_srcComponent() != 1:
                continue  # yalnızca otopilotun kalp atışı
            with self._kilit:
                self._son[tur] = mesaj
                self._son_zaman[tur] = time.monotonic()
            if tur in self._kuyruklar:
                self._kuyruklar[tur].put(mesaj)
            elif tur == "STATUSTEXT":
                self.durum_mesajlari.append(mesaj.text)

    def _kalp_atisi(self) -> None:
        while self._calisiyor:
            if self.kalp_atisi_acik:
                self._gonder(
                    lambda mav: mav.heartbeat_send(M.MAV_TYPE_GCS, M.MAV_AUTOPILOT_INVALID, 0, 0, 0)
                )
            time.sleep(1.0)

    # -------------------------------------------------------- yardımcılar

    @property
    def hedef_sistem(self) -> int:
        return self._m.target_system

    @property
    def hedef_bilesen(self) -> int:
        return self._m.target_component

    def son(self, tur: str) -> Any:
        with self._kilit:
            return self._son.get(tur)

    def mesaj_yasi_s(self, tur: str) -> float:
        """Bu türden son mesajın üstünden geçen süre (hiç gelmediyse sonsuz)."""
        with self._kilit:
            zaman = self._son_zaman.get(tur)
        return float("inf") if zaman is None else time.monotonic() - zaman

    def _gonder(self, islem: Callable[[Any], None]) -> None:
        with self._gonderme_kilidi:
            islem(self._m.mav)

    def gonder(self, islem: Callable[[Any], None]) -> None:
        """Ham MAVLink gönderimi: gonder(lambda mav: mav.xxx_send(...))."""
        self._gonder(islem)

    def _temizle(self, *turler: str) -> None:
        for t in turler:
            k = self._kuyruklar[t]
            while not k.empty():
                k.get_nowait()

    def bekle(self, turler: tuple[str, ...], kosul: Callable[[Any], bool], zaman_asimi_s: float) -> Any:
        """Verilen türlerden koşula uyan ilk mesajı bekler; gelmezse None."""
        bitis = time.monotonic() + zaman_asimi_s
        while time.monotonic() < bitis:
            for t in turler:
                try:
                    mesaj = self._kuyruklar[t].get(timeout=0.05)
                except queue.Empty:
                    continue
                if kosul(mesaj):
                    return mesaj
        return None

    # ------------------------------------------------------------ komutlar

    def komut_gonder(self, komut: int, *parametreler: float, ack_bekle: bool = True,
                     zaman_asimi_s: float = 3.0) -> int | None:
        """COMMAND_LONG gönderir. ack_bekle ise sonucu (MAV_RESULT) döner, gelmezse None."""
        p = list(parametreler) + [0.0] * (7 - len(parametreler))
        self._temizle("COMMAND_ACK")
        self._gonder(lambda mav: mav.command_long_send(self.hedef_sistem, self.hedef_bilesen, komut, 0, *p))
        if not ack_bekle:
            return None
        ack = self.bekle(("COMMAND_ACK",), lambda m: m.command == komut, zaman_asimi_s)
        return None if ack is None else ack.result

    def konum_komutu_gonder(self, komut: int, enlem: float, boylam: float, irtifa_m: float,
                            p1: float = 0.0, p2: float = 0.0, p3: float = 0.0, p4: float = 0.0,
                            zaman_asimi_s: float = 3.0) -> int | None:
        """COMMAND_INT (konumlu komut) gönderir ve sonucu (MAV_RESULT) bekler."""
        self._temizle("COMMAND_ACK")
        self._gonder(lambda mav: mav.command_int_send(
            self.hedef_sistem, self.hedef_bilesen, M.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT, komut, 0, 0,
            p1, p2, p3, p4, int(enlem * 1e7), int(boylam * 1e7), irtifa_m,
        ))
        ack = self.bekle(("COMMAND_ACK",), lambda m: m.command == komut, zaman_asimi_s)
        return None if ack is None else ack.result

    def mod_adi(self) -> str:
        kalp = self.son("HEARTBEAT")
        if kalp is None:
            return "?"
        for ad, kimlik in self._m.mode_mapping().items():
            if kimlik == kalp.custom_mode:
                return ad
        return str(kalp.custom_mode)

    def mod_ayarla(self, ad: str, zaman_asimi_s: float = 3.0) -> bool:
        kimlik = self._m.mode_mapping().get(ad)
        if kimlik is None:
            return False
        sonuc = self.komut_gonder(
            M.MAV_CMD_DO_SET_MODE, M.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED, kimlik, zaman_asimi_s=zaman_asimi_s
        )
        return sonuc == M.MAV_RESULT_ACCEPTED

    def silahli_mi(self) -> bool:
        kalp = self.son("HEARTBEAT")
        return bool(kalp and kalp.base_mode & M.MAV_MODE_FLAG_SAFETY_ARMED)

    # --------------------------------------------------------- parametre

    def parametre_ayarla(self, ad: str, deger: float, zaman_asimi_s: float = 3.0) -> bool:
        """Parametreyi yazar ve otopilotun geri bildirdiği değerle doğrular."""
        self._temizle("PARAM_VALUE")
        self._gonder(lambda mav: mav.param_set_send(
            self.hedef_sistem, self.hedef_bilesen, ad.encode(), float(deger), M.MAV_PARAM_TYPE_REAL32
        ))
        cevap = self.bekle(("PARAM_VALUE",), lambda m: m.param_id == ad, zaman_asimi_s)
        return cevap is not None and abs(cevap.param_value - deger) < 1e-3

    def parametre_oku(self, ad: str, zaman_asimi_s: float = 3.0) -> float | None:
        self._temizle("PARAM_VALUE")
        self._gonder(lambda mav: mav.param_request_read_send(
            self.hedef_sistem, self.hedef_bilesen, ad.encode(), -1
        ))
        cevap = self.bekle(("PARAM_VALUE",), lambda m: m.param_id == ad, zaman_asimi_s)
        return None if cevap is None else cevap.param_value

    # ------------------------------------------------ liste (çit / toplanma)

    def liste_yukle(self, liste_turu: int, ogeler: list[ListeOgesi], zaman_asimi_s: float = 5.0) -> bool:
        """MAVLink görev protokolüyle liste yükler (MAV_MISSION_TYPE_FENCE / _RALLY)."""
        self._temizle("MISSION_REQUEST", "MISSION_REQUEST_INT", "MISSION_ACK")
        self._gonder(lambda mav: mav.mission_count_send(
            self.hedef_sistem, self.hedef_bilesen, len(ogeler), liste_turu
        ))
        bitis = time.monotonic() + zaman_asimi_s
        while time.monotonic() < bitis:
            mesaj = self.bekle(
                ("MISSION_REQUEST_INT", "MISSION_REQUEST", "MISSION_ACK"),
                lambda m: getattr(m, "mission_type", liste_turu) == liste_turu,
                0.5,
            )
            if mesaj is None:
                continue
            if mesaj.get_type() == "MISSION_ACK":
                return mesaj.type == M.MAV_MISSION_ACCEPTED
            o = ogeler[mesaj.seq]
            self._gonder(lambda mav, s=mesaj.seq, o=o: mav.mission_item_int_send(
                self.hedef_sistem, self.hedef_bilesen, s, o.cerceve, o.komut, 0, 0,
                o.param1, 0, 0, 0, int(o.enlem * 1e7), int(o.boylam * 1e7), o.irtifa_m, liste_turu,
            ))
        return False

    def liste_sayisi(self, liste_turu: int, zaman_asimi_s: float = 3.0) -> int | None:
        """Otopilottaki listenin öğe sayısını okur (yüklemenin doğrulaması için)."""
        self._temizle("MISSION_COUNT")
        self._gonder(lambda mav: mav.mission_request_list_send(self.hedef_sistem, self.hedef_bilesen, liste_turu))
        cevap = self.bekle(("MISSION_COUNT",), lambda m: m.mission_type == liste_turu, zaman_asimi_s)
        # İndirmeyi başlatmadan bitir.
        self._gonder(lambda mav: mav.mission_ack_send(
            self.hedef_sistem, self.hedef_bilesen, M.MAV_MISSION_ACCEPTED, liste_turu
        ))
        return None if cevap is None else cevap.count
