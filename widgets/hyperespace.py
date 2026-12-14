"""Hyperespace : un champ d'étoiles qui fonce vers toi, accélère sur le temps fort de chaque mesure.

Aucune donnée. Pensé pour le deck Dancefloor. Quelques dizaines d'étoiles : léger pour le Pi 1.
"""
import math
import random

from core import Widget, Setting
import oledlib

W, H = oledlib.W, oledlib.H
SECONDS = 10.0
N = 110


def stars(seed=12):
    rnd = random.Random(seed)
    return [(rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(0.05, 1.0)) for _ in range(N)]


def depth(t, bpm):
    """Distance parcourue à l'instant t : vitesse de croisière, plus un coup d'accélérateur à chaque temps."""
    beat = 60.0 / bpm
    return 0.5 * t + 0.15 * math.floor(t / beat) + 0.15 * oledlib.ease_out((t % beat) / (beat * 0.35))


def project(x, y, z):
    return W / 2 + x / z * W * 0.45, H / 2 + y / z * H * 0.45


def frame(t, bpm, field):
    img, d = oledlib.new()
    now, before = depth(t, bpm), depth(max(0.0, t - 0.1), bpm)
    for x, y, z0 in field:
        z = (z0 - now) % 1.0 + 0.02
        zb = z + (now - before)
        sx, sy = project(x, y, z)
        if not (0 <= sx < W and 0 <= sy < H):
            continue
        px, py = project(x, y, zb)
        if z < 0.5:
            d.line([px, py, sx, sy], fill=1, width=2 if z < 0.15 else 1)   # traînée : plus près = plus épais
        else:
            d.point((sx, sy), fill=1)
    return img


class Hyperespace(Widget):
    id = "hyperespace"
    title = "Hyperespace"
    description = "Un champ d'étoiles qui fonce vers toi et accélère en rythme. Pour le dancefloor."
    order = 52
    enabled_by_default = False
    color = (120, 200, 255)
    settings = [
        Setting("bpm", "Tempo (battements par minute)", "int", 124, "60 à 180 ; 124 = house"),
    ]

    def screens(self, cfg, data):
        try:
            bpm = max(60, min(180, int(cfg.get("bpm") or 124)))
        except (TypeError, ValueError):
            bpm = 124
        field = stars()
        return [oledlib.Anim(lambda t: frame(t, bpm, field), seconds=SECONDS, fps=15, poster=4.0)]

    def card(self, cfg, data):
        return {"title": "Hyperespace", "text": "Deck Dancefloor, %s BPM." % cfg.get("bpm", 124)}
