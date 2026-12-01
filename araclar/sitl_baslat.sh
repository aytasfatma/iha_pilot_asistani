#!/usr/bin/env bash
# ArduPilot SITL'i (ArduCopter) WSL Ubuntu içinde başlatır.
# Windows'tan çalıştırma:  wsl -e bash araclar/sitl_baslat.sh
# Bağlantı: tcp:127.0.0.1:5760 (WSL, portu Windows'a otomatik aktarır)
#
# EV KONUMU: proje kökündeki ev_konumu.json'dan okunur (pilot ekranıyla aynı yer).
# Elle vermek için: EV="enlem,boylam,rakım,yön" wsl -e bash araclar/sitl_baslat.sh
set -e
KOK="$(cd "$(dirname "$0")/.." && pwd)"
if [ -z "$EV" ]; then
  EV="$(python3 -c 'import json,sys; v=json.load(open(sys.argv[1], encoding="utf-8")); print(",".join(str(x) for x in (v["enlem"], v["boylam"], v.get("rakim_m", 0), 0)))' "$KOK/ev_konumu.json" 2>/dev/null || echo "38.4955,27.7040,100,0")"
fi
echo "Ev konumu: $EV"
HIZ="${HIZ:-1}"                     # simülasyon hız çarpanı
CALISMA="${CALISMA:-/tmp/iha_sitl}"
mkdir -p "$CALISMA" && cd "$CALISMA"
exec /opt/ardupilot/build/sitl/bin/arducopter \
  --model + --speedup "$HIZ" -w \
  --defaults /opt/ardupilot/Tools/autotest/default_params/copter.parm \
  -I0 --home "$EV"
