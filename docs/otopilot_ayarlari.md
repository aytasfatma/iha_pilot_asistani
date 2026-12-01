# Otopilot güvenlik senkronu — ayarlar ve doğrulama (A5)

Bu belge, TASARIM.md Bölüm 7'deki "her ayarın adı ve davranışı resmi kaynaktan
doğrulanacak ve SITL'de denenerek gösterilecek" şartının kaydıdır.

- Otopilot: **ArduCopter V4.5.7** (`/opt/ardupilot`, commit `b720755`, WSL Ubuntu)
- Kaynak: ayar açıklamaları ArduPilot kaynak kodundaki `@Param` belgelerinden okundu.
- Kod: `src/iha_asistani/otopilot/senkron.py`
- Canlı test: `tests/test_sitl.py` (SITL açıkken `IHA_SITL=1`)

## Yazılan ayarlar

| Kod | Ayar | Değer | Anlamı | Kaynak |
|---|---|---|---|---|
| O1 | `FENCE_TYPE` | 7 | Bit 0 azami irtifa + bit 1 evde merkezli daire + bit 2 çokgenler | `libraries/AC_Fence/AC_Fence.cpp` (@Param: TYPE) |
| O1 | `FENCE_ALT_MAX` | 120 m | Azami irtifa çiti (G1 ile aynı) | aynı dosya (@Param: ALT_MAX) |
| O1 | `FENCE_RADIUS` | 500 m | Evden en fazla uzaklık (G2 ile aynı) | aynı dosya (@Param: RADIUS) |
| O1 | `FENCE_ACTION` | 1 | Çit aşılırsa: RTL, olmazsa iniş | aynı dosya (@Param: ACTION, Copter) |
| O1 | `FENCE_ENABLE` | 1 | Çit açık | aynı dosya (@Param: ENABLE) |
| O1 | Çit listesi | her yasak bölge | `MAV_CMD_NAV_FENCE_POLYGON_VERTEX_EXCLUSION` (5002), girilmez çokgen | `modules/mavlink/.../common.xml` |
| O2 | Toplanma listesi | güvenli iniş noktaları | `MAV_CMD_NAV_RALLY_POINT` (5100); RTL en yakın toplanma noktasına ya da eve gider | `common.xml`, `ArduCopter/mode_rtl.cpp` |
| O2 | `RALLY_INCL_HOME` | 1 | Ev de güvenli iniş yeri sayılır | `libraries/AP_Rally/AP_Rally.cpp` (@Param: INCL_HOME) |
| O3 | `FS_GCS_ENABLE` | 5 | Yer istasyonu bağlantısı koparsa olduğu yere in (Land). Önceden 1 (RTL) idi; dönüş yolu yerleşim yerinin üstünden geçebileceği için değiştirildi (SHT-İHA 2026, Madde 18, bkz. `docs/mevzuat_uyumu.md`). RTL modundayken de inişe geçer. | `ArduCopter/Parameters.cpp` (@Param: FS_GCS_ENABLE), `defines.h` (FS_GCS_ENABLED_ALWAYS_LAND), `events.cpp` (failsafe_gcs_on_event) |
| O3 | `FS_GCS_TIMEOUT` | 5 s | Kopma sayılması için süre (aralık 2–120 s) | `ArduCopter/Parameters.cpp` (@Param: FS_GCS_TIMEOUT) |
| Hız | `WPNAV_SPEED` | 500 cm/s (`seyir_hizi_m_s` × 100) | Otopilotun seyir hızı uygulamanın hesaplarındaki hızla aynı olsun. Varsayılan 1000 cm/s ile D2'de (SITL) araç, rotaya açılan NOTAM'ın 10–31 m içine kaydı (güvenli son 0/5; 5 m/s ile 5/5). Eve dönüş de bu hızla olur (`RTL_SPEED` = 0). | `libraries/AC_WPNav/AC_WPNav.cpp` (@Param: SPEED), `ArduCopter/Parameters.cpp` (@Param: RTL_SPEED) |

Her parametre yazıldıktan sonra otopilotun geri bildirdiği değer (`PARAM_VALUE`) ile
karşılaştırılır; çit ve toplanma listeleri yüklendikten sonra otopilottaki öğe sayısı
(`MISSION_COUNT`) okunarak doğrulanır.

## Konum hedefi neden `MAV_CMD_DO_REPOSITION` ile gönderiliyor?

İlk denemede konum hedefi `SET_POSITION_TARGET_GLOBAL_INT` mesajıyla gönderildi.
Hedef yasak bölgenin içindeyken ArduPilot hedefi **sessizce yok saydı**: araç
kıpırdamadı, ama uygulama bunu öğrenemedi (bu mesajın cevabı yoktur).

`MAV_CMD_DO_REPOSITION` aynı çit denetimini yapar ve sonucu `COMMAND_ACK` ile bildirir
(`ArduCopter/GCS_Mavlink.cpp`, `handle_command_int_do_reposition` →
`mode_guided.set_destination` → `fence.check_destination_within_fence`). Böylece
otopilotun reddi pilota iletilebiliyor.

## SITL'de gözlenenler (30 Kasım 2026, ilk deneme)

Ortam: ev çevresinde 100 m × 100 m'lik bir "Örnek NOTAM" (evin 150–250 m kuzeyi),
araç 20 m irtifada. Uygulamanın güvenlik katmanı **bilerek atlandı** (yalnız otopilot).

| Durum | Otopilotun davranışı | Uygulama katmanı (G-kuralları) |
|---|---|---|
| Hedef yasak bölgenin içinde (0, 200) | Komutu reddetti (`MAV_RESULT_FAILED`), araç yerinden kıpırdamadı | G3 komutu baştan reddeder |
| Hedef serbest (0, 350) ama rota bölgeden geçiyor | Rotayı önceden denetlemedi. Araç bölgeye girdi (≈20 m içeri, y ≈ 171 m), "Fence Breached" dedi ve RTL ile eve döndü | G4 komutu baştan reddeder ve dolaşan rota önerir |
| Yer istasyonu kalp atışı kesildi (havada, evden 60 m) | `FS_GCS_ENABLE=1` iken: "GCS Failsafe" → RTL → evde iniş. `FS_GCS_ENABLE=5` ile (1 Aralık 2026): "GCS Failsafe" → LAND → olduğu yere iniş (`test_sitl.py` test 6) | Uygulama zaten bağlı değil; yalnız otopilot korur |

Bu ilk gözlem, iki katmanın birbirini tamamladığını gösteriyor: rota denetimini
uygulama önceden yapıyor, bağlantı kopması gibi uygulamanın kendisinin devre dışı
kaldığı durumlarda ise otopilot koruyor. Kesin sayılar D3 deneyinde (A9) tekrarlı
ölçümlerle elde edilecek.

## A6 ekleri: rüzgâr (SITL)

| Ayar | Anlamı | Kaynak |
|---|---|---|
| `SIM_WIND_SPD` | SITL'deki rüzgâr hızı (m/s) | `libraries/SITL/SITL.cpp` (@Param: WIND_SPD) |
| `SIM_WIND_DIR` | SITL'deki rüzgâr yönü (gerçek derece, estiği yön) | `libraries/SITL/SITL.cpp` (@Param: WIND_DIR) |

Deney panelinden hava değiştirilince bu iki ayar SITL'e yazılır; SITL'de denendi
(10 kt → `SIM_WIND_SPD` = 5.14 m/s, `SIM_WIND_DIR` = 90).

Not: SITL her açılışta (`-w`) ayarları sıfırlar. FS_GCS (O3) gibi ayarlar pilot ekranı
açılırken senkronla yeniden yazılır; senkron yapılmadan bağlantı kesilirse otopilot
kendi başına bir şey yapmaz (SITL'de gözlendi).
