#!/usr/bin/env bash
# ArduPilot SITL'i (ArduCopter) WSL Ubuntu içinde başlatır.
# Windows'tan çalıştırma:  wsl -e bash araclar/sitl_baslat.sh
# Bağlantı: tcp:127.0.0.1:5760 (WSL, portu Windows'a otomatik aktarır)
#
# EV KONUMU: Manisa, Turgutlu civarı YAKLAŞIK bir nokta. Kesin koordinat
# haritadan seçilip doğrulanınca burası ve src/iha_asistani/ayarlar.py güncellenecek.
set -e
EV="${EV:-38.4955,27.7040,100,0}"   # enlem,boylam,rakım(m),yön(derece)
HIZ="${HIZ:-1}"                     # simülasyon hız çarpanı
CALISMA="${CALISMA:-/tmp/iha_sitl}"
mkdir -p "$CALISMA" && cd "$CALISMA"
exec /opt/ardupilot/build/sitl/bin/arducopter \
  --model + --speedup "$HIZ" -w \
  --defaults /opt/ardupilot/Tools/autotest/default_params/copter.parm \
  -I0 --home "$EV"
