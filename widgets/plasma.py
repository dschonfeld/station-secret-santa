"""Plasma : des bandes noires et blanches qui ondulent et se mélangent, façon démo des années 90.

Aucune donnée. Pensé pour le deck Dancefloor.
Performance Pi 1 : les deux champs de sinus sont calculés une seule fois ; chaque image ne fait que
découper, additionner et seuiller des images PIL (code C), sans boucle Python sur les pixels.
"""
import math

from PIL import Image, ImageChops

from core import Widget, Setting
import oledlib

W, H = oledlib.W, oledlib.H
SECONDS = 10.0
_FIELDS = None


def fields():
    """Deux champs de sinus deux fois plus grands que l'écran (niveaux de gris 0-255), calculés une fois."""
    global _FIELDS
    if _FIELDS is None:
        a, b = Image.new("L", (2 * W, 2 * H)), Image.new("L", (2 * W, 2 * H))
        pa, pb = [], []
        for y in range(2 * H):
            for x in range(2 * W):
                pa.append(int(127.5 + 127 * math.sin(x / 9.0) * math.cos(y / 13.0)))
                pb.append(int(127.5 + 127 * math.sin(math.hypot(x - W, y - H) / 7.0)))
        a.putdata(pa)
        b.putdata(pb)
        _FIELDS = (a, b)
    return _FIELDS


def lut(phase, width):
    """Table de seuillage : des bandes de width niveaux, décalées de phase."""
    return [255 if ((v + phase) // width) % 2 else 0 for v in range(256)]


def frame(t, width):
    a, b = fields()
    ax, ay = int(W / 2 + W / 2 * math.sin(t * 0.7)), int(H / 2 + H / 2 * math.sin(t * 0.9))
    bx, by = int(W / 2 + W / 2 * math.cos(t * 0.5)), int(H / 2 + H / 2 * math.sin(t * 1.3 + 1))
    mix = ImageChops.add_modulo(a.crop((ax, ay, ax + W, ay + H)), b.crop((bx, by, bx + W, by + H)))
    return mix.point(lut(int(t * 60), width), "1")


class Plasma(Widget):
    id = "plasma"
    title = "Plasma"
    description = "Des bandes qui ondulent et se mélangent, comme une lampe à lave en noir et blanc. Pour le dancefloor."
    order = 50
    enabled_by_default = False
    color = (200, 80, 255)
    settings = [
        Setting("bandes", "Largeur des bandes (8 à 64)", "int", 24, "petit = plus nerveux"),
    ]

    def screens(self, cfg, data):
        try:
            width = max(8, min(64, int(cfg.get("bandes") or 24)))
        except (TypeError, ValueError):
            width = 24
        return [oledlib.Anim(lambda t: frame(t, width), seconds=SECONDS, fps=15, poster=3.0)]

    def card(self, cfg, data):
        return {"title": "Plasma", "text": "Deck Dancefloor."}
