#!/bin/bash
# Installation de la station Secret Santa sur Raspberry Pi OS Lite 32 bits.
# Usage (sur le Pi, dans le dossier station-secret-santa) :  bash install.sh
set -e
# Chaque étape de ce script est documentée dans docs/01-installation-os.md (et annulée par uninstall.sh).
DIR="$(cd "$(dirname "$0")" && pwd)"
ME="$(id -un)"
BOOT=/boot/firmware
[ -d "$BOOT" ] || BOOT=/boot

echo "== 1/5 Paquets (10 à 30 minutes sur un Pi 1, c'est normal) =="
sudo apt-get update
# --no-install-recommends : on reste léger pour tenir sur une carte de 4 Go
sudo apt-get install -y --no-install-recommends \
  python3-pil python3-requests python3-smbus i2c-tools fonts-dejavu-core \
  python3-pygame python3-pyte dnsmasq-base iw \
  libgbm1 libegl1 libgles2 libgl1-mesa-dri
sudo apt-get clean

echo "== 2/5 I2C (écran OLED) =="
sudo raspi-config nonint do_i2c 0
grep -q "i2c_arm_baudrate" "$BOOT/config.txt" || echo "dtparam=i2c_arm_baudrate=400000" | sudo tee -a "$BOOT/config.txt" >/dev/null

echo "== 3/5 HDMI en 1280x720 (fluide sur un Pi 1) =="
grep -q "video=HDMI-A-1" "$BOOT/cmdline.txt" || sudo sed -i '1 s/$/ video=HDMI-A-1:1280x720@60/' "$BOOT/cmdline.txt"

echo "== 4/5 Services =="
# portail captif : en mode point d'accès, toutes les adresses mènent à la page de configuration
sudo mkdir -p /etc/NetworkManager/dnsmasq-shared.d
echo "address=/#/10.42.0.1" | sudo tee /etc/NetworkManager/dnsmasq-shared.d/santa-captive.conf >/dev/null
for svc in santa-splash santa-station santa-admin santa-portal; do
  sed "s#/home/pi/station-secret-santa#$DIR#g; s#^User=pi#User=$ME#" "$DIR/$svc.service" | sudo tee /etc/systemd/system/$svc.service >/dev/null
done
sudo systemctl daemon-reload
[ -f "$DIR/config.json" ] || echo "{}" > "$DIR/config.json"   # réglages par défaut : voir core.load_config
chmod 600 "$DIR/config.json"   # contient le code d'accès
(cd "$DIR" && python3 boot_splash.py --build)   # image de l'écran de démarrage, affichée dès les premières secondes
sudo systemctl disable getty@tty1.service 2>/dev/null || true   # l'écran 1 est réservé à l'interface
sudo systemctl enable santa-splash santa-station santa-admin santa-portal

echo "== 5/5 Vérification =="
python3 "$DIR/station.py" --test || true
if iw list 2>/dev/null | grep -A12 "Supported interface modes" | grep -q "\* AP"; then
  echo "Dongle wifi : mode point d'accès OK"
else
  echo "ATTENTION : ce dongle wifi ne semble pas savoir faire point d'accès (config par téléphone indisponible)"
fi
df -h / | tail -1 | awk '{print "Carte SD : " $4 " libres"}'
echo
echo "Installation terminée. Redémarre avec :  sudo reboot"
echo "Console de secours sur l'écran HDMI : Ctrl+Alt+F2"
