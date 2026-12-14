"""Tunnel : un damier qui file vers le fond de l'écran en tournant, et le bout du tunnel qui se balade.

Aucune donnée. Pensé pour le deck Dancefloor.
Performance Pi 1 : les cartes de distance et d'angle sont calculées une seule fois ; chaque image ne fait
que découper, seuiller (point) et combiner (logical_xor) des images PIL.
"""
import math

from PIL import Image, ImageChops, ImageDraw

from core import Widget, Setting
import oledlib

W, H = oledlib.W, oledlib.H
SECONDS = 10.0
_MAPS = None


def maps():
    """Distance (inverse, effet de profondeur) et angle autour du centre, sur une zone deux fois plus grande."""
    global _MAPS
    if _MAPS is None:
        dist, ang = Image.new("L", (2 * W, 2 * H)), Image.new("L", (2 * W, 2 * H))
        pd, pa = [], []
        for y in range(2 * H):
            for x in range(2 * W):
                dx, dy = x - W, (y - H) * 1.6
                r = max(1.0, math.hypot(dx, dy))
                pd.append(int(2400 / r) % 256)
                pa.append(int((math.atan2(dy, dx) + math.pi) / (2 * math.pi) * 256) % 256)
        dist.putdata(pd)
        ang.putdata(pa)
        _MAPS = (dist, ang)
    return _MAPS


def frame(t, speed):
    dist, ang = maps()
    cx, cy = int(W / 2 + 30 * math.sin(t * 0.8)), int(H / 2 + 12 * math.sin(t * 1.1))
    box = (W - cx, H - cy, 2 * W - cx, 2 * H - cy)
    zoom, turn = int(t * 40 * speed), int(t * 18)
    a = dist.crop(box).point([255 if ((v + zoom) & 32) else 0 for v in range(256)], "1")
    b = ang.crop(box).point([255 if ((v + turn) & 32) else 0 for v in range(256)], "1")
    img = ImageChops.logical_xor(a, b)
    ImageDraw.Draw(img).ellipse([cx - 5, cy - 3, cx + 5, cy + 3], fill=0)   # le bout du tunnel
    return img


class Tunnel(Widget):
    id = "tunnel"
    title = "Tunnel"
    description = "Un damier qui file vers le fond de l'écran en tournant. Pour le dancefloor."
    order = 51
    enabled_by_default = False
    color = (255, 90, 160)
    settings = [
        Setting("vitesse", "Vitesse (1 à 5)", "int", 3),
    ]

    def screens(self, cfg, data):
        try:
            speed = max(1, min(5, int(cfg.get("vitesse") or 3))) / 3
        except (TypeError, ValueError):
            speed = 1.0
        return [oledlib.Anim(lambda t: frame(t, speed), seconds=SECONDS, fps=15, poster=2.0)]

    def card(self, cfg, data):
        return {"title": "Tunnel", "text": "Deck Dancefloor."}
