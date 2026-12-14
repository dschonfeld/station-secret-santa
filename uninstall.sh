#!/bin/bash
# Annule tout ce que fait install.sh (sauf les paquets apt, listés à la fin). Les fichiers du dossier restent.
set -e
BOOT=/boot/firmware; [ -d "$BOOT" ] || BOOT=/boot
for s in santa-splash santa-station santa-admin santa-portal; do
  sudo systemctl disable --now $s 2>/dev/null || true
  sudo rm -f /etc/systemd/system/$s.service
done
sudo systemctl daemon-reload
sudo systemctl enable getty@tty1.service
sudo rm -f /etc/NetworkManager/dnsmasq-shared.d/santa-captive.conf
sudo nmcli connection delete id SantaHotspot 2>/dev/null || true
sudo sed -i 's/ video=HDMI-A-1:1280x720@60//' "$BOOT/cmdline.txt"
sudo sed -i '/^dtparam=i2c_arm_baudrate=400000$/d' "$BOOT/config.txt"
echo "Désinstallé. L'I2C reste activé (sudo raspi-config nonint do_i2c 1 pour le couper)."
echo "Paquets installés par la station, à retirer si tu veux :"
echo "  sudo apt purge python3-pygame python3-pyte libgl1-mesa-dri && sudo apt autoremove"
