#!/usr/bin/env python3
"""Écran de démarrage : allume l'OLED dès que le bus I2C existe, bien avant le réseau et station.py.

Lancé une fois par santa-splash.service, sous l'utilisateur de la station. Il n'importe que la
bibliothèque standard (ni PIL ni smbus), pour démarrer en une ou deux secondes sur un Pi 1 : l'image
est préparée d'avance dans splash.bin par `python3 boot_splash.py --build` (fait par install.sh).
station.py reprend l'écran dès qu'il est prêt.
"""
import glob
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(HERE, "splash.bin")   # 1 octet : adresse I2C, puis 1024 octets d'image (format oledlib.pack)
I2C_SLAVE = 0x0703
INIT = (0xAE, 0xD5, 0x80, 0xA8, 0x3F, 0xD3, 0x00, 0x40, 0x8D, 0x14, 0x20, 0x00,
        0xA1, 0xC8, 0xDA, 0x12, 0x81, 0x7F, 0xD9, 0xF1, 0xDB, 0x40, 0xA4, 0xA6, 0xAF)
WAIT = 60   # secondes laissées au système pour créer /dev/i2c-* et en donner l'accès


def image():
    import oledlib
    img, d = oledlib.new()
    oledlib.header(d, "Démarrage", "gift")
    for i, line in enumerate(("Je me réveille.", "Un Pi 1 prend son", "temps : patience...")):
        d.text((2, 19 + i * 13), line, font=oledlib.F_SMALL, fill=1)
    return img


def build(path=BIN):
    """Prépare splash.bin avec l'adresse I2C des réglages. Renvoie le chemin écrit."""
    import core
    import oledlib
    cfg = core.load_config(core.load_widgets()[0])
    data = bytes([int(cfg["general"]["i2c_address"]) & 0x7F]) + oledlib.pack(image())
    with open(path, "wb") as f:
        f.write(data)
    return path


def show(path=BIN, wait=WAIT):
    import fcntl
    with open(path, "rb") as f:
        data = f.read()
    if len(data) != 1025:
        return "splash.bin invalide : relancer install.sh"
    end, fd = time.time() + wait, None
    while fd is None:
        buses = sorted(int(p.split("-")[-1]) for p in glob.glob("/dev/i2c-*"))
        try:
            fd = os.open("/dev/i2c-%d" % (1 if 1 in buses else buses[0]), os.O_RDWR)
        except (IndexError, OSError):       # bus pas encore créé, ou droits pas encore posés par udev
            if time.time() > end:
                return "pas de bus I2C utilisable"
            time.sleep(0.5)
    try:
        fcntl.ioctl(fd, I2C_SLAVE, data[0])
        for c in INIT:
            os.write(fd, bytes((0x00, c)))
        os.write(fd, bytes((0x00, 0x21, 0, 127, 0x22, 0, 7)))
        for i in range(1, 1025, 32):
            os.write(fd, b"\x40" + data[i:i + 32])
    finally:
        os.close(fd)
    return None


if __name__ == "__main__":
    if sys.argv[1:2] == ["--build"]:
        print("écrit", build())
    else:
        try:
            err = show()
        except OSError as e:               # écran absent : la station le signalera à son tour
            err = str(e)
        if err:
            print("écran de démarrage :", err)
