"""Égaliseur : seize barres qui sautent en rythme, avec leurs petits plafonds qui retombent doucement.

Il n'y a pas de micro : la musique est imaginaire, le tempo se règle. Pensé pour le deck Dancefloor.
"""
import math

from core import Widget, Setting
import oledlib

W, H = oledlib.W, oledlib.H
SECONDS = 10.0
BARS = 16
BAR_W = W // BARS


def level(i, t, bpm):
    """Hauteur (0-1) de la barre i : grosse caisse sur les basses à chaque temps, le reste en vagues."""
    beat = 60.0 / bpm
    kick = math.exp(-((t % beat) / beat) * 5)                       # 1 au temps, puis retombe
    bass = max(0.0, 1 - i / 5) * kick
    wave = 0.5 + 0.5 * math.sin(t * (3 + i * 0.7) + i * 1.9) * math.sin(t * 1.3 + i)
    hat = 0.6 * (i > 11) * math.exp(-(((t + beat / 2) % beat) / beat) * 8)   # charleston entre les temps
    return max(0.08, min(1.0, 0.6 * wave + 0.65 * bass + hat + 0.1 * kick))


def peak(i, t, bpm):
    """Plafond : la plus haute valeur des 0,8 dernière seconde, qui retombe à vitesse constante."""
    return max(level(i, t - k * 0.05, bpm) - k * 0.05 * 0.6 for k in range(0, 17) if t - k * 0.05 >= 0)


def frame(t, bpm):
    img, d = oledlib.new()
    for i in range(BARS):
        x = i * BAR_W
        h = int(level(i, t, bpm) * (H - 6))
        for y in range(H - 1, H - 1 - h, -3):                       # barres en segments, comme une vraie chaîne
            d.rectangle([x + 1, y - 1, x + BAR_W - 2, y], fill=1)
        py = H - 3 - int(peak(i, t, bpm) * (H - 6))
        d.line([x + 1, py, x + BAR_W - 2, py], fill=1)
    return img


class Egaliseur(Widget):
    id = "egaliseur"
    title = "Égaliseur"
    description = "Seize barres qui sautent en rythme, comme sur une chaîne hi-fi. Pour le dancefloor."
    order = 53
    enabled_by_default = False
    color = (255, 200, 60)
    settings = [
        Setting("bpm", "Tempo (battements par minute)", "int", 124, "60 à 180 ; 124 = house"),
    ]

    def screens(self, cfg, data):
        try:
            bpm = max(60, min(180, int(cfg.get("bpm") or 124)))
        except (TypeError, ValueError):
            bpm = 124
        return [oledlib.Anim(lambda t: frame(t, bpm), seconds=SECONDS, fps=15, poster=0.05)]

    def card(self, cfg, data):
        return {"title": "Égaliseur", "text": "Deck Dancefloor, %s BPM." % cfg.get("bpm", 124)}
