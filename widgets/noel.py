"""Intro de Noël : le traîneau passe dans la nuit, dépose un cadeau, puis le sapin s'illumine.

Premier écran de la rotation (order = 1), donc aussi le premier écran au démarrage de la station.
Affichée en décembre seulement, sauf réglage « toute l'année ».
"""
import math
from datetime import datetime

from core import Widget, Setting
import oledlib

W, H = oledlib.W, oledlib.H
T_SLEIGH = 5.0     # durée de la scène du traîneau
SECONDS = 11.0

REINDEER = [oledlib.sprite(rows) for rows in ([
    "...........#.#.",
    "..........#.#..",
    "...........###.",
    "...........####",
    "..#########.##.",
    ".##########....",
    "#.#########....",
    "..##.....##....",
    ".##.......##...",
    "##.........##..",
], [
    "...........#.#.",
    "..........#.#..",
    "...........###.",
    "...........####",
    "..#########.##.",
    ".##########....",
    "#.#########....",
    "..##.....##....",
    "...##...##.....",
    "....##.##......",
])]
SLEIGH = oledlib.sprite([
    "......##............",
    ".....####...........",
    "....######..........",
    "....#.##.#..........",
    "#...######.........#",
    "#..########.......#.",
    "##############...#..",
    "###############.#...",
    ".##############.....",
    "..############......",
    "...#........#.......",
    ".###############....",
])
GIFT = oledlib.sprite([
    ".#.#.",
    "#####",
    "#.#.#",
    "#####",
    "#.#.#",
    "#####",
])


def scene_sleigh(t):
    img, d = oledlib.new()
    # lune et étoiles dans le bandeau du haut
    d.ellipse([104, 2, 116, 14], fill=1)
    d.ellipse([100, 0, 112, 12], fill=0)
    for i, (x, y) in enumerate(((8, 5), (30, 10), (52, 3), (76, 8), (92, 22), (20, 26))):
        if int(t * 2 + i) % 4:
            d.point((x, y), fill=1)
        else:
            d.line([x - 1, y, x + 1, y], fill=1)
            d.line([x, y - 1, x, y + 1], fill=1)
    # colline enneigée, maison et cheminée
    d.ellipse([-30, 54, W + 30, 100], outline=1)
    d.rectangle([84, 46, 106, 58], outline=1, fill=0)
    d.polygon([(81, 46), (95, 36), (109, 46)], outline=1, fill=0)
    d.rectangle([100, 36, 104, 43], outline=1, fill=0)
    d.rectangle([88, 50, 92, 54], fill=1 if int(t * 3) % 5 else 0, outline=1)
    d.rectangle([97, 51, 101, 58], outline=1)
    # traîneau : deux rennes devant, le Père Noël derrière
    x = -75 + (W + 80) * t / T_SLEIGH
    y = 19 + 4 * math.sin(t * 2.2)
    run = int(t * 5) % 2
    oledlib.paste_sprite(img, SLEIGH, x, y + 2)
    oledlib.paste_sprite(img, REINDEER[run], x + 26, y + 1 + math.sin(t * 6))
    oledlib.paste_sprite(img, REINDEER[1 - run], x + 43, y - 1 + math.sin(t * 6 + 1))
    d.line([x + 19, y + 6, x + 28, y + 6], fill=1)
    d.line([x + 40, y + 5, x + 45, y + 4], fill=1)
    # le cadeau tombe dans la cheminée quand le traîneau passe au-dessus
    t_drop = T_SLEIGH * (100 + 75 - 8) / (W + 80)
    if t_drop <= t < t_drop + 0.9:
        k = (t - t_drop) / 0.9
        oledlib.paste_sprite(img, GIFT, 100, 26 + (36 - 6 - 26) * k * k + 4 * k)
    oledlib.snow(d, t, n=16)
    return img


def scene_tree(t, text):
    """t = secondes depuis le début de la scène."""
    img, d = oledlib.new()
    cx, grow = 30, min(1.0, t / 1.6)
    # sapin : trois étages, dévoilé de bas en haut
    tree = oledlib.Image.new("1", (W, H), 0)
    td = oledlib.ImageDraw.Draw(tree)
    td.rectangle([cx - 3, 55, cx + 3, 61], fill=1)
    for top, bottom, half in ((14, 30, 11), (24, 43, 17), (36, 56, 23)):
        td.polygon([(cx, top), (cx - half, bottom), (cx + half, bottom)], fill=1)
    # boules et guirlande : pixels éteints qui clignotent en alternance
    for i, (bx, by) in enumerate(((cx - 3, 25), (cx + 4, 28), (cx - 8, 38), (cx + 1, 35), (cx + 9, 41),
                                  (cx - 14, 52), (cx - 4, 48), (cx + 6, 51), (cx + 15, 53))):
        if (int(t * 3) + i) % 3:
            td.ellipse([bx - 1, by - 1, bx + 1, by + 1], fill=0)
    cut = int(62 - (62 - 12) * grow)
    img.paste(tree.crop((0, cut, W, H)), (0, cut))
    # étoile au sommet (dans le bandeau du haut) qui pulse, avec des rayons
    if grow >= 1:
        pulse = int(t * 4) % 2
        d.polygon(oledlib.star_points(cx, 8, 6 + pulse), fill=1)
        if pulse:
            for ax, ay in ((-11, 0), (11, 0), (-8, -6), (8, -6)):
                d.point((cx + ax, 8 + ay), fill=1)
    # cadeaux au pied du sapin
    if t > 1.8:
        d.rectangle([cx + 14, 55, cx + 22, 62], outline=1)
        d.line([cx + 18, 55, cx + 18, 62], fill=1)
        d.rectangle([cx - 24, 57, cx - 17, 62], outline=1)
        d.line([cx - 24, 59, cx - 17, 59], fill=1)
    d.line([0, 63, W, 63], fill=1)
    # message qui s'écrit lettre par lettre, à droite du sapin
    lines = oledlib.wrap(d, text, oledlib.F_MSG, W - 60)[:3]
    shown = int(max(0.0, t - 1.6) * 9)
    y = 40 - len(lines) * 8
    for line in lines:
        part = line[:max(0, shown)]
        shown -= len(line)
        x = 58 + (W - 60 - d.textlength(line, font=oledlib.F_MSG)) / 2
        d.text((x, y), part, font=oledlib.F_MSG, fill=1)
        y += 16
    oledlib.snow(d, t + T_SLEIGH, n=16)
    return img


def frame(t, text):
    if t < T_SLEIGH - 0.3:
        return scene_sleigh(t)
    if t < T_SLEIGH + 0.3:  # rideau de neige entre les deux scènes
        return oledlib.tr_snow(scene_sleigh(t), scene_tree(0, text), (t - T_SLEIGH + 0.3) / 0.6)
    return scene_tree(t - T_SLEIGH - 0.3, text)


class Noel(Widget):
    id = "noel"
    title = "Intro de Noël"
    description = "Le traîneau du Père Noël traverse la nuit, puis le sapin s'illumine. À placer en tête de deck."
    order = 1
    color = (230, 60, 60)
    settings = [
        Setting("texte", "Message à côté du sapin", "text", "Joyeux Noël !"),
        Setting("toujours", "Afficher toute l'année", "bool", False, "sinon : en décembre seulement"),
    ]

    def active(self, cfg, now=None):
        return bool(cfg.get("toujours")) or (now or datetime.now()).month == 12

    def screens(self, cfg, data, now=None):
        if not self.active(cfg, now):
            return []
        text = (cfg.get("texte") or "Joyeux Noël !").strip()[:40]
        return [oledlib.Anim(lambda t: frame(t, text), seconds=SECONDS, fps=10, poster=SECONDS - 1)]

    def card(self, cfg, data):
        if not self.active(cfg):
            return None
        n = 25 - datetime.now().day
        sub = "c'est aujourd'hui !" if n == 0 else ("dans %d jour%s" % (n, "s" if n > 1 else "") if n > 0 else "")
        return {"title": "Noël", "text": "L'intro de Noël ouvre la boucle de l'écran OLED.", "sub": sub}
